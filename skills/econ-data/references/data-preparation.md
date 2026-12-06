# Data preparation, descriptive statistics and figures

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-data/references/data-preparation.md SECTION` (its number or title).

- P0. Mandatory rules
- P1. Inventory and audit of received files
- P2. Types and codes
- P3. Keys and tidy tables
- P4. Requested quality audit
- P4a. Mandatory missingness audit before estimation
- P5. Joins, appends and aggregation
- P6. Analysis variables
- P7. Descriptive tables
- P8. Figures
- P9. Requested pipeline audit
<!-- END GENERATED CONTENTS -->

Run the transformations needed for the requested estimate, table or figure. Complete the [missingness audit](#p4a-mandatory-missingness-audit-before-estimation) before estimation. Use the [empirical procedure](empirical.md) for estimation. P1 inventories and runs the general audit template on explicit request, and P4 and P9 supply the checks for that audit.

Use [empirical data preparation](empirical-preparation.md) for measurement, typed intake, linkage, sample accounting and tail decisions.

Use the [intake and codebook example](data-intake.md) for the adopted data contract, source-row diagnostics, observation codes, regional aggregation and sample reconciliation.

## P0. Mandatory rules

1. **Code-driven edits.** Transform files and cells through code. Preserve the received files as immutable inputs. Use the [project layout](reproducible-workflow.md#paths-versions-and-retained-data) to assign each DAG output to its storage location.
2. **Unit first.** Before any transformation, write what one row is and its key, for every table.
3. **Adopted definitions.** Take controls, filters, aggregation rules, base years and weights from worksheet section 4 or the user. Imputation, outlier deletion, winsorizing and corrections use the user's instruction or the source's documentation. Apply the user's specification and worksheet section 4 first, then source definitions and verified metadata.
4. **Measured values stay.** Every derived value is a new column; the original column is kept.
5. **Local repair.** The calculation's owner fixes a direct contradiction with a definition or input contract in the producing step and reruns the affected dependents. Record established source corrections in `data/corrections.csv` (`key, variable, old_value, new_value, evidence, date`) and apply them against the original value. Use the saved result for the answer.
6. **Confidential inputs.** Store names, addresses, free text, exact locations and identifier crosswalks in a restricted folder. Keep outputs and logs free of these fields.
7. **Missingness before estimation.** Start P4a with the eligible population and complete it before estimation. Save the provider's publication rules, rates by group and period, and counts at each stage of sample selection.

## P1. Inventory and audit of received files

On explicit audit request, record the requested files' sizes, formats, SHA-256, sources, vintages and access dates. Run the template on the tables in scope.

```sh
cp skills/econ-data/templates/data_audit.py work/<topic>_audit.py   # set READ, KEY, CODEBOOK, NUMERIC
python3 work/<topic>_audit.py data/raw/<file> outputs/qa/<name>_audit.json
```

It records shape, types, missing and zero counts, ranges and quantiles, codes outside the codebook, failed conversions and key problems. `PASS` records a met contract, `FLAG` a value for review, `BLOCK` a violated contract, and `NOT_RUN` an audit that lacked the inputs or runtime to execute.

## P2. Types and codes

Parse with the declared encoding, separator, numeric marks, header and sheet.

| Meaning | Type | Rule |
| --- | --- | --- |
| identifiers, postal, industry and firm codes | string | preserve leading zeros |
| amounts, quantities, shares | numeric | use the specified unit, denominator and decimal mark |
| integers that can be missing | `Int64` | requires every observed value to be integral |
| binary indicators | boolean or `Int64` | preserve missing values as missing. Keep `0` and `False` for observed values |
| categories | categorical | use levels and their order from the codebook |
| dates and periods | datetime or Period | use the source's format, calendar, time zone and frequency |
| free text | string, restricted folder | keep in restricted storage |

- Codes such as 99, -99, "Refused", "Don't know" become missing when the column's codebook designates them missing. Record refusal, inapplicability or absence of observation in a reason column.
- Retain the recorded categories for zeros, missing values, non-response, inapplicability, zero sales and unreported sales.
- Renaming keeps a one-to-one map from original to new names. Normalize codes in a derived column that preserves distinct categories.

## P3. Keys and tidy tables

1. One column per variable, one row per observation, one table per observation unit; the key is unique and complete.
2. Duplicate keys: extend the key for distinct periods, versions, transactions or submissions. Remove a duplicate ingestion after the submission ID or provider confirms it. Require that evidence before using `drop_duplicates()`. In `assemble`, `duplicates` with policy `identical` requires verified identical rows. Policy `select` (keep the first or last version) requires the provider's version rule or [user].
3. Represent one concept across years as `id, year, value` and store repeated sub-units in their own table. Display long data in wide form with one value per cell.
4. Make absent unit–period rows explicit against a documented frame and mark them `observed=False`.

## P4. Requested quality audit

On explicit request, use the applicable checks in this order. A full-column audit starts with keys, treatment, outcome, sampling, weights and time, then covers the main covariates and remaining columns.

1. Check types, missingness, uniqueness and ranges for columns in scope:
   - completeness: expected units and periods against received ones, by wave, region and period;
   - logic: start ≤ end, components sum to totals, hierarchy consistency;
   - ranges: definitional domains (shares in [0,1], non-negative amounts);
   - distribution: quantiles, concentration at zero, heaping;
   - missingness by variable, group and period, with its reason.
2. Record missing and duplicate keys, failed conversions and unapproved deletions against the input contract. Record an extreme value as `FLAG` in the audit.

## P4a. Mandatory missingness audit before estimation

Audit each outcome on the eligible population during descriptive analysis. Update the audit when the population, outcome or sample definition changes. Complete these three steps before running estimates:

1. Read the provider's documentation for suppression thresholds, observed zeros, coverage, listing and reporting rules. Save the source, version, page or section, and the classification rule for each observation state. Preserve the original outcome and codes.
2. Construct the eligible unit-period frame (P3). Add rows for eligible unit-periods absent from the published file. Classify the outcome using the documented rules. Compute the count and share of each state by design group and period with [`missingness_table`](../templates/data_audit.py). Use all eligible unit-periods within each group and period as the denominator.
3. Record the number of rows and distinct units entering and leaving each stage, from the eligible population through joins, outcome availability, eligibility filters, complete cases and the estimation sample. Save the counts by design group and period and the reasons for exclusions. Reconcile them with the estimation N. For the stages handled by `assemble`, set `sample.accounting` and use `data-record.json.sample.flow` from the [assembly sample record](research-data.md#constructed-variables-and-analysis-samples).
4. For complete cases with observation indicator R, establish the estimator's identifying conditions on R=1 and the relationship between that population and the intended population. Transport an average to the eligible population using justified selection restrictions and overlap.

| Observation state | Classification |
| --- | --- |
| `observed` | Published nonzero value |
| `suppressed` | Value withheld under the publication rule |
| `zero` | Observed value of zero |
| `not_listed` | Eligible unit-period absent from the publication |
| `not_reported` | Reporting failure identified by the source |
| `unknown` | Source evidence permits multiple observation states |

For example, in an illustrative prescriber-year panel, the published nonzero count is at least 11, counts from 1 to 10 are suppressed, and eligible prescribers absent from the annual publication have state `not_listed`. Interpret the rates against the source rules before specifying the estimation sample.

Declare each selection condition, weight and type definition in the audit with its name, role, input columns and measurement periods. For derived variables, declare the source columns as well. Declare thresholds, publication and observation conditions, and complete-case rules. Call `detect_outcome_selection` to flag sample conditions that depend on outcomes. In event studies, call `detect_reference_period_use` to flag sample, weight and type definitions that use the reference period. Selection by a reference-period outcome and weights constructed from that period can change the comparison population and the shape of the event-study path. Record the warning, the resulting target population and the identification argument when adopting the specification. Use the role `normalization` for the regression's omitted reference coefficient.

For the prescriber example, with a 2021 reference year, use the template in the project's data preparation code:

```python
from data_audit import missingness_table, detect_outcome_selection, detect_reference_period_use

table = missingness_table(population, 'group', 'year', 'claims_status')
rules = [
    {'name': 'Claims >= 11 in every year 2019-2021', 'role': 'sample',
     'columns': ['claims'], 'periods': [2019, 2020, 2021]},
    {'name': '2021 patient-count weight', 'role': 'weight',
     'columns': ['patients'], 'periods': [2021]},
    {'name': '2016-2018 prescriber type', 'role': 'type',
     'columns': ['claims', 'patients'], 'periods': [2016, 2017, 2018]},
]
flags = detect_outcome_selection(rules, ['claims', 'claims_status'])
flags += detect_reference_period_use(rules, 2021)
```

The first rule yields both warnings, the second yields the reference-period warning, and the third uses a prior window outside the reference year. Supply all referenced periods in a window and use the reference period's time scale (calendar year or event time). For cohort-specific reference times, audit the corresponding cohort definitions. The functions inspect the declared dependencies and return `FLAG` records for review. Save the English-labeled table, warnings, source documentation and sample-stage counts in `outputs/qa/`.

## P5. Joins, appends and aggregation

1. Declare each table's unit, key and join relationship (`one_to_one`, `many_to_one` or `one_to_many`). Use the `assemble` joins in `skills/econ-data/scripts/research_data.py` or the project's saved implementation.
2. Use a left join from the population table by default. An inner join that drops units follows the adopted sample rule. Settle shared columns by their definitions.
3. Append columns with common definitions, units, currencies and questionnaire versions. Add a `source_file` or `wave` column.
4. Sum flows over the period, take stocks at the stated date and average rates and prices with the adopted weights. Preserve missing totals when every component is missing.

## P6. Analysis variables

Each variable has a definition line in the `assemble` specification (`definitions`: unit, definition, version, source fields, role) before it is built. In `assemble`, these options require worksheet section 4 or [user]: `on_invalid: "missing"` (turns unparsable values into missing), `replace: true` (overwrites a column), `log1p` and `ihs` transformations, and every sample `filters` or `complete_cases` rule.

| Construction | Rule | Check |
| --- | --- | --- |
| indicator | true maps to 1, false to 0, unavailable status to missing | reserve 0 for observed false |
| ratio, per capita | numerator / denominator | denominator > 0; both on the same population and period |
| log | ln(x) for x > 0 | x ≤ 0 is missing; log(x+1) requires section 4 or [user] |
| real values | nominal × CPI_base / CPI_t | same country, series, base year and timing |
| currency conversion | value × rate | rate direction, date and market or PPP basis recorded |
| standardization | (x − mean_ref) / sd_ref | reference population and period fixed and recorded |
| change, growth | x_t − x_{t−1}; 100(x_t / x_{t−1} − 1) | requires adjacent periods (`adjacent_lag`); base zero is missing |
| interaction | D × X | timing, coding and missingness of both |
| winsorizing | at stated quantiles of a stated population | requires [user] approval. Preserve the original column and record the changed count |

Panel rules: `(id, period)` unique; periods as `Period` at one frequency; fiscal and calendar years kept apart; lags between adjacent periods. Derive treatment start, event time and cohort from the design. Features and fills use values available by the observation time.

Variable selection follows the question. Keep identifiers, time, design variables and the adopted covariates. Use the contemporaneous outcome as the result. A prediction can use its earlier releases when the forecast origin follows their availability date. Select predictive features within training folds. For a causal total effect, select pretreatment controls through the adopted identification argument. For a direct effect or mediation analysis, bind the adjustment set, measurement times and identifying conditions in the specification. [Examples and records](empirical-workflows.md)

## P7. Descriptive tables

Produce the requested tables through `skills/econ-data/scripts/research_data.py describe` ([descriptive quantities](implementation-descriptive.md)) or the project's saved code. State each table's population, period, unit and N.

| Table | Content |
| --- | --- |
| A. Data overview | per source: rows, units, periods, first and last period, key duplicates, join match rate |
| B. Missingness and quality | per variable: N total, N valid, N missing, share missing, N zero, N negative, N flagged; by group and period; use P4a's observation-state table for outcomes before estimation |
| C. Numeric variables | N, mean, SD, min, p1, p5, p25, median, p75, p95, p99, max, with the unit |
| D. Categorical variables | count and share per level with missing values as a level; the denominator stated |
| E. By design group | N, mean and SD by treatment and control, baseline and each follow-up |
| F. Panel structure | units, periods, distribution of observed periods per unit, missing unit–periods, share balanced |

Use divisor n − 1 for SD and leave single-observation SD missing. Group means use each group's non-missing values. Weighted means use `sum(w*x)/sum(w)` on valid pairs with the declared weight. Report the unweighted N and use the survey design for survey standard errors.

## P8. Figures

Draw the requested figures from saved results through the [result artifact producers](../../econ-writing/references/result-artifacts.md). Use the writing profile for their form.

| Purpose | Figure | Rule |
| --- | --- | --- |
| distribution of one variable | histogram | bins fixed; skewed variables on a log axis in a separate figure |
| distributions by group | box or violin plot | N per group shown; outliers shown |
| counts or shares of categories | horizontal bars from zero | denominator stated; order from the codebook or by frequency |
| one quantity over time | line | time ascending; break the line at unobserved periods |
| two continuous variables | scatter (transparency or hexbin when dense) | N of complete pairs |
| group means or rates | points with intervals | interval from a design-valid calculation |
| composition | 100% stacked bars | same denominator across groups; missing as its own category |
| levels on different scales | separate panels | one vertical axis per panel |

Build the plotting table at the stated unit. Use positive values on log axes, observed groups for points and consistent colours and markers across figures. Save exploratory figures under `outputs/figures/exploratory/` and final figures under `outputs/figures/final/`.

## P9. Requested pipeline audit

For an explicit pipeline audit, check the stages in scope:

- G0 raw hashes recorded and raw files unchanged;
- G1 every table's unit and key written; keys unique and complete;
- G2 every type change, recode and correction reproducible from the original values;
- G3 every reshape, join, append and aggregation reconciled (rows, matches, values);
- G4 every final column defined (meaning, unit, construction, missing treatment, role);
- G5 sample definitions and N agree across code, tables and figures;
- G6 the requested producer rebuilds downstream outputs from its adopted inputs, with package versions and seeds recorded;
- G7 outputs and logs contain public or approved data values.

For joins, record matched, left-unmatched and right-unmatched counts and classify unmatched keys against the declared population. For reshapes, compare keys, rows and non-missing cells, using the inverse reshape where available. For tables and figures, reconcile group totals, denominators and sample sizes and verify the saved files. Save requested checks and their results in `outputs/qa/` with the rebuild command.
