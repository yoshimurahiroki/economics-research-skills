# Exploration procedure

Exploration uses a fixed procedure and record. Use the results to update which questions to investigate and in what order. Sources are consulting-reference.md §§4–7, [P13 formulation and review routes](../../econ-design/references/formulation.md), and user profile.md Ⅱ.1, Ⅱ.5 and Ⅱ.9.

## 0. Classification

At the start, write one line for each task giving its classification and the reason. Classify work as routine when it has an established procedure and check. Classify work as exploratory when the problem or best approach remains to be determined, and open an [exploration record](../templates/exploration-record.md). Apply this to both research and coordination. The leading `{#econ}` switch activates economic-model depth under R1.

Classify each task at intake using this procedure. Use the same procedure for problem setting, planning and review when the best question or approach is still open. Keep the exploration record beside the assigned task card or worksheet, and run `python3 harness/research_task.py explore FILE` before closing the task. Advance the issue tree with each finding and register the record on the project board.

## 1. Purpose and decision

Quote the original request and state who will decide what and by when. When the request itself leaves the decision open, make the decision to identify the top issue.

Use the [exploration record](../templates/exploration-record.md) in this order.

1. In the purpose and decision table, record what the requester wants and who will decide.
2. In the issue tree and candidate approaches, write the questions that could change that decision and compare how to answer them. Use sections 2–4 to rank the questions before choosing the first comparison.
3. In the execution and tree updates, record what the comparison showed, revise the ranking when the evidence changes it, and choose the next comparison under sections 5–6.

## 2. Issue tree

Split the question that determines the decision into a tree with at least two levels. Select a partition criterion so sibling questions are mutually exclusive and jointly cover their parent. At each leaf, record what the answer will decide. Put operations such as investigating missingness or comparing estimators under verification methods.

Record issue IDs and parent IDs. Use `—` for a top-level parent ID, and give siblings a common partition criterion.

### Link literature inquiries

When the next operation is a broad literature search or requested monitoring, use the [literature evidence contract](../../econ-literature/references/literature-methods.md#evidence-contract-for-landscape-and-monitor) with the current leaf IDs (including leaves added by updates). Keep the original user conditions, estimand, required primary evidence, status, passage ID and reason for remaining gaps in the associated inquiry ledger. For linked inquiries, append `## 文献探索` followed by `[探索契約](lit/<topic>/contract.json)`, relative to the record. `python3 harness/research_task.py explore FILE` checks the linked contract and issue coverage together with the existing tree. Ordinary records and single-claim checks need no new fields. An evidence contract refers to the existing issue tree rather than creating a separate tree. If a leaf concerns a data finding, retain its F-ID.

## 3. Candidate approaches

For each top-level issue, list at least three ways to investigate it from at least two of four evidence families: theory and models, data and estimation, literature and institutions, or examples from practice. State what evidence or comparison each approach provides.

## 4. Priorities

Score `影響` for how much the answer can change the decision, `不確実性` for how much the answer can vary, and `解決可能性` for how far the available information and time can resolve it. Score each from 1 to 5. Rank issues by impact times the scope for a change in the answer, breaking ties by tractability. For higher-ranked issues, use So what for the decision an answer could change and Why so for the reason to check it first.

## 5. First step

Choose the smallest operation that can resolve the top issue and record the prediction before running it. List the anticipated results and the next step for each. Update those branches before each subsequent operation.

## 6. Execution and updates

For each round, save the observation and source, the number of changes to the tree, the effect on the decision and the next step. Write one row for each new issue, priority change, closed issue or hypothesis verdict. After two rounds with zero changes, switch evidence families or revisit the partition criterion at a higher level. Record the evidence family and criterion used in the next round and why the search widened.

Use `追加` when adding an issue, `順位変更` when changing its rank and `打切り` when closing it. For a verdict, select `仮説支持`, `仮説修正` or `仮説棄却` and name the hypothesis in the details column. Use the same column to give the reason for closing an issue.

For a priority change, enter scores for impact, potential variation in the answer and tractability in that order, separated by spaces. For a new issue, enter a JSON object. Use `親ID` for its parent, `分け方の軸` for the partition criterion, `問い` for the new question and `何が決まるか` for what it decides. Use the three score labels as keys and give top-level issues the parent ID `—`. The number of changes to the tree equals the number of rows in that round's update table.

### Literature round reconciliation

For a linked literature inquiry, reconcile the planned routes and actual results, the completed retrievers, the source states and the unresolved IDs before recording a round's observation. Record the planned and completed round counts, cost and deadline separately from whether the evidence settles each issue. If an issue splits, update the linked inquiry rows to the new leaves. Require the determining original passage for a settled leaf; a candidate or an unavailable source remains unresolved. Access problems, budget limits and requests to monitor are recorded as such; they do not mark the claim settled. The existing tree-update and data iteration rules continue to determine the next operation and decision.

## 7. Stopping criteria

Choose `判断が確定` when the decision is settled, `残りの不確実性で判断は変わらない` when the decision stays the same throughout the remaining range of answers, `追加調査の価値が費用を下回る` when further investigation costs more than it is worth, or `期限に到達` when the deadline arrives. Record the decision and open issues. Use `なし` when none remain.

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
