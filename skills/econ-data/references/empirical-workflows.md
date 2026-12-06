# Empirical workflows and decision records

## Store-month walkthrough

Measure transactions at stores A and B by month. Calculate conversion per visit, sales in January 2020 yen and real sales in the previous calendar month.

```sh
pixi run --locked python harness/research.py --root . --profile store-month skills/econ-data/templates/research-project.json
```

`store-assemble` hashes the received store-month and price data with SHA-256 and publishes the adopted `specifications/assemble.json`, analysis table and `data-record.json`. Use store × calendar month as the unique key and join prices many-to-one by month. Record original and real sales in the dictionary. For real sales, document the numerator, deflator, price base, availability and reason for using it. Store A's April record has a missing prior month and store B's February sales are zero yen.

`store-describe` verifies the assembly record's hash and uses its row IDs and dictionary units to save Table 1 and the conversion ECDF. The numerical engine computes type 7 quartiles. For survey variance estimates or R outputs, use the corresponding environment and `engine: "r"`. Aggregate the same table to calendar month and publish the numerator, denominator and store mean. Retrieve the concrete output paths from the runner's `outputs`. [Input specification code](../templates/intake/store_month.py) [Command specification](research-data.md#saved-descriptive-results)

| Calendar month | Conversions | Visits | Stores | Store-weighted rate | Visit-weighted rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2020-01 | 19 | 100 | 2 | 15.0% | 19.0% |
| 2020-02 | 4 | 100 | 2 | 8.0% | 4.0% |
| 2020-04 | 2 | 20 | 1 | 10.0% | 10.0% |

Weight visits equally to estimate conversion per visit. Weight stores equally to compare the representative store. For a same-store time series, recompute numerators and denominators for stores observed throughout the comparison months.

## Workflows by question

### Housing transaction prices and floor area

Use transactions as the main table and keep separate intake tables for properties and listings. In the synthetic example, property A has 60 m² and two sales at JPY 24 million and JPY 30 million. Property B has 90 m² and one sale at JPY 36 million. Use transaction ID as the key and property ID to attach addresses and boundary vintages. Count all three transactions. Equal transaction weights yield JPY 433,300 per m², while total value divided by total area yields JPY 428,600 per m². Use JPY 433,300 for the price per m² of a typical transaction.

Save the price distribution and a scatter plot of area and price. Use log–log for proportional differences among positive values, levels for yen differences and splines over common support for curvature. When area clusters at 60 and 90 m², save counts and means for those two groups. Keep region codes, boundary vintages and district denominators for maps. Split on property ID to predict sales of new properties and keep repeat sales of a property in the same split. [Joins and dictionaries](empirical-preparation.md#types-keys-and-joins) [Functional form and plots](empirical-analysis.md#bk-11-and-msu-s15-scatter-plots-bins-and-local-regression)

### Minimum wages and employment

Use municipality-month employment as the outcome and the effective month as the treatment date. The municipality is the assignment and clustering unit. Count employees at their workplace. Use a separate specification with a matched boundary vintage and population denominator for employment per resident. Record statutory wages, announcement and effective months, and the exposure share in each region × month. Use pretreatment industry composition as a control when it accounts for a common source of adoption and employment changes. Count changes through entry and working hours in the total effect.

In the example, employment rises from 100 to 102 per municipality in the adoption group and from 100 to 101 in the control group. The four-cell difference from the preceding to the effective month is +1 employee. Use municipalities observed in both months. For staggered adoption, record the cohort, base month and eligible controls for each comparison month before estimating. Use the announcement date as the treatment date when responses begin with the announcement. Save cohorts, comparisons, weights and covariance for average effects and event plots. The synthetic district-month training example computes the same four-cell contrast and a series for the cohort adopting in month 5. To predict employment one month ahead, use the latest published employment observation and select on next-month loss. [District panel design](empirical-study.md#causal-targets-and-comparison-groups)

### Next-period demand and order quantities

When stores order at month-end, predict units sold in the next calendar month. Use inventory and stockout records to determine how sales measure demand. Record release months for orders, prices and inventories, known promotions and seasonality. Construct calendar lags and rolling windows from vintages available at the forecast origin. Split by month to predict for existing stores and reserve the final period for evaluation. Fit median imputation or level regrouping within each training period.

The synthetic ordering example charges JPY 2 per unit short and JPY 1 per unit over. With realized demand of 10, an order of 8 based on the same month last year costs JPY 4. A linear model's order of 11 costs JPY 1. Select using costs across common time-series folds. Save predictions and losses in the fixed evaluation period by store, realized demand band and forecast horizon. Send input revisions through the same DAG. Use published sales vintages for training and evaluation. [Release-date forecasts](empirical-analysis.md#bk-32-forecasts-at-the-release-date) [Train preprocessing within folds](empirical-study.md#prediction-targets-and-splits)

## Where to record research decisions

| Decision field | Where ERS stores it | Store-month example |
| --- | --- | --- |
| Purpose, question, population and observation unit | Assembly specification's `question`, `population` and `observation_unit` | Describe received store-months for A and B in January–April 2020 |
| Outcome concept, measure, unit and transformation | `definitions` and `transformations` | Real sales in January 2020 yen, nominal sales × 100 ÷ CPI |
| Main variable roles, timing, functional form and comparison | `role`, `timing`, `measurement` and `rationale` in `definitions`, and the adopted model | Real sales in levels, yen difference from the previous month |
| Control selection and measurement timing | `identification`, `variable_design` and selected estimation columns | Store-month accounting identity. For a policy comparison, measure industry composition before treatment. |
| Missingness, eligibility and common sample | Assembly and estimation `sample`, and saved row IDs | Five received rows, with missing prior months carried into lags. Use stores observed in all comparison months for same-store changes. |
| Verification unit, population and measure | Split, identification and inference contracts and decision records | One visit, conversions per visit, monthly numerators and denominators |
| Tables, figures and interpretation | Saved results and references from the Gallery or manuscript | Monthly table, store-month ECDF, January visit-weighted conversion of 19.0% |
| Rationale, switching condition and sources | `choice`, `reason`, `switch_condition` and `references` in `task_context.adopted_decisions` | Equal visit weights. Switch to equal store weights for the representative store. |
| Pending decision and its effect on the conclusion | `project_open_decision` text and related decision ID | Determine which stores count as continuing from the evidence on closure months. |

Refer to adopted specifications by version. For each candidate functional form, record why it was accepted or rejected and link to the saved comparison sample. Pass a new decision to `harness/state.py add --task-context FILE` using the [completed store-month JSON](../templates/intake/store-month-decisions.json). [State contract](../../../harness/state.md)

## Resume from the first changed step

| Change | Step to resume | Saved objects to reuse |
| --- | --- | --- |
| Price release vintage or district crosswalk | Affected intake or join | Branches independent of the changed input |
| Target months, logs, denominator or deflation | Population selection or variable construction | Original tables and variables using the same definition |
| Covariates, functional form, folds or interval method | Training or inference that consumes the change | Typed analysis table, fixed splits and reusable estimates and covariance |
| Bin edges | Aggregate the plotted values | Results from the same sample and model |
| Colors, title or dimensions | Draw the plot | Saved coordinates and values |

`inputs` lists consumed files and `depends` lists upstream output names. Fix learned bases, preprocessing, splits and random seeds in the model's inputs and outputs. Start with the corresponding generation when the processed table or plot coordinates are already available. [DAG and generations](reproducible-workflow.md#entry-point-and-dependencies)
