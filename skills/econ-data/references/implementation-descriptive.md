# Descriptive quantities and inference

Use for descriptive statistics: choosing the population, unit, weights and summary from the question, and reporting denominators.

## Choose descriptive statistics from the question

For an executable comparison of visit-weighted and store-weighted conversion, use the [store-month result](empirical-workflows.md#store-month-walkthrough).

- Start with the population and period the question concerns, the unit receiving equal or weighted representation, and the quantity to summarize.
- Reuse adopted definitions; a missing choice that changes the economic object is BLOCK and goes to the user ([data preparation P0](data-preparation.md#p0-mandatory-rules)).
- Save the selected summaries with their sample definition, units, grouping keys and denominators for downstream tables and plots.

- **What is observed?** On the eligible population, count usable observations, observed zeros, missing values and suppressed values separately; retain censoring information where present. Count zeros among observed values. Save variable-specific usable counts for available-case summaries and display them where differences in support affect the comparison. Keep observed outcomes in available-case summaries when an unrelated regressor is missing. For a model-sample description, use the actual fitted sample, applying the estimator's omissions. Declare a shared denominator and reconcile it with the rows retained by the library.
- **Whose typical experience?** A record-level mean in a panel weights entities with more usable periods more heavily. For the average entity's period-average outcome, first form each entity's average over the defined period support, then average entities with the adopted entity weights. For the average period's population outcome, aggregate within period first. State how missing periods enter the calculation. Equal entity weights and an unbalanced record mean both use the remaining observations. Report the number of records, entities and periods wherever each matters.
- **How much, how often, or how large on average?** Use a sum for the amount across the observed eligible units and report that coverage with the subtotal. Use total events divided by corresponding total exposure for an exposure rate, with the eligible numerator and denominator formed on the same support. Use an arithmetic mean for an equally represented analysis unit, or `sum(w*y) / sum(w)` on the same usable value–weight pairs for the adopted weighted mean. Establish whether weights represent frequency, population expansion, exposure or another adopted role; use the expansion weights for an expanded population total and normalize weights for a mean. Account for missing or unusable weights and require a defined, nonzero denominator.
- **Where is the distribution concentrated?** Use a median or selected quantiles for a typical rank or tail question; use a mean when the question concerns expected amounts or additive totals. Select spread or tail summaries when the question concerns spread or tails. Record quantile probabilities, interpolation or order-statistic convention, and any weighting convention; match these across engines. Compute the pooled median over the pooled observations. Retain genuine extremes and use the adopted statistic even when it varies substantially.
- **Which group supplies the denominator?** For within-group rates or shares, divide by that group's eligible exposure or count; for a group's share of the population total, divide by the corresponding across-group total. Identify missing group labels and groups with zero usable values. A zero event count at positive exposure gives a zero rate. An empty group or zero exposure gives an undefined rate. Keep counts, denominators and group definitions alongside comparisons so composition changes remain visible.
- **Which measure of dispersion?** Standard deviation uses variation among the defined units, the chosen variance divisor and the weight convention. Calculate each requested statistic using its adopted sampling, clustering or survey design. A descriptive-dispersion request uses the selected descriptive measure.
- **Conditioning population.** Label a summary among participants, employed people, positive outcomes or another selected group with that condition. To describe the whole target population, use its unconditional observations or combine conditional quantities with the relevant group shares under the adopted definition. Compute adjusted predictions at fixed covariates or average predictions over the stated covariate distribution according to the adopted target. Compute the raw observed mean from observations. Keep the conditioning set or averaging population with the saved result.
For arguments, weights and saved quantities, use [the descriptive results specification](research-data.md#saved-descriptive-results).

- Request a balance comparison explicitly. Use `welch` for independent unweighted groups or integer frequency weights, and `estimatr` for an unweighted design with the adopted clusters or blocks. Use `survey` for probability weights and `analytic_wls` for inverse-variance weights. Use `"method": "none"` for descriptive contrasts and population-expansion summaries.
- The treated-minus-control SMD divides the unadjusted mean difference by `sqrt((treated_variance + control_variance) / 2)` with `"denominator": "pooled_sd"`, or by the control SD with `"denominator": "control_sd"`. A zero or missing scale produces a null SMD.

### Example: choose available cases and the represented unit

- Fictional operation trace: five eligible shop–month records cover shops A–D in a two-month window.
- A has observed sales `0` and `18`; B has one observed value `6`; C has one missing value; D has one suppressed value.
- Sales use the same toy currency and price base.
- A's second record has a missing regressor; the other four records have that regressor observed.
- Unrecorded shop–months are missing observations. Observed zeros come from recorded shop–months.
- The stipulated descriptive question uses available observed sales; the stipulated model uses complete cases on sales and the regressor.

- The eligible records number `5`: sales are observed on `3`, missing on `1` and suppressed on `1`; the observed-zero count is `1` within the `3`.
- The observed subtotal is `0 + 18 + 6 = 24`, and the record-weighted mean is `24 / 3 = 8`.
- Sorted observed values are `0, 6, 18`, so the middle-observation median is `6`.
- For an equally weighted average of the two shops' available-period means, A contributes `(0 + 18) / 2 = 9` and B contributes `6 / 1 = 6`, giving `(9 + 6) / 2 = 7.5`; the figure averages shop-specific means over their own observed periods.
- The model sample retains A's first record and B's record, so its descriptive mean is `(0 + 6) / 2 = 3`.
- These results answer different questions; none turns the observed subtotal into sales for all four shops.
