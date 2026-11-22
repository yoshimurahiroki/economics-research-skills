# Intake, construction and codebooks

Use the [regional sales project](../templates/research-project.json) and its [adopted specification](../templates/normalized-data.json) for data intake, relational cleaning, analysis samples and codebooks. The [transaction register](../templates/intake/transactions.csv) and [regional panel](../templates/intake/regional-panel.csv) are ERS synthetic inputs.

Consult [empirical data preparation](empirical-preparation.md) for the research choices and the `prepare` outputs.

Run from the target project root. With `--root .`, give the manifest, state file and raw source paths relative to that root. Select the project manifest and its `intake` profile. Use the regional sales manifest below for the synthetic example.

```sh
pixi run --locked python harness/research.py --root . --store .agents/state/regional-sales-intake.json --profile intake skills/econ-data/templates/research-project.json
```

Retrieve the output paths from the returned stage map. The `publish` stage supplies the named result, structured codebook, Quarto source and rendered HTML. Run the manifest again to reuse its completed generations. For an exported copy, restore the example files at the project-relative paths listed in the manifest and use the project's locked Python and Quarto environment.

To render the codebook separately, copy its QMD and referenced inputs into a working directory with the same relative layout. Run Quarto there on the QMD.

## Adopt definitions before reading values

Start with the target population, period and calendar, row unit, key, outcome, units, numerator, denominator, weight and required columns. The transaction estimand uses settled June 2024 transactions with observed quantities. Mean real sales divides 2020-price sales by the number of retained transactions. Unit value divides the same sales by items sold. The panel estimand divides reported events by the exposure opportunities from the same region-months. Freeze the source vintage, original SHA-256, parser options and column definitions with the adopted specification. Record source path, byte count, encoding, delimiter, header, decimal mark and source record numbers in the receipt. [H §§0.3, 1.1–1.3, 17.5, 18.1–18.3]

## Locate the source records for a key failure

Parse IDs as strings and keep leading zeros. Open the original records identified by `key_issues` and the receipt's `source_records`. Recover a blank key from the provider record and record the correction with its evidence. Stop the dependent join for an empty key.

| Evidence in source records | Adopted operation |
| --- | --- |
| Transaction `0001` has line IDs `01` and `02` | Set the key to transaction × line, or aggregate explicitly to transaction. |
| The provider issued revisions 1 and 2 for the same cell | Retain the source versions and select the revision specified by the release rule. |
| File hash, submission ID and all source fields match a repeated ingestion | Retain one copy in the intake generation and record the repeated source. |
| One district maps to two historical regions | Use a dated crosswalk at its stated grain and apply the adopted allocation weights before aggregation. |
| Two firms share a legal name | Link by stable firm ID and the effective dates of the crosswalk. |

Project each normalized table at its declared grain. For the example, each customer has one region and each product has one class and posted price. Repeated identical attribute projections identify one master record. Conflicting projections identify all source records for the affected key. Make the transaction table the left population and require both many-to-one joins to resolve. Compare the reconstructed columns, IDs and row order against the adopted raw projection before applying any sample filter. E, pinned at `6b3ea9b`, `docs/workflow/data_pipeline.md:21–62`, `exercise/data-pipeline/config/pipeline.json:5–24`. [H §§2.1, 2.3, 18.4, 18.6]

## Carry observation states through reshaping

Use paired values and status fields and preserve each source token. Map markers through `panel.status_codes` in the [adopted specification](../templates/normalized-data.json) and mark positive values as `observed`.

Start with one row per region and an explicit list of month columns. Map each month's event, state, source token, exposure and stock together with `wide_to_long`. Verify complete unique region-month keys against the declared region × calendar support. Apply `long_to_wide` with the same measure map and compare the sorted keys, counts by measure and restored values after harmonizing types and column order. Run the calendar operators on received rows. Region `01` has a structural gap in March, so April's one-period lag, change and growth cells are empty. Region `01` has 10 events in January and 0 in February, so February's change is −10 and growth is −100%. [H §§1.3, 2.2, 2.5, 18.1, 18.5, 18.7, 19.1]

## Construct flows, stocks, rates and weights

- Sum event flows over the adopted months. Region `03` has five measured zero counts and a total of 0. Region `04` has zero usable counts and an empty total.
- Select the exact stock date from the definition. Adopt `2024-05` and select its month-end stock through `baseline` in value mode. Collapse the repeated selected value to one region row. Region `04` has an empty stock cell for `2024-05`.
- Use the same finite event/exposure pairs for the numerator and denominator. In region `01`, 85 events and 130 exposure opportunities give an event rate of 85/130. The exposure-weighted event mean is 4,100/130. The weighted numerator has units of events times opportunities.
- Sum denominators on the usable pairs. A group with measured pairs and a zero sum of weights carries denominator 0 and an empty rate. A group with zero usable pairs carries empty sums, an empty rate and usable N = 0 under the example's `complete` policy.
- For equal-region means, average within regions first and then give each usable region one weight. For equal-month means, average within months first. A record mean gives each usable region-month one weight. For a rate per exposure opportunity, sum events and exposures separately before dividing. Preserve sample counts, both sums and the adopted weighting scheme in the saved result. [H §§2.4, 19.3–19.4, 20.4]

## Record derived variables and sample identities

Keep the nominal amount and create the real amount with `nominal_sales * 100 / cpi`. Record the CPI series, base year, vintage and transaction date; save each derived field's source columns, formula, unit, version, missing rule and timing. Use the transaction-period outcome for that period's analysis. For a pre-treatment covariate, adopt a period that ends before the first treatment date and record that date in the construction definition.

Count each reason on the starting population and count first removals at each ordered step. The eight source transactions give one July row (`0008`), two cancellations (`0004`, `0005`) and two empty quantities (`0005`, `0006`). Transaction `0005` contributes to both counts. The June filter removes one row, settlement removes two further rows and the quantity rule removes one further row, leaving four rows (`8 = 1 + 2 + 1 + 4`). Applying the quantity rule before settlement assigns `0005` to the quantity rule and leaves the same four IDs (`0001`, `0002`, `0003`, `0007`). The quantity for `0003` is an observed zero. Record a model's actual fitted IDs alongside that common sample when a fit selects rows. The regional summary's change from region-months to regions belongs to the aggregation record. [H §§3.1–3.2, 18.5, 19.4–19.5]

## Generate the codebook from saved tables

Retrieve actual row counts and columns from the normalized tables and the analysis tables named by their `data-record.json`. Use the retained definitions to print the variable types, units, meanings, versions and source columns. Print the row unit, primary key and any foreign keys above each table. Carry the sample flow, observation codes, N and denominators from the same calculation that saves the named result. The Quarto source prints these tables at build time and renders to HTML. E, pinned at `6b3ea9b`, `docs/workflow/data_pipeline.md:64–79,170–233`.
