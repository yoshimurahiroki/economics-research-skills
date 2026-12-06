# Source, sample and data correspondence

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-data/references/implementation-data.md SECTION` (its number or title).

- Source to analysis
  - 1. Establish the received source and revision
  - 2. Establish schema, measurement and grain
  - 3. Construct the shared sample and account for exclusions
  - 4. Prepare the estimation input
  - 5. Hand off the analysis and its dependencies
  - Example: overlapping reasons and sequential attrition
- Acquisition
- Data contracts and joins
  - Example: reshape values with their observation status
<!-- END GENERATED CONTENTS -->

Use when building data: acquisition and versions, schema, measurement and grain, the shared sample with exclusion accounting, joins, time alignment and reshaping.

Contents:

- [Source to analysis](#source-to-analysis)
- [Acquisition](#acquisition)
- [Data contracts and joins](#data-contracts-and-joins)

## Source to analysis

Use the [store-month specifications](empirical-workflows.md#store-month-walkthrough) to write measurement timing, grain and retained rows through the existing assembly interface.

- Use the stages below for an end-to-end task, saving outputs in the project's existing data objects, metadata and work record.
- For a bounded task, start with the affected stage's established inputs and stop after the requested consumers.
- Under an execution hold, report the proposed mapping and identify the unperformed sample, join or calculation comparisons in the handoff governed by [TEAM](../../../runtime/TEAM.md).

### 1. Establish the received source and revision

- Input: the supplied files or authorized acquisition request, source documentation and the requested population and period.
- Identify the exact release or vintage and receipt/query details under [Acquisition](#acquisition); label each run a frozen reproduction or a refresh.
- Compare a revised delivery with the prior input's coverage, fields and measurement definitions before reusing its transformations.

- Output: an identified source snapshot with its coverage and revision recorded.
- Continue when the required partitions and documented coverage are present and the requested vintage is established.
- Repair a delivery with missing expected files or records through the authorized acquisition path.
- Preserve a fixed vintage.
- An unspecified vintage in both the user's request and worksheet section 4 is BLOCK: list the available releases and ask the user.
- Select the revision required by the adopted vintage.
- A change confined to supplied values under the same contract still invalidates affected downstream results.
- For a missing required source, identify the missing input, block its dependents and continue independent branches.

### 2. Establish schema, measurement and grain

- Input: the identified source and adopted measure definitions.
- Compare field names, types, categories, units and row grain with the expected contract in every partition.
- A documented rename or representation change can be mapped in the source-to-derived producer; a missing field definition, changed population or changed measurement requires source clarification or a design decision before the dependent transformation.
- Retain the original fields and revision so the mapping is inspectable.
- Apply the existing [identifier, join and timing rules](#data-contracts-and-joins) where those operations enter.

- Record censoring, suppression and nonobservation through source status fields or documented codes. Preserve missing numeric values through parsing, filling and aggregation.
- Follow [P0](data-preparation.md#p0-mandatory-rules), [P2](data-preparation.md#p2-types-and-codes) and [P6](data-preparation.md#p6-analysis-variables) for observed zeros, missingness and source corrections. Stop the dependent transformation and ask the user when the adopted rule is missing from both worksheet section 4 and the user's specification.

- For unit conversions, record the source and target units, conversion factor or series, and applicable dates and price base.
- Apply conversions at the unit where the factor is defined before aggregating when factors vary.
- For aggregation, define the resulting row unit, numerator, denominator and weight meaning together: form the population rate by dividing the eligible numerator total by its corresponding exposure total.
- Establish which units contribute to both totals and preserve missing coverage; label totals with a missing component as observed subtotals.
- A zero denominator yields an undefined rate under the stated contract.

- Output: the requested schema or measurement mapping with field definitions, source correspondence and intended grain; scope derived records to the requested transformations.
- A schema documentation task delivers that mapping with the fields still requiring a source definition.
- When a calculation follows, continue when its required fields have known meanings and the mapping preserves its population and quantities.
- Repair parsing, conversion or grain errors at their producer.
- Preserve fixed measurement and aggregation definitions.
- A needed definition missing from worksheet section 4 is BLOCK: write the candidate definitions and ask the user; preserve the adopted economic object until the definition is settled.

### 3. Construct the shared sample and account for exclusions

- Input: the mapped records and adopted eligibility, missingness and timing rules.
- Implement those rules once in the shared sample builder or relation used by counts, moments and model consumers.
- For a variable-specific descriptive question, derive its available-case subset from that eligibility definition; use the model's joint sample when describing model observations or comparing quantities on a stipulated common sample.
- Keep original row identities, inclusion status and applicable exclusion reasons.
- Count starting units and retained units at the same grain; when aggregation changes that grain, report the source-to-output counts under the grain change, with attrition on the original grain.

- Report two exclusion summaries.
- Overlapping reason counts describe every applicable reason on the starting population and can count a unit more than once.
- Sequential counts use an explicit rule order and count the units newly dropped at each step; these counts plus the retained count must equal the starting count.
- Keep the full reason flags even when assigning a first exclusion reason.
- Report a weighted population or exposure loss separately for a denominator defined by weights, population or exposure.
- The [shared-sample example](implementation-examples.md#example-one-sample-for-counts-and-moments) shows how counts and moments consume one definition.

- For selection based on the outcome or a post-treatment variable, identify that dependence and its effect on the target population.
- A restriction absent from worksheet section 4 is BLOCK: write it with its dependence on the outcome or post-treatment variables and ask the user.
- Record the actual selection rule and its causal dependence. A substitute pre-treatment rule requires adoption.
- When already adopted, retain the rule and make its conditioning explicit in the analysis handoff.
- For a causal estimand on the selected sample, derive the identifying comparison among selected units from the assumptions connecting it to the target potential outcomes.

- Output: the shared sample, retained identities and exclusion accounting under one rule version.
- Continue when membership implements the adopted rules and the counts reconcile.
- For an unexpectedly empty required subset, trace the first stage where it disappears through source coverage, parsing, matching and filtering.
- Repair an implementation defect. When the adopted rules yield zero observations, report the first step with that result and ask the user.
- Preserve the adopted filters until an authorized design change.
- Report a deliberately empty descriptive cell as empty, with undefined means or rates left undefined.

### 4. Prepare the estimation input

- Input: the shared sample and adopted estimator, outcome, regressors, transformations, weights and inference units.
- Build the model columns and encodings from that sample using [estimator, engine and algorithm selection](implementation-engines.md#estimator-engine-and-algorithm-selection).
- Carry row identities and column definitions with the analysis object.
- Account for additional losses caused by lags, transformations, missing model fields or estimator-specific omissions; reconcile the fitted sample with the shared sample and record the library's actual omissions.
- For a requested common-sample comparison, use the adopted common sample across specifications; report intentionally different samples separately.

- Output: an estimation-ready object with its actual sample, design columns, weight meaning and inference identifiers, or an exact unsupported requirement.
- Continue when the implemented estimator and its usable comparison satisfy the adopted specification.
- Repair encoding or mapping errors within that specification.
- Report a missing treatment comparison, identifying variation or required inference units to econ-design for a specification decision. Preserve the adopted model and covariance rule until that decision.
- Descriptive tasks provides their shared sample and defined summaries directly to the next stage.

### 5. Hand off the analysis and its dependencies

- Input: the prepared analysis object and the authorized requested calculation.
- Perform the calculation and [compare changed calculations](implementation.md#compare-changed-calculations), then supply saved quantities and the [result contract](reproducible-workflow.md#carry-analysis-results-into-tables-figures-and-prose) to the requested exhibit or to econ-writing:explain for interpretation.
- Report the shared and fitted sample counts and the count for each exclusion reason.

- Output: the requested analysis result or prepared input, its generating path, interpretation conditions and missing dependencies.
- Continue to dependent exhibits when their inputs match the completed calculation; repair a failed calculation before publishing its descendants.
- For later source, sample or specification changes, resume at the first affected stage and rebuild affected descendants, reusing unrelated matching results.

### Example: overlapping reasons and sequential attrition

The order of conjunctive filters determines the first reason for exclusion while preserving final membership. Save the flags and the filter order. The [transaction example](data-intake.md#record-derived-variables-and-sample-identities) computes both counts from the fixed source.

## Acquisition

- Use the official endpoint and implement its pagination, timeout and rate handling.
- Keep credentials outside source files and outputs, using the project's secret mechanism or environment variables.
- Preserve the source version, acquisition date, query and input identity, using a checksum when needed to identify the acquired bytes.
- Inspect source records to establish coverage and completion, then save the acquired inputs for reuse governed by their access terms.
- Request refresh explicitly. Reproduction uses frozen inputs and acquisition creates a new source snapshot.
- Check file coverage and vintage to establish completeness and freshness.
- Separate acquisition from transformation.

## Data contracts and joins

- Before combining or transforming sources, identify each stage's observation unit, key, quantity units, eligible population and output grain.
- Keep reusable attributes and their grain-specific transformations in a keyed table at the grain that determines them, such as state-year policy in a state-year table, then join them into analysis rows as needed.
- Preserve received raw files and generate lower-level copies from that keyed producer.
- Use the [shared-sample rules](#3-construct-the-shared-sample-and-account-for-exclusions) for counts, sums and denominators, for every engine, such as database null-skipping aggregates, and the [measurement rules](#2-establish-schema-measurement-and-grain) for observed zero, missing, suppressed and censored values.
- Label intentionally different variable-specific descriptive samples.

- Choose a join from the intended population and relationship: check uniqueness on the side expected to be unique, declare one-to-one, many-to-one or intentional many-to-many matching, and inspect unmatched records and row multiplication against that relationship.
- Resolve duplicate keys using the economic grain and adopted source rule.
- Use explicit source lists when an uncontrolled directory scan could admit stale or unrelated files.

- When keys repeat, inspect the repeated records before choosing a remedy.
- For duplicate ingestion of the same source record, remove the repeated ingestion in the source-to-derived transformation while retaining its provenance.
- For distinct periods, versions or subunits, complete the key, apply the adopted version rule, or aggregate to the required grain with the defined weights and denominator.
- Reconcile conflicting values at the same intended key against their original source and revision rule. Using `first` or a mean requires a source rule that justifies it.
- An intentional many-to-many relationship needs a defined resulting unit and allocation rule where amounts would otherwise be counted repeatedly.
- Compare multiplicity by key, as in the [join diagnostic](implementation-examples.md#example-diagnose-join-multiplicity-before-attaching-values). A stable total row count can mask offsetting losses and expansions.

- For unmatched rows, classify each as a malformed identifier, a missing source partition or genuine absence under the adopted population.
- Repair the former at its producer; retain the latter with explicit missingness for units in the target population.
- Use the matched intersection when the adopted design defines it and carry the dropped identifiers and counts into the sample record.
- Represent missing lookups as missing values.
- A calculation requiring complete matches stops and reports the affected keys for reconciliation.
- Investigate unmatched right-side keys for sources covering the same population. A valid left-population calculation proceeds in the presence of extra historical or out-of-scope records.

- When extracting identifiers or categories, choose representation from their meaning before parsing.
- Keep codes such as `001` as strings when leading zeros define valid identifiers. Recover lost width using the source-defined format.
- Normalize spaces, case or padding under the source's identity rules, then check whether normalization merged distinct keys.
- For categorical regressors, preserve labels, level-to-code mapping, reference level and missing-value treatment with the fitted design.
- Use a shared category codebook across training and prediction data and across languages.
- Handle an unseen level under the adopted prediction rule; require an adopted mapping before assigning it a category.
- Treat numeric category codes as labels. Take any cardinal scale or ordered spacing from the source definition.

- For date alignment, give the information available at a decision, an event's response window and a fiscal-period lag each its own date rule.
- Select backward or forward matching, tolerance and tie treatment from that clock; preserve time zones, release times and trading-session boundaries when they determine availability.
- After-close availability requires a release time and the market's closing time.
- Construct calendar or fiscal lags from their period keys when gaps make row shifts unreliable.
- Check boundary dates and overlapping event windows where they change the sample.

- For a wide/long reshape, define the identifier and within-record dimension keys, and map each value together with its status and units.
- Preserve the intended cell support: dropping missing-valued cells changes sample accounting, while expanding every combination can invent out-of-scope records.
- Use the documented observation universe to classify each cell as unobserved in scope or structurally unobserved.
- Settle repeated cell keys under the existing duplicate/grain rules before widening; a pivot's aggregation option changes the calculation.
- Check the resulting keys and value/status mapping against the intended cells, as in the [reshape example](#example-reshape-values-with-their-observation-status).

### Example: reshape values with their observation status

**Use when:** a sparse shop–month table feeds a wide exhibit and a long analysis input. Sales use the same toy currency and price base. The adopted coverage record puts A in scope for January–March and B in scope for February–March. A missing value in a delivered row records an unreported amount; an absent in-scope row marks a gap in delivered records. The requested analysis input retains all in-scope shop–months for sample accounting.

A's delivered records are January sales `0`, February sales explicitly missing, and March sales `6`. B's delivered record is March, with sales `10`. B–February is in scope but absent; B–January is outside coverage.

**Operation trace:** establish keys `A–Jan, A–Feb, A–Mar, B–Feb, B–Mar` from coverage, then attach the four delivered records. Retain source presence and value status: A–February has a delivered record with a missing amount; B–February is a gap in delivered records. Both amounts remain missing. A rectangular exhibit can display B–January as outside coverage. On returning paired value/status fields to long form, recover the five in-scope keys: three observed amounts, one delivered missing amount, and one absent record. The observed zero belongs to the three observed amounts.

**Decision criterion:** dropping every missing numeric value leaves three rows and erases the two in-scope nonresponse states. Treating every display cell as an observation produces six rows and adds an out-of-scope combination. Preserve the five requested keys and their paired values/statuses; keep both missing amounts missing. Compare semantic shop–month keys directly. A subsequent complete-case analysis can select the three observed cells under its adopted rule; perform that selection explicitly after reshaping.
