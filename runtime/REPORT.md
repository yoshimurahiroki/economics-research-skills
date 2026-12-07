# Work report

A report or answer leads with the conclusion and the comparison that decides it. Use the six-section form below when the user or a brief's Return section asks for a formal work report; it is also the form for a worker's return when the brief names this file. The Stop hook checks every report and reply for claims the record can contradict (see Evidence).

A conversation answer follows [WRITING](WRITING.md): give the answer and decisive evidence, with a next action when the user needs one. Give the delivery path when the user needs to open the artifact. Research memos, papers and slides follow their own genres; their introductions, result sections and figures convey research findings. Save a formal report at the requested path. In the conversation, use the report's answer and decisive evidence together; reproduce its six sections when the user asks for the formal report in the conversation.

## Form

For a formal deliverable that requires a caution list, follow [OUTLET](OUTLET.md). Keep each condition, comparison and result needed for the reader's judgment in the report beside the claim it qualifies.

Decide the answer before drafting. Use the original question, the adopted results and the decision the reader faces. Start with the finding or recommendation and the comparison, estimate or reasoning that establishes it in the same paragraph, and state the conditions that determine its interpretation there. Develop the argument paragraph by paragraph: each answers a question raised by the result or the preceding paragraph. For a delivery or implementation report, explain what the change does and why it meets the requested outcome. Counts belong in the opening when they establish that outcome, as in coverage audits or acceptance tests.

A formal report uses six headings, in this order, in the user's language. Give each section that has content for the reader and leave out the others.

| Japanese | English | Content |
|---|---|---|
| `## 結論` | `## Result` | Lead with the answer and its decisive evidence in the same paragraph. When the reader must choose, give the recommended choice and its reason here. Give file or test counts when they answer the request. |
| `## 分かったこと` | `## Findings` | Develop the reasoning in paragraphs; use separate items for independent findings. State each result, the comparison that establishes it and its consequence for the question. Use the exploration record for issue IDs, hypothesis verdicts, changes in priority and the history of adopted decisions. Cite the relevant entries when they support a finding. |
| `## 実施` | `## Work` | The operations, counts of analyses and checks, and their evidence, as a table of 操作, 対象, 結果, 証拠 (Operation, Target, Result, Evidence) or as prose. Refer to existing ledgers and the exploration record for hypothesis decisions and cite the receipts of the commands it reports. |
| `## 保存` | `## Saved` | Where the work is saved: the branch and commit, delivery paths and authorized integration state. |
| `## 残り` | `## Remaining` | The outstanding operations, each with what it will establish, and the receiving owner for an authorized transfer of work. Omit the section when nothing remains. |
| `## 判断を求める事項` | `## Decisions` | Each decision that belongs to the user, its options, the recommended choice and the evidence or its location. Omit the section when there is none. |

For an empirical finding, give the population, outcome, comparison and period needed to understand the estimate. Give its direction and magnitude in the original units; use the baseline, cost or threshold that governs the decision. Compare each consequential mechanism's predicted outcome with the observed outcome. Report the supported predictions, the contradicted predictions and the observations that agree with both. When those shared observations govern a choice between mechanisms, identify the additional outcome whose predicted value changes across the mechanisms. Keep the identifying conditions, measured precision, adverse evidence and sensitivity results that affect interpretation near the finding. For a theoretical result, explain the assumptions, relation that yields the conclusion, and the setting in which the implication changes. For a method choice, compare the consequences of the relevant specifications for the question. Return to the research procedure when the required evidence is absent. Use the adopted inference and robustness results from that procedure; the order of presentation follows the question. For an execution confirmation, give the completed operation and acceptance evidence.

For example, given a constructed comparison of a proposed service expansion, a net gain of 2 per period under the current cost of 10 and projected revenue of 12 supports expansion. A revenue estimate that falls below 10 reverses the decision. The report gives this comparison and its economic meaning; the estimate files and run evidence follow it.

```markdown
## 結論
取込時に重複した識別子を検出します。識別子の重複による結合後の行数の増加を防げます。

## 分かったこと
合成した原票8行では、識別子の重複により結合後の行数が10行になりました。取込時に重複を検出して停止するため、集計に同じ観測を2回用いる事態を防げます。

## 実施
| 操作 | 対象 | 結果 | 証拠 |
|---|---|---|---|
| 実装 | `harness/check_research_smoke.py` | 識別子の重複検査を追加 | 3dd81fb |
| make check | round4 | 通過 | run:5f0c2a91 |

## 保存
`round4` 3dd81fb
```

## Prose

A Japanese report to the user is written in です・ます調. Research deliverables keep the である調 of their profile.

### 表記

Write reports and replies to the user, and every worker's return, in Japanese; a research deliverable follows the language its request names. Keep code, commands, paths, identifiers, option names, software and package names, and abbreviations established in economics (DiD, IV, RD, ATT, SCM, HonestDiD) in Latin script. Write loanwords established in Japanese in katakana (データ、モデル、テスト、ファイル、コミット、ワークツリー、プロファイル). Write the other words in Japanese, choosing the term a Japanese economist uses (推定、識別、処置群、頑健性). `hooks/conduct.py` returns a report or reply whose prose is mostly English (`REPORT_LANGUAGE`); `ERS_REPORT_LANGUAGE=en` sets English for an English-speaking user.

State the answer and its reason together. Follow the next question raised by that answer with the comparison that resolves it. Keep estimates, interpretation and identifying conditions together; use parallel lists for independent findings and tables for comparisons. The number and length of paragraphs depend on the question and evidence. Order the argument by the question and draw its evidence from the exploration record. Follow the applicable profile and use actual exemplars for the reasoning and expression of the genre. Use the quantities and sources from the adopted research.

## Evidence

The hook compares what a report or reply claims with the record:
- a cited `run:ID` exists and its command, exit code and output hash match the claim; a claim that a check passed cites a receipt with exit code 0;
- a commit, push, merge into main or delivery that the report states has happened in the repository;
- a source or artifact path the report cites or says it created exists, resolved from the report's directory, the working directory and the repository root.

A command result comes from a receipt. Run the command through the hook, which saves the command, the exit code and the output hash, and cite the printed `run:ID`:

```bash
python3 PLUGIN_ROOT/hooks/conduct.py run -- make check
```

For repeated checks, supply each input as `--input PATH`; successful receipts remain valid for the same command, input hashes and revision. For a resumable operation, use `--step TASK:STEP` and list its outputs. Add `--external` to an external write. A failed attempt keeps its pending record. Retrieve the current target through the connector before retry. A failed command is reported as the command, its exit code and its receipt, with the failing step from the same run.

## Saved state

State what was saved and where; the hook checks the claims.

- A commit the report says it made names a commit that exists. A push cites the receipt from `git ls-remote origin refs/heads/BRANCH` and names `origin/BRANCH`; the hook compares the remote ref with the local tip. A merge into main follows the user's instruction and the branch contains the tip.
- Record a file delivery in the original request with a line starting `delivery-authority: ` followed by JSON with `path` (absolute real path), `source` (repository path), `kind`, `extension`, `visibility`, `destination`, `repository` (absolute repository path), and `branch`. Put the artifact fields and `sha256` on a line starting `delivery: ` in the report. The hook compares the file with the Git blob and checks the source and destination visibility. Use `markdown` with `.md` for a Markdown file.
- For a counted operation, record `completion-condition: ` in the original request with JSON fields `count`, `command`, `cwd`, and `paths` (absolute output paths). Run the command with `hooks/conduct.py run --output PATH -- CMD`, repeating `--output` for each output. Cite the receipt. While operations remain, state the count as `残り361件` or `remaining 361 items`; 478 audits requested and 117 done gives 361.

## Decisions

A decision item asks the user for a choice that belongs to the user:
- an irreversible deletion or overwrite;
- a push or merge the user has yet to order;
- publication or sending outside the repository;
- a preference or a research specification.

Each item names the options, the recommended one and the decisive evidence or its location. State a choice that changes the result in the opening as well. Approved work runs on the existing approval.

## Language

Revise the report using the prose instructions above. The hook applies the rules of the [conduct dictionary](../quality/conduct_rules.json) and the [regulated expressions](../quality/prose_rules.md) whose delivery action is `flag` (the rule's `delivery_action`, or its `action` where it sets none). A rule sends a report back at most twice; after that the hook lets it through.
