# Execution procedure

The six stages below govern data analysis under the [economist's procedure](../../../runtime/ECONOMIST.md). For a fixed calculation, estimate, reproduction or diagnostic, cite the adopted records and resume at the stage the request needs. Use X1–X7 for execution and record the operations in section 5 of the worksheet `work/<topic>.md`.

Three rules hold throughout:

1. **Existing paths first.** Use the existing scripts, runners and official package calls. New code covers data preparation and case-specific models outside the existing script coverage.
2. **Determining results.** Save every analysis run with its inputs, specification and result or failure. Retain unsuccessful fits and unused candidates in the work record. Select additional operations by ECONOMIST Economic priority.
3. **One source of numbers.** Each result exhibit draws its numbers from one saved result file; text citing that exhibit uses the same values. Source each numerical finding in the answer from a saved result.

## Six stages of data analysis

### A1. Issues, hypotheses and storyline

Set the economic question, competing hypotheses, their predicted observations and the sequence of claims that would answer the question. For the reader's question, state the initial answer, its economic significance and the strongest evidence needed to establish it. Identify the common predictions of consequential competing hypotheses and the comparison that separates them. Open the [exploration record](../../project-work/references/exploration.md#1-purpose-and-decision) for an open research question. Inventory all available literature and select the closest precedent in research design with its page locators before choosing the paper's structure.

### A2. Systematic descriptive comparisons

Follow the [descriptive exploration procedure](exploration.md). For each issue and hypothesis, compare outcomes by relevant groups, periods, economic characteristics and composition; use conditional descriptive statistics, time paths and other comparisons dictated by the question. Record the observation units, feasible choices, denominators, sample, weights and saved results. Describe the observed variation available to identify the proposed effects or parameters. For causal designs, describe treatment and assignment histories, missing observations, comparison support and the observed first stage as relevant to the question. These observations inform A3–A4; formal tests of identifying restrictions belong to A6. Update the storyline and the next comparisons as observations arrive.

### A3. Reconsider issues, hypotheses and storyline

Review the full set of descriptive comparisons. Record which hypotheses the observations support or revise, which questions remain and the corresponding revised sequence of claims. Establish the storyline that the main analysis must substantiate. Choose the most consequential supported answer to each requested question. Use the observed evidence to revise the initial answer and choose the main claim, the necessary support and results that change its interpretation.

### A4. Specify analyses for the storyline

Before running candidate analyses, complete the [storyline and exhibits table](../../project-work/templates/storyline-exhibits.md) by claim and exhibit: claim, exhibit, question, primary specification, data, placement reason and condition for changing the storyline. Record the candidate specifications and the substantive comparison each supplies. In the placement reason, identify whether the claim gives the central answer, necessary support, evidence that changes its interpretation or a record of the analysis. State what would change in the answer, its support or the reader's decision upon removal. Specify estimands, identifying restrictions, measures, samples, weights and models. Use the [empirical decision rules](empirical.md#step-e4-design-and-method-decision-rules) for causal comparisons and the [market model cards](../../econ-design/references/market-models.md) for market-specific choice sets and identifying variation. Record the sampling, assignment and shock dependence structure, and any training, validation or cross-fitting design needed for estimation. Set estimation feasibility and substantive adoption criteria for the intended comparison. Choose the primary inference procedure, applicability branches and required saved statistics before estimating. Reserve evaluation of realized precision, robustness checks, sensitivity analysis and placebo comparisons for A6.

Record which targets and specifications were fixed before observing their inferential outcomes. For data-selected claims use independent confirmation or inference that accounts for selection.

### A5. Run candidates and place exhibits

Execute the candidate specifications using X1–X7. Record every run with the inputs, specification, result file and adoption decision by exhibit; retain failures and any covariance or intervals returned by the estimator. Use estimation criteria such as convergence and held-out prediction error where they define the specified estimator. Select the analysis that answers the exhibit's question for its intended claim, using the criteria recorded in A4. A result that meets the recorded condition for changing the storyline sends the work back to A3 and A4. Preserve the earlier storyline, specifications and results in the work record. Identify the current adopted or rejected analyses; when adoption changes, update the claims, exhibits and their dependent references. Arrange the adopted exhibits in the order of the claims they establish; use one saved result file per exhibit. Present result tables and figures in English in the paper's format.

### A6. Inference and minimum robustness

With the adopted analyses and exhibits settled, apply the inference procedure specified in A4 to their realized estimation samples and dependence structure. Select the minimum robustness checks, sensitivity analyses or placebo comparisons that substantively affect the claims, plus those requested by the user. Record the question, comparison, result and implication of each selected exercise. Save the resulting estimates, covariance and intervals with their inference method and reference distribution. Evidence that changes a claim or its identifying restrictions calls for revision of the affected storyline and exhibits through A3–A5; retain the history and complete A6 for the revised analyses. Complete the [interpretation](../../../runtime/ECONOMIST.md#6-interpretation) of the adopted evidence, using [E7](empirical.md#step-e7-interpretation) for empirical results. Explain the relevant economic magnitude, which of the predicted outcomes the evidence selects, and what changes in the research claim or decision. Preserve the final comparison, precision and substantive conditions in the answer.

## X1. Kind of execution

Pick the first row that matches.

| Work | Procedure | Entry |
| --- | --- | --- |
| Reduced-form estimation (DiD, RD, IV, RCT, panel) | [empirical procedure](empirical.md) | `templates/estimate_ladder.py`, `scripts/research_causal.py run` |
| Structural estimation and counterfactuals | X4 below and [structural implementation](implementation-structural.md) | `scripts/research_markets.py`, `research_dynamic.py`, `equity.py fit` |
| Model simulation from primitives | [modeling step by step](../../econ-design/references/modeling.md) | `econ-design/templates/simulate_model.py` |
| Macro and DSGE calculation | X4 below | `scripts/research_macro.py`, `research_macro_extended.py`, `research_dsge.py` |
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

Rules:

- Consult the source documentation for each field; record its version and the passage that defines the field.
- Keep observed zeros apart from missing, suppressed and censored values; retain suppressed amounts as missing with their suppression status.
- Keep amounts due and paid, levels and changes, conditional and population targets in their adopted roles.
- When the intervention changes reporting or detection, use a source or stage that responds differently, so recording and the outcome can be told apart.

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

1. Match the adopted parameter to the official call in the [implementation table](implementation-engines.md#estimator-engine-and-algorithm-selection); carry sample, weights, fixed effects and model terms into the call. Save the covariance, scores, intervals or resampling inputs required by the inference procedure selected in A4; evaluate the realized precision in A6. For a fixed estimate, carry the adopted covariance specification into the call. Add a feature after confirming the package omits it.
2. Structural work: estimate the primitives once, then solve baseline and intervention from the same fitted primitives; save prices, quantities, policies, profits and welfare for each scenario together.
3. Multi-stage projects run through `python3 harness/research.py --root . research.json`, which records sources, scripts, environment and specifications and reuses stages whose inputs are unchanged ([research runner](../../../harness/research.md)).
4. Record in the worksheet:

```
Command:                <command and arguments>
Saved result:           <path>
Package and version:    <name version>
Convergence / residual: <value against tolerance>
Diagnostics:            <saved result of a diagnostic selected in A6 or explicitly requested>
Seed:                   <seed>
```

## X5. Power and simulation

Match the data-generating process, assignment, dependence and test to the estimand. `research.py power` covers the two-arm Gaussian individual and cluster designs; other designs simulate their own data-generating process with the adopted estimator. Record the minimum detectable effect against the decision threshold.

## X6. Changing an existing calculation

1. Locate the entry, specification, source documentation and saved result of the calculation.
2. Trace the change through keys, joins, sample, weights, formula and interface to every consumer ([compare changed calculations](implementation.md#compare-changed-calculations)).
3. Rebuild the affected stages through the runner; presentation edits reuse the saved result.
4. Record the old and new value of every affected quantity.

## X7. Specification search

In A4, fix the target, population, sample, substantive selection criteria and, for a predictive search, the discovery, validation and holdout roles. In A5, run the declared finite grid and keep each candidate, its saved result or failure, and the exhibit-level reason for adoption. The adopted identifying restriction selects a causal specification. The criterion is the claim and the comparison needed to establish it; a contrary sign is evidence about the claim. Select inference and diagnostic branches in A6. Run explicitly requested diagnostics at the requested stage.

## Adapted working principles

Name the economic magnitude and its unit.
Name the economic constraint or mechanism that bounds the magnitude.
Explain why doubling the magnitude would encounter that constraint.
State which choices the bound permits or rules out for households, firms, or policymakers.
State the allocation, investment, or policy decision that the number changes.
Present the magnitude with its determining mechanism and resulting decision.
