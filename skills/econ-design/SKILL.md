---
name: econ-design
description: Develops economics questions, models, identification, inference and research designs for reduced-form and structural IO, dynamic choice, equilibrium counterfactuals and welfare. Use when users ask what to estimate or how to identify an effect, choose among designs such as DiD, IV, RD or a structural model, or ask for the sign and size of an effect in a stated model.
---

# Economic design

This skill carries steps 1 to 4 of the [economist's procedure](../../runtime/ECONOMIST.md), and applies Economic priority and Requested work. Select the consequential question, reduce restrictions and derive the strongest economic answer.

A question about how an outcome changes gets a signed numerical answer for the named case, computed from standard parameters in the knowledge units or literature.

When the task asks for the direction of an effect in a stated model, run [econ-knowledge:verify](../econ-knowledge/references/verify.md) on the worksheet's Model block. State the returned sign directly in the answer.

1. **Question.** Write the situation, the actors' objectives, choices, constraints and information, and the selected question into the worksheet (steps 1 and 2).
2. **Mechanism.** Build the model step by step through [modeling](references/modeling.md) (fill-in blocks, simulation template), with [model construction](references/designs.md#model-construction) for proofs and the knowledge library; write the changed problem settings, induced strategic or behavioral responses and different preferred actions, then select one concrete action (step 3, ECONOMIST Selecting an action).
3. **Design.** Preserve the original question and derive its strongest substantive answer under the weakest sufficient restriction, following ECONOMIST Economic priority. Choose the estimand and identifying comparison through [estimand to method](references/designs.md#choose-the-estimand-and-method) and the section for the selected family: [causal](references/causal-models.md), [market](references/market-models.md), [dynamic](references/dynamic-models.md), [macro](references/macro-models.md), [DSGE](references/dsge-models.md), [numerical](references/numerical-models.md), [agent](references/agent-models.md), [adaptive experiments](references/adaptive-research.md). Consult the selected section. Leave the other families for their matching requests.
4. **Method.** Pick the package call from the [implementation table](../econ-data/references/implementation-engines.md); with a saved selection contract run `python3 skills/econ-design/scripts/research_design.py select CONTRACT --root . --output outputs/selection.json`. Write the method and inference into the worksheet and hand the design to econ-data.
   For prediction splits and pre-estimation comparison records, use the [district study](../econ-data/references/empirical-study.md).

For a phenomenon-to-question task, use the worksheet’s [formulation gates](references/formulation.md), beginning with G0 in stage 1. Consult the current gate and its selected cards or sources.

The full design procedure for each kind of work is in the [design workflow](references/workflow.md).


For a new field or several open evidence requirements in the design, activate `literature_landscape`: link each identification or mechanism question to the [literature evidence contract](../econ-literature/references/literature-methods.md#evidence-contract-for-landscape-and-monitor). A citation check remains targeted. Carry the estimand, population, identifying variation, assumptions and evidence edition forward to the estimation and manuscript; a LATE keeps its complier population through revision.

<!-- BEGIN GENERATED MODES -->
## Registered operations

- `design`: Choose a research question, model, identification strategy, study design or policy action.
<!-- END GENERATED MODES -->
