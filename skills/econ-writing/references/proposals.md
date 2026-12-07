# Decision proposals and pre-analysis plans

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-writing/references/proposals.md SECTION` (its number or title).

- A. Decision proposal
  - A1. Fill the worksheet first
  - A2. Order of the document
  - A3. Expression
- B. Pre-analysis plan
  - B1. Fill the worksheet first
  - B2. Order of the document
  - B3. Values the user sets
- C. Research updates and correspondence
<!-- END GENERATED CONTENTS -->

Two deliverables that commit someone to an action before the outcome is known: a decision proposal for a firm, and a pre-analysis plan for an estimate. Both are written from the worksheet `work/<topic>.md` after its sections 1 to 6 are filled; the headings below give the default order of the argument, and each part names the worksheet lines it draws on. Use [W1](paper-workflow.md#w1-argument-sheet) to settle the decision maker's question, the adopted answer or planned test, the decisive comparison and its economic importance. Expression follows [WRITING](../../../runtime/WRITING.md). Use the user's Japanese exemplars for Japanese wording and headings.

## A. Decision proposal

A proposal to management (pricing, pay and evaluation, hiring, organization, investment, a pilot). The reader decides; the document gives the recommended action, why it beats the alternatives, what it costs, and what observation would reverse it.

### A1. Fill the worksheet first

| Worksheet line | What it must hold for a proposal |
| --- | --- |
| 1. Decision maker, Decision, Stake | the person who signs, the action on the table, the money, people or time at stake |
| 1. Facts and magnitudes | baseline numbers of the business (revenue, headcount, turnover, conversion) with source tags |
| 2. Question | the choice among concrete options under one objective |
| 3. Model, Prediction | the incentive or market model behind each option and what it predicts |
| 4–5 | estimates from data, or the analytical solution over parameter ranges |
| 6. Decision, Switches when, Measure first | the recommended option, the changed economic premise and its consequence for the adopted action |
| 6. Objections and answers | the strongest alternative explanation and how the recommendation handles it |
| 6. Actions (owner, date) | who does what by when |

### A2. Order of the document

1. **Recommendation.** The action, its expected effect with a range and unit, its cost, and the condition under which another option wins. One paragraph or one slide.
2. **Decision and stake.** Who decides, by when, and the magnitude at stake.
3. **Options compared.** A table of the feasible options under the same objective, population, period and units: expected effect (range), cost, time to effect, and the value of the parameter at which each option wins. Give the preferred option and the strongest alternative the space required to understand the choice. Group other options by the conditions that determine their adoption; retain dominated options and their comparisons in the work record. Present any detail or dropped option that changes the recommendation or the reader's decision.
4. **Economic reasoning.** The actors and their incentives, the model with the condition that determines the choice, and the prediction that determines their ranking.
5. **Evidence.** Estimates with intervals, or simulated outcomes over the parameter ranges, each with its source (saved result, literature, company data).
6. **Implementation.** Steps with owner, date and resources; the order follows dependencies.
7. **Switching conditions.** The consequential alternative economic structure, its mechanism and preferred action under ECONOMIST and WRITING. Measurement design and checks of pay or evaluation indicators against multitask distortions ([knowledge: CONTRACT-07]) stay in the worksheet.

### A3. Expression

- Slides follow the argument, with the recommendation first and the decisive comparison near it. Allocate slides to the questions the decision maker needs answered; split a detailed table across slides when required for legibility.
- Templates: `tex/slides/main.tex` for slides; a document through `tex/paper/quarto_template.qmd`, a meeting material through `tex/slides/meeting_template.qmd`, or the format the user names.

## B. Pre-analysis plan

A plan that fixes the sample, specification, outcomes, inference and decision rule before the outcome data are seen (an experiment, a rollout, an evaluation of a policy change). Its content is the plan itself (sample, outcomes, specification, inference, decision rule), stated as commitments; express the adopted design and its determining comparison under [WRITING](../../../runtime/WRITING.md).

### B1. Fill the worksheet first

Sections 1 to 4 as usual. Before outcome data exist, sections 5 and 6 hold the planned analysis:

- **5. Execution:** record the adopted design and any results already supplied. Simulation, placebo and power calculations serve an explicit request for those deliverables under ECONOMIST Requested work.
- **6. Decision:** the decision rule by estimate range ("adopt when the lower bound of the interval at the user's level exceeds the threshold"). **Switches when:** the threshold. **Specification changes:** none (plan stage).

### B2. Order of the document

Lead with the economic question and the comparison that tests the competing predictions; state why the choice of design or outcome changes the answer. Allocate space to the design commitments that determine the estimand and decision rule. A candidate method list and exploratory computations belong in the work record; explain the alternatives that determine the adopted method. Choose the planned package inference option and decision threshold for the primary claims. In executing the plan, follow A1–A6 of the [analysis sequence](../../econ-data/references/workflow.md#six-stages-of-data-analysis), settling the main-text results and their A5 inference before the minimal robustness in A6.

1. **Question and hypotheses.** The question (worksheet section 2) and the hypotheses as the predictions of the competing mechanisms (section 3), each with the sign or pattern that would support it.
2. **Design.** Assignment or source of variation, the comparison group and the estimand (section 4); the method card for the chosen method ([which method](../../econ-design/references/causal-models.md#which-method)).
3. For randomized designs specify assignment unit and probabilities by stratum, treatment receipt and the interference restrictions. Define the ITT contrast from assignment; for a receipt effect give the IV identifying restrictions and complier population.
4. **Population and sample.** Eligibility, unit, period, sample size, exclusion rules written before the data, and the handling of attrition.
5. **Outcomes.** The primary outcome with its definition and unit; secondary outcomes as a declared family.
6. **Specification.** The headline specification, its determining comparison and conditions for adoption, and the ladder rungs ([empirical procedure](../../econ-data/references/empirical.md), steps E4 and E5), with covariates and fixed effects listed.
7. **Inference.** Cluster level, the few-cluster rule, the multiple-testing family and procedure, and the interval reported.
8. **Requested precision plan.** Use the supplied test size, target power and economic decision threshold, with justified variance, assignment shares, sample size or target effect, clustering and compliance inputs for the adopted design. For independent equal-variance two-arm observations with treatment share p, MDE≈(z_(1−α/2)+z_power)σ/sqrt(Np(1−p)).
9. **Heterogeneity.** The subgroups declared in advance, each with the mechanism that predicts it.
10. **Decision rule.** The action taken for each range of the primary estimate.
11. **Deviations.** Changes after data arrive follow the classes of [step E6b](../../econ-data/references/empirical.md#step-e6b-specification-changes-after-the-first-result) and are reported with their number and reason.

### B3. Values the user sets

The user or decision maker supplies the numerical test threshold, target power, decision threshold and outcome family. Write them with the tag [user]; For fields awaiting user input, ask once and mark them open in the worksheet.

## C. Research updates and correspondence

Write beside published messages of the same kind under [Imitate exemplar documents](../../../runtime/WRITING.md#imitate-exemplar-documents); [Artifact writing S0](artifact-writing.md#s0-choose-the-genre-and-its-template) selects the genre ID. Select `research_update`, `coauthor_request` or `referee_correspondence` to match what the message asks of its reader. Choose its stance, reader, outlet and template separately. Preserve a requested subject line, summary page or response numbering and the economic function of each required slot.

| Genre | Content from the worksheet and admitted sources |
| --- | --- |
| Research update | Research question and current answer or decision, the decisive change from the previous result with magnitude and conditions, evidence and interpretation, the next decision and its proposed action, owner and date. |
| Coauthor request | Recipient and subject, action requested and why it matters for the paper, exact result/version or draft location, alternatives and their consequences when a choice is required, responsibility and date, credited author or signature. |
| Referee correspondence | Recipient and manuscript version, comment or concern with its locator, response and its grounds, change made and new locator, evidence that supports the change, the decision sought when applicable. |

A report of an estimate is a description, a proposed analysis is a request or recommendation, and a formally adopted specification is a decision by its authorized owner. Announce results once they exist. Lead a research update with the result or recommendation that changes the reader's judgment. Compare the adopted result with the previous one on the same estimand, period, sample and units, and explain what a change of definition or weight does to the comparison. Name the evidence supporting the primary specification and the conditions it establishes. Record an executed method separately from its adoption as causal evidence. Report the descriptive result established by a comparison; a causal claim requires identifying evidence. State how contrary evidence changes the research claim or proposed action; present the decisive alternative method and adoption reason beside the recommendation.

Use [REPORT](../../../runtime/REPORT.md) for an execution report with operations, receipts, paths and handover. Distribute those records separately when delivering a research memo or research update; use its opening and exhibits for the question, answer and evidence. A request for execution status is answered with the execution result. For example, changing the comparison group and widening the interval changes the set of effects the study can rule out; the number of newly executed specifications belongs in the work report.

For a referee response, preserve comment numbering and the link between the comment, answer and revised manuscript. For example:

- **Comment 2:** “Does the instrument identify an effect for the whole sample?”
- **Response:** In this binary-instrument, binary-treatment design, independence, exclusion, relevance and monotone receipt identify the Wald ratio as the average effect for compliers. The revised text defines that population and the identifying conditions.
- **Change and evidence:** Cite the revised identification paragraph and the saved estimation result. A new admitted result replaces the estimate and its standard error.

In a referee report, the referee recommends publication or revision; the editor decides. In the author's reply, retain the estimate's magnitude and precision when responding to a requested tone. Preserve the identification scope, standard errors and intervals when condensing the message.

The W1 brief records credited author, authorized voice, recipient role, admitted experience sources and separate send authority. Use the recipient's documented role and the actual research record. Keep private review notes, identifying information in blind review and unauthorized manuscript passages outside copies intended for circulation. Obtain authorization for submission or sending separately from the drafting request.
