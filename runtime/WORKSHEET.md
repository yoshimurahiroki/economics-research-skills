## Save
Set `Status: closed`, `Current step: 7`, `Next action: none` and fill section 6 Decision.
`python3 hooks/check.py finish work/TOPIC.md --session SESSION < work/TOPIC-draft.md`
Use the concrete session supplied by the hook. Finish cleans the answer and files named under `Deliverable and its path` in section 7, then output one repair list. Cite inputs and record intermediate result files in section 5. Use `finish --inspect` for explicit prose inspection.

# <topic>

Keep headings and labels. Use compact entries and source tags: [user], [context: path], [knowledge: ID], [literature: path of the saved source you read, or param:ID from harness/parameters.py], [data: path], [assumption]. A literature number comes from a fetched copy saved under the project; search snippets, summaries and recalled values are leads to fetch. Leave optional fields blank. Requested work selects the analysis. Section 6 supplies the derived judgment to WRITING. Use the fields relevant to the requested analysis: a fixed value uses its saved source and specification, a nonquantitative or theoretical judgment uses its determining comparison or derivation. Use Magnitude for a quantitative interpretation; for a mechanism question, compare each candidate prediction with the observed outcomes.

For a formulation task, set `Formulation: active` before G0. Save one JSON object on each G0–G11 line in its section. Use the [field guide](../skills/econ-design/references/formulation.md) at the current stage.

Classify the task before starting. For exploratory work, keep the tree and its updates in the linked [exploration record](../skills/project-work/templates/exploration-record.md). Carry the record’s final question and decision into sections 2 and 6. Close the task after `python3 harness/research_task.py explore FILE` accepts the record.

Mode (routine or exploratory) and basis:
Exploration record path (exploratory work):
Formulation:
Status: open
Current step:
Next action:

## 1. Situation and stakes

Decision maker:
Decision:
Actors and objectives:
Stake: (economic or research consequence of the answer)
Facts and magnitudes: (cite the sources for the adopted facts and decision)
Context consulted:
G0:
G1:

## 2. Question

Choices, constraints, information:
Change under study:
Question: (cite the request or exploration record; state the reader's question, initial answer in terms of the target, comparison, result and meaning; update it from the evidence)
Upstream alternative (active R1 depth flag):
G2:
G3:
G4:
G5:
G6:

## 3. Model

Knowledge units: (cite the units used and state their mechanism in the prediction field)
Candidate models and fit to the case:
Structural comparison (changed economic premise):
Key condition (first-order, incentive, equilibrium):
Equilibrium solution: existence conditions, optimality and market-clearing conditions, and the equilibrium selection rule used in the baseline and intervention.
Prediction and competing prediction: (actor, choice, changed constraint or information, predicted outcome; when a rival matters, record common and contrasting observations and the result or source that measures them)
G7:
G8:
G9:

## 4. Estimand and identification

With data: (cite the adopted specification and record the comparison, population, unit and primary inference specification, independent units and required statistics)
Analytical solution: (cite the adopted derivation or record the plan)
Fixed before results:
Plan:
G10:
G11:

## 5. Execution

Commands run and saved result files: (cite the inputs and run, each result path or ID and adoption decision; identify the current adopted result and its definition for section 6; record each local adopted result file as one `[data: PATH]` tag, PATH from the project root)
Checks (convergence, nesting, diagnostics):
Saved statistics for the adopted inference procedure:

## 6. Interpretation and decision

Result against the predictions: (repeat the section 5 `[data: PATH]` tag, result ID or source tag of the adopted result, and cite its stage 4 specification; state the comparison, actors or observations, population, period, unit, evidence type and economic reason. For consequential alternative mechanisms, record the supported, contradicted and observationally equivalent predictions.)
Magnitude: (value and unit against the sourced baseline, counterfactual, threshold or relevant range; retain the adopted precision and conditions when they determine the judgment)
Specification changes:
Decision: (answer the original question with the adopted claim, action, estimate or verdict and its determining evidence and economic reason)
Switches when: (when relevant, changed setting, induced response and different action)
Measure first:
Objections and answers: (when a consequential rival or objection exists, its contrasting prediction, evidence and effect on the claim)
Actions (owner, date):

## 7. Expression

Deliverable and its path: (record each artifact path, using backticks for paths with spaces)
Exemplar documents read: (documents read through, with pages, and the path of the imitation record work/<topic>/imitation.tsv)
Status at close:
