# Structural models, estimation and decisions for equity valuation

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-data/references/equity-models.md SECTION` (its number or title).

- Model scope
- 1. Define the valuation target, units and identification
- 2. Differentiated demand and price competition
- 3. Homogeneous goods, capacity and supply curves
- 4. Identify costs from productivity and markups
- 5. Entry, investment and duration of competitive advantage
- 6. Customer switching, search and acquisition investment
- 7. Vertical contracts and platforms
- 8. Derive sustainable FCF from quantities
- 9. Cash, financing constraints, interest rates and valuation methods
- 10. Reverse DCF and optimal investor choice
- 11. Translate investor disclosures and news into economic inputs
- 12. Sequence of calculations
<!-- END GENERATED CONTENTS -->

Use for the valuation models behind `equity`: demand and competition, cash-flow dynamics, discount rates, reverse valuation and after-tax decisions.

Contents:

- [Model scope](#model-scope)
- [1. Define the valuation target, units and identification](#1-define-the-valuation-target-units-and-identification)
- [2. Differentiated demand and price competition](#2-differentiated-demand-and-price-competition)
- [3. Homogeneous goods, capacity and supply curves](#3-homogeneous-goods-capacity-and-supply-curves)
- [4. Identify costs from productivity and markups](#4-identify-costs-from-productivity-and-markups)
- [5. Entry, investment and duration of competitive advantage](#5-entry-investment-and-duration-of-competitive-advantage)
- [6. Customer switching, search and acquisition investment](#6-customer-switching-search-and-acquisition-investment)
- [7. Vertical contracts and platforms](#7-vertical-contracts-and-platforms)
- [8. Derive sustainable FCF from quantities](#8-derive-sustainable-fcf-from-quantities)
- [9. Cash, financing constraints, interest rates and valuation methods](#9-cash-financing-constraints-interest-rates-and-valuation-methods)
- [10. Reverse DCF and optimal investor choice](#10-reverse-dcf-and-optimal-investor-choice)
- [11. Translate investor disclosures and news into economic inputs](#11-translate-investor-disclosures-and-news-into-economic-inputs)
- [12. Sequence of calculations](#12-sequence-of-calculations)

## Model scope

- Use this technical reference to derive the firm's monetary profit, required reinvestment, equity value and investor decisions from optimization by actors choosing prices, quantities, investment and contracts.
- Start from [equity.md](equity.md).
- Use the equations, observation requirements and numerical procedures below. For routine company analysis, add primary data for the firm and its markets.
- The bibliography gives the sources of the theory and identification results.

## 1. Define the valuation target, units and identification

- Define the markets that affect firm value by product, geography, customer, transaction stage and period.
- Identify foreign suppliers, imports, internal production, deferred purchases and other alternatives available to the same customers.
- Draw market boundaries from customer substitution.
- Use foreign prices, quality, capacity, R&D and procurement terms in the relevant demand, cost and entry conditions.

- Consumers maximize expected utility within budgets, product availability, contracts and search time.
- Firms choose prices, production, quality, investment, entry and financing as best responses to competitors' policies.
- When managers receive private benefits, solve investments under their objective and calculate equity value from monetary cash flows received by shareholders.
- Compare the after-tax, net-of-cost proceeds of buying, holding and selling at common dates, currency, risk and budget.

| Object | Observations and timing | Conversion into monetary values |
| --- | --- | --- |
| Product market | Products, transaction prices, quantities, potential customers, rivals, ownership, quality, taxes, region and period | Express prices per input quantity unit. Match buyer prices after discounts and ancillary charges to the firm's receipts after taxes and distribution deductions. |
| Firm or business | Consolidation scope, segments, sales, costs, capacity, working capital, taxes, investment, financial assets and liabilities | Aggregate product profits to business and firm levels and eliminate intragroup transactions. Use consolidated profit for consolidated activities and the profit share for equity interests. |
| State and action | Demand, capacity, customers and cash known before the decision, followed by prices, investment, contracts and next states | Date orders, payments, start of operations, sales and collection separately. Add capacity when equipment is ready. |
| Accounting period | Opening and closing balances, period flows, fiscal periods, filing and release times and revised versions | Separate cumulative and standalone quarters, and stocks from flows. Use vintages available at the valuation time. |
| Currency and equity | Operating currencies, transaction exchange rates, nominal or real basis, amount scale, share scale and dilution | Align future cash flow and discount rates in currency and price basis. Keep share price and distributions as currency per share. |
- `price_unit` scales prices, `amount_unit` scales financial amounts and `share_unit` scales share counts.
- `quantity_unit` names the physical unit. Provide conversion multipliers in the conversion inputs.
- When quantities are in thousands of tons, express prices, capacity and cost curves on that quantity basis.
- To derive annual FCFF from monthly market gross profit, aggregate each market in the 12-month period once.
- Calculate each month's gross profit separately when seasonality, contract revisions or capacity utilization vary, then sum the 12 months.

- For every fitted coefficient, save `name`, `role`, `moments`, `variation`, `exclusion` and `source` in `identification.parameters`.
- Record moment columns, the institutional changes and dates that changed prices or conduct, the demand shocks the instruments must be independent of and the monetary scale of coefficients.
- Label each result as observed, estimated here, externally estimated or specified.
- When additional variation becomes available, add heterogeneous tastes, dynamics, contracts or financing constraints and recompute the same decision.
- Determine precision from identification, the data and the calculation.
- [1–4]

- Choose candidate models that represent the relevant behavior and counterfactual and identify their coefficients.
- Document the choice in `selection_priority` and `selection_reason`.
- Establish exclusions and global identification as well as sample size and matrix rank.
- For set-identified coefficients, construct a joint admissible set and bound values and decisions over it.
- Optimize profit over the joint admissible set to obtain its bounds.

## 2. Differentiated demand and price competition

Demand, instruments, share inversion, nested and random-coefficient choice, micro moments, the PyBLP estimation sequence, ownership-matrix price conditions, recovered markups and the identification of conduct from costs follow [market-models.md](../../econ-design/references/market-models.md#differentiated-demand-and-supply) and knowledge units DEMAND-02 and DEMAND-03. Valuation adds the conversions below. [1]

### Choices observed among buyers

When supplier choices are observed for all buyers or travelers, estimate conditional demand at fixed total purchases \(M_m\). Select reference product \(r\).

\[
\log(s_{jm}/s_{rm})=(x_{jm}-x_{rm})'\beta
 -\alpha(p_{jm}-p_{rm})+(\xi_{jm}-\xi_{rm})
\]

- Estimate the equation by IV.
- Reference products also have endogenous prices and demand shocks. Apply the exclusion restriction to the differenced shock \(\xi_j-\xi_r\).
- This model allocates a fixed total among suppliers.
- To estimate responses in total demand, model participation using market size and observed choices such as canceling or adding trips, postponing purchases or switching transport modes.

- For `model: conditional_logit` in `fit`, give nonreference `products` the price and `reference_price`. Use `I(prices-reference_price)` in the linear formula.
- In `reference_products`, save one row per market with `market_ids, product_ids, firm_ids, prices, shares, market_size`.
- Shares across all products sum to 1.
- Solve price best responses simultaneously for every owner. Solve the reference product's firm in the same system.
- Order cost, utility and ownership arrays in `counterfactual` with all inside rows followed by all reference rows.
- Carry `market_scope: fixed_total_choice_among_all_observed_products` into valuation and decisions. Forecast firm-wide growth from a separate total-demand estimate.

### Gross profit and cost diagnostics

- The conduct model determines the recovered costs.
- Use retail data to estimate retail margins. Calculate manufacturer profit at the manufacturer transaction stage using wholesale prices, logistics, selling costs and contracts.
- For quantity-dependent marginal costs, use \(C(q)=\int_0^q mc(v)\,dv\) for total variable cost.
- Aggregate prices, quantities, variable costs and gross profit from products to firms. Deduct fixed costs, taxes and reinvestment for FCFF.
- [1,5]

- The differentiated-demand CLI's `gross_profit=(price-unit_cost)×quantity` is operating gross profit with product-specific marginal costs fixed in the market-period.
- For quantity-dependent costs, update the estimated cost function at every price iteration and use its integral to derive gross profit for valuation.
- When quantity enters the supply regression, evaluate the integral of marginal cost at counterfactual quantities.

- Conditional logit's `cost_support` reports the count, share, product IDs and minimum of recovered negative marginal costs.
- Review demand coefficients, transaction stage, quantity units, choice sets and conduct, and fit a specification that reproduces observed costs.
- Record the mechanism and magnitude of a subsidy or other source of negative net marginal cost in `negative_cost_interpretation`.
- Apply the baseline cost diagnostics to the markets selected by `io_model`. When valuation supplies `io.products`, inspect unit costs for the selected counterfactual or manual IO input as well.
- Establish a model and data that identify the price coefficient before deriving gross profit for forecasts.

The evidence that changes the decision is price elasticity, actual switching, rival supply, pass-through and demand rotation. Use those observations to estimate an increase in market power. Calculate the after-tax cash flow that accrues to the firm through quantities, quality, costs and price competition.

## 3. Homogeneous goods, capacity and supply curves

In `skills/econ-data/scripts/equity.py fit`, `model: cournot` estimates the inverse demand by 2SLS and solves the capacity-constrained quantity equilibrium described in [market-models.md](../../econ-design/references/market-models.md#differentiated-demand-and-supply) (the shared solver; supply schedules and residual demand are in its auction section). [3,6]

- Solve the one-dimensional total-quantity equation with SciPy's `brentq` and verify every firm's capacity-constrained best response.
- In `observations`, use unique `market_ids` by market-period, `price`, `quantity`, demand `controls` and supply `instruments` that shift output.
- Put column names in `inverse_demand.controls` and `inverse_demand.instruments`.
- For an external estimate, set `quantity` in `inverse_demand.coefficients` to \(-b\).

- In `markets[].firms[]`, provide `firm_ids`, `unit_cost`, `cost_slope` and `capacity`. Put demand shifters in market `controls` and additional demand changes in `demand_shift`.
- Construct \(c_i,d_i,K_i\) from facility and operating data, contract prices, labor, materials and electricity.
- For expansion, closure or import growth, pass the new firm set to `counterfactual.markets`.

Operating gross profit is \(Pq_i-c_iq_i-d_iq_i^2/2\). For a firm at capacity, its current capacity shadow price is

\[
\mu_i^K=P-c_i-(b+d_i)q_i\ge0
\]

This is the marginal effect of one extra unit of capacity on current profit. Value expansion using construction costs, lead time, service life, maintenance, future demand and rival expansion. Value facilities over their useful lives using demand, capacity and costs in each period.

- Pass aggregate monetary gross profits in `market_firms` to `forecasts[].io`.
- With `forecasts[].io_model={spec,outcome,firm_id,market_ids}`, valuation runs the specified fit and calculates annual EBIT for the selected firm and markets.
- This recomputes quantities and prices when news changes costs, capacity or demand.

## 4. Identify costs from productivity and markups

Production-function estimation with a control function, and the markup from output elasticity and input expenditure share, are in [market-models.md](../../econ-design/references/market-models.md#cost-entry-switching-and-vertical-contract-identification). [2]

- To derive costs from physical technology, minimize input costs at each output and capacity state to obtain variable and marginal costs.
- Feed the cost curve into the price or quantity equilibrium for a cost-reduction counterfactual.
- Solve together for the increase in gross profit, lower prices and higher output, and the plant and working capital required by a productivity improvement.
- Choose the action using estimated markups, after-tax cash flows and returns on reinvestment in each state.
- [2]

## 5. Entry, investment and duration of competitive advantage

Observed entry counts bound the fixed cost relative to variable profit ([market-models.md](../../econ-design/references/market-models.md#cost-entry-switching-and-vertical-contract-identification)). Translate firm counts into monetary profit using the monetary scale of demand and costs, observed expenditure and known payoffs. [3]

### Finite-state games

- Record demand, productivity, capacity, quality, customer bases, projects under construction, entry and exit, and relevant cash and debt in state \(s_t\).
- Action \(a_{it}\) is chosen from the firm's feasible options, such as investing, waiting, entering, closing or repricing.
- For investments taking two periods, record two construction stages and allocate payments to ordering, construction and completion.
- Add operating status and startup costs for facilities with shutdown and restart costs.

- Let current monetary payoffs be \(\pi_i(s,a;\theta)\), joint transitions \(F(s'\mid s,a)\) and discount factors \(\beta_i\).
- When price competition follows investment, solve the price and quantity equilibrium in each \((s,a)\) to obtain payoffs.
- Follow the institution's timing for simultaneous investment, sequential entry and contract renewals.
- Derive future market shares from next states under investment and competitors' actions and calculate business value.
- [3,7]

`skills/econ-data/scripts/equity.py dynamic` implements a finite-state Markov game with independent Type I extreme-value private action shocks of mean zero and known scale \(\sigma_i\). Let \(v_i(s,a_i)\) be the choice-specific value averaged over rivals' policies. Then

\[
P_i(a_i\mid s)=
 \frac{\exp(v_i(s,a_i)/\sigma_i)}
 {\sum_b\exp(v_i(s,b)/\sigma_i)}.
\]

For transition \(F_P\), mean payoff \(\bar\pi_i\) and policy entropy \(H(P_i)\) under fixed policies,

\[
V_i=(I-\beta_iF_P)^{-1}

       \{\bar\pi_i+\sigma_iH(P_i)\}.
\]

- Use SciPy to match firms' policy log odds to their best responses.
- Inspect policies, Bellman residuals, `best_response_gain` and initial and solved policy logits.
- With multiple roots, keep the policy, price and value for each, and use consistent equilibrium selection across the baseline and counterfactual.
- Update reachable states and transitions when technology or feasible actions change.

### Observations, estimation and monetary scale

- `firms` and `states` are ID arrays covering potential entrants as well.
- `profiles` contains each state's Cartesian product of firm actions. Each row carries `state`, `actions` and `payoffs` in firm order, and successor probabilities in `transitions`.
- `observations` has `market_id, period, state, actions, next_state`. Estimate transitions from observed joint states and actions.
- For unobserved actions, obtain transitions from technology, construction schedules, regulation or comparable facilities.

- Represent costs and other terms with `parameters: [{name, initial, bounds}]` and `payoff_features: {name: [coefficients_in_firm_order]}`.
- Add coefficient-feature products to baseline payoffs.
- An entry-cost feature is \(-1\) on entry and zero otherwise.
- Pass fixed coefficients as `{name, value}`.
- The nested fixed point (NFXP) solves all firms' equilibrium for every parameter candidate to compute

\[
\widehat\theta=
 \arg\max_\theta\sum_{m,t,i}
 \log P_i(a_{imt}\mid s_{mt};\theta)
\]

In two-step estimation, fit transitions first and then use the action likelihood. Re-estimate both steps within each firm- or market-level resample and recompute values.

- Estimation requires common knowledge of states, the private shock distribution and scale, conditionally independent transitions, known monetary payoffs for the reference action, discount factors and equilibrium selection in observed markets.
- Set exit payoff to zero when sale proceeds, shutdown costs and guarantee obligations imply zero.
- Joint identification of the discount factor and all payoffs requires variation or restrictions in addition to observed actions.
- Use a firm-specific cost shifter that enters its own payoff and affects rivals through its actions to isolate strategic effects.
- [3]

- With `flow_timing: current`, the current payoff is cash flow at valuation and \(\beta_i\) discounts later periods.
- Align timing when preparing end-of-period cash-flow inputs.
- Discount the cash flows generated by the policies at a rate reflecting their risk to calculate equity value.
- When the price of risk varies by state, use physical transitions and state prices separately and solve a separate Bellman equation with state-price-weighted expectations.
- The CLI uses the specified constant discount factor for each firm and the specified transitions.

### Convert choice values into monetary values

Recognize sales, variable expenses, fixed cash costs and operating taxes at the current payoff date. Treat plant and entry expenditure, working capital and closure salvage at their corresponding dates. Use depreciation for taxes and deduct capital expenditure once. Count shared holding-company costs either in operating payoffs or in consolidation adjustments.

`shock_role: monetary_action_payoff` counts private shocks as monetary payoffs. With `choice_only`, the shocks enter the choice equation and monetary payoffs come from the specified cash flows. The monetary value then follows from

\[
V_i^{cash}=(I-\beta_iF_P)^{-1}\bar\pi_i
\]


- In `state_values`, `value` is choice value and `cash_flow_value` is monetary value.
- Pass `game`, `target_firm` and `initial_state` to `value` with `method: dynamic_game`. Use `flow_definition: unlevered_after_tax_cash_flow_excluding_financial_assets` and the same currency and amount scale.
- Adjust the initial state's monetary value for assets, liabilities and other claims using the same rules as for other businesses.
- Use either the dynamic continuation value or the DCF terminal value for one business.
- Use the value of total company distributions as equity value when the model already accounts for cash and debt.

### Bound values and actions with inequalities

Moment inequalities for observed and feasible alternative actions, with the selection-induced error means and equilibrium-set bounds, are in [designs.md](../../econ-design/references/designs.md). [4]

- Minimize squared positive violations and search the jointly admissible parameter set.
- Minimize and maximize firm value or the NPV difference between actions within those constraints.
- Buying is robust when it beats alternatives in all admissible models.
- When ranks change, obtain evidence on the fixed costs, demand or entry probability that determine the boundary.

## 6. Customer switching, search and acquisition investment

Switching as state-dependent demand and its customer-base transition are in [market-models.md](../../econ-design/references/market-models.md#cost-entry-switching-and-vertical-contract-identification); sequential search, reservation utility and search-cost recovery are in the search section of the same file. [5]

- Take the resulting price-dependent demand as firms' pricing input. Recompute equilibrium allowing price to change search order.
- Use observed price information and search order to calculate how lower search costs affect prices, advertising and gross profit.
- Start from shares and add available comparison-site, search-set and switching survey data. Bound value over the admissible range of set-identified search costs.

## 7. Vertical contracts and platforms

Nash-in-Nash bargaining and two-sided participation equilibria are in [market-models.md](../../econ-design/references/market-models.md#cost-entry-switching-and-vertical-contract-identification). [5]

- Update contract sets and disagreement payoffs for changed counterparties, regulations, mergers or supply interruptions. Resolve all contracts.
- Calculate manufacturing, wholesale and retail payoffs by stage and eliminate transfers within the consolidated company.
- Value vertical ownership from changes in prices, quantities, investment and payments to outsiders. Eliminate intracompany profit transfers in consolidation.

Carry persistent installed bases, contracts and network investment into next-period states in a dynamic game. Compute FCF through changes in participation, trade, prices, acquisition investment and maintenance costs.

## 8. Derive sustainable FCF from quantities

Link segment production and sales to the accounts using the same identities.

\[
\begin{aligned}
R_t&=\sum_j p_{jt}q_{jt},\\
GP_t&=R_t-\sum_jC_j(q_{jt}),\\
EBIT_t&=GP_t-F_t^{cash}-DA_t,\\
NOPAT_t&=EBIT_t-T_t^{operating},\\
FCFF_t&=NOPAT_t+DA_t-I_t^{maintenance}-I_t^{growth}

                    -\Delta NWC_t.
\end{aligned}
\]

- In `forecasts[].segments[]`, give each business `name`, `sources`, `quantity_unit`, `price_unit`, `price` and `unit_variable_cost`, plus `cost_slope` where applicable.
- Use `quantity` or calculate it from `capacity × utilization`.
- Record fixed cash costs, depreciation, capital spending and working-capital changes by business. Record common costs in the corresponding `corporate_*` fields.
- The calculator converts the price and variable-cost currency scale to the financial amount scale.
- Supply fixed costs, depreciation, capital expenditure and working capital in the financial amount scale.

- For businesses disclosing the split, pass both `maintenance_capex` and `growth_capex`. For disclosures giving an aggregate, pass `capex`.
- Likewise use both `corporate_maintenance_capex` and `corporate_growth_capex`, or use the total `corporate_capex`.
- When reporting both corporate total and components, reconcile them to the same amount and count it once.
- When the split is missing for some businesses, sum capital spending across all businesses and corporate activities and return `capex_split: not_fully_identified`.
- Use detailed disclosures about replacements and capacity expansion to separate maintenance and growth.

Avoid counting the same sales in IO and physical segments. Where gross profit comes from IO or segment data, deduct fixed costs and depreciation and use the resulting structural estimate as that year's forecast EBIT.

### Maintenance, growth and working capital

- Build maintenance expenditure from replacement schedules that preserve capacity, safety and quality, equipment age, repairs and replacement costs.
- Compare accounting depreciation with actual replacement cycles and use those cycles to calculate replacement expenditure.
- For growth investment, count equipment, pre-opening costs, development, customer acquisition, quality or new locations that generate future profits.
- Record the lag between expenditure and profit.
- [7,8]

Operating working capital equals receivables, inventories and other operating assets less operating payables. Account for cash and financial liabilities separately. For example,

\[
AR_t=R_t\,DSO_t/D_t,\quad
Inventory_t=COGS_t\,DIO_t/D_t,\quad
AP_t=Purchases_t\,DPO_t/D_t
\]

forecast balances with these equations and put the change from the previous period into cash flow.
- \(D_t\) is the number of days in the period. \(Purchases_t\) is purchases, equal to cost of goods sold plus the change in inventory.
- Align prepayments and contract liabilities with actual billing and fulfillment dates.
- Collection delays, purchase terms and safety stocks during disruptions affect demand, costs and financing needs.

- Use `cash_taxes` to reflect loss carryforwards, deductions, tax rates and payment timing.
- Enter tax effects beyond default \(\max(EBIT,0)\tau\) as the usable tax amounts and dates.
- In APV, recognize interest tax shields once and calculate operating taxes on an unlevered basis.
- When capitalizing R&D, add current spending back to EBIT and deduct economic amortization. Update invested capital, depreciation and investment correspondingly.
- Treat presentation capitalization as a reclassification that preserves monetary FCF.

- When disclosed capital expenditure contains capitalized cash interest, move the cash portion from operating investment to financing cash flow.
- Record accrued capitalized interest and the current cash payment separately. Use payment records to identify cash interest. When missing, state the reclassification amount used and its sensitivity.
- Reconcile investment components and interest payment periods, counting each once.

### Return on capital and economic profit

Define the measures using operating invested capital \(K\) as follows.

\[
K_t=K_{t-1}+I_t^{maintenance}+I_t^{growth}-DA_t+\Delta NWC_t,
\quad
ROIC_t=NOPAT_t/K_{t-1},
\quad
EP_t=NOPAT_t-r_tK_{t-1}.
\]

- When comparing with external measures using average capital, state each denominator.
- The calculator rolls forward from `invested_capital_begin` and reports ROIC and economic profit.
- Set `incremental_roic_lag` for a diagnostic dividing incremental profit by net reinvestment that many years earlier.
- Cycles, prices, acquisitions and exchange rates also change profits. Identify the causal effect of investment with a design that addresses them.
- Estimate incremental investment returns by comparing equilibria under adoption and rejection of the investment under common demand, costs and competition.

With the same capital definition, cash flow and discount rate,

\[
V_0^{op}=K_0+\sum_{t=1}^{T}
 \frac{EP_t}{\prod_{\ell=1}^{t}(1+r_\ell)}
 +\frac{TV_T-K_T}{\prod_{\ell=1}^{T}(1+r_\ell)}.
\]

Use the identity to check that DCF value equals existing capital plus future excess profits. Quantify whether sales growth generates enough profit to cover reinvestment and whether demand, technology, contracts or entry deterrence sustain excess profits.

### Terminal value and the end of competitive advantage

Under ordinary perpetual growth,

\[
FCFF_{T+1}=NOPAT_{T+1}
 \left(1-\frac{g}{ROIC^{incremental}}\right),
\qquad
TV_T=\frac{FCFF_{T+1}}{r-g}.
\]

`terminal.roic` is the return on reinvestment. Derive average return on installed capital from profit and capital at the terminal date. Use market maturity, rival expansion, patent or contract expiration and substitute technologies to forecast terminal profits and capital. [8]

- When excess profit ends for existing and new capital, set \(NOPAT_{T+1}=rK_T\) and reinvestment \(=gK_T\), yielding \(TV_T=K_T\).
- Use `terminal.competitive: true` for this case.
- It requires \(g<r\) and positive end-of-period operating capital.
- Use one value for each profit or cash flow, either calculated or supplied as NOPAT or FCFF.

- `competitive_advantage: {years, forecast}` repeats the specified annual row for an integer number of years after the explicit forecast and then calculates terminal value.
- Roll invested capital forward using each year's net reinvestment.
- The input gives the duration of the specified profit and investment plan.
- Estimate the actual life of the advantage from entry, technology, contracts, customers and capacity.
- When solving backward for its duration, report the required years of the repeated plan and the life estimated from behavior and markets separately.

Measure remaining finite resources, equipment or rights and their depletion or deterioration. Choose renewal or closure dates. Value finite-period cash flows with asset liquidation and working-capital recovery according to the operating rights or equipment life.

## 9. Cash, financing constraints, interest rates and valuation methods

### Joint planning for cash and investment opportunities

Given available cash \(w\), investment \(I\), present value of future returns \(f(I)\), external financing \(e=\max(I-w,0)\) and financing cost \(C(e)\), solve

\[
\max_{I\ge0}\ f(I)+w-I-C(e).
\]

- At an interior solution with positive external financing, \(f'(I)=1+C'(e)\).
- Value extra cash through lower financing costs and newly feasible investments.
- Use cash, capacity, debt and investment opportunities as states in dynamic models. Choose funding, distributions, investment and closure jointly.
- To rank financing constraints, use identifying supply-of-funds variation alongside the investment-cash relationship.
- [7]

- Relate required cash to payroll and purchases, fluctuations in working capital, collateral, regulation and contractual restrictions.
- Treat required cash as operating capital and add distributable excess cash when calculating equity value.
- Add surplus cash at the valuation date to operating value at that date. Place future growth investment in forecast FCFF and financing cash flows at the dates it occurs. For a valuation immediately after a date-zero investment, use the post-investment balance and start future FCFF after that outlay.
- Calculate total firm NPV and existing shareholder NPV separately when investment transfers value to creditors.

### Economic channels of interest rates

| Channel | Input changes | Results to recompute |
| --- | --- | --- |
| Customer borrowing and purchase deferral | Loan payments, disposable income, durable holdings and capital demand | Demand, substitution, prices, quantities and order timing |
| Input, procurement and inventory financing | Supplier terms, inventory carrying costs and supplier financing constraints | Cost curves, working-capital needs and capacity |
| Firm borrowing and refinancing | Maturities, fixed and floating rates, covenants, taxes and funding costs | Feasible investment, after-tax interest and shareholder distributions |
| Competitors and potential entrants | Investment profitability, refinancing and entry or exit costs | Rival capacity, contracts, equilibrium and profit persistence |
| Financial assets | Balances, maturities, reinvestment yields and price sensitivity | Financial income, asset value, operating value and equity value |
| Discounting | Currency, horizon, operating risk and debt policy | Present values of operating cash flow, tax shields and shareholder cash flow |
Map all channels to the same rate change. Changing the discount rate with the operating forecast fixed measures the discounting effect. For the total effect, recompute customer, supplier and rival responses. Use realized interest rates for past payments and current financing terms for refinancing costs. [6–8]

### FCFF, APV and equity value

Calculate nonfinancial company equity value as

\[
E=V^{op}+(Cash-Cash^{operating})+A^{nonop}
 -Debt-Lease-PensionDeficit-Minority-OtherClaims.
\]

- Assign financial asset interest and dividends to the financial accounts and add the assets in the equity calculation.
- Deduct lease debt once when recorded in the liability fields.
- Align noncontrolling interest deductions with the business value's consolidation scope.
- Divide \(E\) by diluted shares for fair value per share.
- Reflect value transfers, cash and share count in a common forecast for share-based compensation, conversions, options, buybacks and issues.

- Apply consistent lease accounting to operating cash flow and equity value.
- When future rent reduces operating profit and FCFF, the rent deductions in enterprise value already account for the corresponding lease obligation.
- When lease debt is deducted as a financial liability, reclassify rent and reconcile right-of-use assets, economic depreciation, reinvestment, taxes, interest and principal.
- Check for overlap between debt entries and rent already capitalized in operating value.

For a constant target debt policy with usable tax deductions, discount FCFF at the corresponding WACC. When debt varies with time, use

\[
V^{APV}=PV(FCFF;r_U)
 +PV(TaxShield;r_{TS})-PV(FinancingCost;r_{FC})
\]

Add the present value of expected financial-distress and financing-induced agency costs in FinancingCost to the extent that they are outside forecast operating cash flows; reflect changes in these costs and tax shields when debt policy changes.


- For `method: apv`, align `financing` with operating forecast years. Pass `interest_expense`, `tax_rate` or explicit `tax_shield`, `financing_cost` and row `discount_rate`.
- Use `unlevered_cost_of_capital` and applicable `unlevered_discount_rate` for operating discount rates.
- A financing row discounts tax shields and funding costs at the same specified rate. For distinct risk profiles, calculate each present value at its own rate before adding them.

- Specify the years when shields are usable, deductibility conditions, future debt and funding costs.
- For continuing shields, give `financing_terminal` the post-forecast year's shield, growth and discount rate. For debt that ends, pass `{value: 0}`.
- Count interest tax benefits once, either as an APV shield or through after-tax debt cost in WACC.
- Derive the cost of capital from current rates, business, currency, country, horizon and comparable business risk.
- [8]

### Financial firms, asset businesses and multisegment firms

- Bank deposits and borrowings are operating inputs.
- Model deposit demand \(D(r_D)\), loan demand \(L(r_L)\), repayment and credit loss, deposit outflows, liquidity and required equity jointly.
- Match expected credit losses, recoveries and interest income to loan cohorts. Solve best responses for deposit rates, loan rates and asset mix.
- For insurers, use policy cash flows, claims and lapse, invested assets, reserves and required capital.
- Account for operating liabilities as operating funding within the business value.
- [6]

Residual-income valuation uses beginning book equity \(B_{t-1}\), comprehensive income \(CI_t\) and net distributions \(D_t\).

\[
B_t=B_{t-1}+CI_t-D_t,\qquad
RI_t=CI_t-r^E_tB_{t-1},\qquad
E_0=B_0+PV(RI)+\text{terminal adjustment}
\]


- Account for valuation or currency translation adjustments charged directly to equity in the clean-surplus relation.
- Feasible distributions equal profit less growth in required capital, within the limits imposed by regulation, contracts and liquidity.
- Use feasible distributions in the dividend model.
- Align recovery or sale values, costs, taxes and the scope of assets and liabilities in NAV.

- Select a suitable method for each SOTP segment.
- Weight FCFF, APV and specified dynamic-game enterprise values and residual-income, dividend and NAV equity values by ownership share.
- Add uncounted group financial assets and liabilities once. Align ownership shares and the debt scope in group equity value.
- Use foreign peer multiples to compare scale, growth, capital and earnings. Value the target from its cost structure and capital efficiency.

## 10. Reverse DCF and optimal investor choice

### Conditions implied by the current share price

\[
F(\theta)=P^{fair}(\theta)-P^{market}
\]


- `skills/econ-data/scripts/equity.py reverse` changes one input at a JSON Pointer and uses `value` to recompute operating results, financial results and share value.
- Supply `{base, target_price?, parameter}`. Use the valuation input or saved result for `base`. The target is `current_price` when omitted.
- In `parameter`, provide `path` to the existing input, `economic_quantity` describing the quantity, `lower`, `upper` and `kind`.
- For a `continuous` parameter, run `brentq` using a sign change over the specified interval.
- For multiple intervals, provide `brackets: [[lower, upper], ...]`.
- For an `integer` advantage duration, evaluate all integer years in the interval and report the smallest with value at least equal to price, along with all evaluated values.
- State the other fixed inputs and economic reasons for holding them fixed.

- Solve for a firm condition such as demand level, price sensitivity, capacity, unit cost, growth investment, margins, capital efficiency or advantage duration.
- When varying an IO input, recompute prices and quantities through `io_model` or the corresponding model.
- Derive quantities and investment following a capacity change from the model's constraints and optimality conditions.
- Check whether implied prices and quantities satisfy market size, capacity, investment budgets and rivals' best responses.

When multiple equilibria, entry thresholds or indivisible investments make value nonmonotone, scan the feasible range for all root intervals and boundaries. Locate roots in each interval and at boundaries. For a root-free interval, report its minimum and maximum values and each gap from the share price.

- One share price imposes one valuation condition on demand, costs and duration. Joint identification needs additional independent conditions.
- A single-variable reverse calculation identifies what that variable must satisfy with other inputs fixed.
- For multiple conditions, calculate, for example, the demand-growth and entry-cost curve \(F(\theta)=0\) and intersect it with the region admitted by the data.
- Report the economic conditions that produce the observed share price.

### Compare buying, holding and selling over the same horizon

- Derive annual per-share cash distributions \(d_t\), terminal holding-period price \(P_H\) and dilution from the firm's optimal policy.
- Reflect total buybacks in post-buyback share count and corporate cash. Use actual cash dividends per retained share.
- Derive the exit price from enterprise value, cash, debt and shares at the exit date.
- When using the DCF terminal value as a sale basis, align the holding horizon, end of the explicit forecast and terminal balance sheet.
- [8]

Let \(C_0\) be initial investor cash, \(n_0\) current shares, \(n\) chosen shares and \(B\) cost basis. Denote cash after the trade, realized taxes and commissions by \(C_0(n)\), after-tax distributions by \(d_t^{net}(n)\), final net proceeds by \(L_H(n)\) and the after-tax alternative return for the same currency and horizon by \(r_A\). Compare using

\[
W_0(n)=C_0(n)+
 \sum_{t=1}^{H}\frac{d_t^{net}(n)}{(1+r_A)^t}
 +\frac{L_H(n)}{(1+r_A)^H}.
\]

- Maximize over \(n\) satisfying budget \(C_0(n)\ge0\), lot size and position limits.
- This is equivalent to comparing after-tax terminal wealth when interim distributions earn the alternative return.
- For random payoffs, this NPV criterion corresponds to linear utility of discounted wealth under the stated alternative return. With risk preferences or loss constraints, add existing portfolio exposures and maximize the adopted expected utility or constrained wealth objective over the same feasible share counts.
- Record the respective cost bases for existing and new shares and the tax dates for current and future sales.
- Apply the specified tax and fee rules for gains, losses and transaction charges.

Supply `holding` and `decision` to `value` to maximize after-tax present value over share count at the specified alternative return, budget and position limit. The `decision` input is

~~~json
{

  "held_shares": 0,
  "cash_budget": 100000,
  "max_position_shares": 100,
  "lot_size": 100,
  "taxes": {
    "dividend_rate": 0,
    "capital_gain_rate": 0,
    "capital_loss_credit_rate": 0,
    "deduct_selling_costs": false,
    "capitalize_buying_costs": false
  },
  "fees": {
    "buy_rate": 0,
    "sell_rate": 0,
    "buy_fixed": 0,
    "sell_fixed": 0
  },
  "alternative": {
    "currency": "JPY",
    "horizon_years": 5,
    "annual_after_tax_return": 0.03,
    "user_preference": "Use as the alternative return over the same horizon"
  }
}
~~~

- Replace the example tax rates, budget and alternative return with the investor's values.
- Provide `tax_basis_per_share` for existing shares.
- Specify money in currency units and position in actual shares. Corporate `amount_unit` and `share_unit` apply to corporate aggregates.
- Match the alternative horizon to `holding` cash flows and store the `source` of the alternative return.
- For dated cash flows, put annual distribution dates and the final sale date in `cash_flow_dates`.
- With the piecewise-linear tax and fixed-fee objective, evaluate the budget and position limits, current holdings, the zero taxable gain point and adjacent trading lots.

- The objective, inputs and constraints determine the reported decision.
- Determine share count from the value-price gap, budget, trading constraints and investment objective.
- Use current net sale proceeds as the opportunity cost of retaining existing shares. Use purchase price as the tax basis.
- IRR summarizes the cash-flow sequence. Compare alternatives with different scales or timings using monetary values discounted at the same opportunity cost.
- [7,8]

- For multiple securities, form state-dependent cash flows that share demand, interest, exchange-rate and competition exposures. Compare allocations under budgets, existing holdings, taxes, lot sizes, concentration and loss constraints.
- Solve the adopted expected-utility or loss-constrained objective when applicable.
- Report the result as conditional single-stock NPV maximization for the specified investor inputs.

### Decision thresholds and the value of additional information

- Denote the difference between the two best buy, hold and sell alternatives by \(\Delta W(\theta)\). Solve for demand, costs, rates, entry timing, acquisition costs or renewal rates at \(\Delta W=0\).
- Show where the boundary lies relative to estimates, the admissible set and feasible policies.
- Hold when it exceeds selling for every admissible cost and demand combination.
- When admissible costs or demand cross the boundary, specify which forthcoming filing, contract or operating observation would select each policy.

Given a predictive distribution for new information \(z\), calculate

\[
EVSI=E_z[\max_a E(W_a\mid z)]-\max_aE(W_a)
\]

and subtract acquisition costs to value research or waiting. For an admissible set alone, show how decisions vary across that set. Evaluate documents by the information they supply about which action to choose.

## 11. Translate investor disclosures and news into economic inputs

- Break news into the original release, period, revision and measured volumes, prices, capacity, contracts, spending and rates.
- Update margins by relating disclosed quantities to prices and costs.
- For price increases, update demand and equilibrium using affected customers, products, effective date, taxes, discounts and rival prices.
- For expansion, update payments, completion, yields and rival responses. For regulation, update effective dates, covered trades and compliance costs. For orders, update delivery, cancellation and collection.

Follow the [valuation update procedure](equity.md#update-valuation-with-new-information) for original release IDs and correction order.

- Hold fitted structural parameters fixed for forecast updates. Use new behavior observations to re-estimate coefficients.
- Fix dynamic `parameters[{name,value}]` for forecast updates and pass them as `initial` when re-estimating.
- Add price, quantity and instrument observations to re-estimate demand coefficients when needed.
- Classify the input prices and quantities as estimation data or exogenous future-market inputs.

- For each update, save firm and rival equilibria, annual sales, costs, NOPAT, reinvestment and FCF, operating value, the equity bridge, per-share value, investor NPV and optimal shares.
- Attribute changes by replacing input groups in a fixed order and report any remaining interaction amount.
- Allocate joint changes once using the specified attribution order and joint-effect calculation.

See [trading supply and demand](equity.md#scope-of-trading-supply-and-demand) for the uses of share prices and margin and arbitrage balances.

## 12. Sequence of calculations

For joint dynamic demand and supply, solve firm policies and equilibrium from each period's exogenous state and calculate monetary profit by firm. Account for taxes and reinvestment to value equity and select the investor action. Keep the sequence reproducible.

For specialized production, search, switching, bargaining or two-sided specifications, solve the equations under the stated observation and identification requirements using NumPy, SciPy and existing estimators. Pass the solved policies, prices, quantities, costs and monetary cash flows to the common valuation input. See [entry points](equity.md#purpose-and-entry-points) for commands and the [workflow table](equity.md#workflow-from-inputs-to-investment-decisions) for results to save.
