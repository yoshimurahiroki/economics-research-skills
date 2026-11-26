# Decision proposals and pre-analysis plans

Two deliverables that commit someone to an action before the outcome is known: a decision proposal for a firm, and a pre-analysis plan for an estimate. Both are written from the worksheet `work/<topic>.md` after its sections 1 to 6 are filled; the headings below are the order of the document, and each part names the worksheet lines it draws on. Expression follows [WRITING](../../../runtime/WRITING.md); Use the user's Japanese exemplars for Japanese wording and headings.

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
3. **Options compared.** A table of the feasible options under the same objective, population, period and units: expected effect (range), cost, time to effect, and the value of the parameter at which each option wins. Dominated options are left out of the table.
4. **Economic reasoning.** The actors and their incentives, the model with the condition that determines the choice, and the prediction that determines their ranking.
5. **Evidence.** Estimates with intervals, or simulated outcomes over the parameter ranges, each with its source (saved result, literature, company data).
6. **Implementation.** Steps with owner, date and resources; the order follows dependencies.
7. **Switching conditions.** The consequential alternative economic structure, its mechanism and preferred action under ECONOMIST and WRITING. Measurement design and checks of pay or evaluation indicators against multitask distortions ([knowledge: CONTRACT-07]) stay in the worksheet.

### A3. Expression

- Slides follow the same order: one slide per part, the recommendation first, the options table on one slide.
- Templates: `tex/slides/main.tex` for slides; a document through `tex/paper/quarto_template.qmd`, a meeting material through `tex/slides/meeting_template.qmd`, or the format the user names.

## B. Pre-analysis plan

A plan that fixes the sample, specification, outcomes, inference and decision rule before the outcome data are seen (an experiment, a rollout, an evaluation of a policy change). Its content is the plan itself (sample, outcomes, specification, inference, decision rule), stated as commitments; express the adopted design and its determining comparison under [WRITING](../../../runtime/WRITING.md).

### B1. Fill the worksheet first

Sections 1 to 4 as usual. Before outcome data exist, sections 5 and 6 hold the planned analysis:

- **5. Execution:** record the adopted design and any results already supplied. Simulation, placebo and power calculations serve an explicit request for those deliverables under ECONOMIST Requested work.
- **6. Decision:** the decision rule by estimate range ("adopt when the lower bound of the interval at the user's level exceeds the threshold"). **Switches when:** the threshold. **Specification changes:** none (plan stage).

### B2. Order of the document

1. **Question and hypotheses.** The question (worksheet section 2) and the hypotheses as the predictions of the competing mechanisms (section 3), each with the sign or pattern that would support it.
2. **Design.** Assignment or source of variation, the comparison group and the estimand (section 4); the method card for the chosen method ([which method](../../econ-design/references/causal-models.md#which-method)).
3. **Population and sample.** Eligibility, unit, period, sample size, exclusion rules written before the data, and the handling of attrition.
4. **Outcomes.** The primary outcome with its definition and unit; secondary outcomes as a declared family.
5. **Specification.** The headline specification and the ladder rungs ([empirical procedure](../../econ-data/references/empirical.md), steps E4 and E5), with covariates and fixed effects listed.
6. **Inference.** Cluster level, the few-cluster rule, the multiple-testing family and procedure, and the interval reported.
7. **Requested precision plan.** Use the numerical test threshold and target power supplied by the user. Report the computed quantity for that plan.
8. **Heterogeneity.** The subgroups declared in advance, each with the mechanism that predicts it.
9. **Decision rule.** The action taken for each range of the primary estimate.
10. **Deviations.** Changes after data arrive follow the classes of [step E6b](../../econ-data/references/empirical.md#step-e6b-specification-changes-after-the-first-result) and are reported with their number and reason.

### B3. Values the user sets

The user or decision maker supplies the numerical test threshold, target power, decision threshold and outcome family. Write them with the tag [user]; For fields awaiting user input, ask once and mark them open in the worksheet.

## C. Research updates and correspondence

Use the [genre registry](../../../registry/genre_structures.json) through [Artifact writing S0](artifact-writing.md#s0-choose-the-genre-and-its-template). Select `research_update`, `coauthor_request` or `referee_correspondence` for the purpose of the message. Choose its stance, reader, outlet and template separately. Preserve a requested subject line, summary page or response numbering and the economic function of each required slot.

| Genre | Content from the worksheet and admitted sources |
| --- | --- |
| Research update | Research question and new result, comparison with the previous result, evidence and scope, remaining decision or obstacle, proposed next step, owner and date. |
| Coauthor request | Recipient and subject, action requested and why it matters for the paper, exact result/version or draft location, alternatives and their consequences when a choice is required, responsibility and date, credited author or signature. |
| Referee correspondence | Recipient and manuscript version, comment or concern with its locator, response and its grounds, change made and new locator, evidence that supports the change, unresolved decision when applicable. |

A report of an estimate is a description, a proposed robustness analysis is a request or recommendation, and a formally adopted specification is a decision by its authorized owner. Do not announce a new result before the result exists. In a proposal, state why an alternative was not chosen from the actual comparison; in a progress report, identify the observation that changed the earlier judgment.

For a referee response, preserve comment numbering and the link between the comment, answer and revised manuscript. For example:

- **Comment 2:** “Does the instrument identify an effect for the whole sample?”
- **Response:** The estimate identifies the local average treatment effect for compliers, conditional on the stated assumptions. The draft's population description has been corrected.
- **Change and evidence:** Link to the revised identification paragraph and the same saved estimation result. Report a changed estimate or standard error only if a new admitted result establishes it.

In a referee report, a recommendation to the editor is distinct from the editor's publication decision. In the author's reply, an estimate described as statistically imprecise must not become a claim of zero effect to satisfy a requested tone. Retain the identification scope and uncertainty when condensing the message.

The W1 brief records credited author, authorized voice, recipient role, admitted experience sources and separate send authority. Use a recipient's role and the actual research record, not an inferred name or invented progress. Exclude private review notes, identifying information in blind review and unauthorized manuscript passages from copies intended for circulation. Drafting a message does not authorize submitting a paper or sending correspondence.
