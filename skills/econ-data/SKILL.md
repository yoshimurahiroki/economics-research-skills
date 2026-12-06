---
name: econ-data
description: Acquires, transforms and joins economic data, runs estimates and reproductions through the ERS runners (causal methods, BLP, NFXP, MPEC, structural GMM, dynamic games, DSGE and equilibrium counterfactuals), implements research code through its existing owners, and values Japanese and global equities from public filings, sustainable cash flow and news. Use when users want data downloaded or prepared, an estimate, regression, simulation, pipeline rerun or share-price valuation (データ, 推定, 回帰, 再現, 株価).
---

# Research data

Run worksheet step 5 through existing scripts under [ECONOMIST](../../runtime/ECONOMIST.md).

Preserve the adopted objective, feasible set, transfers and mechanism. Save changed premises, responses, equilibrium or optimum, source definitions and the mechanism selecting the action.

0. **Procedure.** Compute the requested estimate and inference through the [empirical procedure](references/empirical.md). Reuse saved results and record the determining estimate in the worksheet.
1. **Data.** Acquire through [research data](references/research-data.md) and run the transformations needed for the result through [data preparation](references/data-preparation.md). The calculation's owner repairs direct contradictions with a definition or input contract at the affected step and reruns its dependents. Run audits and diagnostics on explicit request.
   For intake, normalization, panel construction or a codebook, use the [regional sales workflow](references/data-intake.md) and its runnable manifest. For measurement, provider releases, entity linkage, weights or sample construction, use [empirical data preparation](references/empirical-preparation.md).
   For discovery and hypotheses use [exploration](references/exploration.md). For fitted descriptions, shapes and forecasts use [empirical analysis](references/empirical-analysis.md).
   For prediction splits, causal comparison support, spatial coverage, SQL or result publication, run the [district study](references/empirical-study.md).
   For an assembly-to-description run, a study workflow or a decision record, use the [store-month example](references/empirical-workflows.md). For a textbook section, course file or package API, use the [source index](references/empirical-sources.md).
2. **Estimation.** Run the selected method from the [implementation table](references/implementation-engines.md) with the matching script in `skills/econ-data/scripts/` under the ERS root: `skills/econ-data/scripts/research_causal.py` (`skills/econ-data/scripts/research_causal.py example METHOD` prints a specification skeleton; R methods run through it, together with `research_causal.R` and `research_rct.R`), `skills/econ-data/scripts/research_markets.py`, `skills/econ-data/scripts/research_dynamic.py`, `skills/econ-data/scripts/research_macro.py`, `skills/econ-data/scripts/research_macro_extended.py`, `skills/econ-data/scripts/research_dsge.py`, `skills/econ-data/scripts/research_numerics.py`, `skills/econ-data/scripts/research_welfare.py`. Specification fields and calls are in [implementation calls](references/implementation-calls.md); worked runs in [implementation examples](references/implementation-examples.md).
3. **Projects.** `run` uses [pipeline execution](references/run.md). Multi-stage work runs through `python3 harness/research.py --root . research.json` ([research runner](../../harness/research.md)).
4. **Equity valuation.** The `equity` mode follows [equity](references/equity.md).
5. **Report.** Save results with their inputs, sample, units, estimator and inference; write the determining estimate and inference into the worksheet for step 6, then complete the requested answer.

The general procedure is in the [data workflow](references/workflow.md).


When descriptive exploration reveals an unidentified mechanism or several source questions, follow [when an observation needs a source](references/exploration.md#when-an-observation-needs-a-source), activating `literature_landscape` for an unfamiliar field and attaching issue IDs to the findings. When the output is used in a versioned manuscript, pass the saved result and exact evidence paths to [paragraph composition](../econ-writing/references/paragraph-workflow.md#command-entry-points); preserve sample, unit, specification, contrast and inference in the manuscript.

<!-- BEGIN GENERATED MODES -->
## Registered operations

- `execute`: Acquire, transform, join, calculate, estimate or change research data and code.
- `equity`: Evaluate Japanese, US and overseas equities from public filings, IR and market observations; estimate competition, compute sustainable cash flows, reverse valuation, after-tax investment decisions and news-driven changes.
- `run`: Run, reproduce or regenerate a project's analysis pipeline, tables or figures.
<!-- END GENERATED MODES -->
