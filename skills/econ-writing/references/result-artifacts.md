# Generate artifacts from saved research results

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-writing/references/result-artifacts.md SECTION` (its number or title).

- Research memos and paper exhibits
- Artifact scope
- Save displays at analysis or registration
- Publish figures from saved coordinates
- Publish a dashboard from saved results
- Browse compare and edit saved results
- Source basis for reuse and provenance
- Default LaTeX family
- Adopt an artifact specification
- Claims, coverage and requested re-review
- Interface: Save displays at analysis or registration
- Interface: Browse compare and edit saved results
- Interface: Default LaTeX family
- Interface: Adopt an artifact specification
- Interface: Claims, coverage and requested re-review
<!-- END GENERATED CONTENTS -->

Use to turn saved results into tables, figures, numerical text and slides: registration, display specifications, inference blocks, model-based displays and claim coverage.

Contents:

- [Artifact scope](#artifact-scope)
- [Research memos and paper exhibits](#research-memos-and-paper-exhibits)
- [Save displays at analysis or registration](#save-displays-at-analysis-or-registration)
- [Publish figures from saved coordinates](#publish-figures-from-saved-coordinates)
- [Browse compare and edit saved results](#browse-compare-and-edit-saved-results)
- [Source basis for reuse and provenance](#source-basis-for-reuse-and-provenance)
- [Default LaTeX family](#default-latex-family)
- [Adopt an artifact specification](#adopt-an-artifact-specification)
- [Claims, coverage and requested re-review](#claims-coverage-and-requested-re-review)
- [Interface: Save displays at analysis or registration](#interface-save-displays-at-analysis-or-registration)
- [Interface: Browse compare and edit saved results](#interface-browse-compare-and-edit-saved-results)
- [Interface: Default LaTeX family](#interface-default-latex-family)
- [Interface: Adopt an artifact specification](#interface-adopt-an-artifact-specification)
- [Interface: Claims, coverage and requested re-review](#interface-claims-coverage-and-requested-re-review)

## Research memos and paper exhibits

The body follows [W1–W2](paper-workflow.md#w1-argument-sheet) and [G1](paragraph-workflow.md#g1-paragraph-sheet). A Markdown research memo opens with the answer, its comparison and its magnitude. Each paragraph ends in the result that raises the next question, and the next paragraph compares the evidence that answers it, explains its economic meaning and derives the implication. Headings name these questions or answers. A paper establishes premises and results in the order the argument needs; slide bullets hold parallel facts and prose holds dependent steps.

Exhibits come from the main-text results adopted in A5 of the [analysis sequence](../../econ-data/references/workflow.md#six-stages-of-data-analysis), and A6 adds the minimal robustness those claims need. The existing storyline and exhibit plan records each claim and exhibit ID, its placement and its adoption reason; the placement reason names the question raised by the preceding claim and the proposition the exhibit establishes. The decisive comparison and the competing result that changes its reading sit together in the body, additional evidence the argument needs goes to the appendix, and other runs and unused specifications stay in the work record. When an adopted result changes, the questions, claims, exhibits and implications that depend on it are revised under W2/G1 before composing. [Finish](../../../runtime/WRITING.md#5-finish) checks the sequence, numbers, conditions and sources against the current plan. The requested level of detail applies, and the complete saved results are kept.

- Present explanatory tables in concise Japanese and empirical result tables and figures in English, using economics journal conventions. Give a concrete example of the observation unit (e.g., a named municipality in the sample or its geographic code) and identify the sample, period, outcome units and inference method for each exhibit.
- Choose the display to answer its comparison question. Give the decisive result the greatest visual prominence. Select each panel for its role in the argument and its legibility in the medium.
- For event studies and group trends, the level and log panels are the default when both scales have economic meaning. Use an appropriate saved scale in displays of outcomes such as percentage-point employment effects or other outcomes defined in levels. Draw one adopted interval per plotted estimate; different specifications or inference sets retain their own series or panels.
- In a DiD with level and log panels, preserve each panel's estimand, sample, outcome transformation and identifying restriction. Define the log support and save any exclusions or alternative transformations in that panel's specification.

Use the existing result registration and provenance paths for registered displays. For a saved CSV or TSV, the following templates produce paper exhibits directly from its rows. Keep the selected source result and its version and definitions alongside the exhibit. Labels, captions, notes and interval labels follow the [English profile](../../../profiles/top-five-en/PROFILE.md); the adjoining text or a concise note explains the decisive contrast.

### Paper tables

[paper_table.py](../templates/paper_table.py) produces a Markdown table and a LaTeX table with booktabs rules from the same input. Each row in the input identifies a term and a model. The first appearance of each term and model sets the displayed order. Arrange the selected rows by the comparison in the adopted storyline: primary estimates first, nearby alternatives that change their interpretation, then supporting results at the appropriate location. For registered regression displays, use the existing `term_order`, `model_order` and panel settings. Keep the original result IDs, values, intervals, missing cells and units attached to each row and column.

| Column | Saved value |
| --- | --- |
| `term` | English outcome or coefficient label |
| `model` | English specification or group label |
| `estimate` | Coefficient or descriptive statistic |
| `se` | Standard error |
| `ci_low`, `ci_high` | Lower and upper endpoints of the selected interval |
| `n` | Observation count for the model |
| `baseline_mean` | Baseline outcome mean for the model |

The renderer places the estimate, standard error in parentheses, confidence interval in brackets, observations and baseline mean in paper-table order. Empty numeric cells preserve absent quantities; supply interval endpoints as a pair. Repeat model-level statistics with the same values across terms, or supply them on one row for that model. In descriptive tables, use the statistic or variable name as the term and the comparison group as the model. Supply saved means, medians or standard deviations as estimates with their corresponding term labels.

Example input (illustrative DiD estimates):

```csv
term,model,estimate,se,ci_low,ci_high,n,baseline_mean
Post x Treated,Level,-0.640,0.460,-1.540,0.260,1200,54.200
Post x Treated,Log,-0.0126,0.0104,-0.0330,0.0077,1200,3.990
```

Run from the ERS root:

```sh
pixi run --locked python skills/econ-writing/templates/paper_table.py analysis/att.csv \
  --output outputs/table-att --caption "Effects on the outcome" \
  --interval-label "95% CI" --digits 4 \
  --note "County-year observations; standard errors clustered by state."
```

The command writes `outputs/table-att.md` and `outputs/table-att.tex`. Load `booktabs` in the LaTeX preamble. The table's caption, notes and model labels supply the outcome scale, units, sample and inference definition. Put the relevant sample, comparison, denominator, weight, period and inference definition at the start of the notes when needed to read the table. Give technical reproduction details a reference to the corresponding source or work record.

### Paper figures

[paper_figure.py](../templates/paper_figure.py) produces PDF and PNG figures with panels A (level) and B (log) from the saved coordinates. Supply the same fields for an event study and a group trend:

| Column | Saved value |
| --- | --- |
| `scale` | `level` or `log` |
| `x` | Numeric event time or calendar time |
| `series` | English series name |
| `estimate` | Estimate or group mean on the saved scale |
| `ci_low`, `ci_high` | Endpoints of one saved interval, or two empty cells for a descriptive point |

Supply both scales from the producing analysis for this two-panel template. When the question calls for a single saved scale, or when the level measure defines the comparison, use the existing [saved-coordinate renderer](#publish-figures-from-saved-coordinates) with that scale. Preserve the original estimates and interval endpoints in each specification, and identify different specifications or sensitivity assumptions through their series or panels. A row with empty estimate and interval cells marks an unestimated period and starts a gap in the plotted line. The figure draws the stored intervals and retains each series' line style and marker across panels. In event-study figures, the horizontal reference line is zero and the vertical event line defaults to event time zero. Supply the event time used in the result. For group trends, the horizontal axis defaults to calendar year.

Example input (illustrative quarterly event-study estimates):

```csv
scale,x,series,estimate,ci_low,ci_high
level,-1,ATT,,,
level,0,ATT,-0.6,-1.5,0.3
log,-1,ATT,,,
log,0,ATT,-0.01,-0.03,0.01
```

```sh
pixi run --locked python skills/econ-writing/templates/paper_figure.py analysis/event.csv \
  --output outputs/figure-event --kind event-study --event-time 0 \
  --xlabel "Quarters since reform" --level-label "Employment per establishment" \
  --log-label "Log employment" --interval-label "Illustrative intervals"
```

Use `--kind group-trends --xlabel Year` for saved means by group and time. The command writes the figure to `outputs/figure-event.pdf` and `outputs/figure-event.png`. Give the population, period, weights and inference method in the accompanying figure caption.

## Artifact scope

Apply [WRITING](../../../runtime/WRITING.md) to every prose and visual choice. Existing technical interfaces and scientific results below remain in force.

Place quantities and exhibits as the corresponding parts of the exemplar documents do; the [genre registry](../../../registry/genre_structures.json) records the bindings. Assign each quantity a main placement and record the role of each re-display. Repeat a value in the body, title, exhibit or caption when the new placement provides a needed comparison, benchmark or interpretation. Order rows, columns and panels by the role of each result in the argument, keeping the saved scientific quantities and definitions intact. Table orientation, column count and specification marks follow the selected outlet.

For each consequential claim, the result interpretation at its research owner (ECONOMIST) establishes the argument: the compared objects with their populations, units and periods; the magnitude against a benchmark or decision threshold, with the assumptions behind each interval endpoint stated beside it (WRITING [section 3](../../../runtime/WRITING.md#3-expression-rules) works one example); whose constraint, incentive or choice generates the result; the strongest competing explanation and the observation that separates it; and the decision the claim changes. A memo, discussion or slide presents the steps that determine the conclusion, in the order from evidence to inference, with the scientific conditions and precision beside the conclusion they define. Headings follow the relations the reader needs. Reopen the research judgment when the evidence a decision needs is missing.

- Complete the economist's procedure's result interpretation before registering a consequential analytical claim.
- Register the saved report with `sources[].metadata.result_interpretation={"path":...,"sha256":...}` in this artifact specification.
- Registration checks its exact result and specification hashes, retains the judgment reference with the existing producer and carries it into Gallery links.
- An interpretation for different result bytes is refused.
- Display edits retain numerical rows and existing prose; internal judgment fields remain internal. A change in the claim or its conditions calls for updated interpretation and the dependent public text.
- Reuse a matching adopted interpretation directly.

- The artifact operations extend `harness/research_evidence.py` and generate a manifest for the existing `harness/research.py` DAG.
- The research owner adopts the result sources, displayed quantities, units, words, equations and code spans.
- The resulting registry retains each original result in full. Preserve the covariance, inference reference, confidence-set structure and JSON nulls.
- Each input is identified by its project-relative path and SHA-256.
- A binding fixes the correspondence between each saved input and its displayed quantity and reports `status:"bound"`.
- A binding can carry a substantive judgment, kept with its supporting evidence.

Numerical prose and slide bodies use scalar projection. Compose the wording in a UTF-8 template with `{{stat:ID}}` tokens. Save schema `ers-scalar-projection-v1` with `quantities` and `bindings` objects. Each quantity ID owns `label`, `unit`, population, period and outcome, and exactly one of: `saved:{path,sha256,keys,unit_keys}` selecting a JSON scalar with `evidence.lookup`; `value` with `source:{document_id,locator}`; or `expression` over named quantities, decimal constants, parentheses and `+ - * /`. `unit_keys` selects the saved unit when the source declares it. Composition selections retain their registry path/hash, exact keys and original quantity origins.

Each binding selects `quantity`, decimal `format` (for example `,.0f` or `+.2f`), `scale`, `rounding` (`half_even`, `half_up`, `down`), `sign` (`ascii`, `unicode`), `prefix` and `suffix`. Copy exact prefixes and suffixes with their Japanese units and TeX escapes. Decimal arithmetic precedes display-time rounding. Label each figure by economic outcome and unit even when the digits are equal. Save published estimates and their precision measures as source primitives. save calculated displays as formulas.

```sh
python3 harness/research_artifacts.py scalars --root . \
  --spec work/TOPIC-quantities.json \
  --template work/TOPIC-draft.in.md \
  --output work/TOPIC-draft.md \
  --trace work/TOPIC-quantities-trace.json
```

A deliverable file that carries a table or figure is written this way: finish reads its trace beside it as `FILE.scalar-trace.json` and requires every number with a unit other than a year, and every decimal or signed number, to come from a `{{stat:ID}}` token. A TeX file and the files it inputs form one deliverable, and a file of tables or figures written by `skills/econ-writing/templates/paper_table.py` or `harness/research_artifacts.py table` is read as is.

Completion is the projected draft and its `ers-scalar-trace-v1` record: source identities and keys, formula inputs, computed values and units, display conversions, exact numerical and unit spans, template/specification/body hashes. The command reports paths, hashes and occurrence counts. Submit that complete projected draft to the existing finish transaction and output its complete saved body. Scripts consume the full quantity record; writing consumes selected projections and compact trace. Embedded `templates` map output paths to tokenized model bodies and use the same command with `--models`.

## Save displays at analysis or registration

1. **Routed result → display metadata.** Save supported claims in `metadata.public_claims`; retain assumptions, restrictions, missingness, failures and notes in `metadata.internal`. Carry the scientific conditions that define the displayed claim into the public claim, accompanying text or caption; Reserve run and diagnostic records for the internal metadata. Keep the complete scientific result and existing diagnostic fields at their original owner. Each public claim names its quantity with the population, period and units that define it and carries its numerical uncertainty; apply [WRITING](../../../runtime/WRITING.md) to its expression.
2. **Saved precision measures → renderer.** `metadata.uncertainty` selects numerical cells by zero-based `row`, `columns`, `kind`, quantity `label` and `unit`. Use `se` or `p_value` with one column; `p_value` uses the dimensionless unit `"1"`. Use `confidence_interval` or `credible_interval` with two ordered endpoint columns and the saved fractional `level`. Example: `{"kind":"confidence_interval","row":0,"columns":["ci_low","ci_high"],"label":"Employment","unit":"pp","level":0.95}` renders `Employment: 95% CI [-1, 5] pp` from those saved cells. The renderer preserves signs and zeros and applies the saved column formats. Existing numerical rows and confidence-set displays retain their source definitions, with nulls, disconnected components and unbounded sets preserved. The `p_value`, interval and `joint_test` values go to the exhibits and the saved result, while the text states estimates and magnitudes.
3. **Selected display → public artifact.** Gallery formats those fields as `public_text` for HTML, Markdown, LaTeX, plots and meeting consumers. Selection retains scientific metadata and internal records for writing; public renderers use the explicit projection. Register metadata changes through the existing result-registration path and regenerate affected assets. Review titles, labels and claims against WRITING and the selected population, period, unit and result. Associate each claim and label with a consulted corresponding original and the saved cells, and adapt the form to the target.
- Public claims record the complete saved display.
- A row-filtered selection emits its selected standard errors and intervals and retains the original claims internally; adopt a claim for the new selection through result registration.
- Gallery's returned `public_text` is the resolved read-only projection consumed by meeting formats.
- Edit the original registered item and select it again to update that projection.

- The same `research-artifact-registry-v1` registry holds an `items` object keyed by stable display IDs.
- Save the rows needed by a table or plot when the analysis produces them.
- A saved source result can carry `display_items`, an array of the display records below, or `display:{kind,rows,metadata}` with nested saved blocks.
- Named additional blocks in `displays` retain separate pointwise/simultaneous or design-specific views.
- Normalization maps those blocks to the existing items. Use a named coefficient or statistic table for coefficient or statistic sources awaiting display rows.
- Register an existing saved registry to create one PNG per selected display, usable in previews and native Google Slides:

- `--items analysis/display-items.json` selects an explicit array of display records supplied by the completed analysis.
- An existing item's `id` with display or metadata overrides reuses its saved rows and columns.
- Use `--no-render` to register the rows and settings with an empty asset list.
- Use repeated `--format` arguments to generate the required SVG, PNG, HTML, PDF or LaTeX files.
- Save the requested inference with the official producing function before registration.

- Keep one canonical registry for a research result and its displays.
- `save_registry` stores common display definitions and producer information in `shared_metadata`; each item retains its `metadata_ref` and its distinct fields.
- Identical producer containers and resolved options use `source_fields` to reference their keys inside the same record's complete `source_result`.
- `load`, `gallery_registry` and the evidence reader restore the same public record and item values from those saved references.
- Save display overrides and regenerate the formats used by the selected manuscript or meeting.
- Skill packages contain the reusable implementation and rules; each research project retains its own inputs and completed results.

- Each item contains `id`, `title`, `kind`, `result_ids`, `columns`, `rows`, `metadata`, `display`, `interpretation`, `status`, `links` and `files`.
- `columns` is an array of `{key,label,unit}`.
- Each row contains scalar saved cells and its `result_id`; JSON null remains a missing cell and numeric zero remains zero.
- `files` is an array of project-relative display paths.
- Basic kinds are `descriptive`, `sample_composition`, `distribution`, `time_series`, `group_comparison`, `coefficient`, `event_study`, `robustness`, `alternative_specification`, `table` and `figure`.

- A producer's `display` or named `displays` block can supply the same `columns` and `display` objects.
- Registration retains their labels, units, selected axes, series, facets and formats; for omitted presentation choices, select settings from the corresponding consulted original and save them as the presentation settings.
- For a structural result, save parameter and moment tables as `kind:"table"` and scenario outcomes as `kind:"structural"`.
- Give a row its `scenario`, `quantity`, `value` and `unit`.
- The interface accepts `display:{plot_type:"bar",x:"scenario",y:"value",facet:"quantity"}`; Select a presentation drawn from a consulted original that preserves the saved scientific definitions and distinct units.
- Each panel prints its saved unit.
- The producer saves every requested aggregate, difference and welfare measure before registration.
- A confidence-set display assigns one row to each parameter and result, with each connected component on the row for its parameter.

- Save each descriptive summary at its analysis grain, with the relevant group, period or bin keys, usable counts, denominator, weights and measurement units.
- Preserve bin edges and interval closure for distributions, and the adopted convention for quantiles.
- Save coefficient and event-study estimates together with their already computed endpoints.
- The renderer selects and draws those cells.

- `skills/econ-data/scripts/research_data.py describe` produces Table 1 (mean, SD, median, requested quantiles and usable counts), group balance, sample flow, trends and saved distribution coordinates through the [descriptive-result interface](../../econ-data/references/research-data.md#saved-descriptive-results).
- Distribution metadata names `distribution_type`: `histogram`, `density`, `ecdf` or `box`.
- Histograms save bin edges and counts; density and ECDF plots save coordinates; box plots save `ymin`, `lower`, `middle`, `upper`, `ymax` and outlier counts.
- Rendering loads those quantities as saved.
- An individual observation identity remains in the scientific result; display metadata keeps sample definitions, groups, periods and aggregate contributions.

- Save a quantile-effect curve as `kind:"qte"` with numeric `quantile`, `estimate` and its computed `ci_low` / `ci_high` endpoints.
- Registration maps it to the existing line figure, whose renderer places the quantile on the horizontal axis and the outcome unit on the vertical axis.
- Select a presentation drawn from a consulted eligible original that preserves the saved definitions.
- A counterfactual CDF uses `kind:"distribution"`, `metadata.distribution_type:"ecdf"`, its outcome unit in `metadata.outcome_unit`, and a named `display.series` for each potential-outcome distribution.
- Preserve the producing estimand, target population, aggregation and pointwise or simultaneous inference.

- Save a continuous-DID dose curve as `kind:"dose-response"` with `dose`, `estimate`, `se` and the official `ci_low` / `ci_high`.
- The existing line figure can use the saved dose unit horizontally and the target's unit vertically: outcome units for ATT(d), outcome units per dose unit for ACRT(d).
- Select a presentation drawn from a consulted eligible original that preserves the saved definitions.
- Event-time aggregates use the existing `event_study` display.
- Carry `target_parameter`, `dose_support`, `dose_est_method`, `dose_time_invariant`, `parallel_trends_type`, `dose_aggregation` and the adopted `dose_cohort_independence` with the cohort, comparison, population, period and inference definitions.
- Select the saved pointwise or simultaneous block and its actual critical value.
- The producing `contdid::ggcont_did()` output and serialized fit remain attached to the same result.
- Writing consumes the selected target, coordinates and definitions through `composition_context`.

- For `distribution_effect`, select the saved probability display or `displays.percentage_points`.
- The latter contains the CDF contrast, standard error and interval endpoints multiplied by 100.
- The saved `threshold` and `threshold_unit` define the original outcome cutoff, while `unit`, `effect_scale` and `scale_factor` define the selected effect display.
- These fields and the display's scaled inference flow to gallery selection and Writing.
- Associate percentage-point prose with the saved `_pp` statistics; a probability value converts through the saved `_pp` statistic.

- Saved regression blocks use `kind:"regression"` with `term`, `estimate`, `se`, `ci_low`, `ci_high` and `p_value`.
- The comparison table uses existing result IDs as model columns and retains saved counts, clusters, fixed effects, controls, sample policy, period, weights, estimator and units.
- A common-sample comparison names that adopted sample; model-specific samples retain their separate definitions.
- Event-study rows retain `event_time`, role and saved interval endpoints. Preserve null endpoints at a reference period.
- Existing `diagnostics.group_time.cells` also projects directly to ATT(g,t) and cohort event displays; each saved cell keeps its value, endpoints, calendar time, event time, base and role.
- Individual sample IDs and weights stay in the original result. For `staggered_did` the original result saves row membership once, in `diagnostics.group_time.membership`: `row_time`, `row_cohort` and, for weighted samples (some sampling weight away from 1), `row_raw_weight` and `row_sampling_weight`, each aligned with `sample.included_ids`, plus `fit_order` (did's row order, stored when did reorders the `included_ids` rows) and a `rule` string that derives each cell's sample, treated and control sets and weights from those arrays, `time`, `group` and `base_period`. Each cell carries the counts `n_sample`, `n_treated`, `n_control` and `n_units_treated`. A cell that lists its own `sample_ids`, `treated_ids`, `control_ids`, `sampling_weights` or `raw_sampling_weights` holds its exact vectors, and those lists override the rule for that cell.
- The saved `interval_type` / `ci_kind`, `confidence_level` and `reference_event_time` / `reference_time` travel into the display.
- RDD, IV, heterogeneity, sensitivity and counterfactual blocks use their producer's saved coordinates and named estimates through the same interface.

- The renderer can place a coefficient and its labeled numerical standard error on separate rows.
- Select the presentation from a corresponding consulted original while retaining the saved numerical inference and scientific definitions.
- `show_se`, `show_ci` and `show_p` select saved numerical inference under WRITING.
- Keep annotation and note fields in the saved metadata; presentations omit them.
- Existing `show_stars` fields remain readable for saved-specification compatibility; rendering omits these stars and their legend.
- `model_column` and `outcome_column` identify saved model/outcome columns; `model_order`, `model_labels`, `term_order` and `term_labels` set their display.
- An optional `term_column` selects the saved semantic term column for table alignment; its values define `term_order` and table labels while the original `term` and statistic keys remain intact.
- Tables preserve the saved `panel`, or combine the selected `facet` with subgroup, group and period.
- For marginal effects, the producer saves the original variable and a panel identifying its contrast, response group and `by` values.
- Coefficient plots use the original `term` positions and their `term_labels`.
- `column_groups:[{label,models}]` groups columns; `panels:[{label,terms}]` groups coefficient rows; `statistic_rows:[{field,label}]` selects saved model metadata.
- `preset:"paper"|"meeting"`, `digits`, `table_number` and `latex_label` control presentation.
- Comparison retains each model's saved `formats` and fallback `digits` regardless of selection order.
- Associate formats with the original saved columns `se` / `standard_error` / `std.error`, `p_value` / `pvalue` / `p.value`, and `ci_low` / `lower` / `conf.low` with their corresponding upper endpoints.
- Model metadata uses that model's column formats.
- The same returned `presentation` accompanies selected raw rows into Markdown and native Google Slides tables, so their coefficient and inference cells stay aligned.

- Specialized `plot_type` values are `att_gt`, `cohort_event`, `parallel_trends`, `rdd`, `iv_first_stage`, `iv_reduced_form`, `iv_confidence_set`, `scm`, `scm_gap`, `scm_placebo`, `binned_scatter`, `smd`, `structural` and `geo`, alongside existing coefficient, event-study and distribution displays.
- Save points, line coordinates and interval endpoints separately with `component` and series/side keys.
- ATT(g,t) rows retain cohort, calendar time and effect; geographic rows retain a serialized GeoJSON geometry and its saved value.
- The `x`, `y`, `lower`, `upper`, `component`, `cohort`, `time`, `value`, `geometry` and `facet` display fields select saved columns.
- The scientific metadata owns reference periods, treatment times, cutoffs and bandwidths; those definitions stay fixed under presentation edits.

The producing analysis supplies each specialized display's coordinates and defining metadata:

| Display | Saved inputs and application conditions |
| --- | --- |
| DID and event studies | Event time, estimate, saved endpoints and reference/pre-treatment/post-treatment role; calendar time and cohort for ATT(g,t), and a cohort series for cohort-event plots. Retain base period, treatment timing/history, comparison group, sample, anticipation and aggregation weights. Keep pointwise and simultaneous intervals in separate named blocks with their actual level and family. |
| RDD | Numeric running-variable coordinates (`running`, `x`, `bin_mid` or `mean_x`), binned outcomes and their saved endpoints, and separate left/right fitted-curve rows. Retain cutoff, bin edges, side, plotting bandwidth and estimation bandwidth under their saved definitions. Register RDD coefficients as a table. The running-variable axis serves coordinate-based displays. |
| IV | Save first-stage and reduced-form outcomes, stage/result identity, instruments, sample and any plotted points or fitted coordinates. A confidence-set display retains each connected component's `lower`, `upper`, `lower_unbounded`, `upper_unbounded` and `set_type`; finite endpoints, empty sets and the real line keep their saved meanings. |
| Synthetic control | Time and separately identified observed, synthetic, gap and placebo series, with treatment time, donor definition, fit period and sample. The gap display consumes a saved difference; the producing analysis subtracts the series and fits the donor weights. |
| Structural results | Named fitted, baseline and counterfactual scenarios, saved grid/path coordinates, equilibrium points and requested welfare quantities. Retain scenario premises, parameter definitions, population and units; use separate axes or facets for different measurement units. |
| Geography | A saved region/location ID, serialized GeoJSON geometry and the corresponding value. The producing analysis owns the geographic-ID mapping and boundary version; the renderer draws that mapping directly. |
Axis and series selection choose existing saved columns. Binning, curve estimation, effect aggregation, confidence-set inversion, donor fitting and equilibrium solution remain with the producing analysis.

- For presentation figures, inspect axis and legend text at the rendered slide size.
- The existing `legend_location:"above"` option places series labels above the plotting area in up to three columns; select placement and wrapping by reference to the consulted original while keeping the saved exhibit visible.

### Draw the model's economic relationship

- Use the adopted equations to select the relationship carrying the claim.
- Save its calculated coordinates through the existing result producer and display them with `kind:"structural"` and the existing line, scatter, area or structural plot.
- The manuscript and exhibit consume the same model, parameter values, scenario and units.

Select the economic relationship, coordinates and exhibit form. For each choice, cite the source consulted, adopted equation and saved result. State the claim that the exhibit evaluates. Preserve the source-to-output correspondence in the existing record.

- Set `component:"equilibrium"` for optimum or equilibrium points and `display.point_label` to their saved label column.
- A `component:"region"` row uses `display.lower` and `display.upper` as its two economic boundaries.
- The renderer shades their saved coordinates; the producing calculation supplies the area and welfare quantity.
- These boundaries carry the region's economic meaning.
- Save statistical intervals in their own component.

- A phase path uses `component:"path"` and `display.path_order` naming its numeric period or sequence column.
- The renderer joins rows in that order, preserving a trajectory whose state coordinate reverses direction.
- Budget lines, demand, supply, best responses and policy functions use the existing coordinate order for their curves.
- Separate panels retain separate units.
- The existing table and bar presentations support state-transition probabilities with origin and destination labels.
- Choose the presentation and labels from an exemplar of the same kind of display, keeping the saved probabilities and their definitions.

Labels, axes, captions and discussion follow [WRITING](../../../runtime/WRITING.md) and the paper's symbols, comparison and audience; the scientific definitions stay attached to the saved result.

- At registration, `metadata` joins the saved result IDs to `producers` and `result_definitions`.
- Retain the actual producing run and specification IDs, code/specification/result references and hashes, engine and environment, sample and population, observation, assignment, analysis and inference units, treatment recipient, delivery actor, comparison, period, variables, measurement units, estimand, weights and saved inference settings.
- Use `observation_unit`, `assignment_unit`, `analysis_unit`, `inference_unit`, `treatment_recipient` and `delivery_actor` for those adopted roles.
- These fields flow through result comparison and `composition_context` to Writing.
- DID definitions retain treatment history, anticipation, cohort composition, aggregation weights, comparison groups and base period.
- Record the SE method, inference unit, clustering, degrees of freedom, interval type and level in `inference`.
- For clustered inference, table and figure notes give the cluster unit and independent cluster count, treated and comparison cluster counts where applicable, and the adopted finite-cluster reference procedure.
- Producers retain the executed official function, effective options and saved-result format version.
- A source's optional `metadata` object supplies run, environment and economic definitions to the normalizer; an item's metadata supplies its shared display definitions.
- The selected input's provenance remains in the registry; fitted individual IDs stay in the scientific result.
- `status` records adoption, and `links.tasks` / `links.documents` store the IDs of existing work and manuscripts that use the result.

- An assembled analysis carries `variables` and `data_construction` from its hash-bound `data-record.json`.
- The selected definitions retain economic roles, original fields, timing, formulas, units, denominator, grain and common-sample accounting.
- Executed variable construction, computation, orthogonal-score, heterogeneity, policy and experimental-design definitions take precedence over source and display metadata.
- Use those saved definitions with the corresponding coefficient or contrast when explaining levels, rates, logs, growth, real amounts and treatment exposure.
- The fitted sample remains the official estimator's returned sample.
- Gallery selection and Writing retrieve the saved result directly.

- Carry the executed result's `inference` through registration, display selection and writing.
- A declaration such as `type:"official"` supplements that saved procedure, reference distribution and interval definition.
- For the same interval family and level, executed fields take precedence over declared fields.
- Select a separately saved display block for another family or level; existing endpoints keep their labels under a metadata override.
- Each selected block retains its own interval definition and rows.

- Structural solvers can store complete paths inside `scenario`.
- Keep those calculated arrays in `source_result`; captions take their wording, under WRITING, from a corresponding consulted original and use the adopted scenario definition or its saved ID, name and description.
- Supply additional intervention definitions through the source or display `metadata`.
- This preserves the complete numerical result and gives each exhibit its economic comparison.

- Model-based results carry `model_contract`, `knowledge_ids`, `equations`, `notation`, `parameter_roles`, `assumptions`, `normalization`, `equilibrium_selection`, `welfare_definition` and `horizon` in the same saved definitions.
- The producer's adopted definitions or the artifact specification's source `metadata` supplies those fields.
- `parameter_roles` identifies each estimated, calibrated or fixed parameter and its source and unit.
- Read these selected definitions with their saved quantities to compose the Model, Results and Discussion; match notation and defining conditions across the equation, table, figure and manuscript.
- The selected item's `source_reference` records this context to its existing registry version.
- Knowledge IDs locate their registered derivations; the adopted model and saved result govern the paper's actual claim.

- The executed result's `computation` travels through that same definition projection into tables, figures and `composition_context`.
- It records the performed estimation, solution, Jacobian or simulation operation, parameter treatment and numerical target.
- Its actual producer values take precedence over display metadata.
- Use these saved operations with `parameter_roles` and `welfare_definition`, borrowing the explanation from corresponding consulted originals with minimal target-specific adjustment, to explain the calculated object and reuse the same solution or fitted parameters in a subsequent passage.

- Orthogonal-score results carry `orthogonal_score`: the executed score model, potential-outcome or contrast target, treatment levels, quantiles or tail definition, selection mechanism and sample-splitting roles.
- Forest results carry `heterogeneity`: treatment contrasts, instrument and compliance population, survival horizon and censoring conditions, aggregation and weights.
- Registration preserves these executed definitions in comparison and `composition_context`; they stay fixed under presentation metadata.
- The complete saved result retains fitted IDs, folds and native fits.

- Policy results carry the adopted `policy` definition: treatment arms, baseline rule, value target, score, training and evaluation roles, costs and allocation constraints.
- Experimental results carry `experimental_design`: assignment mechanism, arms, probabilities, randomization unit, estimator, contrasts and diagnostic design.
- Keep observation IDs, fold membership, assignment vectors and score arrays in the complete source result.
- Gallery comparison compares these definitions, and Writing selects the corresponding saved values, costs, assignment rates, effects, power and interval endpoints through the same registry.
- A changed policy target or assignment design receives its own producing result.

- When a manuscript inference uses a saved diagnostic, covariance block, model condition or evaluation definition outside the named statistics, select its exact JSON path with `research_results.evidence_paths` in the existing [writing brief](paragraph-workflow.md#command-entry-points).
- For example, `{"specialist-did-r01": [["diagnostics", "pretreatment_test"]]}` selects the original `joint_test` result.
- `composition_context` outputs that value with its registry path, exact source-result keys and content hash alongside the same result's definitions and quantities.
- Select the additional saved paths needed to establish the null, tested contrasts, interval family or evaluation population.
- The writer uses the official method and adopted design to explain their inferential relation through [paper guidance](paper-workflow.md#w3-compose-section-by-section).
- The existing result record retains unselected diagnostics and observation-level arrays.

Consult the [interface](result-artifacts.md#interface-save-displays-at-analysis-or-registration) for the exact input forms.

## Publish figures from saved coordinates

Use the [exploration exhibit dictionary](../../econ-data/references/empirical-analysis.md#exhibit-dictionary-for-exploration) for a descriptive comparison. Use the saved result's exhibit ID for each finding that cites that result.

Write the comparison in one sentence and select the figure, its units and its grain. For a comparison of annual employment rates across treatment groups, save one row per group and year with the rate, denominator and sample ID. Use the [employment and occupational choice examples](models/figure-tables/figure-table-examples.md) for the result blocks, display specifications and paper and slide placement.

In the producing result, give each `displays.NAME` block a `figure_id`, `kind`, `rows` and `metadata.coordinate_type`. That block owns the plotted values and their scientific definitions. For a result produced by `describe`, project the selected variable and sample's saved rows to the keys below. Copy the adopted units and the producer's bin and weight definitions. Use the saved result ID and result version for the source record.

| Coordinate type | Saved data and metadata |
| --- | --- |
| `line` | `series, period, value, n`. Use integer calendar indices with saved `period_step`. Save one row per series and period. A skipped index or a `null` value starts a new run. |
| `bar` | `category, value` and `category_order`. For ratios save `count, denominator, value` and the denominator definition. For 100% stacks add `component` and set `stacked:true` with `component_order`. |
| `histogram` | `bin_low, bin_high, count`, with `closure, weight, n` and the variable unit. The rectangle runs from 0 to `count / (bin_high - bin_low)`. |
| `scatter` | `pair_id, x, y` and finite-pair `n`. Store missing measurements as null coordinates. The display prints the selected valid N. |
| `curve` and `step` | Save x and result-scale y, support and any interval endpoints. A spline carries its basis settings. A calibration curve carries its probability breaks and closure, mean prediction, event share and N by bin. |
| `hexbin` | One row per populated hexagon with `x, y, count, geometry`. Store its closed ring as a JSON string. Carry the grid, extent, weight rule and pair N. |
| `coefficient` and `event_study` | `term` or `event_time`, `estimate, lower, upper, role`, plus `confidence_level` and `interval_type`. Copy the adopted lower and upper endpoints from the estimator. Give reference and unestimated rows null estimates and endpoints. For event time, save the reference and first exposure periods, the eligible comparisons and cohort weights with the ATT definition. |
| `geo` | One result row per key with the value and its denominator. A rate can carry its numerator. Put the year, denominator unit and adopted breaks in metadata. Add a `boundary` block with geographic key, boundary version, CRS and GeoJSON Polygon or MultiPolygon rows. Use a common regional grain. |

Register the saved result and export the chosen item with a display specification. The display JSON uses Gallery keys such as `title`, `x_label`, `y_label`, `colors`, `series_labels`, `legend_location` and `preset`. Choose `paper` for 6.3×3.9 inches at 11 pt or `projection` for 12.8×7.2 inches at 28 pt.

```sh
pixi run --locked python harness/research.py gallery register --root . \
  --registry analysis/saved-results.json --output analysis/gallery.json --no-render
pixi run --locked python harness/research.py gallery export --root . \
  --registry analysis/gallery.json fig-trend --display-spec analysis/fig-trend-paper.json \
  --directory outputs/figures/paper
```

Each `figure_id.coordinates.json` stores one row per mark with an `element_id`, coordinates and zero-based `source_rows`. A line segment refers to its two observations; an event-time reference line comes from the saved metadata. The coordinate export carries the result ID, fingerprint and plot-specific measurements. PDF and SVG carry the glyphs for Japanese labels, and PNG uses 300 dpi. Attach `figure_id.pdf` to paper TeX and `figure_id.svg` to the slide source. Export a saved `kind:"regression"` table through the same command for HTML and TeX.

Declare the result computation, Gallery registration and display as research DAG stages. The display stage consumes the coordinate registry, style and labels. A change to the bin, denominator, or interval goes into the corresponding computing input. Use the example's manifest builder to wire named outputs to their consumers.

Sources are H §6.1–6.10, §7.1–7.3, §20.8, §21.1–21.4, §22.1–22.9, §23.2–23.5, §24.1–24.3 and §30.2, and E `docs/workflow/reporting_pipeline.md:22–87`.

## Publish a dashboard from saved results

Use [the dashboard reference](../../econ-data/references/dashboard.md) to select a display, register its saved slices and build the offline HTML. The reference specifies the project contract, research DAG commands and version record.

## Browse compare and edit saved results

- `harness/research_evidence.py gallery` and `harness/research_artifacts.py gallery` expose the same commands.
- `show ID` outputs one selected display and its `revision` for an edit; `preview ID --output PATH` renders saved rows to HTML.
- `render --item ID` saves a PNG generation from the selected item's rows; for a paper export, select `--format svg`, `--format pdf` or `--format tex` as needed.
- `list` supports `--kind`, `--status` and seven definition filters: `--result-id`, `--sample`, `--comparison`, `--outcome`, `--specification`, `--period` and `--adoption`.
- `compare` keeps the selected records together, outputs the saved regression comparison and reports definition differences.
- Use the original columns in a table when the specialist’s saved rows supply result columns in place of x/y coordinates.

- The Python interface `gallery_items(root, gallery_spec_path, query="")` outputs display records with `files: list[str]`, `columns: list[{key,label,unit}]` and `rows: list[dict]`.
- Its rows and columns reflect the saved display selection, while the registry keeps the complete saved rows.
- Each record's `source_reference` names the existing registry JSON path, item key and content version for the existing DAG.
- They retrieve saved results; raw data, producer code, source specifications and execution environments stay as recorded.
- The meeting module takes this record list as its explicit selection input. The bundle carries the selected display assets, rows and metadata.
- Comparison reports definition differences for every selected result. An item with several results contributes each result.
- It classifies definitions by agreement, mismatch or missing required fields, and reports effects with the weights and aggregation as saved.

Supply `item_ids=[...]` to select exact displays in their requested order. CLI `select` and `compare` use that same path. Projection, table composition and manuscript handoff operate on those selected records; unselected displays remain stored for their own consumers.

- Select and arrange main and supporting exhibits, tables, figures, Results and Discussion by mapping each content, argument and visual choice to corresponding consulted source passages and exhibits.
- Use the existing argument's claim/evidence IDs and `exhibits.node_ids` to connect that inference to saved item IDs and their `source_reference`.
- Preserve the selected estimates, sample/comparison definitions, model parameters, fit quantities, counterfactual outcomes and welfare measures as saved; keep the task's own conditions and conclusions.
- Record every source correspondence and necessary target-specific adjustment.

- The local marimo app uses the project's existing Python environment with pinned `marimo` and `matplotlib`.
- It offers all seven definition filters, multiple result selection, preview, comparison, table headings/columns/order/notes, plot type, saved specification and series selection, series order and labels, axes/scales/ranges, colors, legend, title and dimensions.
- Paper and presentation styles set the figure text size; Noto Sans CJK JP supplies Japanese glyphs.
- Preview shows the table or figure draft. Save keeps the selected result ID. A failed save keeps the inputs. Cancel reloads the saved display.
- The app separately edits interpretation, findings, issues, adoption decisions/status and task/document links.
- It exports the selected display records as JSON for meetings while preserving the existing project, history, GitHub and meeting screens.

- `edit_gallery_item(root, registry_path, item_id, changes, expected_revision=None)` classifies changes as display (`title`, `display`), interpretation (`interpretation`, `findings`, `issues`, `adoption_decision`, `status`, `links`) or scientific (`rows`, `metadata`, units, result identity or other definitions).
- The UI and `edit --expected-revision HASH` command check edits against the current item's `state.content_hash`.
- Display edits preserve saved scientific rows and produce a complete new display generation.
- Interpretation edits preserve display assets.
- A scientific change goes through the existing adopted-specification and result-registration path.
- A saved view keeps the selected sample, estimator, denominator, bins and inference.

- The returned `changed_references` identifies the edited fields with existing JSON references: `keys:["items",ITEM_ID,"display"]`, `rows`, `metadata`, `interpretation` or `files`.
- Associate consumers with the fields they actually use through the existing argument/task dependency graph.
- A figure uses its rows, columns and display; interpretation uses its saved result definitions.
- A label edit regenerates the selected display consumers, an interpretation edit reopens its text consumers, and an authorized specification change updates the corresponding scientific result and its actual descendants.
- Keep unrelated result IDs reusable.
- The gallery uses the existing task store and registry. Operations follow their existing authority.

### Find code, data, results and documents

Use the same Gallery entry to search the project's existing task outputs, consumed files, saved DAG generations, result registries and selected meeting bundles:

- Repeat `--registry` or `--meeting` for additional existing owners.
- `--id`, `--kind`, `--question`, `--result-id`, `--sample`, `--comparison`, `--outcome`, `--specification`, `--period`, `--adoption` and `--status` narrow the recorded metadata.
- Search terms all match within the same artifact.
- The Python interface is `artifact_catalog(root, registry_paths=(), store=..., query=..., filters=..., task_ids=(), include_history=False, meeting_paths=())`.
- The workspace's artifact search tab uses this interface; the existing result tab continues to select saved exhibits for manuscripts and meetings.

- Each returned item names its stable ID, path, format, producer role, recorded content version, run/task and exact source references.
- Scientific definitions and their versions remain beside their producing result; task dependencies, decisions and document links point to their existing owners.
- Identical file-path/content-version pairs share one search row with all recorded producers and consumers.
- The selected state, registries and meeting records define the query’s complete input set.
- `file_present` reports file presence; the version is the producer's recorded hash.
- Use the selected owner's existing `show`, `select` or `resume` operation before consuming its values.

- For each saved pipeline, profile, parent and stage, the default view selects its latest completed task record.
- `--history` expands the query to retained generations and earlier task-output snapshots.
- `latest_recorded` identifies that selection; an exhibit's saved adoption status identifies its scientific use.
- A search result preserves the original version even when the file has subsequently changed.
- A saved search selection is a view of these source records; the source owners retain updates and history.

- Keep code at its module, source data at its project data path, derived data with its assembly specification and data record, calculations in their saved DAG generation, figures with their Gallery assets, writing at its manuscript source, and meetings in their bundle.
- Register newly produced code, data and documents through the existing task `output` operation; the research runner already registers its outputs and dependencies.
- Register figures through Gallery and select their saved records for the meeting or writing consumer.
- Update all producing and consuming references together for an authorized move.
- File discovery and layout changes reuse the saved scientific quantities.

Consult the [interface](result-artifacts.md#interface-browse-compare-and-edit-saved-results) for the exact input forms.

## Source basis for reuse and provenance

- The [AEA Data and Code Availability Policy, February 2026](https://www.aeaweb.org/journals/data/data-code-policy), requires a program-to-output-to-exhibit map and reproduction instructions with software, hardware and running-time requirements.
- These fields belong to the producing result and reproduction package.
- The gallery retains their saved identities for result reuse.
- The policy's data-access and deposit provisions govern a separately authorized replication deposit.

- The [AEA Data Editor's preparation guidance](https://aeadataeditor.github.io/aea-de-guidance/preparing-for-data-deposit) connects data provenance, computational requirements, programs and expected outputs.
- Its “No manual modifications” section requires figures, tables and numerical text to be generated from code.
- Saved numerical rows and persistent display settings give the local editor that executable correspondence.

[TIER Protocol 4.0's Output folder](https://www.projecttier.org/tier-protocol/protocol-4-0/root/output/) preserves generated tables, figures and other reported results, with separate data-appendix and analysis outputs. The gallery's kinds and source links retain that distinction in the existing registry.

- [showyourwork's dependency configuration](https://show-your.work/en/latest/config/#dependencies) declares the files used by each script and reruns the consuming workflow section when those dependencies change.
- ERS applies that dependency principle through its existing DAG and selected JSON references.
- It reuses saved estimates when display settings change.

- The marimo documentation defines [reactive controls](https://docs.marimo.io/guides/interactivity/), [selectable tables](https://docs.marimo.io/api/inputs/table/), [explicit run buttons](https://docs.marimo.io/api/inputs/run_button/), [application arguments](https://docs.marimo.io/api/cli_args/) and [HTML export](https://docs.marimo.io/guides/exporting/).
- The local app uses those native controls for browsing, editing and explicit saves.
- Source versions above were consulted on 2026-11-05.

- The [modelsummary extension interface](https://modelsummary.com/vignettes/modelsummary_extension.html) accepts saved tidy/glance model quantities.
- The existing analysis engines extract quantities from their supported fitted objects.
- [ggfixest](https://grantmcdermott.com/ggfixest/) supplies coefficient and event-study displays for supported fixest objects; its post-estimation calculations belong to the producing analysis.
- The gallery consumes the chosen endpoints and reference period already saved by that producer.
- Its rendered display exports follow the same saved-data separation as the official [ggplot2 saving interface](https://ggplot2.tidyverse.org/reference/ggsave.html).

- The renderer supports specialized layouts informed by the event-study and balance presentation examples in [EconAgentSkills](https://github.com/JonasWeinert/EconAgentSkills/tree/main/_skills/communication/econ-visualization), the event-study and RDD layouts in [SSCI-Plots](https://github.com/O0000-code/SSCI-Plots/blob/main/references/chart-types-causal-econ.md), and the model/series identities in [ggfixest's extraction code](https://github.com/grantmcdermott/ggfixest/blob/main/R/iplot_data.R).
- Select each actual layout and its visual elements by correspondence to a consulted eligible original in the source categories specified above; record the correspondence and necessary adjustments.
- The existing renderer supplies the display operations.
- The producing RDD analysis saves [rdplot's `vars_bins`, `vars_poly`, cutoff and bandwidth](https://github.com/rdpackages/rdrobust/blob/main/R/rdrobust/R/rdplot.R).
- Bin intervals and fitted curves keep their separate roles.
- Gallery browsing uses the saved displays as they are.

## Default LaTeX family

- New paper and slide exports use the supplied [Econometrica paper](../../../tex/paper/ecta_template.tex) and [metropolis slides](../../../tex/slides/main.tex).
- The generator replaces each `%% BEGIN NAME` … `%% END NAME` region of the two templates (title, authors, support, abstract, keywords, body, bibliography) and keeps the preamble, so `python harness/research_artifacts.py generate-adapters --root .` rebuilds both adapters after a template edit; inspect corresponding real source pages and slides for all content and visual choices.
- Keep the paper's class, configuration and `ecta-fullname.bst` together.
- A citing direct document loads its project bibliography at `tex/bibliography.bib`; a missing requested bibliography remains a build error.

The existing artifact helper derives Pandoc adapters from those exact source templates:

- The project Quarto defaults and new artifact LaTeX/PDF stages consume those adapters.
- The shared LuaLaTeX helper handles the journal class's fontspec initialization, citation-aware BibTeX runs, backreferences and previous-PDF restoration on a failed build.
- Template, package and build-helper versions enter the affected stage inputs, so a layout change rebuilds the corresponding artifacts while preserving matching estimates and their scientific definitions.
- Keep explicitly adopted document formats with their existing projects.

Consult the [interface](result-artifacts.md#interface-default-latex-family) for the exact input forms.

## Adopt an artifact specification

- Use the project's completed result files and existing authored article and slide sources.
- The artifact specification's `sources` list gives each distinct `id`, `result`, `code` and, where applicable, `specification` and `data`, all relative to the project root.
- A saved producer `spec_sha256`, `data_sha256`, `script_sha256` or `producer_sha256` must match the selected file.
- When a producer left a hash unrecorded, provide the owner's SHA-256 in `expected_hashes` for each selected code, specification or data input.
- That adopted hash pins the selected input.
- Preserve the actual source result and execution record when establishing that historical correspondence.

- Choose the artifact's selected rows, panels and sources by the claim and adoption reason. Reuse the registered values for a different display order, orientation or level of detail. Trace each displayed value, interval, denominator and scientific definition to its original saved result ID and current version.
- The normalizer registers every finite `{value,unit}` in `statistics`, names coefficients, standard errors, saved `p_value` entries, saved interval limits and observation counts, and retains the complete source result.
- It preserves null entries as null.
- Generic saved intervals use `confidence_lower.TERM` and `confidence_upper.TERM`; explicitly saved 95% intervals retain `confidence_95_lower.TERM` and `confidence_95_upper.TERM`.
- Their level and inference definition remain attached to the saved result.
- For older coefficient results, supply `coefficient_units` as the authoritative mapping of each parameter to its actual unit.
- `quantities` can explicitly select additional finite source-result key paths and their adopted units.
- Stable keys are `<source-id>.<semantic-key>`.

- The key paths in `sources[].quantities` and `research_results.evidence_paths` use nonempty strings for object keys and zero-based nonnegative integers for array positions.
- A `describe` mean can be selected by `["display","rows",0,"mean"]`; match that saved row's variable, group, period and unit before assigning its semantic statistic name.
- The saved result's hash covers the array order.
- Boolean, negative and out-of-range indices are refused.
- Registration and Writing reuse the stored value.

- Each `bindings` entry supplies a registry `key`, exact `unit`, numeric `format`, `display_unit` and human-readable `label`.
- Supported formats are `f`, `g`, `e`, or a precision such as `.3f`.
- A template statistic consists of two opening braces, `stat:name`, and two closing braces.
- The table and figure markers use the same brace pairs around `table` and `figure`.
- The projection writes a value and its displayed unit together.
- The saved render trace links each occurrence to its statistic and source; rendering consumes those saved values directly.
- `figure` selects binding IDs sharing one unit.

- Optional `definitions` bindings project saved nonempty strings into both article and slide templates.
- A definition placeholder contains two opening braces, `definition:name`, and two closing braces.
- Each entry supplies a `key` array into the same registry.
- Select an adopted equation or comparison from `records.SOURCE.source_result`, or a selected item's economic definition from `items.ITEM.metadata.result_definitions.SOURCE`.
- Select a string leaf for an equation, notation entry, parameter role, comparison or inference description; arrays, objects and numerical values retain their own saved types.
- The renderer copies definition text verbatim in one scan and preserves Unicode, equations and braces.
- Numerical occurrences keep their correct evidence spans after insertion.
- The [native research renderer](../../../harness/research.md) accepts the same definition placeholder in section stages, with `stage`, `output` and `key` identifying the consumed saved output.
- Both paths retain the existing result dependencies and artifact formats.

- A `models` entry names the `source`, exact article `equation`, exact `code_quote`, source-result `residual_key` and tolerance.
- Optional `parameters` name an exact manuscript target and code quote, a specification key and its unit, and a registered result statistic.
- Normalization retains these adopted mappings in the source record’s `metadata.model_mappings`, alongside the saved quantities and input references.
- Article and slide rendering consume the selected results directly.
- An optional `judgment` retains the owner's actual assessment of the equation-to-code correspondence and economic interpretation.
- Exact text matching establishes the selected passages.

For an adopted specification at `analysis/artifacts.json`, materialize and execute it with:

- The generated stages normalize each selected result separately, merge their registry, render the table and SVG, generate article and slide sources with their saved-statistic traces, and export article HTML, LaTeX, PDF and Quarto HTML plus Beamer slide PDF.
- The article and slide sources are Quarto Markdown.
- Pandoc and Quarto execute as declared stages, and the Quarto output retains its executable version and hash.
- The PDF stages use a project-local LuaTeX cache.
- Wrapper stages declare their external commands in `executables`: Pandoc for LaTeX, Pandoc/LuaLaTeX/`pbibtex` for PDF, and Quarto for Quarto HTML.
- The runner resolves these commands in each stage environment and records their executable hashes in reuse signatures.

- Result, specification, data, code and template bytes enter the ordinary stage signatures.
- The inputs to LaTeX wrapper stages are the consumed artifact specification, source template and Python helpers.
- Materialization validates both authored templates. Each article or slide renderer validates its selected template.
- Normalization, registry merging, tables and figures loads the specification. Manuscript bodies enter at article or slide rendering.
- A changed result rebuilds its registry fragment and descendants; a figure consuming a different source remains reusable.
- A changed code or specification hash fails its old source binding until the owner adopts the changed input and its corresponding result.
- The normalizer loads each selected saved result and producing file once per operation and retains the selected quantities with that pinned content.
- Run the manifest again after an authorized update; the existing research runner retains prior generations and rebuilds affected stages.
- When a changed result changes the adopted argument, search and read corresponding originals and update article or slide text by borrowing, imitation and minimal adjustment, recording the correspondence.

Consult the [interface](result-artifacts.md#interface-adopt-an-artifact-specification) for the exact input forms.

## Claims, coverage and requested re-review

- The same `harness/research_evidence.py review CONTRACT --root PROJECT --output PACKET` selects registered claims and their original source passages.
- An anchor accepts an optional evidential `role` such as population, identification, assumption, result or counterevidence.
- A claim's `bindings` list refers to the existing `numbers`, `models` or `mappings` IDs; the packet draws its result values, producing inputs and code spans from that list.
- `bind` checks their existing units, identities, formatted values, original equations and residuals.
- Multiple anchors and bindings establish their separate roles; the owner judges the resulting inference. Compare the actual passage, theorem or exhibit with the adopted claim and the result interpretation in Artifact scope. Judge the magnitude and its comparison, the economic mechanism supported by the evidence, the decisive competing explanation and its implication for the research decision. Inspect how changing a material identifying condition or population changes the conclusion. Preserve the conditions and precision; a source or quantity match establishes correspondence, while the assessment records the owner's judgment about the inference.

- Select `coverage.claims:true` when the request requires automated claim-coverage inspection.
- `claim_coverage` then locates citation, quantitative, inference, causal and theoretical sentence candidates within `coverage.spans`, with the manuscript as the default scope.
- It reports exact Unicode character spans, detection signals and uncovered candidates.
- The substantive review judges the actual argument and the material claims outside those lexical signals.
- Selected coverage enforcement retains a supported `coverage.claim_judgment` using the existing reviewer/decision/rationale judgment.
- A specific nonmaterial candidate can have its exact `target` and reasoned `judgment` in `coverage.claim_accounts`.
- The explicitly selected `coverage.spans` define the numerical scan. Find the declared source and statistic references directly.

- A requested review round adds a `review` object to the same contract. Economic assessment follows econ-review to reduce sufficient premises and strengthen the conclusion for its fixed target and evidence; record the derivation and economic implications in the existing rationale, prioritizing impact. Revision requirements follow the evident-error criterion in ECONOMIST Economic priority. A newly authorized review objective starts a new assessment with its stated criteria.
- Its initial `criteria` are nonempty `{id,text}` rows.
- The owner's `assessment` has a `reviewer` and `findings`; each finding retains `id`, `claim_id`, `criterion_id`, `decision` (`supported`, `revision-required`, `unresolved` or `removed`), `rationale` and nonempty hash-pinned file `references`, with an optional exact `span`.
- Revised text has exact manuscript spans in `changes`. For substantive repairs, give the actual passage or frame, evidence, effect on the reader’s judgment and the warranted revision in the existing finding rationale. Resolve a disputed claim at its existing research owner before changing its scientific content.
- The resulting `reviewed` record means that the supplied evidence assessment covers its selected claims; its findings can still require repairs.
- Certification and release require their own authority.

- Re-review points `review.previous` to the saved completed review's `{path,sha256}`.
- Initial criteria, adopted scientific identities and finding targets remain fixed.
- A changed criterion is refused.
- Omitted initial findings are refused when supplying the revised assessment.
- A removed finding requires the actual earlier claim to be absent from the new manuscript.
- The packet identifies `claims_to_reassess`, `reusable_claims` and removed claim IDs.
- Reused findings record their prior review in `reused_from`; current source/result context stays beside the current manuscript.

- The manuscript's whole-file hash pins the delivered version.
- Each claim fingerprint instead records its actual quoted claim, adopted identities, source editions/propositions and original locators, selected quantity and producing code/input identities.
- The claim fingerprint hashes the selected claim with those evidence and identity fields. Manuscript character offsets stay with the assessment.
- A peripheral edit preserves those judgments; a changed selected claim, source edition or calculation input reopens its dependents.
- Register the selected fingerprint, decision and rationale as an existing state object output when continuation needs it, and let each writing or analysis task consume that output ID.
- Requeue the changed output through the existing state helper; preserve unrelated outputs and completed consumers.

- Use the dedicated `review.author_response` field for the author letter. Supply `review.response_after`, a hash-pinned separately saved assessment of the current evidence.
- The command validates that assessment and its criteria before scanning the letter, and reports `response-comparison-required` with unchanged evidence findings.
- Compare the letter's assertions with those findings.
- A new determining fact triggers a new assessment on the same evidence path and changes the verdict there.
- This selected file dependency controls the packet contents and runs in the existing reviewer Agent.

- To generate a requested response from the completed revision, supply the current assessment with each finding's `changes` and `references`, then select `review.response_draft` through the same review entry point.
- It outputs the original comment and passage, current revision, supporting evidence and response text.
- Use [econ-review's response contract](../../econ-review/references/review.md) for the language, finding selection and source correspondence.

Compose the finished response with the existing writing host after revising the actual manuscript and assessing its changed claims:

- The host and rule files use the existing [paragraph callback interface](paragraph-workflow.md#command-entry-points).
- The task's operation is `econ-writing:compose`, `econ-writing:revise` or `econ-writing:translate`.
- Its payload carries the requested language, adopted scientific identities, selected original comments and passages, actual revised spans, assessment reasons, source text and saved quantities.
- The host output `{"responses":{"FINDING_ID":"completed response text"}}` for exactly the selected findings.
- The same host observer associates that returned wording with its actual invocation.
- Borrow the response’s content selection, structure and wording from corresponding consulted originals and adapt them to the assessed revision, reasoning and location.
- The packet retains the full evidence correspondence and execution; the Markdown letter contains the comments and completed responses.
- Ordinary direct writing uses the same source-first borrowing, imitation, minimal adjustment and correspondence procedure and saves its finished text in the requested destination.

Consult the [interface](result-artifacts.md#interface-claims-coverage-and-requested-re-review) for the exact input forms.

## Interface: Save displays at analysis or registration

```sh
python harness/research.py gallery register --root "$PROJECT" \
  --registry analysis/saved-results.json --output analysis/gallery.json
```

## Interface: Browse compare and edit saved results

```sh
python harness/research.py gallery list --root "$PROJECT" \
  --registry analysis/gallery.json --query "employment"
python harness/research.py gallery compare --root "$PROJECT" \
  --registry analysis/gallery.json main-event-study alternative-event-study
python harness/research.py gallery select --root "$PROJECT" \
  --registry analysis/gallery.json main-event-study sample-table \
  --output meetings/selected-results.json
python -m marimo run harness/research_gallery.py -- \
  --root "$PROJECT" --registry analysis/gallery.json
python harness/research.py gallery ui --root "$PROJECT" \
  --registry analysis/gallery.json --headless --port 2718
```
```sh
python harness/research.py gallery search --root "$PROJECT" \
  --registry analysis/gallery.json --meeting meetings/current --query "employment"
python harness/research.py gallery search --root "$PROJECT" --kind code
python harness/research.py gallery search --root "$PROJECT" \
  --store .agents/state/team.json --task RESEARCH_TASK --history
```

## Interface: Default LaTeX family

```sh
python harness/research_artifacts.py generate-adapters --root "$PROJECT"
```

## Interface: Adopt an artifact specification

```sh
python harness/research_evidence.py artifacts materialize \
  --root "$PROJECT" --spec "$PROJECT/analysis/artifacts.json" \
  --output "$PROJECT/analysis/artifact-manifest.json" \
  --python "$ANALYSIS_PYTHON" --pandoc "$PANDOC" --quarto "$QUARTO"
python harness/research.py --root "$PROJECT" analysis/artifact-manifest.json
```

## Interface: Claims, coverage and requested re-review

```sh
python harness/research_evidence.py review writing/current-contract.json \
  --root "$PROJECT" --output writing/current-review.json \
  --host writing/host-adapter.py --rules writing/rules.json \
  --request 'Compose the referee response from the assessed manuscript revision.' \
  --writing-mode compose --execution-kind single-agent-sequential \
  --author-id author --response-output writing/response.md
```
