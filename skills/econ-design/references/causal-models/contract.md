## Specification and result

- Use `python skills/econ-data/scripts/research_causal.py run SPEC.json --output RESULT.json`. `skills/econ-data/scripts/research_causal.py example METHOD` prints the shared fields and the required and permitted options of a core method as a skeleton to fill.
- The shared specification records `method`, canonical `data` or hashed `data_record`, unique nonempty `id`, `outcome`, `regressors`, `endogenous`, `instruments`, population/period/unit, estimand, identification, assignment, inference and method-specific `options`.
- Relative paths resolve against the specification.
- CSV, Parquet and Arrow IPC share the existing projected reader; preserve textual IDs and the selected method's observation rule, and retain unobserved outcomes for selection models.

- Use the selected method's body and selector-produced execution specification for its columns, inference type and options.
- The exact shared fields are owned by `research_design.RUN_FIELDS`, common/method option validation by `research_causal.run`, staggered-DID forwarding by `_staggered_did`, and DoubleML inputs by `_doubleml`.
- The [core method reference](basic.md#core-causal-and-empirical-methods) owns HDFE/IV/RDD and their parameter meanings; the selected extension body owns its specialized interface.
- Column lists contain distinct nonempty names and roles; numeric analysis columns are converted at the estimator boundary while IDs remain text.
- Complete-case selection requires observed adopted weights and effect/cluster keys; selection models retain their unobserved rows under their own score.
- Python matrix estimators require numeric analysis columns; native R functions own factor encoding.
- Use an intercept by default. Fixed effects or differencing can absorb it.
- Preserve the adopted coefficient scale.
- Execution validates the actual input/interface before fitting.

- Results retain engine versions, named estimates/covariance/inference, fitted/excluded IDs, row/sample counts, diagnostics, definitions, input hashes and semantic `statistics` with units.
- Method contracts own their native quantities and row mapping; shared atomic publication owns saving.
- The existing `skills/econ-data/scripts/research.py estimate` retains its persisted OLS/2SLS/PLR/two-period-DID formats; new DoubleML selections use the causal runner.
