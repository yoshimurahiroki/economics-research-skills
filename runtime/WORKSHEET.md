## Save
Set `Status: closed`, `Current step: 7`, `Next action: none` and fill section 6 Decision.
`python3 hooks/check.py finish work/TOPIC.md --session SESSION < work/TOPIC-draft.md`
Use the concrete session supplied by the hook. Finish cleans the answer and files named under `Deliverable and its path` in section 7, then output one repair list. Cite inputs and record intermediate result files in section 5. Use `finish --inspect` for explicit prose inspection.

# <topic>

Keep headings and labels. Use compact entries and source tags: [user], [context: path], [knowledge: ID], [literature: source], [data: path], [assumption]. Leave optional fields blank. Requested work selects the analysis. Section 6 supplies the derived judgment to WRITING.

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
Stake:
Facts and magnitudes: (cite the sources for the adopted facts and decision)
Context consulted:
G0:
G1:

## 2. Question

Choices, constraints, information:
Change under study:
Question: (state the adopted question and cite the request or exploration record)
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
Prediction and competing prediction:
G7:
G8:
G9:

## 4. Estimand and identification

With data: (cite the adopted specification and record the comparison, population, unit and inference)
Analytical solution: (cite the adopted derivation or record the plan)
Fixed before results:
Plan:
G10:
G11:

## 5. Execution

Commands run and saved result files: (cite the inputs and run and give the saved result path or ID)
Checks (convergence, nesting, diagnostics):

## 6. Interpretation and decision

Result against the predictions: (both observations, their outcomes, the determining mechanism and the saved result that supports Decision)
Magnitude:
Specification changes:
Decision: (adopted action, estimate or verdict and derived reason)
Switches when: (changed setting and action)
Measure first:
Objections and answers:
Actions (owner, date):

## 7. Expression

Deliverable and its path: (record each artifact path, using backticks for paths with spaces)
Exemplars used (structure, Japanese expression): (record source IDs, locators and borrowed wording for each paragraph)
Status at close:
