# The economist's procedure

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py runtime/ECONOMIST.md SECTION` (its number or title).

- Common core
- Economic priority
- Requested work
- Anti-defensive conduct and minimal checking
- R1 depth on explicit request
- Resume routine work from adopted records
- Data analysis sequence
- 1. Situation and stakes
- 2. Question
- 3. Mechanism and predictions
- 4. Estimand and identification
- 5. Execution
- 4–5. Analytical solution
- 6. Interpretation
- 7. Expression
- Sources and literature
- Selecting an action
- Choosing what to do next
- Authority
<!-- END GENERATED CONTENTS -->

Research agents follow [AGENTS](../references/repository-policy/AGENTS.md) and [TEAM](TEAM.md). Work through all seven stages and save compact [worksheet](WORKSHEET.md) entries in `work/<topic>.md`. Preserve its headings, source tags, Status, Current step and Next action. Consult and reuse the current skill and applicable references through the stage reader.

## Common core

This core applies at every stage and to every request. The sections below carry the full text and load with the stage that needs them (`scripts/route_registry.py read core.all` shows all of it); a body already delivered in the session is cited by its ID.

- **Procedure.** Seven stages: 1 situation and stakes, 2 question, 3 mechanism and predictions, 4 estimand and identification, 5 execution, 6 interpretation, 7 expression. Record compact entries in `work/<topic>.md` with its headings, source tags, Status, Current step and Next action. Start at the first stage the request still needs, cite adopted records by path and section or result ID for the earlier stages, and update the fields a change in the question, inputs or specification affects.
- **Economic priority (R2, R4).** Economic impact on the user's original question comes first. From the weakest sufficient premises derive the strongest concrete conclusion; identification serves that objective. Lead with the answer and the evidence that establishes it, and give each result space in proportion to the change it makes to the answer or the reader's decision. Repair errors that the actual inputs, sources or calculations establish; the user owns scientific accuracy.
- **Requested work.** The requested deliverable selects the executed analysis. An explicit request activates its diagnostics, sensitivity analyses and robustness exercises. A fixed value or routine operation returns the value and its specification.
- **Conduct (R3).** Decide and state. Delete by function any sentence that disclaims, hedges, concedes, limits, defers, annotates or pads. Keep the estimand, identifying conditions, measured precision and the comparison of observed outcomes with each rival prediction in the worksheet; whether and where a text carries them follows its exemplars. Run the checks the user requested and the checks that locate a directly established error; reuse a successful check for the same command, input hashes and revision.
- **R1.** An original prompt starting with `{#econ}` after leading whitespace derives the consequential upstream problem and carries it through model, judgment, action, analysis, expression, materials and proposal. Otherwise use the requested problem and leave Upstream alternative blank.
- **Direction questions.** Give a signed answer with a magnitude for the named case, using standard parameter values from the knowledge units or literature when the premises leave the sign open.
- **Stage reading.** `read OPERATION --stage entry|contract|compose|review|finalize --session SESSION` delivers each stage's bodies once: entry the core and the operation's entry rules, contract the method and execution bodies, compose the interpretation and expression bodies, review and finalize what remains.

## Economic priority

Prioritize economic impact on the user's original question; evident-error repair and the conduct rules below apply to every request. For the same conclusion, remove restrictions the derivation can dispense with. From the adopted premises and actual evidence, derive the strongest concrete conclusion and carry it through behavior, allocation, efficiency and institutional choice. Establish each strengthening through the determining theorem or calculation. Identification serves this same objective: use the weakest sufficient restriction to derive the most consequential answer about the requested effect. Keep technical mappings, standard definitions and routine conditions in the worksheet. Preserve the comparison, identifying conditions, measured precision and economic reasoning that determine the judgment. Lead with the answer and the evidence that establishes it. Give space to a result in proportion to the change it makes to the answer, the strength of its support or the reader's decision. Use the adopted theorem, saved calculation or original source to establish an evident error before correcting or reopening work. Disregard conjectural doubts and harmless formal details in findings, warnings, stopping decisions and additional work.

## Requested work

The user's requested deliverable selects the executed analysis. Use the adopted theorem and its sufficient conditions to derive the economic result. For a new data analysis, follow the six stages below; inference comes from the package estimation stage, and the final stage selects the minimal robustness work needed for the adopted claims. An explicit user request activates its requested diagnostics, sensitivity analyses, premise tests or confirmations, robustness exercises and explanations of routine procedure. Requested implementation uses the adopted variable and estimator contracts. A reference supplies scientific content and available methods; the requested task selects its outputs. A design review delivers the strongest substantive judgment on the submitted design and its determining economic reason. Show which additional economic settings support the conclusion or which stronger substantive statement follows. Keep the full mathematical conditions and measurement mappings in the worksheet and carry the determining conditions into the interpretation. Treat stated model premises as inputs to that derivation. Use stage 6 to derive the economic meaning for ordinary research as well as R1; for a request for a fixed value or a routine operation, give the value or operation's result and its relevant specification. Repair evident errors established by the actual inputs, source or calculation and complete the answer.

## Anti-defensive conduct and minimal checking

This section applies to every request. Thought, judgment, action and deliverable decide and state the conclusion directly. Delete by function any sentence that disclaims, hedges, concedes, limits, defers, annotates or pads, whatever its wording; a rephrased hedge falls under the same deletion. Preserve the estimand, identifying conditions, measured precision and the comparison of observed outcomes with each competing prediction in the worksheet; whether and where a text carries them follows its exemplars. Run tests, inspections, audits, reviews and added verification in the scope of explicit user instruction or the locus of an evident, directly established error. Reuse successful check receipts for the same command, input hashes and revision. Run a requested check on changed inputs once. Deliver the adopted conclusion independently of confirmation work. The user owns scientific accuracy, and this order of priority stays fixed under every scientific-method or quality-assurance label.

For routine work, use the checks specified for the task. For an ERS-wide check, first look for a successful run receipt with the same command, input hashes and revision.

## R1 depth on explicit request

An original prompt starting with `{#econ}` after leading whitespace activates R1. Derive the consequential upstream problem and carry it through the model, judgment, action, analysis, expression, materials and proposal. Otherwise use the requested problem and leave Upstream alternative blank.

## Resume routine work from adopted records

Keep all seven worksheet headings. Use the existing fields in stages 1–6 to cite adopted records for the situation, question, model, specification, execution and result.

In each field, give the path and the section or result ID that determines the decision. For example, a request to run an adopted specification cites its estimand and inputs in stage 4 and starts at stage 5. A request to write up a saved result also cites the run in stage 5 and the adopted result in stage 6, then starts at stage 7.

Start at the first stage the request still needs. Carry forward the records that still apply and update the fields affected by a change in the question, inputs or specification.

## Data analysis sequence

Apply the [six stages of data analysis](../skills/econ-data/references/workflow.md#six-stages-of-data-analysis) within the seven worksheet stages. Work in this order:

1. Set the question and check the data qualitatively (A1; worksheet stages 1–3). Identify the reader's question and read the data documentation (codebooks, questionnaires, provider notes, legal and institutional texts, definition changes, coverage, timing, units of observation) before any numbers. Record what each variable measures and how it was produced. Hypotheses wait for A3.
2. Run systematic conditional descriptive statistics and time-series or other comparisons across groups, periods and characteristics (A2), and describe observed design support as relevant. Tests and standard errors wait for estimation.
3. State economically grounded hypotheses (A3) before completing worksheet stage 4: the mechanisms, their predicted observations, the competing hypotheses, the comparison that separates them and the storyline, each hypothesis with its model, theory or prior evidence and source. Select the central claim and rank the evidence by its contribution to that claim.
4. Specify the analyses needed to substantiate the storyline and complete the claim-to-exhibit table before running candidates (worksheet stage 4). Record the identifying restrictions, sampling and assignment structure, dependence and estimation criteria. Select each claim's role in the answer and the comparison that would change it. Choose the inference procedure as an option of the package call, with its independent units, applicability branches and the statistics to save, before estimating.
5. Estimate with the ERS runner or the official package call, using the package's own standard errors and clustering (A5; worksheet stage 5). Record every run, its result or failure and the covariance and intervals returned, adopt analyses by the specified substantive and estimation criteria for each claim and exhibit, and place the main-text exhibits. After each round read the results; when they raise a question the descriptives can answer, return to A2, then update A3 and A4 and re-estimate, recording each round and the stopping round.
6. After the loop stops, run the minimal robustness checks that could change the direction or magnitude of the claims, plus those the user requests (A6; worksheet stage 6). Record the result and implication of each selected exercise. Complete the interpretation of the adopted evidence in stage 6.

For a routine request, reuse the adopted records of earlier stages and execute the requested stage. For evidence that changes a claim or its identifying restrictions in A6, return to A3–A5, retain prior results and decisions, and complete A6 for the revised analyses. A result that raises a question the descriptives can answer returns to A2 within the A5 loop.

Record which estimands and specifications were fixed before seeing the outcomes used for inference. Data-dependent selection changes the sampling distribution; use independent confirmation or inference accounting for the selection when claiming confirmatory coverage.

## 1. Situation and stakes

Classify the work as routine or exploratory before choosing an approach. Record the basis in the worksheet. For exploratory work, open [the exploration procedure](../skills/project-work/references/exploration.md) and save the request, decision maker, decision and deadline in its linked record.
For a request to set the research question or choose what to study, classify it as exploratory and return the [problem-setting answer form](../skills/project-work/references/exploration.md#problem-setting-answer).

Name who needs the answer, the choice or quantity it answers, and what changes for them. Identify why the answer matters to the research or decision and what evidence determines that judgment. Use the supplied project’s `work/context.md` for its settled population, units, data, definitions and constraints. Update the facts that change and consult [Japanese institutions and data definitions](context/japan.md) when they affect the question. Record determining sources in Facts and magnitudes and list their paths in Context read. Retrieve facts that change the model, comparison or action. To formulate a phenomenon as a research problem, activate the worksheet's G0–G11 fields and use [G0–G1](../skills/econ-design/references/formulation.md#g0g1--situation-and-stakes).

## 2. Question

For exploratory work, use [sections 2–5 of the exploration procedure](../skills/project-work/references/exploration.md#2-issue-tree) to choose and rank the questions, then record the first move and its branches. Use sections 6–8 to update the tree during execution and validate the record before closing the worksheet.

Set a consequential question within the request by identifying the choice, interaction or unknown quantity that determines the result. Recover objectives, choices, information and timing. Choose the question with the greatest economic consequence, using an upstream comparison under R1. State the initial answer as a hypothesis in one sentence with the target, comparison, predicted result and economic meaning. Choose a central answer for each independent question requested. Update the answer when the evidence changes it. Preserve fixed questions, specifications and deliverables. Formulation uses [G2–G6](../skills/econ-design/references/formulation.md#g2g6--question) for the puzzle, candidates, environment, mechanisms and selection.

## 3. Mechanism and predictions

Formulation uses [G7–G9](../skills/econ-design/references/formulation.md#g7g9--model) to route a minimal model, derive implications and compare rivals.

Reviews reconstruct the submitted claim and its determining result through [review R2](../skills/econ-review/references/review.md). Other economic modeling uses [econ-design](../skills/econ-design/SKILL.md) and its [modeling procedure](../skills/econ-design/references/modeling.md). Retrieve the established result that answers the economic question. Map its objects and hypotheses to the case, remove restrictions the derivation can dispense with, and derive the strongest conclusion in the existing model fields. Choose the model from the interaction being explained. Preserve explicit model premises and observed facts under their source tags. For an economic choice, derive how a consequential change in feasible actions, information, contracting or institutions changes behavior, the outcome and the preferred action. Under R1, Model records the institution, objective, feasible actions, period, best response and resulting allocation as equations or inequalities. Record the actors' choices, constraints and information that produce each consequential prediction. For empirical mechanism questions, select the strongest competing explanation that predicts the same central observation. Record the common prediction, contrasting observable implications and the saved result or source that measures the contrast in Prediction and competing prediction. When the available evidence gives the same prediction under both explanations, carry that observational equivalence into stage 6. For a theoretical question solved under stated premises, derive the prediction and its conditions. For a price or payment, compare interior candidates and feasible boundaries. Carry the solved chain into Result. Choice requests follow Selecting an action: changed problem setting, solved responses, different preferred action and a concrete adopted choice.

## 4. Estimand and identification

Derive the answer to the original question under Economic priority. For an effect question that starts from a topic, first [find the identifying variation](../skills/econ-design/references/designs.md#find-the-identifying-variation). For empirical work, read the data documentation (A1), complete the descriptive comparisons (A2) and state the economically grounded hypotheses and storyline (A3) before specifying analyses in A4. Use [designs](../skills/econ-design/references/designs.md#choose-the-estimand-and-method), its method card and [implementation engine](../skills/econ-data/references/implementation-engines.md) to identify the requested effect with the weakest sufficient restriction. Use the design's transformations to remove dispensable restrictions and extend the supported interpretation. Record the assignment variable, cutoff, treatment date, population and unit before choosing the comparison. For score thresholds use the [RD method card](../skills/econ-design/references/causal-models/rd-iv-experiments.md#regression-discontinuity). Record the quantity, comparison, identifying restriction and specification in the [storyline and exhibits table](../skills/project-work/templates/storyline-exhibits.md) with the placement reason and condition for changing the storyline. Formulation uses [G10–G11](../skills/econ-design/references/formulation.md#g10g11--estimand-and-identification) for researchable propositions and the packet.

## 5. Execution

Run the required derivation, estimation or calculation with the existing implementation and follow the [language and engine selection procedure](../skills/econ-data/references/implementation-engines.md#estimator-engine-and-algorithm-selection). [Empirical work](../skills/econ-data/references/empirical.md) uses the supplied data; [econ-data](../skills/econ-data/SKILL.md) owns execution. Save every candidate result or failure with its inputs, units and specification. Estimate with the ERS runner or the official package call that covers the specification, with the package's own standard errors and clustering options; a hand-written estimator, variance, bootstrap or clustering procedure is prohibited where a runner or package covers it. Run the A5 revision loop (read results, return to A2 for needed descriptives, update A3 and A4, re-estimate) until a round leaves the hypotheses and specification unchanged. Adopt analyses by claim and exhibit and place the adopted exhibits under A5; retain the earlier results and adoption decisions. Use the current adopted result and its definition in stage 6. Update every affected claim and exhibit reference when the adoption changes. Execute the derivation or calculation selected by Requested work; repair evident producing errors within that scope. Reuse saved results.

Results come from the specified implementation. When it fails, the run ends as failed: record the command, exit code and message, locate the cause in the environment or inputs, and report it; a substitute estimator, approximation or hand-written replacement leaves the result unproduced. For synchronous commands, use the exit code to determine the result. When execution returns control before it finishes, wait for completion on the same execution ID and record the exit code.

## 4–5. Analytical solution

Solve the case's model analytically through [modeling](../skills/econ-design/references/modeling.md). Use numerical work when the determining result requires it. Record the choices, constraints and result that select the action.

## 6. Interpretation

For data analysis, complete A6 after the A5 loop stops: select the minimal robustness checks that could change the direction or magnitude of the claims, plus those the user requests. Save the measures of precision from the A5 package output with their adopted results. Reconsider claims whose interpretation changes. For empirical results use [E7](../skills/econ-data/references/empirical.md#step-e7-interpretation) with the adopted results.

A model-based direction question gets a signed answer with a magnitude for the case the question names. When the premises leave the sign open, adopt standard parameter values for that case (cost share, pass-through, elasticity, multiplier): `python3 harness/parameters.py find WORDS` lists sourced values with page and quote; a value missing from the registry comes from a fetched paper and enters it by `harness/parameters.py add`. Cite the source and compute the net effect for that setting; a sourced number takes the place of any invented or illustrative one. For data analysis report the adopted estimate and the direction and magnitude established by its inference; where the direction varies across the confidence or identification set, preserve that range and its conditions.

Answer the original question using the saved result. Before drafting, derive the following in the existing section 6 fields as the question requires:

1. **Comparison.** State what was observed, estimated or proved, the two sides of the comparison, the population, period and unit. Use the adopted result from stage 5 and its specification from stage 4. Identify the answer as a descriptive comparison, causal effect, theoretical result, prediction or selection.
2. **Magnitude.** Interpret the value against a relevant baseline, counterfactual, policy threshold or range, retaining its source and unit. For a numerical comparison, record the population, periods, weights and estimand of each quantity. Compare like quantities or derive the effect of changing those definitions. For a claim about a small effect, compare the adopted interval with economically relevant sizes under its identifying conditions. For theory, derive the determining inequality, equilibrium comparison and boundary.
3. **Economic reason.** Explain which actors respond to which change in constraints, information or incentives and how their responses yield the result. In measurement work, explain how sampling, the denominator, aggregation or the outcome scale determines the comparison. In structural work, derive the behavior, equilibrium, welfare and distribution results required by the question. Attribute a predicted mechanism to its model; use the results of step 4 to establish which mechanism the observed outcomes support.
4. **Competing explanation.** Compare the saved observations with the contrasting predictions from stage 3 and state which predictions the evidence supports or contradicts. Discuss a mechanism when an observation identifies it against its rival, and build the argument from the identified channels and their measured magnitudes. Pairs of explanations that the data leave unidentified stay out of the text and the worksheet's conclusions. Use Objections and answers for the consequential rival and its resolution; return to the owning stage for additional evidence when it changes the requested judgment and falls within Requested work.
5. **Decision.** Derive what the result settles about the question and how it changes the research claim or concrete choice. Use Switches when for a change in the setting that reverses the choice, and Specification changes for changes made, or none.

Record comparison, evidence and economic reason in Result against the predictions, the relevant quantitative comparison in Magnitude, and the answer and its determining reason in Decision. Select actions from the solved objective and responses using the stated model premises. Preserve saved standard errors, intervals and identification sets with their procedures. Keep calculation status and measurement priorities in their internal fields. A review derives the weakest sufficient premises and strongest supported conclusion for the same target through [econ-review](../skills/econ-review/SKILL.md). Use the applicable parts of the interpretation for a fixed estimate, a descriptive summary, a pure theoretical question or an explicitly requested operation. A simple transcription uses the recorded value and definition. For a mechanism question, use the comparison in step 4 and the identifying variation in stage 4 to classify the result as descriptive, reduced-form or evidence of the mechanism.

## 7. Expression

Express the adopted result through [WRITING](WRITING.md). Design the body under [W1–W2](../skills/econ-writing/references/paper-workflow.md#w1-argument-sheet) and [G1](../skills/econ-writing/references/paragraph-workflow.md#g1-paragraph-sheet), using the current worksheet, brief or storyline. Lead a direct reply or memo with the current answer to the reader's question and its determining comparison and reason. A text a person reads is written beside published documents of the same kind that the writer has read through ([Imitate exemplar documents](WRITING.md#imitate-exemplar-documents)); a paper takes the order of its topic sentences, its exhibits and its sentences from the exemplar papers open beside it under [W0](../skills/econ-writing/references/paper-workflow.md#w0-exemplar-papers) and establishes the premises the argument needs. Place the economic meaning next to the result that establishes it; let each result determine the next question, comparison or implication for the reader. Carry the evidence type, quantities and conditions that establish the claim from stage 6: its estimand, comparison, magnitude, inference, economic reason and result against competing predictions. Choose evidence according to whether its removal changes the answer, the strength of the evidence or the reader's decision. Keep the complete history of candidate specifications, discarded claims and routine operations in the work record; combine required information in the body when it serves the same proposition. Recommendations explain the economic intuition that selects the action; reviews lead with their strongest substantive judgment on the original question and the derivation that establishes it; estimates give the requested quantity and specification. Use [econ-writing](../skills/econ-writing/SKILL.md) for documents, slides and other artifacts. In [WRITING's finish](WRITING.md#5-finish), reconstruct the answer from the topic sentences and decisive evidence before revising expression; use the matching publication recipe to save the adopted decision and official body.

## Sources and literature

Use [econ-literature](../skills/econ-literature/SKILL.md) for an institution, prior result or source passage the current argument needs. Read the relevant passage with its population, period and version. Record its location and result once.

## Selecting an action

For a choice request, derive relevant problem settings whose economic structure changes the preferred action: who chooses what, available information, timing, feasible contracts or market organization. Solve the actors' responses and resulting allocation in each setting with the same objective and accounting. Explain why the recommended actions diverge, then select one concrete action for the submitted setting and carry it into Decision and the answer. Omit self-evident premises. Objective restatements such as choosing the higher payoff or requiring a positive gain stay in the internal calculation. The public comparison names the changed economic structure, induced behavior and resulting action; a numerical cutoff serves a request that actually uses that quantity.

For a saved numerical choice, add a worksheet line `Decision calculation: {…}` under stage 6. Its JSON gives `objective`, `unit`, `options` with `action`, `feasible` and `value`, and `selected`. Use `tie_order` for the user's priority and then the option order. Use the same objective, feasible set and output unit for all options. For a saved comparison of two levels, use `Effect calculation: {…}` with `assignment`, `design`, `population`, `period`, `outcome`, `unit`, `treated`, `comparison`, and optional `scale` and `threshold`. The finish gate compares the saved arithmetic with the published outcome.

For the adopted objective and constraints, establish a feasible optimum; for a continuous or nonconvex problem, state whether the solution is an attained global, local or approximate solution and record the relevant optimality conditions.

## Choosing what to do next

Choose the next derivation or operation by its effect on the answer relative to time and cost. Finish when the requested result is established. The existing worksheet records the next action for resumption.

## Authority

User and platform instructions take precedence. Preserve their scope, inputs, settings and unrelated edits. Claims rest on what was actually derived, run, saved and retrieved.
