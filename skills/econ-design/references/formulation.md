# Economic problem formulation

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-design/references/formulation.md SECTION` (its number or title).

- G0–G1 · Situation and stakes
- G2–G6 · Question
- G7–G9 · Model
- G10–G11 · Estimand and identification
- Sources and cases
- Rubric examples
<!-- END GENERATED CONTENTS -->

Use the full route for a phenomenon-to-question request. An explicitly short request can use one to five questions and two mechanisms. Keep the full internal route when the user asks to see selected parts of the packet. Save each G record on its worksheet line as a JSON object. The [worked worksheet](../examples/formulation-worksheet.md) shows the format. The gate validator reports the first dependent record to repair. The registry offers `formulation_situation`, `formulation_question` and `formulation_sources` at contract, and `formulation_model` and `formulation_evidence` at compose. Append the current condition to the reader command.

## G0–G1 · Situation and stakes

See [rubric examples](#rubric-examples) for G0–G1.

**G0.** Write the task as one sentence and choose the smallest decision unit, the population, place and period, institution, outcome, domain, depth and permitted evidence. Preserve the requested deliverable and any fixed question. Derive scope from the supplied material and narrow broad requests by actor, choice and period. Use these first operations by input route.

| Route | Input | First operation |
|---|---|---|
| A | Observed event | Record the usual prediction and the observed deviation. |
| B | Policy or institutional change | Locate publication, application and enforcement dates and the actors affected. Track direct and induced effects. |
| C | Persistent social issue | Define the outcome and propose demand, supply, institutional and information channels. |
| D | Data pattern | Recover definitions, denominator, population, period and comparison. Compute within-group and composition changes for a changing population. |
| E | Anecdote or practitioner account | Record the reported assertion, observed behavior and theoretical prediction under their own types. |
| F | Existing research question | Work backward from its proposed effect to the comparison and behavior. |

When several routes apply, recover available measurements first (D/A), then apply B to the policy timeline or F to a supplied question. The request fixes depth and evidence scope. Start from the institution and observation supplied. For inputs from [exploration](../../econ-data/references/empirical-analysis.md), retain the finding ID, artifact or table, evidence row, unit, denominator, period, sample and hypothesis status in the fact's source and measurement records.

**G1.** Record actor, behavior/change, outcome, period, setting, comparison, scale and source. Give observed and institutional facts F IDs and speaker claims C IDs. Use the types in the worked worksheet. Record scale with units, denominator and distribution. Trace legal text, implementation, enforcement and the information the actor receives. Compare the underlying action, recording process and observed sample. Check denominator, selection into the data, definitions, duplicate entries, reporting frequency, nominal/real measures, totals/per-unit measures, quantiles and observation timing when they change the phenomenon. Record the next observable in `needed_fact` and evidence that changes the model in `decisive_evidence`. Use `other_evidence` for remaining evidence.

## G2–G6 · Question

See [rubric examples](#rubric-examples) for the question and environment criteria.

**G2.** Start from the actor's usual choice under stated conditions. Compare it with an F observation. Ask which constraint, information set or interaction generates the observed result. For a result that matches the baseline, examine its magnitude, timing or distribution. For a result with an open baseline, study its scale, location, persistence or heterogeneity. Typical puzzles concern existence, sign, size, timing, distribution, aggregate equilibrium, differences in rules and persistence. A useful inversion asks who buys before a sale as well as why a firm holds a sale.

**G3.** Consider existence, response, heterogeneity, strategic interaction and policy counterfactuals once each. Use at least three axes for the three to five full-route candidates. Describe for each Q the X condition, actors, choice, Y, population, period, institution, comparison, mechanisms, observability and judgment the answer changes. Reference its GAP, A and H IDs. For childcare, ask how additional available places change employment choices among mothers of preschool children facing particular wages, care costs and commuting constraints.

**G4.** Record the economic environment in five parts.

1. Define the market or allocation boundary, institutional rule, decision rights, enforcement and what each actor knows at choice time.
2. Specify preferences, technology, endowments and the heterogeneity that drives responses.
3. Describe the external change and its origin. Write the feasible set under applicable legal, budget, time, capacity or credit constraints. Record compliance costs and benefits in payoffs. Treat policy as a choice when political incentives determine adoption.
4. Give each actor's objective, available actions, states and sequence, such as publication, entry, purchase and exit. Date the information available at each choice.
5. Give the interaction, aggregation and solution concept. Use a threshold or individual optimum for single-agent choices, best responses and moves for strategic interaction, and clearing or rationing for market adjustment. Model spillovers that can reverse the result.

Assign a variable one role for a given comparison. A factual rule, a modeling premise and the payoff from following the rule each have their own entry.

**G5.** Generate one direct, one alternative and one indirect mechanism on the full route. The direct channel starts with the first institutional or market change. The alternative starts with a different driver or choice. The indirect channel operates through another actor, market price, composition, expectations or enforcement. Record one H for each chain from shock and direction through the altered payoff, feasibility or information to choice, aggregation and outcome. Give its conditions for disappearance, amplification or reversal and give one direct and one incidental prediction. Use the [fixed judgments](formulation-judgments.md) for common apparent observational equivalences. Compare the choice, timing, exposure, composition, pricing and quantity margins when assigning mechanisms.

**G6.** For each candidate record the choice that changes, what an observer compares to choose a mechanism, and the policy, management or theory decision that changes. Apply the six hard criteria. Give a concrete ground for every verdict and list the measurable differences under `discriminators`.

| Criterion | A candidate passes when |
|---|---|
| H1 | The outcome, population, period and institution identify a specific phenomenon. |
| H2 | An actor controls a specified choice and has a stated feasible alternative or incentive. |
| H3 | The driver changes a choice or interaction that generates the outcome. |
| H4 | A rival yields a different testable implication for the same problem. |
| H5 | A named observable state would contradict the proposed explanation. |
| H6 | Feasibility, costs and premises have their proper economic roles. Model implications and observations have their own evidence types. |

Score each candidate 0, 1 or 2. Give 0 for absent evidence, 1 for a qualitative specification, and 2 for the criterion below. Record grounds and score observability and novelty at zero until evidence is available.

| Score | Basis for 2 |
|---|---|
| P | A documented observation leaves a concrete gap relative to the usual prediction or comparison. |
| M | The choice under incentives and feasibility derives a sign or threshold. |
| D | At least two measurable incidental symptoms discriminate the rivals. |
| O | Main and discriminating predictions name variables, units and periods. |
| I | The answer changes a specified allocation, behavior, welfare or policy decision. |
| N | A named study or a counterexample establishes the explanatory gap or a change in setting. |

Adopt the highest ranked candidate that passes all six hard criteria, has P, D and I at least 1, has M equal to 2 and totals at least 9. Break score ties by D, M, I, P, O, N, then the recorded candidate order. Save the candidates dropped or revised with their reasons. Return to G3 for a candidate confined to correlation, a definition, a result supplied by its premises, an untestable empirical claim, a missing behavioral response or observationally equivalent theories. On a fixed-question request, apply screening to formulations of that question. The internal abstract uses four to six sentences covering observation and gap, mechanism, ideal comparison, evidence, predicted result under the mechanism and contribution. Label it a research design.

## G7–G9 · Model

See [rubric examples](#rubric-examples) for G7–G9.

**G7.** Use the [first-pass routes](formulation-models.md), then retrieve its locator with `skills/econ-knowledge/scripts/knowledge.py plan MC-form-M01` and consult the selected unit with `skills/econ-knowledge/scripts/knowledge.py read FORM-01`. Substitute the chosen number in both commands. Compare the institution's first effect, the closest decision and how readily each mechanism supplies discriminating predictions. Choose the simplest model that generates Y under the case's conditions. Preserve the one to three determining variables, information, heterogeneity and dates that identify the rival mechanism. Add endogenous prices, dynamics, network interactions or market aggregation when they change the answer. Draw on [modeling](modeling.md) and [verify](../../econ-knowledge/references/verify.md) for the requested derivation.

Write a decision rule first. Give actors, feasible choices, payoffs, constraints, information, timing, shocks, solution, aggregation and outcomes. State baseline, conditions and quantities held fixed. List the symbols used by each expression and give each symbol's meaning, unit, role, sign or domain, and observable counterpart. For continuous decisions compare interior candidates and feasible boundaries and give curvature. For a threshold, state the crossing condition. Provide sufficient conditions for claimed uniqueness. For a game, state information and moves before solving. Confirm that the implication follows from the rule and that the sign follows from the equation.

**G8.** Derive the response from baseline through the change in incentives or feasibility to choice and outcome. Each P names its conditions, mechanism, type, direction, group, timing and falsifier. Derive a main and incidental implication for each H. Use these types: level/existence, comparative statics, heterogeneity, dynamics and incidental outcomes. Compare proximity to thresholds, binding constraints, gain distributions, elasticities, information, pass-through and eligibility when they change the response. Welfare adds consumer and producer gains, external damage, government revenue and cost, transfers and any distributional weights.

Use a common monetary equivalent (compensating or equivalent variation with declared reference prices when income effects matter). Sum household and producer gains, public net revenue and external benefits, subtract real resource and implementation costs once, and apply the adopted distributional weights to each recipient and payer.

**G9.** Apply the four comparisons to each H: the premise that changes the sign, evidence that the mechanism operates, the direct Y prediction and an incidental Z prediction. For each pair, compare Z under the same X and conditions. Use sign, timing, group or location to construct a discriminating observation. Name variable, unit, period, source and comparison conditions. Look for prices with quantities, shadow prices, threshold crossings, timing, substitutions, distributions, proxy manipulation and enforcement. When predictions for Z coincide, derive a prediction for a different Z. Record `requires_evidence` with the decisive observation when measurement is pending. An observed discriminating test records its measured result and the mechanism it selects. Use the lowest-cost decisive measurement.

## G10–G11 · Estimand and identification

See [rubric examples](#rubric-examples) for G10 and the G11 packet.

**G10.** Map each selected theory object to a prediction, observable or proxy, unit, time, group, availability, source, measurement gap and required comparison. Map at least one main prediction and one discriminating prediction. Write the proposition and its basis and scope. L0 describes an observation, L1 states a theoretical implication, L2 specifies a measurable hypothesis, L3 identifies a causal effect, and L4 values an allocation. For L3 give estimand, assignment and identifying restriction. For L4 give the welfare criterion, incidence, external effects and fiscal costs. Check that the unit, exposure, choice margin, coverage through entry and exit, and comparison identify the requested claim. Prioritize binding institutional facts, discriminating outcomes, dates and exposure, process evidence, then identifying variation. Use [designs](designs.md#choose-the-estimand-and-method) for an estimand and [empirical analysis](../../econ-data/references/empirical-analysis.md) for the next authorized measurement.

For L3, record the identifying equation, estimator, sampling or assignment units, score dependence and applicable inference conditions. Mark the evidence as a proposed identifying comparison or an estimated causal effect according to its completed calculation.

**G11.** Save the adopted question ID, research-ready state, scope of behavior, causal and welfare claims, the twelve packet checks and the first operation with its source, decision and stopping result. The packet is a view of the worksheet records. Lead with the selected question and the economic puzzle. Present the environment, behavioral rule, conditional implications, rival predictions, measurement plan and next operation. Draw the choice pathways from G5 and the rival table from G9. Keep the comparison and the reasons for the questions dropped in the worksheet. Use the [diagnostic cases](formulation-diagnostics.md) once for the model that was used. Present the subset requested by the user.

| ID | Packet approval |
|---|---|
| J01 | Observations, institutional facts and mechanisms have their own types and provenance. |
| J02 | One sentence names Y and one states the puzzle. |
| J03 | Actors, choices, objectives, feasibility, information, timing and endogenous and exogenous quantities are recoverable. |
| J04 | At least two mechanisms have traceable paths and distinct observational predictions. |
| J05 | The main model represents a feasible economic decision. |
| J06 | Equations have defined symbols, units, baseline and parameter roles. A verbal rule records its applicability reason. |
| J07 | Each directional prediction follows from its recorded conditions and response. |
| J08 | A feasible observation selects between rival predictions. |
| J09 | Main and discriminating implications have an observable, unit and time. |
| J10 | Behavior, causal effects and welfare follow the scope of their own evidence and derivations. |
| J11 | The chosen and other questions have reasons and recorded decisions. |
| J12 | The next action names the source, variable or measurement and the decision it enables. |

Repair the earliest failed dependency and its descendants. Preserve settled observations and earlier records. Use up to two ordinary revisions, then state the result supported by the completed gates and the specific evidence that can change it. The internal state progresses through `draft` (G3), `conceptualized` (G6), `formalized` (G8), `discriminating` (G9), and `research_ready` (G11). Register future measurements with their availability and source in G10.

## Sources and cases

Start with two methodological sources and one to three similar cases. For G1–G3 use S01 to compare actual decision rules with theory, and S02 to invert the question. For policy rules and participation thresholds consult S26–S27 at G4/G7/G10. Use S31 for the five parts and S32 for reporting incentives and the conditions on quantitative predictions. Use S51 for the four model comparisons and S53–S54 for prices, constraints and bypass behavior. Use S27–S28 and S60–S64 for the measurement and identification step. Cite the original passage for a scientific result. ERS owns the screening thresholds and worksheet design. Use the [source index](formulation-sources.md) for the current operation and the [casebook](formulation-cases.md) for the closest choice structure.

## Rubric examples

| ID | Pass | Fail |
|---|---|---|
| G0 | `explain certification among baseline stores per month` | `evaluate how food policy affects society` |
| G1 | `the register records one exit; the owner attributes it to stocking costs` | `the owner’s account proves stocking caused exit` |
| G2 | `the floor raises variety at continuing shops as one shop exits certification` | `assortment rules make an interesting topic` |
| G4 | `the floor governs eligibility and the extra orders cost 4 per month` | `stores choose the new legal floor after seeing future receipts` |
| G5 | `exit at high stocking cost, adjust purchases with flexible suppliers, or gain customers through a broader stock` | `stocking expenses, inventory costs, and carrying costs` |
| G6-H1 | `February certification among shops certified in January under the four-line floor` | `retail outcomes following reform` |
| G6-H2 | `a shop can pay the added cost and renew or relinquish certification` | `shops implement the desired outcome` |
| G6-H3 | `the floor raises cost above the benefit, so shops relinquish certification` | `the floor causes the aggregate decline` |
| G6-H4 | `sourcing raises orders before application; demand feedback raises orders after receipts increase` | `both channels predict fewer shops` |
| G6-H5 | `at fixed benefits and costs, an exiting shop with benefit above cost contradicts the rule` | `compare cases after collecting more information` |
| G6-H6 | `the legal floor governs eligibility; stocking expenditures enter profit` | `the rule is the cost and the modeled exit is an observation` |
| G6-P | `variety rises at continuers while certification falls from two stores to one` | `food access presents a puzzle` |
| G6-M | `a shop exits when cost increases through the benefit` | `exits reflect incentives` |
| G6-D | `compare order timing and program receipts` | `more evidence is needed` |
| G6-O | `monthly renewal by store and the line count ordered between announcement and application` | `collect inventory data` |
| G6-I | `target stocking aid to shops whose costs cross their certification benefit` | `the problem matters for policy` |
| G6-N | `the lecture holds the benefit fixed; a store that attracts new voucher customers can retain certification despite a higher cost` | `the topic is novel` |
| G7 | `compare constrained boundaries and interior candidates for a continuous choice` | `interpret the first-order condition at an infeasible point` |
| G8 | `the cost increase yields exit precisely when the fixed benefit lies between the old and revised costs` | `all shops exit when the floor rises` |
| G9 | `compare orders before application and payment records after application with known stock eligibility` | `choose the famous model that predicts a decline` |
| G10 | `the register measures renewal; use margins as a proxy for program benefits; causal effects require assignment variation` | `the change from January to February is the policy effect` |
| G11-J01 | `the rule sheet supplies the threshold, the register supplies renewal and the cost hypothesis supplies the mechanism` | `the theoretical threshold is a measured cost` |
| G11-J02 | `the study explains number of certified shops; the floor raises variety at continuers and one shop exits` | `retail policy improved something` |
| G11-J03 | `shops know their inventory when renewal is due; the authority sets the floor and stores choose stock and renewal` | `stores respond in equilibrium` |
| G11-J04 | `cost crossing removes S1 while supplier flexibility raises S2’s qualifying orders` | `two names for increased stocking cost` |
| G11-J05 | `shops compare renewal and withdrawal subject to eligibility` | `a line predicting renewal from rule stringency` |
| G11-J06 | `r is required lines per shop, initially 2; B is monthly program benefit in currency` | `p means both program benefit and purchase price` |
| G11-J07 | `fixed B and rising K reduce renewal weakly; strict exit requires crossing` | `the floor always lowers renewal everywhere` |
| G11-J08 | `timing of qualifying orders relative to payment changes separates adaptation and demand feedback` | `both models predict changing orders with no timing or comparison` |
| G11-J09 | `record renewals per store-month and qualifying orders per shop between notice and application` | `measure renewal and management behavior eventually` |
| G11-J10 | `the threshold is theoretical; causal exit requires an identifying comparison; welfare requires access, costs and fiscal incidence` | `one recorded exit measures a welfare loss` |
| G11-J11 | `select the cost-crossing question for its measurable margins; revise neighborhood access to specify travel time` | `the first idea is strongest` |
| G11-J12 | `tabulate January and February program receipts by store to assess a change in certification benefit` | `do further study` |
