# Work report

Use this form for a formal work report requested by the user, a worker's return to its lead, or an operation that requires the record of execution and delivery. The Stop hook checks the formal report with `hooks/conduct.py` against the repository.

A conversation answer follows [WRITING](WRITING.md): give the answer and decisive evidence, with a next action when the user needs one. Give the delivery path when the user needs to open the artifact. Research memos, papers and slides follow their own genres; their introductions, result sections and figures convey research findings. Save formal reports at the requested path and draw the reader-facing answer from them. The formal report retains execution evidence and the required counts (write 0 for an empty category).

## Form

For a formal deliverable that requires a caution list, follow [OUTLET](OUTLET.md). Keep each condition, comparison and result needed for the reader's judgment in the report beside the claim it qualifies.

Decide the answer before drafting. Use the original question, the adopted results and the decision the reader faces. Select evidence in order of its effect on the answer. Give the most consequential comparison and its interpretation the space they need. Keep the execution order and receipts in Work, even when the findings follow a different order. For a task whose purpose is delivery or implementation, explain what the change does and why it meets the requested outcome.

Six headings, in this order, each once. Use the user's language.

| Japanese | English | Content |
|---|---|---|
| `## 結論` | `## Result` | State the answer to the request, the adopted judgment and its decisive result. When the reader must choose, give the recommended choice and its reason here. Give file or test counts when they answer the request. |
| `## 分かったこと` | `## Findings` | Write the findings in order of importance, as paragraphs or as separate items. Give `N件` (`N items`) when reporting a count, with one item or paragraph per finding. A finding can occupy a developed paragraph. State the result, the comparison that establishes it, its meaning and the consequence for the question. Routine reports use the accepted facts and their reasons. For exploratory findings, use ordinary prose or the issue ID with an effect label (issue added, priority changed, issue dropped, hypothesis supported, hypothesis revised, hypothesis rejected). Retain issue-tree changes in the exploration record and cite entries that explain the answer. |
| `## 実施` | `## Work` | A table with the columns 操作, 対象, 結果, 証拠 (Operation, Target, Result, Evidence). Record operations and their evidence. Refer to an existing ledger for repeated entries and retain required receipts. |
| `## 保存` | `## Saved` | The branch, its tip commit and the count of working-tree changes; delivery paths and authorized integration state. |
| `## 残り` | `## Remaining` | `N件` (`N items`), then one item per outstanding operation or an accurately counted group, with what the operation will establish. Name the receiving owner for an authorized transfer of work. |
| `## 判断を求める事項` | `## Decisions` | `N件`, then one item per decision, the options, recommended choice and the evidence or its location. |

For an empirical finding, give the population, outcome, comparison and period needed to understand the estimate. Give its direction and magnitude in the original units; use the baseline, cost or threshold that governs the decision. Compare each consequential mechanism's predicted outcome with the observed outcome. Report the supported predictions, the contradicted predictions and the observations that agree with both. When those shared observations govern a choice between mechanisms, identify the additional outcome whose predicted value changes across the mechanisms. Keep the identifying conditions, measured precision, adverse evidence and sensitivity results that affect interpretation near the finding. For a theoretical result, explain the assumptions, relation that yields the conclusion, and the setting in which the implication changes. For a method choice, compare the consequences of the relevant specifications for the question. Return to the research procedure when the required evidence is absent. Use the adopted inference and robustness results from that procedure; the order of presentation follows the question. For an execution confirmation, give the completed operation and acceptance evidence.

For example, given a constructed comparison of a proposed service expansion, a net gain of 2 per period under the current cost of 10 and projected revenue of 12 supports expansion. A revenue estimate that falls below 10 reverses the decision. The report gives this comparison and its economic meaning; the estimate files and run evidence belong in Work and Saved.

```markdown
## 結論
取込時に重複した識別子を検出します。識別子の重複による結合後の行数の増加を防げます。

## 分かったこと
1件
- 合成した原票8行では、識別子の重複により結合後の行数が10行になりました。取込時に重複を検出して停止するため、集計に同じ観測を2回用いる事態を防げます。

## 実施
| 操作 | 対象 | 結果 | 証拠 |
|---|---|---|---|
| 実装 | `harness/check_data_intake.py` | 識別子の重複検査を追加 | 3dd81fb |
| make check | round4 | 通過 | run:5f0c2a91 |

## 保存
`round4` 3dd81fb、作業ツリー差分 0件

## 残り
0件

## 判断を求める事項
0件
```

## Prose

A Japanese report to the user is written in です・ます調. The report gate flags sentences in plain style in `## 結論` and `## 分かったこと` (`ja-plain-in-report`). Research deliverables keep the である調 of their profile.

State the answer and findings in prose. Give the reason or consequence after the finding, using a connective when it helps the reader follow the reasoning. Use parallel lists for separate findings and tables for comparisons. The number and length of paragraphs depend on the question and evidence. Avoid a second summary of the conclusion, repeated hypothesis verdicts and execution logs in Findings. Follow the applicable profile and use actual exemplars for the reasoning and expression of the genre. Use the quantities and sources from the adopted research.

## Evidence

Each row of the table cites at least one item the hook can check:
- a commit hash that exists in the repository;
- a path that exists (a deleted or moved path cites the commit that removed it);
- a run receipt `run:ID`;
- a URL.

A command result comes from a receipt. Run the command through the hook, which saves the command, the exit code and the output hash, and cite the printed `run:ID`:

```bash
python3 PLUGIN_ROOT/hooks/conduct.py run -- make check
```

For repeated checks, supply each input as `--input PATH`; successful receipts remain valid for the same command, input hashes and revision. For a resumable operation, use `--step TASK:STEP` and list its outputs. Add `--external` to an external write. A failed attempt keeps its pending record. Retrieve the current target through the connector before retry.

A row whose operation is a command, such as `make check`, cites the receipt of that same command. A result of 通過, 成功, passed or succeeded requires a receipt with exit code 0. A turn that ran a command through the hook ends with the report as well. A failed command is reported as the command, its exit code and its receipt.

Use the receipt's command in Operation, execution directory or affected path in Target, and actual exit code in Result. Put the matching `run:ID` in Evidence. Give the failing step from the same run when the exit code is nonzero.

## Saved state

Use `git branch --show-current`, `git rev-parse HEAD` and `git status --porcelain` in the affected repository at the time of handback to fill Saved.

- `## 保存` names the current branch and its tip commit, and states `作業ツリー差分 N件` (`working-tree changes: N`) equal to `git status --porcelain`.
- A task with an authorized commit records it in Saved. When the lead owns integration and commits, the worker reports the actual uncommitted paths and names the lead in Remaining for the assigned integration operation. A completed routine task records its acceptance results and delivery even when another owner performs integration.
- A push or merge into main follows the user’s instruction. Cite the receipt from `git ls-remote origin refs/heads/BRANCH` and name `origin/BRANCH` for a push. The hook compares the saved remote ref and local tip.
- Record a file delivery in the original request with a line starting `delivery-authority: ` followed by JSON with `path` (absolute real path), `source` (repository path), `kind`, `extension`, `visibility`, `destination`, `repository` (absolute repository path), and `branch`. Place the artifact fields and `sha256` after `delivery: ` in Saved. The hook compares the file with the Git blob and checks the source and destination visibility. Use `markdown` with `.md` for a Markdown file.
- For a counted operation, record `completion-condition: ` in the original request with JSON fields `count`, `command`, `cwd`, and `paths` (absolute output paths). Run the command with `conduct.py run --output PATH -- CMD`, repeating `--output` for each output. Cite the receipt in Work. A grouped remaining row uses `残り361件` or `remaining 361 items`.

## Remaining work

`## 残り` counts every operation of the request that has yet to run, giving the result each operation will establish. A grouped item gives the number of operations: 478 audits requested and 117 done gives `361件`, with an item such as `- 残り361件を監査すると、規則違反の件数が確定します。`. A report with remaining work states the same count, such as `361件`, in `## 結論`.

## Decisions

A decision item asks the user for a choice that belongs to the user:
- an irreversible deletion or overwrite;
- a push or merge the user has yet to order;
- publication or sending outside the repository;
- a preference or a research specification.

Each item names the options, the recommended one and the decisive evidence or its location. State a choice that changes the result in Result as well. Approved work runs on the existing approval.

## Language

Revise the report using the prose instructions above. The hook checks the [conduct dictionary](../quality/conduct_rules.json) and the [regulated expressions](../quality/prose_rules.md).

A rule sends a report back at most twice. After that the hook lets the report through and records the violation in its ledger. `python3 hooks/conduct.py violations` prints the counts per rule.
