# Exploration procedure

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/project-work/references/exploration.md SECTION` (its number or title).

- 0. Classification
- 1. Purpose and decision
- 2. Issue tree
- 3. Candidate approaches
- 4. Priorities
- 5. First step
- 6. Execution and updates
- 7. Stopping criteria
- 8. Handoff to a routine
- Record validation
- Problem-setting answer
<!-- END GENERATED CONTENTS -->

Exploration updates which questions to investigate and in what order, using each result. Its sources are the [P13 formulation and review routes](../../econ-design/references/formulation.md).

## 0. Classification

At the start, write one line for each task giving its classification and the reason. Classify work as routine when it has an established procedure and check. Classify work as exploratory when the problem or best approach remains to be determined. Apply this to both research and coordination; the leading `{#econ}` switch activates economic-model depth under R1.

A short exploratory question (one decision, one round of work) is recorded in four worksheet lines: the request and who decides what by when, the first comparison with its predicted result, the observation after it, and the stopping reason from section 7. A request to choose what to study returns the [problem-setting answer](#problem-setting-answer) form.

Open the full [exploration record](../templates/exploration-record.md) when the question splits into several issues, the work runs over several rounds, or the comparison is saved for the project board or for later reuse. Keep it beside the assigned task card or worksheet, advance the issue tree with each finding, register it on the project board and run `python3 harness/research_task.py explore FILE` before closing the task. The validator matches the record's Japanese section headings, column names and fixed labels (`探索`, the four evidence families, the change types and the stopping reasons) literally, so a record in any language keeps those keys and writes its cell text in the user's language; an English heading fails with `explore_section` and exit 2. Sections 1–8 below describe the full record.

## 1. Purpose and decision

Quote the original request and state who will decide what and by when. When the request itself leaves the decision open, make the decision to identify the top issue.

Use the [exploration record](../templates/exploration-record.md) in this order.

1. In the purpose and decision table, record what the requester wants and who will decide.
2. In the issue tree and candidate approaches, write the questions that could change that decision and compare how to answer them. Use sections 2–4 to rank the questions before choosing the first comparison.
3. In the execution and tree updates, record what the comparison showed, revise the ranking when the evidence changes it, and choose the next comparison under sections 5–6.

### Available literature and closest precedent

At the start of research exploration, make an inventory of all papers and other research documents in the project’s local literature collection, inherited sources and other available records. Give each item one row with its path or source ID, citation and edition, question, data, design and role in the current research. Record the number listed and the number available; record an unread item's status while retrieving its content. Select the one precedent closest in research design, comparing the assignment or variation, estimand and observation unit across the inventory. Read the relevant pages; record the exact edition, page locators, structure of the argument, main exhibits and what their comparisons establish. Use this precedent before choosing the paper's storyline and exhibit order. For an empty collection, record a count of zero and use the literature procedure below to obtain a precedent. The [exploration record](../templates/exploration-record.md) supplies the tables.

### Data analysis sequence

For data analysis, organize the exploration record around the [six stages](../../econ-data/references/workflow.md#six-stages-of-data-analysis). In A1, set the question, read the data documentation (codebooks, questionnaires, provider notes, legal and institutional texts, definition changes, coverage, timing, units of observation) and record what each variable measures and how it was produced. In A2, plan conditional descriptive statistics and time-series or other comparisons by question, run them systematically and record each observation. In A3, state the economically grounded hypotheses, their predicted observations, the competing hypotheses, the separating comparison and the storyline, each with its economic basis and source. In A4, fill the [storyline and exhibits table](../templates/storyline-exhibits.md) for each claim and proposed exhibit and choose the package inference option before executing candidate specifications. In A5, estimate with the runner or package call, record all runs, adopt analyses and place exhibits by claim and exhibit, and record each revision round (what changed and why, with the stopping round). In A6, select the minimal robustness comparisons that could change the claims.


## 2. Issue tree

Split the question that determines the decision into a tree with at least two levels. Select a partition criterion so sibling questions are mutually exclusive and jointly cover their parent. At each leaf, record what the answer will decide. Put operations such as investigating missingness or comparing estimators under verification methods.

Record issue IDs and parent IDs. Use `—` for a top-level parent ID, and give siblings a common partition criterion.

### Link literature inquiries

When the next operation is a broad literature search or requested monitoring, use the [literature evidence contract](../../econ-literature/references/literature-methods.md#evidence-contract-for-landscape-and-monitor) with the current leaf IDs (with leaves added by updates). Keep the original user conditions, estimand, required primary evidence, status, passage ID and reason for remaining gaps in the associated inquiry ledger. For linked inquiries, append `## 文献探索` followed by `[探索契約](lit/<topic>/contract.json)`, relative to the record. `python3 harness/research_task.py explore FILE` checks the linked contract and issue coverage together with the existing tree. Ordinary records and single-claim checks keep their current fields. An evidence contract refers to the existing issue tree. When a leaf concerns a data finding, retain its F-ID.

## 3. Candidate approaches

For each top-level issue, list at least three ways to investigate it from at least two of four evidence families: theory and models, data and estimation, literature and institutions, or examples from practice. State what evidence or comparison each approach provides.

## 4. Priorities

Score `影響` for how much the answer can change the decision, `不確実性` for how much the answer can vary, and `解決可能性` for how far the available information and time can resolve it. Score each from 1 to 5. Rank issues by impact times the scope for a change in the answer, breaking ties by tractability. For higher-ranked issues, use So what for the decision an answer could change and Why so for the reason to check it first.

## 5. First step

Choose the smallest operation that can resolve the top issue and record the prediction before running it. In descriptive exploration, start with the conditional or temporal comparison for which the rival hypotheses predict different patterns. List the anticipated results and the next step for each. Update those branches before each subsequent operation.

## 6. Execution and updates

For each round, save the observation and source, the number of changes to the tree, the effect on the decision and the next step. Record how each data comparison changes the storyline; record descriptive comparisons under A2, hypotheses under A3, main analyses and revision rounds under A5 and robustness under A6. Write one row for each new issue, priority change, closed issue or hypothesis verdict. After two rounds with zero changes, switch evidence families or revisit the partition criterion at a higher level. Record the evidence family and criterion used in the next round and why the search widened.

Use `追加` when adding an issue, `順位変更` when changing its rank and `打切り` when closing it. For a verdict, select `仮説支持`, `仮説修正` or `仮説棄却` and name the hypothesis in the details column. Use the same column to give the reason for closing an issue.

For a priority change, enter scores for impact, potential variation in the answer and tractability in that order, separated by spaces. For a new issue, enter a JSON object. Use `親ID` for its parent, `分け方の軸` for the partition criterion, `問い` for the new question and `何が決まるか` for what it decides. Use the three score labels as keys and give top-level issues the parent ID `—`. The number of changes to the tree equals the number of rows in that round's update table.

### Literature round reconciliation

For a linked literature inquiry, reconcile the planned routes and actual results, the completed retrievers, the source states and the open IDs before recording a round's observation. Record the planned and completed round counts, cost and deadline separately from whether the evidence settles each issue. When an issue splits, update the linked inquiry rows to the new leaves. Require the determining original passage for a settled leaf; a candidate or an unavailable source remains open. Access problems, budget limits and requests to monitor are recorded as such and leave the claim open. The existing tree-update and data iteration rules continue to determine the next operation and decision.

### Compare exploration records with the ledgers

For a research project registered for [literature audit](practice.md#audit-literature-exploration-across-studies), append the optional `## 文献探索の監査記録` section from the [exploration record](../templates/exploration-record.md). Put a single fenced JSON object there. This section holds the researcher's observations and judgments; the linked contract, search and acquisition events, original-source records and watch runs remain the sources for machine counts.

- `reported`: record previously reported metric values before consulting the machine counts. For example, record `{"rounds": 2, "issues": 3, "settled_issues": 2, "unique_studies": 4, "unique_documents": 5, "stop_reason": "cost_exceeds_value"}` when the researcher's hand count uses these definitions: completed literature rounds after round 0, issues and settled issues in the evidence contract, distinct `paper_id` values and available document editions in the original-source records, and the contract's stop category. Keep the number of rounds in the existing general exploration table; a round comparing estimators counts there. Omit missing hand counts or use null.
- `daily_costs`: record each measured hand-recorded cost with `time` (ISO timestamp with timezone), nonnegative `amount`, `unit` and `run_id`. A cost already recorded on an event as `"cost": {"amount": 100, "unit": "JPY"}` goes into the event-cost total; the audit displays hand-recorded totals in `reported_costs` separately. Use separate units for researcher minutes, monetary cost in JPY and monetary cost in USD. Preserve the actual amount and unit; the report groups by date in JST and unit. A feedback entry's cost is retained with that entry and counts once in the event total.
- `feedback`: after a run, offer the researcher an opportunity to give an assessment. Record the supplied text verbatim in `text`, with `time`, `run_id`, `cost` (amount and unit; null for a missing cost), `stop_reason` and `proposal`. Keep both favorable and unfavorable assessments. For an unanswered request omit the entry; a proposal about search depth enters an adoption decision and leaves a rule and a completed run as recorded.

When a reported number disagrees with a computed one, inspect the affected IDs and original records. The audit reports both values and the comparison reason; the numeric difference is the reported value minus the computed value when both are observed under the same definition. For example, a working paper and its journal edition are two document editions of one study; source duplicates count as one piece of evidence of a treatment effect. When a log is missing or damaged, preserve the old hand count and the valid observations until additional evidence explains the discrepancy. Take a complete machine count as the sole basis for the discrepancy against the full reported total.

## 7. Stopping criteria

Choose `判断が確定` when the decision is settled, `残りの不確実性で判断は変わらない` when the decision stays the same throughout the remaining range of answers, `追加調査の価値が費用を下回る` when further investigation costs more than it is worth, or `期限に到達` when the deadline arrives. Record the decision and open issues. Use `なし` when none remain.

### Evidence for changing an exploration rule

Read this subsection for a project registered for literature audit.

The operative priority and stopping rules are sections 4 and 7 above. The [literature round procedure](../../econ-literature/references/literature-methods.md#initial-map-and-successive-rounds) owns the scope and comparison of known proportions. Use the following identifiers when recording their evidence: `literature.priority` for the impact and residual doubt ordering, `literature.stop` for the search-value decision, and `literature.known_proportion` for the configurable 0.70 reference proportion. The latter compares identical scope and frozen start sets; a high known proportion measures search coverage; the validity of an identification assumption and the value of further evidence follow from the evidence.

Keep `rule_evidence` in the optional audit section of the exploration record:

| Field | Record |
|---|---|
| `rule_id`, `version`, `previous_version` | Rule identifier, consecutive positive integer version starting at 1 for that rule, prior adopted version (null when none). Retain the old entries, with proposals and rejections. |
| `threshold` | Numeric proposed or adopted value, using the rule's measurement definition; the known proportion is between 0 and 1. |
| `source` | The original paper's `document_id`, `version` and positive integer `page`; adoption requires that exact edition and a recorded page in the existing corpus. When a method-theory paper belongs to another corpus, also give its project-relative `record` path to that corpus's existing `source_record.json`. This avoids counting the method paper among the research inquiry's substantive evidence. |
| `trial_refs`, `run_ids` | Existing experience records or task outputs (project-relative paths), and distinct evaluated run IDs. |
| `trial_conditions`, `comparison_result` | Question, search scope and measurement definitions held comparable, costs, open consequential issues, and the actual comparative result with its failed trials. |
| `decision`, `decision_ref` | `proposed`, `rejected` or `adopted`; link to the recorded review or adoption decision (project-relative file path, required for adoption). |

Compare multiple runs before adopting a new threshold. For a labor-policy review, compare the cost of retriever effort and the number of consequential identification gaps found at two different known-proportion thresholds, holding question, search language, eligible population and round-start sets comparable. Check that the earlier stop retains the corrections to the estimand and institutional eligibility. Require evidence and a recorded adoption decision for a change. Append the evidence under a new version, link the prior adopted version, and keep the discarded trials and old version.

Use `thresholds` to declare the values actually used in the recorded investigation, keyed by `rule_id`. The audit compares them with the latest supported adoption; absent an adoption, the known-proportion reference stays at 0.70. The audit diagnoses recorded changes. Pass an adopted change to the existing procedure and its next application, and retain the old recorded value for earlier runs.

## 8. Handoff to a routine

Turn any part of the work with a settled procedure into a routine. Record the procedure or template and the location of its check. Use `なし` for an empty handoff.

## Record validation

Complete the work when `python3 harness/research_task.py explore FILE` accepts the record. Apply PX1-MECE and PX1-CANDIDATES in the [review criteria](../../econ-review/references/review.md#exploration-criteria) to check that the partition makes sibling issues mutually exclusive and exhaustive and that the evidence families offer different evidence or comparisons. Register the exploration record in the [project board source](../templates/project-board.md).

## Problem-setting answer

When the request asks what to study or which research question to pursue, classify it as `探索`. Use sections 1–5 to compare and rank questions, and use sections 6–8 to update the record as evidence arrives. Return the following five level-two headings in order. Use the named columns for each Markdown table.

| Heading | Columns | What to write |
|---|---|---|
| `判断` | `決める人`, `決めること` | Name the decision maker and the decision from the request in one row. |
| `論点の木` | `論点ID`, `親ID`, `分け方の軸`, `問い`, `何が決まるか` | Show at least two levels and use `—` for a top-level parent. Give siblings the same partition criterion and state what each leaf decides. |
| `候補` | `論点ID`, `系統`, `問い` | State at least three candidate questions tied to distinct issues in the tree. Use at least two of `理論とモデル`, `データと推定`, `文献と制度` and `実務の事例`. |
| `優先順位` | `論点ID`, `影響`, `不確実性`, `解決可能性` | Score each candidate from 1 to 5 on each measure. Put the highest rank first using the order in section 4. For each candidate sharing the highest rank, write separate lines below the table starting with `- E1 So what:` and `- E1 Why so:`, using that candidate's ID. |
| `最初の一手` | `論点ID`, `一手`, `予想` | Name the first move for a highest-ranked candidate and state the expected result in one row. Under `### 結果ごとの分岐`, use a second table with columns `結果` and `次の一手` to give at least two possible results and the next move for each. |

Use `python3 harness/research_task.py explore FILE --answer` to check the answer. The Stop hook applies the same checks to the final text.
