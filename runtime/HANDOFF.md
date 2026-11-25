# Handoff between agents

A lead hands work to another agent with a brief, and the agent submits a work report in the form of [REPORT](REPORT.md). A lead is the user's supervising assistant or an ERS lead. An agent is a Codex stage or an ERS worker. `python3 hooks/conduct.py brief FILE` checks a brief. `python3 hooks/conduct.py report FILE --repo DIR` checks a report against the repository it describes.

## Brief

``要注意点一覧 `OUTLET_PATH` に，確認，頑健性，仮定，断り書き，代替説明，未確認の事項を節ごとに記入する．一覧に入れた事項と同旨・類似の記述は，引き継ぎ書 に入れない．一覧を引き継ぎ書に添えて提出し，フックが本文と一覧の各項目を照合できるようにする．``

Nine headings, in this order, each once. The brief carries the work plan of one issue: the task mode, the question it answers, the decision it serves, the sources, the output and the done-when checks.

Fill the template below from the current worksheet or task card.

- Copy the original request into Goal. Put the adopted decision and its source in Settled.
- Use the recorded input revisions in Inputs and the approved write paths in Scope.
- Start Operation with the recorded next action. Carry the result path and the condition for accepting it into Done when and Return.

Validate and hand over the same saved brief. Reuse a successful receipt when the command, input hashes and revision match.

| Japanese | English | Content |
|---|---|---|
| `## 目的` | `## Goal` | The user's request, quoted verbatim in a `>` block, then the line `出典：ユーザー（YYYY-MM-DD）` (`Source: user (YYYY-MM-DD)`), then the goal in one sentence. The source line marks the quote as the user's words, which the regulated-expression check leaves as written. |
| `## 区分` | `## Mode` | One line, `定型：根拠` or `探索：根拠` (`Routine: basis` or `Exploratory: basis`). For 定型 give the location of the existing form and its check. For 探索 give the question whose best approach the task will search. |
| `## 論点と仮説` | `## Issues and hypotheses` | For 定型, give the issue, hypothesis and 判定条件 (decided by). For 探索, write `論点：問い` and `決めること：判断` (`Question:` and `Decision:`) on separate lines. |
| `## 確定事項` | `## Settled` | Decisions already made, each with its date and source. The agent builds on them as given. |
| `## 入力` | `## Inputs` | Files, commits, data and versions, as paths or hashes. |
| `## 担当範囲` | `## Scope` | The files and directories the agent writes. The agent inspect every other path and writes none of them. |
| `## 操作` | `## Operation` | Numbered operations, in execution order. |
| `## 完了条件` | `## Done when` | List items, each one a check the hook or a command can decide: a file exists, a command exits 0, a count equals N. For 探索, require `python3 harness/research_task.py explore FILE` with the record path and follow [the exploration procedure](../skills/project-work/references/exploration.md). |
| `## 返却` | `## Return` | The report path and the statement that the report follows `runtime/REPORT.md`. |

```markdown
## 目的
> 実証経済学のデータ分析スキル集をデータ整理と分析フローのスキルに反映させてください

出典：ユーザー（2026-11-20）

スキル集第1〜4章の操作を ERS の検査と記入例に組み込む。

## 区分
定型：`skills/project-work/templates/research-task.md` のカードを使い、`harness/research_task.py` で検査する。

## 論点と仮説
- 論点：第1〜4章の操作に対応する ERS の検査と記入例はどれか。
- 仮説：P5 はキー、結合、標本の操作を検査する。
- 判定条件：操作表の各行に ERS の file:line があれば支持し、対応箇所を探した結果で修正する。

## 確定事項
- 2026-11-20 ユーザー: Codex が実装し、Claude がレビューする。

## 入力
- `data/empirical-economics-data-analysis-skills.md`
- `round4` 981991e

## 担当範囲
- `skills/econ-data/`
- `harness/check_data_intake.py`

## 操作
1. 第1〜4章の操作を1行ずつ表にする。
2. Gap 列が partial か missing の行を実装する。

## 完了条件
- `make check` が exit 0 で終わる。
- 操作表の全行に ERS の file:line がある。

## 返却
`work/inventory4/P10a-execution.md`、`runtime/REPORT.md` の形式。
```

## Template

Copy the block below into the brief file and replace each `<...>`. Keep the nine headings in this order. For an exploratory task, write the 論点 and 決めること lines under 論点と仮説 and the `research_task.py explore` check under 完了条件, as the table above describes.

```markdown
## 目的
> <ユーザーの依頼を一字一句そのまま引用する>

出典：ユーザー（<YYYY-MM-DD>）

<目的を1文で書く。>

## 区分
定型：<既存の型の場所と、その検査>

## 論点と仮説
- 論点：<1つの問い>
- 仮説：<1つの仮説>
- 判定条件：<仮説を支持する条件と、修正する条件>

## 確定事項
- <YYYY-MM-DD> <決めた人>: <決定>

## 入力
- `<パスまたはハッシュ>`

## 担当範囲
- `<書いてよいファイルとディレクトリ>`

## 操作
1. <実行順の操作>

## 完了条件
- <終了コード0で終わるコマンド、そろうファイル、Nに等しい件数>

## 返却
`<報告のパス>`、`runtime/REPORT.md` の形式。
```

## Return

The report is a work report. Its `## 残り` counts the brief's operations and done-when items that are still open. Its `## 判断を求める事項` lists the choices that belong to the lead or the user, each with the recommended option.

## Settled decisions

A settled decision stays as given in the brief. The agent applies it, and a conflict between a settled decision and the data is a decision item in the report.
