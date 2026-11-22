# Dashboard for exploring saved results

Python generates SVG and HTML tables from results saved by the research DAG and the P6 coordinate tables. The browser selects saved combinations, inspects values, highlights groups and exports observations. The research DAG aggregates, selects and estimates data, computes intervals and matches boundaries upstream.

## R1–R10

| Requirement | Rule | Check |
| --- | --- | --- |
| R1 Exhibits | Use P6 coordinates and saved tables. With unequal bin widths, make area proportional to frequency. Break lines at missing months, draw policy dates and intervals at their saved positions, and preserve leading zeros in geographic keys. | dashboard-panels |
| R2 Selection | Use the comparison in the research question to select a format and rule ID from the table below. | dashboard-panel-rules |
| R3 Interaction | Every saved combination is reachable. Pointer and keyboard focus show the same saved value. Highlight groups by classification and group IDs. | dashboard-interaction |
| R4 Findings | Create an observation for a selection that corresponds to a saved evidence scope. PB1 matches the version and source rows and assigns an F-ID. | dashboard-finding-board |
| R5 Provenance | Each value, N, denominator, interval, tick and note value traces to a saved block field. Show the data version and regeneration command. | dashboard-provenance |
| R6 Determinism | Record a fixed timestamp and input hashes. Running with the same inputs in separate destinations produces byte-identical HTML and version records. | dashboard-byte-identical |
| R7 Offline | Embed SVG, tables, data, interaction code, fonts and licenses in the HTML. Use CSP to disable network connections. | dashboard-offline |
| R8 Budget | Cap the dashboard at 50 panels, 6 slices per panel and 300 slices overall. Allow up to 8 MiB of HTML, 6 MiB of data and exhibits, 1.5 MiB of base64 fonts and 0.5 MiB of page frame and licenses. Limit interactive marks to 2,000 per slice and 30,000 overall. Limit map and hexbin vertices to 100,000 overall. | dashboard-budget |
| R9 Display | Use P6 dimensions and fonts: 6.3×3.9 inches and 11 pt in print, 12.8×7.2 inches and 28 pt for projection. Preserve series colors, line and point styles, intervals and zero-based bars. Show the sample, period, N, denominator, unit and a title stating the result. | dashboard-theme |
| R10 Prose | Apply P4 and Japanese rhythm checks to titles, notes, legends, cells, tooltips and instructions. | dashboard-prose |

## Select exhibits

| type | Question and rule | Saved fields |
| --- | --- | --- |
| descriptive | Compare levels and dispersion. BK-09, OT-19, descriptive | Observation unit, variable, eligible N, valid N, missing N, mean, SD, quantiles and probabilities, interpolation method, weights, unit |
| histogram | Inspect modes and tails. G01, G04, histogram | Bin ends, closure, counts, widths, density, weights, denominator, missing N |
| group | Use dots to compare ranks and zero-based bars for counts or rates. G05, G10, G26, scatter, bar | Group keys and order, estimates, interval endpoints, level and type, group N, numerator and denominator or eligible N |
| time | Inspect changes in calendar time. G12–G16, line | Series, calendar index, displayed month, step, value, N, denominator, missingness, policy dates, labels and sources |
| crosstab | Inspect category combinations as counts and rates. G10, G11 | Row and column keys and order, counts, row, column and overall denominators and rates, marginal totals and weights. G11 uses independent reference values. |
| scatter | Inspect pairs of continuous values. G07, scatter | Pair keys, coordinates, units, number of finite pairs, group keys. Record the original sample size and selection when sampling. Use points for at most 500 finite pairs. |
| hexbin | Inspect at least 501 finite pairs or continuous values selected for aggregation. G07, hexbin | Vertices, grid, domain, cell counts, number of finite pairs, weights, color scale |
| map | Compare regional levels and examine counts and rates. G21, geo | String region keys, boundary version, coordinate reference system, polygons, values and missingness, numerators and denominators, bins and legend |
| decomposition | Compare components of the total change. G18–G20 | Comparison and base periods, components and groups, levels, shares and denominators by period, weights, contributions, total change, sample N, unit |
| coefficient | Inspect coefficients and intervals. coefficient, event_study | Terms, estimation specification, coefficients, saved interval endpoints, levels and types, N, clusters, units, relevant reference and treatment start periods |

## Views and controls

Show the data version and regeneration command beside the title, with shared filters and the question index below it. Keep filters at the top of the viewport while scrolling.

Start each panel with the question and a title stating the result. Expand the exhibit when its panel enters the viewport. Show the sample and period below the exhibit, then N and the denominator alongside the measurement unit. Export an observation beneath the result ID and version.

Order filters by group, period, region and sample. Derive choices from saved combinations that match the values to the left. Gray out unavailable choices and explain why. After a change, prefer combinations that retain all filter values to the right. Use specification order to break ties.

When switching panels, match values on shared axes. Among matches, prefer the default and then specification order. Use the default combination when the match set is empty. Show the values currently displayed for axes changed by the switch.

Pointer and keyboard focus show the same saved value, sample N and denominator. Place the measurement unit beside the value. Use the result ID and version to trace the saved cell. Highlights use classification and group IDs and persist across panels. Select a saved evidence scope for the observation and export it as `finding-<panel_id>-<slice_id>.json`.

## Specifications and saved blocks

Save a UTF-8 `ers-dashboard-spec-v1` at `analysis/dashboard/spec.json` in the project root. See [spec.json](../templates/dashboard/spec.json). Use ASCII letters, digits, hyphens and underscores in IDs, and keep IDs unique within their lists.

Follow the example for specification keys and choice order. Set the language to `ja` or `en` and the generation time to a fixed UTC ISO 8601 timestamp. Use the adopted data record's SHA-256 as the data version and calculate each slice's result version with `state.content_hash` on `records[result_id].source_result` from the Gallery.

Choose `paper` or `projection` typography and identify the project font, its hash, font number and license. Select axes that match the comparison, such as group, period, region or sample. List each axis's choices in display order and provide a value on every axis for each slice. Give a fixed panel one empty tuple.

Retrieve the block in `records[result_id].source_result` using the Gallery's `metadata.display_source.key`. Match the block's `metadata.dashboard_slice` against the selected values. In `metadata.dashboard`, `context` gives `sample_id`, `sample_label`, `population`, `period`, `unit`, `weight`, `n`, `n_entities` and `denominator`. A denominator has `value`, `label` and `unit`. In `axes`, each axis has `label`, `unit`, `scale`, `domain` and `ticks`, and each tick has `position` and `label`. The `cells` mapping gives each cell name a `source_path` within the block and a `unit`. Each entry in `evidence_scopes` has `id`, `source_rows`, `population`, `period`, `denominator`, `unit`, `n_observations` and `n_entities`. Source row indexes start at zero. Store each group key as `classification_id:group_id` in the source row's `group_keys`.

Titles and notes draw from saved cells via `{{stat:NAME}}`. Compare slices on shared axes and scales. Display observed zeros as 0 and mark missing values in the selected language. The HTML's `ers-dashboard-payload-v1` holds the P6 coordinate tables and references for the displayed saved cells. The `ers-dashboard-version-v1` record stores the fixed timestamp, input and HTML hashes, and panel and slice counts.

## Build and check

1. Run `make lexicon-deps` to install the English lexicon for P4. Use the P10 exhibit dictionary to choose the question and plot type, then register the P6 coordinates, display specifications and saved values upstream.
2. Run `dashboard-inputs` and put the Gallery result ID, hash and item ID into the specification. Place the same font and license used in the paper inside the project.
3. Run `dashboard` and open `dashboard.outputs.html` from the runner. Distribute this HTML and save its version record in the DAG.
4. Export an observation and import it into PB1 with the Gallery specified.

For the store-month example, copy `spec.json` into the project and put the Noto Sans CJK JP Regular TTC and its license at the specified paths. For other projects, record the chosen font and its hash in the specification.

For a direct build, use `--record version.json` to save the version record and pass it to `check` with the generated `index.html`. For a DAG build, use the HTML and record from the same `dashboard.outputs` entry.

```sh
python3 scripts/route_registry.py read econ-data:execute --stage contract --condition research_dashboard
pixi run --locked python harness/research.py --root . --profile dashboard PROJECT_MANIFEST
pixi run --locked python harness/research_dashboard.py build --root . --spec analysis/dashboard/spec.json --gallery GALLERY --data-record DATA_RECORD --manifest PROJECT_MANIFEST --output index.html --record version.json
pixi run --locked python harness/research_dashboard.py check index.html --record version.json
python3 harness/project_board.py update --root . --finding-stub FINDING --finding-gallery PROJECT_RELATIVE_GALLERY --hypothesis H-001a
make check
```

Check R1 and R2 during generation and against existing HTML. Apply the same rules to R5–R10 and the specification. Deno can verify R3 and R4 interactions. Where Chromium is available, open the page through the existing `ERS_SLIDE_BROWSER` path to check offline rendering and the finding download.

Set `ERS_DASHBOARD_REFERENCE=1` to measure performance on the reference machine. The maximum over five runs determines the result. The limits are 2.0 seconds for the initial display and 150 ms for switching. Use fontTools to create the embedded WOFF font.
