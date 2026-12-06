# Official causal calls and saved results

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-data/references/implementation-calls.md SECTION` (its number or title).

- Shared tables and language handoff
- Fit results and execution handoff
- Native regression calls and results
- Causal selection and execution handoff
- Official R calls and inference bindings
- DID nuisance specifications
- Staggered DID fits and display
- Official DoubleML score fitting
- Julia fixed effects and IV execution
- Official project scripts
- Cost-benefit accounts
<!-- END GENERATED CONTENTS -->

Use when writing the specification for a runner call: native regression calls, causal selection hand-off, DID nuisance specifications, DoubleML scores, official R calls, Julia, and how fit results are saved.

Contents:

- [Shared tables and language handoff](#shared-tables-and-language-handoff)
- [Fit results and execution handoff](#fit-results-and-execution-handoff)
- [Native regression calls and results](#native-regression-calls-and-results)
- [Causal selection and execution handoff](#causal-selection-and-execution-handoff)
- [Official R calls and inference bindings](#official-r-calls-and-inference-bindings)
- [DID nuisance specifications](#did-nuisance-specifications)
- [Staggered DID fits and display](#staggered-did-fits-and-display)
- [Official DoubleML score fitting](#official-doubleml-score-fitting)
- [Julia fixed effects and IV execution](#julia-fixed-effects-and-iv-execution)
- [Official project scripts](#official-project-scripts)

## Shared tables and language handoff

- Use SQL for relational selection, joins and valid aggregation before collection, through the existing [assembly and shared-table contract](research-data.md#shared-tables-across-sql-python-r-and-julia).
- DuckDB [pushes supported projections and predicates into Arrow datasets](https://duckdb.org/docs/stable/guides/python/sql_on_arrow); Python or R can retain an existing in-memory calculation when its working set fits.
- Use the [shared-table contract](research-data.md#shared-tables-across-sql-python-r-and-julia) for formats, schema and sample identities, and [entry point and dependencies](reproducible-workflow.md#entry-point-and-dependencies) to declare dependencies and reuse completed stages.
- Load saved R models, Julia serialized fits and named results for subsequent inference or rendering; those operations retain the original estimation.

## Fit results and execution handoff

- Execute the fit, extract named estimates and the requested economic contrast using the package's documented post-estimation methods.
- Use an established contrast implementation such as `marginaleffects` when it supports the fitted model and required covariance.
- Judge fit completion from the values the package returned and its termination criteria. Follow the [result lifecycle](reproducible-workflow.md#carry-analysis-results-into-tables-figures-and-prose) to save and use those quantities.

- Associate each requested manuscript quantity with the selected native response before building its display.
- Preserve the native coordinate labels, sample or state mapping, effective inference and scenario in the saved result.
- Consult the native output section for the selected engine and check its actual signature through the [version procedure](implementation-engines.md#estimator-engine-and-algorithm-selection).

- For a selected mathematical contract, retain the decisive derivation and equation-defined output under the same adopted specification.
- For a registered runner or external API, retain its actual producing call and response.
- Carry both through the [design handoff](../../econ-design/references/designs.md#deliver-the-selected-result) and the existing saved-result lifecycle.
- Parameter estimates, calibrated inputs, policy functions and welfare aggregates keep their own economic roles in the resulting manuscript.

- Keep frequency, analytic, probability and iterative working weights distinct.
- Compute weighted means or losses with their defined weight total and normalization.
- Retain the fitted row identities, exclusions, column order and encoding needed by post-estimation so post-estimation uses the fitted sample.

## Native regression calls and results

- Call the selected package directly from the existing analysis entry point.
- For example, an adopted level model with unit and year effects and state-clustered inference can use `fit <- fixest::feols(y ~ treatment + x | id + year, data = d, vcov = ~state)` after constructing its specified sample.
- An adopted exponential conditional-mean model can use the corresponding `fepois` call; changing that function changes the model and requires the corresponding design choice.
- Derive requested contrasts from the saved fit, its sample mapping and official post-estimation methods.

| Native result | Extraction into the existing result owner |
| --- | --- |
| PyFixest fitted regression | Extract coefficients by the term names returned by [`tidy`](https://github.com/py-econometrics/pyfixest/blob/2fb86f30a65f4ad9fa70b1e69bc8da6d0bbcd5db/pyfixest/estimation/models/_result_accessor_mixin.py). Save the adopted interval from `confint` with its level and coefficient family. Retain the data and fitted arrays needed by the requested subsequent operation when choosing [`store_data` and `lean`](https://github.com/py-econometrics/pyfixest/blob/2fb86f30a65f4ad9fa70b1e69bc8da6d0bbcd5db/pyfixest/estimation/api/feols.py). |

## Causal selection and execution handoff

- The existing `skills/econ-data/scripts/research_causal.py select` command accepts `--stage entry|contract|compose|review|finalize`.
- Selection attaches `method_selection.stage_knowledge`: the selected method/model's complete current-stage units, exact contracts and true prerequisites from the canonical knowledge reader.
- `entry` and `finalize` defer technical bodies.
- Supply the existing `--task`, `--root` and `--store` to reuse matching task-bound bodies; use `--restore` after actual context loss.
- Selection names the method. The producing call runs the estimate.
- Apply the returned body before adopting the method and continue through the saved execution specification.
- A missing curated binding reports `knowledge_required`. Complete the knowledge retrieval before execution.

- For a complete selection-to-execution handoff, supply the ordinary run fields or an adopted run specification.
- `official_implementation.execution_specification.specification` is the existing causal runner's JSON input, with `missing_fields`, `unbound_inputs` and `adoption_required` beside it.
- Execute that input through the returned command after completing its bindings and required design decision.
- `official_implementation.dependencies` supplies existing registry resource IDs and requirements paths.
- Restore the corresponding family, or record the selected pins through `runtime.packages` and their requirements source through `runtime.files` and stage inputs.
- Use the existing harness's `runtime.requirements` when the complete declared family is installed; its version probe checks every pin in that file.

## Official R calls and inference bindings

- The existing [causal runner](../../econ-design/references/causal-models/r-calls.md#official-r-calls-in-the-same-runner) connects its documented R functions through its `run` command.
- `options.args` carries native scalar/vector arguments; `options.columns` supplies analysis columns as native arguments.
- The runner checks the installed exported function or selected S3 method against `formals`, rejects names absent from the installed implementation, records the actual interface and package version, and saves the official numerical result with a native serialized fit.
- Subsequent `wild_cluster_bootstrap`, `club_sandwich` and `honest_did` operations consume saved results.
- `honest_did` additionally requires `target` and `aggregation_population` and binds the pre and post terms to the saved event times (see its [card](../../econ-design/references/causal-models/did.md#honest_did)).
- `skills/econ-data/scripts/research_dsge.py` selects its model through `model`, which takes `stochastic_rbc`, `hank_one_asset` or `dolo_yaml`; any other or missing value stops with exit code 2 ([DSGE models](../../econ-design/references/dsge-models.md)).
- Preserve the original coefficient, model and sample when adding a requested inference calculation to a saved fit.

- Restore the selected R dependencies and any pinned author-source revisions from [the existing requirements file](../scripts/requirements-causal-r.json).
- Obtain the adopted revisions of `fwildclusterboot` and its `summclust` dependency from GitHub.
- `nonabs_did` additionally uses `DIDmultiplegtDYN` for `DCDH`, `PanelMatch` for `PanelMatch`, and `fect` for `FE`, `IFE` or `MC`.
- `DIDmultiplegtDYN` and `DCDH` require the declared R `polars`, which the existing R companion loads before fitting.
- Its official `LIBR_POLARS_BUILD=false` installation uses the release's checksummed prebuilt Rust library.
- Register the selected engine in the same R runtime as the wrapper.

- `skills/econ-design/scripts/research_design.py select` associates the structured inference contract with the native call: DID cluster columns, `alp`, `cband` and `bstrap` reach both `did::att_gt` and `did::aggte`; the robust IV cluster reaches `ivDiag::AR_test(cl=...)`.
- A simultaneous DID family enables the multiplier bootstrap.
- A request for analytical clustering can retain did 2.5.1's analytical cluster covariance.
- Use `inference.cluster` or `inference.clusters` for column bindings and retain the economic unit in `inference_unit`.
- The returned proposal records changed options and missing bindings, preserving the adopted specification.
- The [pinned did source](https://github.com/cran/did/blob/453a1be859411edc1c8933891940cb3a570d7095/R/att_gt.R) supplies the actual inferential interface.

- The same inference binding supplies explicit cluster columns and confidence levels to the existing fixest and RDD calls.
- `fixest::feols`/`fepois` receive a `vcov` cluster formula with the adopted cluster columns; the runner invokes the official fitted object's `confint(level=...)`.
- `rdrobust::rdrobust` receives `level` in percent and one cluster vector through `options.columns.cluster`; a fuzzy effect requires its receipt vector.
- RDD records the official `N` and `N_h`, retaining input IDs alongside the official object's aggregate sample counts.
- The [fixest interface](https://lrberge.github.io/fixest/reference/feols.html) and [pinned rdrobust source](https://github.com/rdpackages/rdrobust/blob/0e990b829bc123334b5227f1ae7d820faff14726/R/rdrobust/R/rdrobust.R) define these argument and count contracts.

- For cluster inference, retain the declared independent cluster count, treated-cluster count and common shocks, and reconcile them with the fitted sample.
- The selector's inference comparisons connect saved linear-model fits to the existing `fwildclusterboot::boottest` or `clubSandwich::coef_test` operation.
- They preserve the fitted sample, coefficient contrast and null, report the supported model class and leave the adopted inference intact.
- An explicit wild-bootstrap `options.seed` seeds both R and the package's `dqrng` generator.
- CR2/Satterthwaite and a null-imposed wild bootstrap use their own working covariance, leverage, bootstrap weight and assignment conditions.
- Choose the reference distribution from the adopted dependence and inference model and assess its sample requirements.
- Saved group-time ATT and Anderson–Rubin confidence sets retain their estimator-specific inference.

## DID nuisance specifications

- Match nuisance specifications as carefully as the final regression.
- `DRDID::drdid_panel` uses one supplied covariate matrix in both propensity and outcome nuisance models, expects a supplied intercept, and exposes a control-group trimming threshold.
- A requirement for different nuisance covariate sets needs an implementation that supports the chosen score and its inference.
- In a balanced-panel `did::att_gt` comparison, time-varying covariates use the earlier period; the unbalanced-panel/repeated-cross-section path uses period-specific covariates.
- For the total ATT, use covariates measured before treatment and anticipation. In an unbalanced panel, carry observed unit baseline values across rows when the adopted comparison conditions on those values. In repeated cross sections, use available predetermined covariates, such as baseline group attributes attached to each sampled observation. Period-specific values require covariates unaffected by treatment and the adopted conditional identification assumptions (Baker et al. 2026, §§4.1, 4.3).
- Select that path deliberately and use the adopted group-time aggregation.
- Request clustered covariance from the estimator and supply the actual cluster labels for fitted rows.
- Use a documented procedure that carries the independent sampling unit into the chosen score or resampling calculation.

## Staggered DID fits and display

- For `staggered_did`, supply all adopted inference choices to `did::att_gt`, then pass the adopted `aggte` settings.
- The runner retains its historical defaults for existing specifications and forwards explicit `clustervars`, `bstrap`, `biters`, `cband`, `alp`, `base_period`, `anticipation`, panel/unbalanced-panel settings and `weightsname`.
- Aggregation can specify `type`, `balance_e`, event window and its bootstrap settings.
- Save official standard errors and critical values directly.
- The joint analytical covariance of the official influence functions and bootstrap standard errors are separately named.
- Keep the normalized reference in the display as a reference row; save pretreatment diagnostic rows and post-treatment ATT with their distinct roles.
- Each event-time aggregate carries its cohort weights and actual target-sample IDs.

- Use the returned `display.rows` for tables and figures.
- Event-study rows carry `event_time`, estimate, standard error, saved interval endpoints, population count, units and role.
- `display.metadata` carries the aggregation, interval family, level and adopted reference.
- The existing gallery renders these saved values.
- The gallery reuses saved estimates and inference.

| Native result | Extraction into the existing result owner |
| --- | --- |
| `did` group-time and aggregated effects | [`AGGTEobj`](https://github.com/bcallaway11/did/blob/9ead26b9d37c7f2bc202bebc4f5e8220ab7e8c13/R/AGGTEobj.R) carries `overall.att`, `att.egt`, `egt`, standard errors and the critical value for the selected family. Save the [`aggte`](https://github.com/bcallaway11/did/blob/9ead26b9d37c7f2bc202bebc4f5e8220ab7e8c13/R/aggte.R) type, event window, balancing rule and actual aggregation weights with the corresponding quantities. Dynamic, group and calendar summaries each keep their own target definition. |

## Official DoubleML score fitting

- DoubleML selection materializes the official score and the [causal runner's executable specification](../../econ-design/references/causal-models/heterogeneity.md#official-doubleml-fits): IRM uses `ATE` or `ATTE`, PLIV preserves `partialling out` or `IV-type`, and IIVM uses `LATE`.
- `run` constructs the official class with the adopted treatment/instrument roles, nuisance learners, independent-unit folds and supported clustering, then saves official coefficients, SEs, `p_value` and confidence intervals (`ci_low`, `ci_high`) in the common result. These statistics go to the exhibits and the saved result, while the text states estimates and magnitudes.
- Actual folds, score components, nuisance predictions, weight definitions and repeated-split estimates remain attached to their sample IDs.
- The same selector and causal runner execute PLR (`partialling out` or `IV-type`) and two-period panel DID (`observational` or `experimental`).
- Existing `skills/econ-data/scripts/research.py estimate` inputs retain their supported interface and call that same fitting function, carrying their original KFold or StratifiedKFold identities and learner defaults into its explicit sample-splitting input.
- Their saved results also retain the official score components and nuisance predictions.
- The versioned IIVM normalization restriction and official correction are recorded in the causal contract; an unsupported setting is rejected before fitting.

## Julia fixed effects and IV execution

- The causal runner's `fixed_effects_julia` calls [FixedEffectModels.jl 2.2.0 `reg`](https://github.com/FixedEffects/FixedEffectModels.jl/blob/d2ed2c727072af20a79767bc66f4b5a562e2ad98/src/fit.jl) for the adopted linear projection or IV model with declared fixed-effect columns.
- It sets analytic weights, homoskedastic/HC1/cluster covariance, demeaning tolerance, iteration limit and singleton rule, and executes on CPU in Float64.
- The saved result retains the official coefficient names, covariance, intervals, `esample`, convergence and Julia/package versions, plus the serialized fit and data identity.
- Register the project's Julia executable and `Project.toml`/`Manifest.toml` to the existing stage; select this implementation from its required function or observed performance on the adopted calculation.

## Official project scripts

- The [official implementation selector](../../econ-design/scripts/research_design.py) also registers model-specific native programs to the existing [research argv stage](../../../harness/research.md#capture-the-selected-python-r-or-julia-environment).
- Select the adopted Bayesian engine or business design from the corresponding sections in [implementation selection](implementation-engines.md#bayesian-project-implementations).
- Retain each existing project's model program and native package calls in that stage.

- Supply `options.stage` using the [research harness stage contract](../../../harness/research.md#run-an-adopted-pipeline), with the model's named outputs and the canonical data, adopted specification, model program, helpers and native model sources as inputs.
- `runtime.files` tracks the selected lock/project files; Julia tracks Project.toml and Manifest.toml with the actual `--project` prefix.
- External CmdStan/toolchain binaries use the stage's existing `executables` and tracked installation/model files.

- Selection supplies `official_implementation.execution_specification.stage`.
- The selector merges the chosen exact package pins and supported Python/R `runtime.apis` into the supplied stage, retains its scientific inputs/outputs and rejects conflicting selected versions.
- It tracks the selector source owning those pins.
- `status="inputs_required"` lists absent stage bindings; `status="specified"` carries the adopted stage into the existing manifest.
- The installed API probe checks its actual version/signature in the same interpreter that executes the program.
- Install the returned Python `install_requirements` or restore the selected R/Julia project according to `installation`; the actual runtime records its full installed dependency closure.

- The native program converts the canonical table to the selected API's declared model input: Stan/NumPyro/Turing arguments; MMM geo/time/channel arrays; CLV customer summaries; forecast ID/time tables and summing matrix; optimizer variables/constraints; survival duration/event tables; energy components; or graph/agent initial states.
- Preserve observation IDs, temporal ordering, sample/weights, units, parameter roles and scenario definitions through that transformation.
- Use the selected official fit, predictive, diagnostic, reconciliation or solver function directly.

- Save the complete native fit, chain files, predictive samples or network/model artifact among the stage's named outputs.
- Its result summary retains the adopted specification/data identities, actual package/runtime/call/options, coefficient/draw/series/node labels, scientific convergence or solver status, inference/diagnostics and economic units.
- Bayesian actions retain draw-level expected profit/loss and feasible constraints; forecast/inventory actions retain lead-time demand/scenario probabilities and the adopted underage/overage costs; budget/capacity actions retain both the objective and resource restrictions.
- Map tables, figures and prose to these saved quantities through the same result dependencies and renderer used by existing fits.

The selector describes the required native result in `result_contract`; the program's producing call and returned output establish the result. Existing `bayesian_model` PyMC/CausalPy specifications continue through their native causal-runner interface with `model_file`, `builder`, sampling and posterior output.

## Cost-benefit accounts

Run `python3 skills/econ-data/scripts/research_welfare.py run SPEC.json`. Set `method` to `cost_benefit` and give the CSV path in `data` and the result JSON path in `output`, relative to the specification. In `columns`, give the CSV header for each of `alternative`, `actor`, `period`, `category`, `value`, `unit`, and `source` or `result_id`. Each row records an increment from the common comparison baseline, valued in the common currency at `options.price_base_year` prices.

- Record `benefit` and `externality` as signed monetary gains, `resource_cost` as expenditure on resources (savings are negative), and `transfer` as receipts less payments. Enter the two sides of transfers in the same year. Record government expenditures less receipts in `fiscal`; these entries form the government budget account.
- In `options`, give the valuation year `base_year` and the list `discount_rates` of objects with `rate` (annual real rate as a decimal fraction), `source` and `page`. Give `fiscal_actors` as the government budget actor names; use an empty list when the decision concerns private budgets.
- For distributional analysis, give `options.distribution_weights` as an object keyed by actor, each with `weight` (nonnegative), `source` and `page`. Give a weight for each actor.

Net benefits are the sum of benefits, externalities and net transfers less resource costs. The sum of the net benefits of actors outside the government budget account gives willingness to pay; divide it by the net fiscal cost to obtain the MVPF (Hendren and Sprung-Keyser 2020, pp. 1212, 1216, 1219–1222). The JSON records the positive-benefit, nonpositive-cost case as `"infinity"`; for nonpositive willingness to pay and nonpositive cost it records `null` with status `undefined`. The status for an empty government budget account is `not_applicable`. The ranking uses net benefits or, where supplied, the weighted sum of actors' net benefits; equal values receive equal ranks. The results retain the discount factor and present value of each ledger row, the accounts by alternative and actor, and the range of ranks and net benefits over the discount rates.

Establish whether the reform is marginal, the transfer is cash, recipients optimize privately and the effects are confined to recipients; in this benchmark the willingness to pay equals the mechanical cost, and for the other cases use the corresponding valuations below (Finkelstein and Hendren 2020, pp. 148, 152–156).

For a one-dollar increase in cash benefits, count existing recipients to obtain mechanical cost M and value their additional cash dollar for dollar; at an interior participation margin the entrants' private cost equals their benefit, so their first-order welfare effect is zero. Record the additional net fiscal cost due to behavior F and calculate FE=F/M and MVPF=1/(1+FE) for positive net cost (Finkelstein and Hendren 2020, pp. 148–150).

For a finite increase in benefits, calculate the area under the recipient-count curve between the initial and final benefit levels, valuing the first and last dollars at their respective marginal values. Under a linear response use the rectangle for existing recipients and half the rectangle formed by the increase in enrollment and benefit amount for new recipients; estimate the demand curve or solve a model of behavior for other response functions (Finkelstein and Hendren 2020, pp. 152–153, 162).

For recipients making private decision errors, use the specified welfare utility function or elicit valuations in an experiment that removes the decision bias, and value the changes in marginal recipients' welfare (Finkelstein and Hendren 2020, p. 153).

For a marginal in-kind transfer estimate W, the willingness to pay of existing recipients per dollar of mechanical expenditure, and calculate W/(1+FE) under private optimization and effects confined to recipients. Estimate demand from market or randomized prices, or value nonmarket benefits using hedonic wages or prices, calibrated utility, stated willingness to pay, or monetary valuations of earnings and health outcomes (Finkelstein and Hendren 2020, pp. 153–155).

Calculate each expenditure and financing policy's own MVPF, for the identified tax change or reduction in other expenditure as well; match the net fiscal cost of the increase to the revenue raised. For the same beneficiary group and positive net costs, shift one net budget dollar from the lower to the higher MVPF (Finkelstein and Hendren 2020, pp. 151–152, 156–157).

Record signed benefits for households, firms and every other affected group; with total benefit B_j for policy j, calculate the social weight as the sum of group benefits times their social weights divided by B_j. Compare weighted MVPFs for the budget-neutral reform or use a tax-schedule change affecting the same income group as a benchmark (Finkelstein and Hendren 2020, pp. 152, 157–158, 163).

For tariff reforms define the population valued, estimate pass-through and import demand responses, and calculate its willingness to pay and net government tariff receipts for the same policy change. For large reforms calculate the area under the demand curve or solve a trade model with substitution and terms-of-trade effects (Finkelstein and Hendren 2020, pp. 161–163).

For a marginal procurement subsidy per enrollee, sum consumer and provider benefits among existing participants and calculate the fiscal externality from the public cost difference for entrants switching from other publicly financed options; retain the allocation of benefits across actors (Finkelstein and Hendren 2020, pp. 163–164).
