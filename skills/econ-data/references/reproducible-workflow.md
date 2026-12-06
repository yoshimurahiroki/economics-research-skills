# Reproducible execution

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-data/references/reproducible-workflow.md SECTION` (its number or title).

- Locate the requested result
- Paths, versions and retained data
- Entry point and dependencies
- Promote an exploration and retain a presentation
- Carry analysis results into tables, figures and prose
- Complete outputs and failure propagation
- Reproduce the requested path
- Hand off a masked manuscript for independent replication
- Record the command and restore its environment
- Reduce a reproduction error to its first divergent stage
- Deliver the reproduced result
<!-- END GENERATED CONTENTS -->

Use [ECONOMIST](../../../runtime/ECONOMIST.md) for required consultation, reasoning, execution, integrated review and verification. Use the [execution procedure](workflow.md) for files and delivery, [state](../../../harness/state.md) for persistent version-linked reuse and restart, and the applicable [publication](../../../harness/publication.md) section for a requested publication operation.

Use the existing contracts for [complete output replacement](../../../runtime/ECONOMIST.md#5-execution), [multi-file publication](../../../harness/publication.md#complete-generation-boundary), and [Git staging, moves and scoped commits](../../../harness/publication.md#working-files-git-and-delivery).

## Locate the requested result

- Map each requested table, figure or numerical claim to its saved inputs, sample, specification, producing code and execution command.
- Establish the producer by following its writes and consumers; use filenames in prose or scripts as locators.
- Preserve access instructions, dependency versions and seeds in the existing record.
- Apply econ-data's dependency rules to reuse unchanged objects and regenerate affected outputs.

## Paths, versions and retained data

Use the [regional sales DAG](../templates/research-project.json) to assign a home to each research object. Keep the received bytes in `data/raw/`, typed source-grain tables in `data/intermediate/`, common-sample inputs in `data/analysis/`, and the named result in `analysis/`. Put figure builds in `outputs/figures/`, the article and codebook in `manuscript/`, dated presentation releases in `slides/`, and experimental specifications, logs and charts in `notes/`. The runner records published generation paths under `.agents/research/`. [H §§14.1–14.2, 30.1–30.4]

For a regional-sales study, put reusable construction functions in `src/regional_sales/`, the command wiring in `scripts/build_panel.py`, and the key and calendar tests in `tests/test_build_panel.py`. The command imports the package, takes the adopted specification as input, and writes the requested artifacts. The tests call the same construction functions on fixed records. Record the build command in the project README. E, pinned at `6b3ea9b`, `docs/workflow/ai_coding.md:151–160,260–265`, `scripts/python/simulate.py:4–33`.

Use permanent names such as `scripts/build_panel.py`, `analysis/result.json` and `outputs/figures/event-rate.pdf`. Record the question ID `regional-sales`, specification ID `regional-sales-june-2024`, run ID, result ID `regional-sales-summary`, exhibit ID `region-event-rate` and document ID in the build record. For a seminar release, fix its Git tag, result generation and SHA-256, exhibit specification and published PDF in `slides/seminar-2024-07/`. Reproduce the release from those pointers. Refresh a source into a new snapshot, compare the definitions and rebuild the affected branches under the updated adoption. E, pinned at `6b3ea9b`, `docs/workflow/reproducible_code.md:106–130,158–181`. [H §§17.5, 30.1–30.4]

Track source code, adopted specifications, data definitions, environment locks, tests, build commands and documentation in Git. For a restricted transaction register, commit a pointer such as `sources/transactions.json` with the institutional archive locator, release ID, access procedure, relative restored path, data dictionary and the SHA-256 from receipt. Store the bulk register in the approved archive. Track small synthetic inputs that reproduce the build. Retain generated results through the DAG or a selected reproduction package. E, pinned at `6b3ea9b`, `docs/workflow/reproducible_code.md:158–181,357–380`.

## Entry point and dependencies

Use the [empirical restart table](empirical-workflows.md#resume-from-the-first-changed-step) to assign changes in source vintages, shape, folds, inference or plot settings to their producing stages.

- The [local research runner](../../../harness/research.md) implements this lifecycle through `harness/state.py`: declare the adopted stages, actual files and named consumed outputs in one analysis manifest, then execute commands or numerical templates.
- Connect rendering placeholders to the exact saved statistic and unit.

Use the runner and environment rules of the [execution procedure](workflow.md). Trace the numeric chain input → transformation → estimate → exhibit, attaching the adopted sample and estimator definitions at the stages that establish them.

- Register the selected Python, R or Julia interpreter and package closure through the [existing runtime contract](../../../harness/research.md#capture-the-selected-python-r-or-julia-environment).
- Put the actual interpreter in `argv` and `runtime.probe_argv`, and any interpreter invoked by that stage in `runtime.companions`.
- Use `runtime.packages` for the selected package versions and `runtime.files` for the adopted requirements, Pixi/rv locks or Julia Project/Manifest files; also declare those files as stage inputs.
- Use `runtime.requirements` when the complete named requirement file defines the selected environment.

- Files referenced inside an analysis specification participate in that stage's input identity.
- The research runner resolves its existing entry points' data, construction records, canonical tables, model sources and saved-result references using the producer's path rules, and follows those rules for generated specifications from completed dependencies.
- Store generated table and analysis references relative to their containing record or specification so publishing the generation preserves them.
- Table formats and SQL execution select the corresponding reader and engine packages in the declared runtime.
- Declare external wrapper commands in the stage's `executables` list.

- Track the inputs that determine output identity: data version, code and relevant helpers, adopted definitions, parameters, seeds and relevant environment settings.
- Reuse requires matching dependencies and a completed output. Compare versions, definitions and completion evidence in addition to timestamps and filenames.
- Rebuild affected descendants and retain unaffected results.
- Use the current dependency record to track status.
- When persistent task state is needed, map these used artifacts and definitions to `consumes` under [the state contract](../../../harness/state.md); `after` records start order.
- Track the consumed output ID, content version and definition versions.
- Reuse this result and its comparison records when their own consumed outputs and definitions remain current.
- A changed consumed definition invalidates affected results even when their displayed values match.
- A joint publication request requires a publication group.

- When presentation changes would rerun costly estimation, save the model quantities and requested diagnostics under the lifecycle below.
- Use the existing result object and dependency system.
- Add persistent caching when avoided computation exceeds storage and dependency-management costs.
- Keep one producer for each result; update that producer and its consumers through the existing pipeline and status store.

## Promote an exploration and retain a presentation

Use the [employment project](../../econ-writing/references/models/research-publication/workflow.md) for the build commands and output paths. Give the exploration a numbered directory, record its input version and SHA-256, and track its code and projection theme. Save the two state rows once. The exploration QMD loads the saved Markdown table and displays the figure drawn from the saved CSV.

Record the initial selection in the adoption card. Carry the sample, observation unit, outcome unit, estimand, producer and consumer IDs there. Assign later input snapshots to the current-result stage. The paper extracts the current selection for its headline contrast, sample count, table rows and figure. Register QMD statistic keys through the runner and type the bibliography key once in the Zotero record.

Assign each seminar a dated release and record the SHA-256 of its result and theme in that release. Keep the rendered deck with its QMD, saved result, figure inputs and release record. Treat the paper theme as a drawing input. The worked project keeps the compiled article beside a relative image path, so a new palette redraws the SVG and PDF and reuses the compiled article. Sources H §§25.1–25.5, 26.1–26.5, 29.5 and 33.5.

## Carry analysis results into tables, figures and prose

- Apply this lifecycle when producing, managing or reusing analysis outputs.
- For a bounded explanation or prose revision, use the supplied table's sufficient estimates, definitions and adopted selection directly; a requested calculation authorizes retrieval of row identities or a refit when it requires them.
- Retrieve the calculation inputs required by the requested claim, comparison or new statistic.

- For reusable analysis, use the project's existing keys or records for a stable identity of the economic question or requested output, the adopted specification revision, and each execution attempt.
- Use the existing registry for a single calculation.
- A rerun changes the run identity; a specification change also changes the revision.
- Select the intended result explicitly under the publication rule below.

- Attach the calculation's contract by reference to the saved result: source and derived-input versions, actual selected sample and exclusion rule, outcome and regressor definitions, and the estimator.
- For regression, record the formula or equivalent design, fixed effects, category encodings and reference levels, weight meaning and normalization, and requested inference settings such as clustering unit, small-sample adjustment or resampling scheme.
- Retain actual fitted-row identities or a reproducible sample artifact. After estimation, reconcile that sample with the intended filter and count.
- Record units, population, period and denominator where they define the statistic.
- Record the fields that define the operation. For an unweighted descriptive total, record its eligible observations and units.
- Reuse the adopted specification and sample records through a reference shared by the rows.

- Save reusable numeric quantities in a versioned structured result with named keys.
- Preserve precision for downstream calculations and round at rendering.
- Identify a coefficient by its variable, transformation, level or interaction and reference-category meaning.
- Give a contrast its own key and defining expression or weights over the named terms.
- Keep the ordered design-to-key mapping when a library's matrix order matters.
- A changed term meaning requires a changed definition; a display-label edit retains the key.
- Compute a point contrast from the named estimates and weights.
- For each requested post-estimation calculation, retain its required fitted object, complete covariance or resampling draws and the environment needed to load them.

- For model-based results, carry the [design handoff's](../../econ-design/references/designs.md#deliver-the-selected-result) equation-to-quantity mapping in the existing adopted definitions.
- Use the model fields supported by [saved display metadata](../../econ-writing/references/result-artifacts.md#save-displays-at-analysis-or-registration) for contract and knowledge locators, equations, notation, parameter roles, assumptions, normalization, equilibrium selection, welfare definition and horizon.
- Record each parameter role's source and unit and each policy or value's state and time coordinates.
- Keep full calculated paths in `source_result` and place their adopted scenario definition in the display metadata.
- The artifact specification's `sources[].metadata` can attach these established definitions when registering a saved result.

- Record fit status and each requested quantity's status in the existing result object.
- Mark a collinear term or reference level with its actual status; preserve an estimated zero as a numeric estimate.
- Determine fit completion from the estimator's adopted termination condition and the actual response.
- Apply the task's diagnostic-use rule to intermediate solver output.
- Release each downstream calculation when its named inputs are present and complete, and retain the recorded cause of an omitted quantity.

- Make tables, figures and numerical prose consumers of the same selected numeric result and definitions.
- When several outputs reuse it, map each cell, point or sentence to its statistic key and specification in the existing build record.
- Display conversions, rounding, labels and layout belong to rendering.
- A changed outcome scale, contrast or denominator changes the calculation and its dependencies, even for a request framed as a figure edit.
- Keep technical provenance in result and operational records; research prose states the economic definition, mechanism and requested quantities under WRITING.

- Use the existing `gallery select` operation to hand the chosen display rows, `metadata.result_definitions` and `source_reference` to writing.
- Match a sentence's quantity to its selected `result_id`, named row or statistic, unit and scenario; use the saved equation and parameter roles to explain the mechanism.
- Selection retrieves the registered content and preserves its source version.
- A requested calculation that changes a contrast, valuation or equilibrium runs again in its producing analysis and updates the affected result and prose through the same dependencies.
- Revisions to wording, notation labels or exhibit layout consume the established quantities.

- For reusable descriptive tables and plots, save the calculated summary at its declared grain with the relevant group, period or bin keys, statistic, usable count, denominator, weights, population, period and units that reproduce its definition.
- Retain bin edges and interval closure for binned data; retain the chosen quantile convention for quantiles.
- Reference the shared sample, weight definition and units from each row.
- Let the table, plot and caption consume that summary.
- State a rate's or mean's denominator in the unit, axis, table heading or explanatory text that defines the quantity.
- Show differences in compared samples or observation opportunities and state common definitions once.
- Choose displayed information for the reader's understanding, comparison and judgment; show the counts and denominators that define the exhibit's comparison.
- Keep display order, labels, colors, output dimensions and format in the existing rendering specification.
- A label change reuses the summary; a changed denominator, group definition, binning or quantile convention regenerates the affected summaries and consumers.
- Keep missing cells distinguishable from observed zero cells in that shared object.

- For a comparison, match named quantities and trace the changed source, sample, measure, specification and estimator.
- To isolate a requested component within scope, hold the other components fixed and compare the resulting named quantities.
- Give each common-sample or specification-specific result its own population and identity.
- Report the quantities that change and attribute each contribution to the comparison that establishes it.

- Select the current result for each intended output through the project's existing specification-to-run mapping or manifest.
- Publish a complete result when it matches the currently active selection, using the [publication boundary](../../../runtime/ECONOMIST.md#5-execution).
- This keeps exploratory variants, failed retries and older attempts finishing late from replacing the adopted result.
- A prior complete result remains usable for outputs selecting its dependencies; outputs requesting revised dependencies wait for a matching result.

## Complete outputs and failure propagation

Use [publication contract](../../../runtime/ECONOMIST.md#5-execution) to expose a complete output generation; use [state](../../../harness/state.md) to resume a failed stage when persistent state is needed. Use its [working files and delivery rules](../../../harness/publication.md#working-files-git-and-delivery) for relocation, Git and packaging.

- The runner drains command output into a bounded diagnostic in the existing execution result.
- Follow the [runner's recovery procedure](../../../harness/research.md#recover-interrupted-attempts) after an interruption or execution failure.

- Interpret empty results through the stage's contract and [sample-accounting rules](implementation-data.md#3-construct-the-shared-sample-and-account-for-exclusions).
- For a permitted zero-row result, publish the expected schema, count and input/rule identity.
- For an estimate requiring observations, stop that dependent stage and record the unavailable estimate in the internal execution record.
- A missing required file, a truncated file, or a file containing the header alone where rows are required fails the output contract even on a successful exit.

## Reproduce the requested path

- Run the requested path through its actual entry point and inspect the requested outputs.
- Use the full pipeline for a requested clean reproduction or a result that requires the full dependency chain.
- Compare affected outputs with the specified reference using the adopted tolerance or one derived from rounding and numerical calculation.
- Reuse established checks of unchanged inputs.
- Trace a mismatch to its sample, source version, definition or calculation; repair the producing error, regenerate affected consumers and repeat their comparison.
- Keep the reproduced quantities and their source correspondence in the requested research output.
- Select this operation for an explicit reproduction request.

Use replication studies to examine the analysis choices in the original study. When a subgroup finding arose from examination of the data, specify that subgroup before the follow-up experiment and use the new observations to estimate its treatment effect (Imbens 2021, pp. 168–169).

## Hand off a masked manuscript for independent replication

1. The original analyst freezes the adopted manuscript, compiled PDF, tables and figure coordinates. Record the raw-data SHA-256, actual fitted sample ID, estimator specification, weights, fixed effects, inference and environment locks. Assign stable keys to counts, coefficients, SEs, interval limits and reference or omitted categories. Use the same key when prose, table cells and plotted points quote the same quantity. Generate `answer.csv` from the saved result at full precision.
2. The handoff editor replaces the empirical values with their keys in `masked-manuscript.qmd` and its table cells. Replace plotted points, curves and intervals with a figure skeleton that identifies each series and its keys. Retain axis titles and units. For an employment study the prose says “The employment effect is [EMP-01] percentage points, with SE [EMP-02], interval [EMP-03] to [EMP-04] and [EMP-05] observations.” Retain formulas, sample rules, row and column labels and comparison groups. Search captions, annotation layers, figure assets and manuscript attachments for leaked values. Give the independent implementer the masked document, methods, schema and synthetic input. Match field names, types, composite keys, frequency, categories, missing codes and sample structure with generated values. Keep the original code, results, conversations, raw data and answer in evaluator storage.
3. The implementer writes the independent code, dependency declarations, regeneration command, promised output keys and `ambiguity.md`. For the example, document how the adopted event window and clustering unit follow from the masked methods. Run the code on the dummy data and freeze the implementation and environment. The evaluator runs that version on the frozen original input through its authorized data path, captures the command and exit code, and saves `replication.csv`.
4. The evaluator copies the [comparison template](../templates/replication-comparison.json) beside the two CSVs and sets one rule per statistic before receiving the independent values. Use exact integer counts and event times, exact category codes and a tolerance in each estimate's unit. Both CSVs use UTF-8. The reference names `source_result`, for example `employment-fit-v3`. With a registered sample, confirm that the actual fitted keys match its `sample_id`. For direct sample matching, specify a canonical encoding of sorted fitted keys and write its SHA-256 to `sample_id` in both files. Use `status=value` for a numeric or categorical value. Use a blank value with `unreported`, `undefined`, `positive_infinity` or `negative_infinity` for the corresponding state. Use an integer token for each count or event time. Specify the inferential method and interval level in the frozen specification.

```csv
key,statistic,reference_value,unit,source_result,sample_id,status
EMP-01,employment_effect,1.36,pp,employment-fit-v3,employment-panel,value
EMP-02,employment_se,0.42857142857142855,pp,employment-fit-v3,employment-panel,value
EMP-03,employment_ci_low,0.52,pp,employment-fit-v3,employment-panel,value
EMP-04,employment_ci_high,2.20,pp,employment-fit-v3,employment-panel,value
EMP-05,n_obs,1240,observations,employment-fit-v3,employment-panel,value
```

Use this structure for the independent output. Its row order follows the independent implementation.

```csv
key,statistic,replicated_value,unit,sample_id,status
EMP-05,n_obs,1240,observations,employment-panel,value
EMP-01,employment_effect,1.360000001,pp,employment-panel,value
EMP-02,employment_se,0.42857142857142855,pp,employment-panel,value
EMP-03,employment_ci_low,0.52,pp,employment-panel,value
EMP-04,employment_ci_high,2.20,pp,employment-panel,value
```

Run the [comparison command](../../../harness/reproduction.py) from the ERS root. Relative CSV paths resolve from the comparison JSON directory. Keep the output report and exit code with the evaluation record.

```sh
pixi run --locked python harness/reproduction.py compare "replication evaluation/replication-comparison.json" \
  > "replication evaluation/comparison.json"
```

The comparator takes the union of unique keys and compares statistic, unit, sample ID, status and value. For a finite estimate with reference value `a` and independent value `b`, accept `abs(b - a) <= atol + rtol * abs(a)`. The example's estimate falls within `[1.3599999863, 1.3600000137]`. All five rows report `within_tolerance` and the command exits 0. A key present on one side reports `missing_key` and names the side to supply it. A field or value mismatch reports `comparison_failure` and names the fields to inspect. Both outcomes produce a report and exit 1. Invalid input structure, such as duplicate keys, exits 2. The report records all compared and missing keys, both input values and the verdict counts.

Trace count differences through population, period, keys, exclusions and fitted rows. Trace means and rates through weights, denominators, missing codes and timing. Trace coefficient differences through regressor definitions, reference groups, fixed effects, weights and the estimator. Trace SE and interval differences through clustering, degrees of freedom, resampling and interval level. Trace event curves through cohort, event time and comparison groups. For a discrepancy in a rendered figure, trace coordinates, units, bins and axes. For a same-code replay, start with the input hashes, runtime, seed and thread settings. Record the first divergent stage and the method choice in `ambiguity.md`. Repair the manuscript description or producing code and repeat the independent comparison against the selected version. Source H §§31.2–31.6.

## Record the command and restore its environment

Record the entry directory, exact argv, path bases, input version, adopted environment, output path and exit code. Shell commands quote paths with spaces. A DAG stage uses one string per argument. Its cwd is the pending generation, `{root}` selects the project directory for source inputs, `{dep:STAGE:NAME}` selects a completed dependency, and `{out:NAME}` selects the destination inside the new generation. Analysis specification references resolve from their specification and `skills/econ-data/scripts/research_data.py` references from its `--root`. Use `research:execution` for the recorded `cwd`, `argv`, `returncode` and bounded output. Keep a producer's exit code before a downstream shell pipe, or use Bash `pipefail` and record `PIPESTATUS` for a pipeline. Sources H §§16.1–16.3. E `docs/workflow/bash_commands.md:11–85,117–145,304–340`, revision `6b3ea9b`.

For a project wrapper, give `scripts/replicate.sh` a shebang matching its interpreter and record its executable bit with `chmod u+x scripts/replicate.sh`. Git's executable mode for that file is `100755`; use `git add --chmod=+x scripts/replicate.sh` to stage the mode explicitly. Name and document the settings in the project command and its startup file. For example `config/replication.env` sets `export OMP_NUM_THREADS=1` and a clean Bash run loads it with `source "config/replication.env"`. For interactive Bash record the environment setup in `.bashrc`, with a login startup file sourcing it where the project uses that setup. Set the deterministic value in the stage's `env` and supply authorized host settings by variable name in `inherit_env`. The runner records inherited values as hashes. Keep tokens in their approved storage and out of logs. E `docs/workflow/bash_commands.md:53–65,117–129` and `exercise/bash-commands/report/answers.md:9–55`, revision `6b3ea9b`.

This stage invokes the executable wrapper, which extracts its first argument and writes its second. Its input is one argument even with a space in the filename.

```json
{
  "id": "replicate",
  "inputs": ["scripts/replicate.sh", "data/raw/employment panel.csv"],
  "depends": {},
  "outputs": {"result": "replication.csv"},
  "argv": ["/usr/bin/bash", "-c", "exec \"$1\" \"$2\" \"$3\"", "replay", "{root}/scripts/replicate.sh", "{root}/data/raw/employment panel.csv", "{out:result}"],
  "env": {"PATH": "/usr/bin:/bin", "OMP_NUM_THREADS": "1"}
}
```

Restore the adopted environment from its project root. In ERS run `pixi install --locked` and use `pixi run --locked` for commands. In an independent Python project run `uv sync --locked` against `uv.lock` and select its `.venv/bin/python`; in an independent R project run `Rscript -e 'renv::restore()'` from the renv root with its pinned R and project startup. Record the resolved interpreter, version, package versions, OS and CPU from `uname -sm`, and system dependencies used by the calculation. For a Python ERS stage declare `pyproject.toml` and `pixi.lock` in `inputs` and `runtime.files`, and give `argv` and `runtime.probe_argv` the same selected interpreter path. For uv declare `pyproject.toml` and `uv.lock`; for renv declare `renv.lock` and the selected project startup files and R library location. The [runtime contract](../../../harness/research.md#capture-the-selected-python-r-or-julia-environment) records those file hashes and the executable path, hash and observed version with the result. Restore the same lock for replay. Sources H §§15.1–15.4. E `README.md:132–231`, `uv.lock:1–3` and `renv.lock:1–19`, revision `6b3ea9b`.

## Reduce a reproduction error to its first divergent stage

Start with the failing command, its `cwd`, selected environment, exit code, and first diagnostic. Keep the smallest input that reaches the same code and reproduces the discrepancy. Record the expected and observed output and compare the first intermediate output that diverges. For a panel join, keep one key `(store_id=NJ03, year=2024)` and two matching rows on the right. Run the join stage with those inputs and its original `many_to_one` contract. The duplicate should fail before any estimate is produced. Compare the input grain and the stage's key definition, then correct the producer that emitted two rows for that key. Run the tiny input through the repaired join, then regenerate the affected outputs with the original input and compare them to the adopted definitions. Sources H §34. E `docs/workflow/ai_coding.md:213–233`, revision `6b3ea9b`.

## Deliver the reproduced result

Deliver the requested result and comparison with the source under econ-data's output and reporting rules. Requested text and exhibits follow [WRITING](../../../runtime/WRITING.md) and use the reproduced quantities and definitions.
