# Design procedure

Steps 2 to 4 of the [economist's procedure](../../../runtime/ECONOMIST.md) in detail: from a request to an adopted question, model and design. Work through the steps in order. Reuse compact entries in `work/<topic>.md`; fill the determining derivation and result. ECONOMIST Economic priority and Requested work select the derivation, analysis and delivery.

Three rules hold throughout:

1. **Write before choosing.** Every choice (question, model, design, method) is written in the worksheet with its reason before the next step uses it.
2. **Compare, then adopt.** Derive the adopted result from its determining economic interaction. Compare an alternative when it changes the consequential answer.
3. **Decision rules decide.** Choose a table row by the requested quantity and economic comparison; record the target and reason when several rows apply.

## D1. Kind of design work

Pick the first row that matches the request.

| Request | Output of this procedure | Steps |
| --- | --- | --- |
| A research question or project idea | adopted question with contribution | D2, D3, D4, D7 |
| A model, a derivation or a proof | model, solution and proposition | D2, D3 ([modeling](modeling.md)) |
| An empirical design for a given question | estimand, comparison, method, inference | D2, D4, D5, D6, D7 |
| A choice among designs or methods | structural settings, derived rankings and adopted design | D2, D5, D8 |
| A policy or business recommendation | model, simulation and decision rule | D2, D3, [modeling](modeling.md) steps 4 to 6 |
| Preregistration, grant or data plan | design with confirmatory and exploratory branches | D2 to D7 |

```
Kind of work:   <row>
Deliverable:    <file or answer>
```

## D2. Question

Fill:

```
Decision and decision maker:        who acts on the answer, and what they choose
Behavior or mechanism explained:    the choice, incentive, information problem or equilibrium at the core
Question (one sentence):            how does <change> affect <choice/outcome> of <actors>, <population>, <period>
Closest existing answer:            paper or result, and what it leaves open (econ-literature)
What this question adds:            new variation, new mechanism, new population, new decision margin
Upstream alternative (R1 depth on): the question whose answer would move the decision more, and why this one is kept
Determining economic margin:        the choice or interaction driving the largest consequence
```

Rules:

- The current turn's R1 depth flag activates the Upstream alternative field. Leave it blank when the flag is off.
- Preserve the object of a statistical operation and explain the economic assignment and outcome process that selects its specification. Match each coefficient, causal effect and mechanism claim to its own comparison and evidence.
- When the closest existing answer already settles the question for this population and margin, narrow the question to the margin it leaves open or report the existing answer.
- When exact knowledge of a missing number would still leave the decision open because the objective is undefined, settle the objective first.

## D3. Model and predictions

Use [modeling](modeling.md) to select and apply the established result for the question. Record the case mapping and determining derivation, then fill the applicable fields:

```
Adopted model and result:                <model>, knowledge units <IDs>
Prediction of interest:              sign or size of the effect, comparative static
Competing model and its prediction:  <model>: <prediction>
Separating observation:              sign, group difference, timing, dose response or non-effect that differs
```

Rules:

- **Predictions.** State the prediction that answers the question. Analyze a competing mechanism when its implication changes the interpretation or action.
- **Conflicting predictions:** derive which economic structure produces each result and how the case selects the relevant structure.
- **Behavioral hypothesis:** name the driver, an independent measure of it, and the comparison that yields contrasting predictions from the standard and behavioral models.
- **DiD heterogeneity:** choose partitions of pretreatment characteristics that answer the policy question. Balance the heterogeneity captured by finer partitions against the number of treated and eligible comparison units and the precision of partition-specific ATT estimates. Report support and precision for the chosen partitions. ([Baker et al. (2026), Section 4.5](https://doi.org/10.1257/jel.20251650))
- **Diagnosis of a problem:** derive the margin linking obstacle, intervention and resulting choice, accounting for displaced activity and responses of existing participants; a local target can improve while total value falls.

## D4. Comparison that tests the predictions

Fill:

```
Population, period or boundary where predictions differ:
Treated and comparison units:
Assignment of the variation:         random / rule / timing / threshold / instrument / none
Groups, sample and criteria fixed before seeing results:  yes, written in the worksheet
```

Rules:

- **Policy expansion:** compare the actors moved by the new policy with those moved by the identifying variation; a mismatch is a different estimand and is written as such.
- **Finite or phased interventions:** the response over the whole path is the object; one-period contrasts are rungs.
- **Eligibility:** define who is eligible and what changes for them (information, actions, payoffs), keeping eligible nonparticipants in the population.
- **Timing gaps:** when one choice is fixed and another responds, the estimand names which.
- **Announced rules:** when an eligibility or score rule is announced, compare anticipatory behavior and manipulation of the score.

## D5. Estimand and method

Follow the estimand-to-method sequence in this order and fill each line:

```
Requested use of the estimate:        the decision of D2 and its threshold
Population and contrast:
Observation unit and assignment unit:
Outcome and scale:                    levels, logs, rates, shares, counts
Identifying variation:
Identifying equation and restrictions: the adopted result from designs.md, its assumptions, support and economic justification for the proposed target.
Inference:                            source of randomness, dependence, covariance or resampling; cluster level, count and small-sample rule as applicable
Method:                               the row matching the target and economic comparison in empirical.md E4
Package call:                         from the implementation table
```

- **DiD inference:** state the source of randomness (sampling, treatment assignment or a model of outcome shocks), which variables are fixed and random, the target population and the dependence structure. Choose the covariance or resampling procedure accordingly. ([Baker et al. (2026), Sections 3.3 and 6](https://doi.org/10.1257/jel.20251650))

Use [designs: estimand and method](designs.md#choose-the-estimand-and-method), the family section of [designs](designs.md) (difference-in-differences, RD, IV, shift-share, synthetic control, structural, networks) and the [implementation table](../../econ-data/references/implementation-engines.md). A saved selection contract runs through `python3 skills/econ-design/scripts/research_design.py select CONTRACT --root . --output outputs/selection.json`. A structural model uses the matching file: [market](market-models.md), [dynamic](dynamic-models.md), [macro](macro-models.md), [DSGE](dsge-models.md), [numerical](numerical-models.md), [agent-based](agent-models.md).

## D6. Variables

For each variable, one line:

```
<name>: role (outcome / treatment / instrument / running variable / control / weight / cluster), definition,
        unit, timing relative to treatment, source field, construction
```

Rules:

- Use pretreatment controls and justify any strictly exogenous time-varying covariate. A treatment-affected variable serves as an outcome or mediator.
- **DiD covariate changes:** compare normalized differences in changes of strictly exogenous covariates between treated and comparison units. Use differential changes in treatment-affected variables as evidence about outcomes or mechanisms; covariates used for adjustment must satisfy the identifying restrictions. ([Baker et al. (2026), Section 4.1](https://doi.org/10.1257/jel.20251650))
- Weights state whose average they produce.
- When predictive learners choose nuisance controls, the identifying adjustment set stays in the model.
- The construction record travels with the data into estimates and writing (`skills/econ-design/scripts/research_design.py variables`).

## D7. Feasibility

Fill:

```
Data source and documentation read:   <source>, <fields>, <grain>, <period>, <keys>
Variation present in the data:        number of treated units, timing, support near the threshold, first stage
Expected precision:                   minimum detectable effect against the decision threshold of D5
Access and permissions:
Confirmatory and exploratory branches (for preregistration):
```

Rules:

- Use supplied facts and the adopted theorem to derive the requested comparison. Empirical execution consumes the supplied data; a design review completes its result from the submitted design and stated model premises.
- Use the requested estimate and its saved interval to complete the answer. Additional design work follows Economic priority; an explicitly requested power or data plan uses its own precision target.

## D8. Choice among designs

When several designs remain, fill one row each:

```
Design   Estimand   Identifying assumption   Precision vs threshold   Data and delay cost   Decision it supports
```

Rule: rank by whether the design can change the decision of D2 (precision against the threshold), then by cost and delay; derive how a consequential change in the problem setting changes the ranking, then select the concrete design for the requested use through ECONOMIST Selecting an action. Choose methods by their fit to the economic question and identification conditions.

## Hand-off

When exploration yields competing mechanisms, use the board issue and its decision criterion to fix the predicted contrast. Carry the F-IDs, population, period, comparison, exposure, measurement and selection into D4–D7. Use variation that yields a different prediction for each competing mechanism and save the required inputs and decision threshold.

Copy into the worksheet sections 2 to 4: the question (D2), the model and predictions (D3), the comparison, estimand, method and inference (D4 to D6), and provide the design to [econ-data](../../econ-data/SKILL.md) for execution through the [empirical procedure](../../econ-data/references/empirical.md).


## Adapted working principles

Use [D2](#d2-question) to specify the actors and [D3](#d3-model-and-predictions) to compare candidates, then record the premise they share.
Change that premise where it alters incentives or feasibility, and derive each setting's choices and outcomes.
Adopt the model or market setting that changes the decision most.
