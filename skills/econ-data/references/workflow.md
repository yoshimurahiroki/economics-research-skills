# Execution procedure

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-data/references/workflow.md SECTION` (its number or title).

- Six stages of data analysis
- X1. Kind of execution
- X2. Source to variables
- X3. Shared tables and the analysis sample
- X4. Estimation and solution
- X5. Power and simulation
- X6. Changing an existing calculation
- X7. Specification search
- Adapted working principles
<!-- END GENERATED CONTENTS -->

The six stages below govern data analysis under the [economist's procedure](../../../runtime/ECONOMIST.md). For a fixed calculation, estimate, reproduction or diagnostic, cite the adopted records and resume at the stage the request needs. Use X1–X7 for execution and record the operations in section 5 of the worksheet `work/<topic>.md`.

Three rules hold throughout:

1. **Existing paths and packages first.** Use the existing scripts, runners and official package calls. Writing an estimator, variance, bootstrap or clustering procedure by hand is prohibited when a runner or package covers the specification; the package's own standard errors and clustering options supply inference. New code covers data preparation and case-specific models outside the existing script coverage. A project implementation of an estimation step is allowed for a step that runners and packages leave uncovered, with that reason recorded. Register project code once in the project registry and call it by ID: `python3 ERS/harness/project_registry.py --root PROJECT list`, then `call ID NAME=VALUE`; `stage ID` prints its pipeline stage for an adopted run, and `scan DIR` lists copied scripts that one registered method replaces. An `estimate` entry names its runner or package and the uncovered step.
2. **Determining results.** Save every analysis run with its inputs, specification and result or failure. Retain unsuccessful fits and unused candidates in the work record. Select additional operations by ECONOMIST Economic priority.
3. **One source of numbers.** Each result exhibit draws its numbers from one saved result file; text citing that exhibit uses the same values. Source each numerical finding in the answer from a saved result.

## Six stages of data analysis

### A1. Question and qualitative check of the data

Set the economic question and the reader's decision it serves. Before any numbers, read the data documentation: codebooks, questionnaires, provider notes, legal and institutional texts, definition changes, coverage, the timing of institutions and treatments, and the units of observation. Record what each variable measures and how it was produced (the X2 line per variable). Open the [exploration record](../../project-work/references/exploration.md#1-purpose-and-decision) for an open research question. Inventory all available literature and select the closest precedent in research design with its page locators before choosing the paper's structure. A1 fixes the question and the data facts; hypotheses wait for A3.

### A2. Systematic descriptive comparisons

Follow the [descriptive exploration procedure](exploration.md). Compute conditional descriptive statistics, time paths and comparisons across groups, periods and economic characteristics as the question dictates, and compare outcomes by relevant groups, periods and composition. A2 stays descriptive: tests and standard errors wait for A5. Record the observation units, feasible choices, denominators, sample, weights and saved results. Describe the observed variation available to identify the proposed effects or parameters. For causal designs, describe treatment and assignment histories, missing observations, comparison support and the observed first stage as relevant to the question. These observations feed A3 and A4; identification checks belong to A6. Update the next comparisons as observations arrive.

### A3. Economically grounded hypotheses

From the A2 observations and economic theory or literature, state each mechanism and the observations it predicts, the competing hypotheses, the comparison that separates them and the storyline. Each hypothesis names its economic basis: a model, a theory or prior evidence, with source and page locator. Identify the predictions the competing hypotheses share. For the reader's question, state the initial answer, its economic significance and the strongest evidence needed to establish it. Establish the storyline that the main analysis must substantiate, choose the most consequential supported answer to each requested question, and choose the main claim, the necessary support and the results that change its interpretation. Record which hypotheses the observations support or revise and which questions remain.

### A4. Specify analyses for the storyline

Before running candidate analyses, complete the [storyline and exhibits table](../../project-work/templates/storyline-exhibits.md) by claim and exhibit: claim, exhibit, question, primary specification, data, placement reason and condition for changing the storyline. Record the candidate specifications and the substantive comparison each supplies. In the placement reason, identify whether the claim gives the central answer, necessary support, evidence that changes its interpretation or a record of the analysis. State what would change in the answer, its support or the reader's decision upon removal. Specify estimands, identifying restrictions, measures, samples, weights and models. Use the [empirical decision rules](empirical.md#step-e4-design-and-method-decision-rules) for causal comparisons and the [market model cards](../../econ-design/references/market-models.md) for market-specific choice sets and identifying variation. Record the sampling, assignment and shock dependence structure, and any training, validation or cross-fitting design needed for estimation. Set estimation feasibility and substantive adoption criteria for the intended comparison. Choose the inference procedure here as an option of the package call (the package's standard error type, clustering level or resampling method), with its applicability branches and the statistics to save. The A5 output supplies the realized precision; robustness checks, sensitivity analysis and placebo comparisons belong to A6.

Record which targets and specifications were fixed before observing their inferential outcomes. For data-selected claims use independent confirmation or inference that accounts for selection.

Fix each analysis as a contract in `registry/analyses.json` before A5: its claim, role (main, support, robustness or descriptive), for a main analysis its `claim_kind` (causal, descriptive, structural, prediction or theory; the title and answer ask the question that kind answers) and for a causal one its `variation` (the assignment rule from [Find the identifying variation](../../econ-design/references/designs.md#find-the-identifying-variation)), estimand, population, unit, weights, columns, implementation (runner and method, package and function with the step the runners leave uncovered, or a registered method), the literature basis with page, the saved A2 descriptives it rests on, its runner spec and result paths, and in `design` the identification choices the spec must equal (a staggered DiD fixes its control group, base period, anticipation, baseline covariates and aggregation, following [the DiD steps](empirical.md#step-e4-design-and-method-decision-rules)). `python3 ERS/harness/project_registry.py --root PROJECT check` compares the contract with each spec and saved result: the method, outcome, entity, time and weights must match, and the result must come from the current spec version, and the research finish gate returns `ANALYSIS_CONTRACT` for a substitute estimator, a changed weight or a stale result. A project that holds a saved runner result (a `method` and `provenance.spec_sha256`) or a script calling an estimator within three folders of its root finishes after `registry/analyses.json` lists its analyses; a worksheet in a topic folder `work/<topic>/` keeps the contract in `work/<topic>/registry/analyses.json`. After the user approves the lineup, `approve --note "<the user's words>"` records it; an approved analysis stays in the contract, and the user removes it by recording `dropped` with `dropped_by: user` and the reason, and robustness waits for the main analysis to be adopted. `analyses` prints one line per analysis. The `fixed` block holds the user's title, subtitle and question with the manuscripts that carry them; `check` finds a manuscript that lost the wording and any change made after the approval.

### A5. Standard estimation and the revision loop

Estimate with the ERS runner or the official package call that covers the specification (`did`, `fixest`, `HonestDiD`, `rdrobust`, `linearmodels`, `pyfixest` and the like), using X1–X7. `python3 ERS/skills/econ-data/scripts/research_causal.py example METHOD` prints the runner's specification skeleton for a method; fill it and run `skills/econ-data/scripts/research_causal.py run SPEC.json --output RESULT.json`, so the result carries the provenance the analysis contract checks. Take standard errors, confidence intervals and clustering from the package's own options as chosen in A4. Writing an estimator, variance, bootstrap or clustering procedure by hand is prohibited where a runner or package covers it. A project implementation is allowed for a step that runners and packages leave uncovered, and the record states that reason; data construction and case-specific models stay allowed. Record every run with the inputs, specification, result file and adoption decision by exhibit; retain failures and the covariance or intervals the package returns. Use estimation criteria such as convergence and held-out prediction error where they define the specified estimator.

After each round, read the results. When they raise a question the descriptives can answer, return to A2 for the additional descriptives, then update the hypotheses (A3) and the specification (A4) and re-estimate. Record each round: what changed and why. The loop stops when a round leaves the hypotheses and the specification unchanged; record the stopping round. A result that meets the recorded condition for changing the storyline reopens A3 and A4 in the same way. Preserve the earlier storyline, specifications and results in the work record. Select the analysis that answers each exhibit's question using the A4 criteria, and identify the current adopted or rejected analyses; when adoption changes, update the claims, exhibits and their dependent references. Arrange the adopted exhibits in the order of the claims they establish; use one saved result file per exhibit. Present result tables and figures in English in the paper's format.

When the reader questions a shown result, rerun the contracted analysis that produced it, on the same series, measure and scale, and report the outcome as computed. Another measure, data set or scale is a new analysis: add it to the contract, where `check` refuses its adoption until the user approves the lineup.

### A6. Minimal robustness

After the loop stops, run the short list of checks that could change the direction or magnitude of the main claim, plus those the user requests. Record the question, comparison, result and implication of each selected exercise. Inference comes from the A5 package output; A6 reuses it. Evidence that changes a claim or its identifying restrictions returns to A3–A5; retain the history and complete A6 for the revised analyses. Complete the [interpretation](../../../runtime/ECONOMIST.md#6-interpretation) of the adopted evidence, using [E7](empirical.md#step-e7-interpretation) for empirical results. Explain the relevant economic magnitude, which of the predicted outcomes the evidence selects, and what changes in the research claim or decision. Preserve the final comparison, precision and substantive conditions in the answer.

## X1. Kind of execution

Pick the first row that matches.

| Work | Procedure | Entry |
| --- | --- | --- |
| Reduced-form estimation (DiD, RD, IV, RCT, panel) | [empirical procedure](empirical.md) | `templates/estimate_ladder.py`, `scripts/research_causal.py run` |
| Structural estimation and counterfactuals | X4 below and [structural implementation](implementation-structural.md) | `scripts/research_markets.py`, `skills/econ-data/scripts/research_dynamic.py`, `skills/econ-data/scripts/equity.py fit` |
| Model simulation from primitives | [modeling step by step](../../econ-design/references/modeling.md) | `econ-design/templates/simulate_model.py` |
| Macro and DSGE calculation | X4 below | `scripts/research_macro.py`, `skills/econ-data/scripts/research_macro_extended.py`, `skills/econ-data/scripts/research_dsge.py` |
| Data cleaning, construction and joins | [data preparation](data-preparation.md) P1–P6, then X3 | `templates/data_audit.py`, `scripts/research_data.py assemble` |
| Descriptive statistics and figures | [data preparation](data-preparation.md) P7–P8 | `scripts/research_data.py describe` |
| Power, minimum detectable effect, estimator simulation | X5 | `scripts/research.py power` |
| Equity valuation | [equity](equity.md), [valuation models](equity-models.md) | `scripts/equity.py` |
| Code change in an existing analysis | X6 and [implementation rules](implementation.md) | the existing entry |

```
Kind of execution:   <row>
Entry command:       <command>
```

## X2. Source to variables

Fill one line per variable before writing any cleaning code; cleaning itself follows the [data preparation procedure](data-preparation.md):

```
<variable>: source file and field, population, observation unit, period, unit, numerator / denominator,
            timing, treatment of missing / suppressed / censored values
```

Keep these lines in the project's `registry/variables.tsv`; `harness/project_registry.py check` ties each variable to its table in `registry/data.tsv` and to the registered method that produces it.

Rules:

- Consult the source documentation for each field; record its version and the passage that defines the field.
- Keep observed zeros apart from missing, suppressed and censored values; retain suppressed amounts as missing with their suppression status.
- Keep amounts due and paid, levels and changes, conditional and population targets in their adopted roles.
- When the intervention changes reporting or detection, use a source or stage that responds differently, so recording and the outcome can be told apart.

Derive the data requirements from the welfare expression: determine the aggregates of microeconomic observations sufficient for evaluating the policy and whether reduced demand functions for factor services must be estimated from the flows themselves (Donaldson 2022, pp. 198–200).

## X3. Shared tables and the analysis sample

1. Clean each source once, through its `assemble` stage, into one table per grain (household, firm, household-month); keys are complete and unique, joins are declared, and `data-record.json` stores source, version and units ([shared tables](research-data.md#shared-tables-across-sql-python-r-and-julia)).
2. Build the analysis variables, weights and histories from the shared tables, then the analysis sample once, with groups formed from pre-treatment information.
3. Print and record the sample accounting:

```
Rows in source -> after each restriction (rule: count) -> analysis sample
Unique keys:            yes / duplicates and their treatment
Treated / control:      counts by period
```

## X4. Estimation and solution

1. Match the adopted parameter to the official call in the [implementation table](implementation-engines.md#estimator-engine-and-algorithm-selection); carry sample, weights, fixed effects and model terms into the call. Save the covariance, scores, intervals or resampling inputs required by the inference procedure selected in A4; the realized precision comes from this call. For a fixed estimate, carry the adopted covariance specification into the call. Add a feature after confirming the package omits it.
2. Structural work: estimate the primitives once, then solve baseline and intervention from the same fitted primitives; save prices, quantities, policies, profits and welfare for each scenario together.
3. Multi-stage projects run through `python3 harness/research.py --root . research.json`, which records sources, scripts, environment and specifications and reuses stages whose inputs are unchanged ([research runner](../../../harness/research.md)).
4. Record in the worksheet:

```
Command:                <command and arguments>
Saved result:           <path>
Package and version:    <name version>
Convergence / residual: <value against tolerance>
Diagnostics:            <saved result of a robustness check selected in A6 or explicitly requested>
Seed:                   <seed>
```

## X5. Power and simulation

Match the data-generating process, assignment, dependence and test to the estimand. `skills/econ-data/scripts/research.py power` covers the two-arm Gaussian individual and cluster designs; other designs simulate their own data-generating process with the adopted estimator. Record the minimum detectable effect against the decision threshold.

To evaluate RD graphical methods, sample representative empirical RD designs and calibrate each score distribution, continuous conditional-mean function, error distribution and sample size; add a known intercept shift on the right and randomly assign graph-generating processes to readers (Korting et al. 2023, pp. 1983–1985, 1990–1997).

Place one empirical graph at a random position among 19 simulated graphs and ask each reader which graph looks different; examine dispersion within and between bins, and use local-linear conditional means, heteroskedastic errors and dependence structures in alternative calibrations (Korting et al. 2023, pp. 1993–1994, 2014).

For each graph rule and imposed jump, first average binary classifications over independent reader and sample draws within each DGP, then average across sampled DGPs; use common data realizations across methods and compare power at matched false-positive rates (Korting et al. 2023, pp. 1984–1986, 1999, 2005–2009).

Choose the graph rule by integrating its false-positive and false-negative probabilities against the distribution of discontinuities and the losses from each classification error; compare RMSE of readers’ magnitude estimates and local polynomial estimates on the same simulated samples (Korting et al. 2023, pp. 1984–1987, 1999–2001, 2009).

## X6. Changing an existing calculation

1. Locate the entry, specification, source documentation and saved result of the calculation.
2. Trace the change through keys, joins, sample, weights, formula and interface to every consumer ([compare changed calculations](implementation.md#compare-changed-calculations)).
3. Rebuild the affected stages through the runner; presentation edits reuse the saved result.
4. Record the old and new value of every affected quantity.

## X7. Specification search

In A4, fix the target, population, sample, substantive selection criteria and, for a predictive search, the discovery, validation and holdout roles. In A5, run the declared finite grid and keep each candidate, its saved result or failure, and the exhibit-level reason for adoption. The adopted identifying restriction selects a causal specification. The criterion is the claim and the comparison needed to establish it; a contrary sign is evidence about the claim. Choose the inference branch in A4; it runs inside the A5 package call. Select robustness checks in A6. Run explicitly requested diagnostics at the requested stage.

## Adapted working principles

Name the economic magnitude and its unit.
Name the economic constraint or mechanism that bounds the magnitude.
Explain why doubling the magnitude would encounter that constraint.
State which choices the bound permits or rules out for households, firms, or policymakers.
State the allocation, investment, or policy decision that the number changes.
Present the magnitude with its determining mechanism and resulting decision.
