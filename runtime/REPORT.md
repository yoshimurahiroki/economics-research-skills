# Work report

A coordinator turn that changes files, runs commands or states completed work ends with this report. A worker's report to its lead uses the same report. The Stop hook checks every report with `hooks/conduct.py` against the repository and sends a failing report back for rewriting.

## Form

``要注意点一覧 `OUTLET_PATH` に，確認，頑健性，仮定，断り書き，代替説明，未確認の事項を節ごとに記入する．一覧に入れた事項と同旨・類似の記述は，報告 に入れない．一覧を報告に添えて提出し，フックが本文と一覧の各項目を照合できるようにする．``

Six headings, in this order, each once. Use the user's language. The report follows the order a reader decides in: the answer, what changed in the evidence, the work behind it, where it is saved, what comes next and what the reader decides.

| Japanese | English | Content |
|---|---|---|
| `## 結論` | `## Result` | One to three sentences: what now exists, with its numbers. |
| `## 分かったこと` | `## Findings` | `N件`, then one list item per finding: the issue ID, its effect on the issue tree and the observation that produced the effect. Begin with `ID（論点追加）:`, `ID（順位変更）:`, `ID（論点打切り）:`, `ID（仮説支持）:`, `ID（仮説修正）:` or `ID（仮説棄却）:`. In English use `ID (issue added):`, `ID (priority changed):`, `ID (issue dropped):`, `ID (hypothesis supported):`, `ID (hypothesis revised):` or `ID (hypothesis rejected):`. The original issue-plus-sentence form also works when the sentence ends by stating the hypothesis verdict. |
| `## 実施` | `## Work` | A table with the columns 操作, 対象, 結果, 証拠 (Operation, Target, Result, Evidence). One row per operation. |
| `## 保存` | `## Saved` | The branch, its tip commit and the count of working-tree changes. |
| `## 残り` | `## Remaining` | `N件` (`N items`), then one list item per remaining operation, written as a sentence that names what it will establish (〜すると〜が分かります). |
| `## 判断を求める事項` | `## Decisions` | `N件`, then one list item per decision, each with the recommended choice. |

```markdown
## 結論
P5 の取込検査9件を実装し、round4 に 3dd81fb でコミットしました。

## 分かったこと
1件
- L2（仮説棄却）：原票8行を3表から全行再現できたので、結合で行が落ちるという仮説を棄却しました。

## 実施
| 操作 | 対象 | 結果 | 証拠 |
|---|---|---|---|
| 実装 | `harness/check_data_intake.py` | 検査9件を追加 | 3dd81fb |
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

`## 結論` and each item of `## 分かったこと` are prose written by issue. State the finding first, then its reason or consequence, with the connective that names the relation (したがって, そのため, その結果, すなわち, 次に). The operation log goes in the `## 実施` table, one row per operation. The Japanese rhythm check flags three consecutive sentences with the same ending, eight or more consecutive nouns, and three consecutive sentences of 30 characters or fewer.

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

Use `git branch --show-current`, `git rev-parse HEAD` and `git status --porcelain` in the affected repository after the final commit to fill Saved.

- `## 保存` names the current branch and its tip commit, and states `作業ツリー差分 N件` (`working-tree changes: N`) equal to `git status --porcelain`.
- A finished task commits its changes to the working branch: `## 残り` states 0件 when the working tree has 0 changes, and a report with changes left counts their commit in `## 残り`.
- A push or merge into main follows the user’s instruction. Cite the receipt from `git ls-remote origin refs/heads/BRANCH` and name `origin/BRANCH` for a push. The hook compares the saved remote ref and local tip.
- Record a file delivery in the original request with a line starting `delivery-authority: ` followed by JSON with `path` (absolute real path), `source` (repository path), `kind`, `extension`, `visibility`, `destination`, `repository` (absolute repository path), and `branch`. Place the artifact fields and `sha256` after `delivery: ` in Saved. The hook compares the file with the Git blob and checks the source and destination visibility. Use `markdown` with `.md` for a Markdown file.
- For a counted operation, record `completion-condition: ` in the original request with JSON fields `count`, `command`, `cwd`, and `paths` (absolute output paths). Run the command with `conduct.py run --output PATH -- CMD`, repeating `--output` for each output. Cite the receipt in Work. A grouped remaining row uses `残り361件` or `remaining 361 items`.

## Remaining work

`## 残り` counts every operation of the request that has yet to run, with one list item each and the result it will establish after `→`: 478 audits requested and 117 done gives `361件`, with items such as `- 残り361件を監査すると、規則違反の件数が確定します。`. A report with remaining work states the same count, such as `361件`, in `## 結論`.

## Decisions

A decision item asks the user for a choice that belongs to the user:
- an irreversible deletion or overwrite;
- a push or merge the user has yet to order;
- publication or sending outside the repository;
- a preference or a research specification.

Each item names the options and the recommended one. Approved work runs on the existing approval.

## Language

Revise the report using the prose instructions above. The hook checks the [conduct dictionary](../quality/conduct_rules.json) and the [regulated expressions](../quality/prose_rules.md).

A rule sends a report back at most twice. After that the hook lets the report through and records the violation in its ledger. `python3 hooks/conduct.py violations` prints the counts per rule.
