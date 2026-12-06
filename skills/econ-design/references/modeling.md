# Building and simulating a model, step by step

Use existing knowledge to answer the economic question. Save the determining reasoning in the worksheet and reuse settled content.

## Step 1. Decision and actors

State the objective, feasible choices, information and timing. Identify the choices and interactions that generate the observed situation and the question whose answer changes the decision.

## Step 2. Candidate models

Retrieve the established result for that interaction with `skills/econ-knowledge/scripts/knowledge.py search`, then `skills/econ-knowledge/scripts/knowledge.py plan UNIT-ID --read --focus`. Inspect its objects, hypotheses and conclusion. Reuse the returned body and consult a prerequisite when the derivation uses it. Choose candidates by their explanation of the actors' choices and the observed or predicted outcomes. For empirical mechanism questions, select an economically consequential rival that accounts for the same central observation.

## Step 3. Fit to the case and order the ladder

Map the result's objects to the case. Record observed facts and explicit model premises under their source tags. Choose the smallest structure that represents the actors' consequential choices and establishes the requested result. Trace each restriction to its use in the derivation and remove redundant restrictions; use logical implication and wider applicability to judge weaker premises. A changed hypothesis uses its corresponding result or a direct derivation. Record the common and contrasting predictions of consequential rival explanations, the comparison population, unit and period, and the saved observations or sources that measure the contrast. Use the common prediction to identify observational equivalence and the contrasting prediction to choose evidence that would tell the explanations apart. Select a new comparison when it changes the requested conclusion under Requested work.

## Step 4. Write the model

Write objectives, choices, constraints, information and the solution concept. Apply the mapped result and derive the determining optimality condition, equilibrium, identifying equality or deviation argument. Carry the induced behavior through allocation, prices or participation to efficiency, distribution and institutional choice as needed to solve the requested decision. Record the mathematical step establishing the conclusion in Key condition and its implication in Result. For a given theoretical mechanism derive the applicable conditions and boundary. For empirical work state which predictions are observable and which restrictions identify the mechanism. For production-function identification, classify each input by two dimensions: whether it is set before the current productivity innovation or adjustable after it, and whether it changes a future state. The decision timing determines which current inputs or lags are measurable before the innovation; the state transition determines which inputs enter the continuation value and the proxy policy. Use both dimensions to derive the proxy's conditioning variables and the admissible current or lagged moments from the information set and state transition.

For a choice request, use [Selecting an action](../../../runtime/ECONOMIST.md#selecting-an-action) to derive behavior and choose an action across settings.

## Step 5. Code and simulation

Reuse closed forms, saved results and existing solvers. Numerical work serves the determining comparison. The existing `skills/econ-design/templates/simulate_model.py` supports its covered numerical models. Save input definitions, units, economic premise, response and result. Execute sequentially.

## Step 6. Read the results

Use the solution to answer the question. Explain the determining condition and compare behavior under the relevant settings. Derive the allocation, aggregate or equilibrium response before interpreting welfare, distribution or institutional choice when the question concerns those outcomes. Compare the derived prediction with the recorded observations; state the mechanism the evidence singles out and the economically relevant observational equivalences. Where the sign or preferred choice changes at a boundary, give the condition that splits the cases and the decision for the submitted setting. Apply ECONOMIST Economic priority and Requested work to objections and further calculations; record evident errors with their resolutions. Measurement priorities stay in Measure first. Use [WRITING](../../../runtime/WRITING.md) to express the supported result.
