# Handoff between agents

A lead hands work to another agent with a brief. A lead is the user's supervising assistant or an ERS lead. An agent is a Codex stage or an ERS worker. The nine-heading form below applies when a formal brief is requested, as for a delegation series; any other handoff states the original request, the adopted facts, the inputs, the files the agent writes, the operations, the done condition and where to return, in the headings the work needs. `python3 hooks/conduct.py brief FILE` checks a formal brief. A brief that names a report path asks for the report in the form of [REPORT](REPORT.md); `python3 hooks/conduct.py report FILE --repo DIR` checks that report's claims against receipts and the repository it describes.

## Brief

For a formal deliverable that requires a caution list, follow [OUTLET](OUTLET.md). Keep the conditions, comparisons and evidence needed for the receiving agent's decision in the brief.

A formal brief has nine headings, in this order, each once. The brief carries the work plan of one issue. Name the decision, the question that governs it and the result that would reverse or change the decision. Specify the evidence needed for that result and where the agent can obtain it. A routine task uses its established operations and acceptance conditions.

Fill the template below from the current worksheet or task card.

- Copy the original request into Goal. Describe the operation to be performed and the answer it will establish. Put the adopted decision and its source in Settled.
- Give the question and decision under Issues and hypotheses; for exploratory work, prioritize the comparison or observation that would change the answer. For routine work, give the facts and acceptance conditions.
- Use the recorded input revisions in Inputs, with the location of the decisive evidence, and the approved write paths in Scope.
- Start Operation with the recorded next action. Put execution checks in Done when. In Return, specify the finding or choice the lead needs and the comparison or evidence that establishes it; give the report path and the form in REPORT.

Validate and hand over the same saved brief. Reuse a successful receipt when the command, input hashes and revision match.

For example, an exploratory brief for a decision about service expansion names the cost of 10 per period as the established threshold, requests the revenue estimate at the proposed capacity, and asks the worker to return the preferred capacity and the comparison that establishes it. Give the location of the demand data and the conditions that define that comparison in Inputs and Settled.

| Japanese | English | Content |
|---|---|---|
| `## 目的` | `## Goal` | The user's request, quoted verbatim in a `>` block, then the line `出典：ユーザー（YYYY-MM-DD）` (`Source: user (YYYY-MM-DD)`), then the work to perform and the decision it serves. The source line marks the quote as the user's words, which the regulated-expression check leaves as written. |
| `## 区分` | `## Mode` | One line, `定型：根拠` or `探索：根拠` (`Routine: basis` or `Exploratory: basis`). For 定型 give the location of the existing form and its check. For 探索 give the question whose best approach the task will search. |
| `## 論点と仮説` | `## Issues and hypotheses` | For 定型, give the issue, hypothesis and 判定条件 (decided by). For 探索, write `論点：問い` and `決めること：判断` (`Question:` and `Decision:`) on separate lines. Specify the comparison that could change the decision and the evidence needed to judge it. |
| `## 確定事項` | `## Settled` | Decisions already made, each with its date and source. Name the adopted result and the premises the agent uses. |
| `## 入力` | `## Inputs` | Files, commits, data and versions, as paths or hashes. Identify the results, tables or source sections that determine the answer. |
| `## 担当範囲` | `## Scope` | The files and directories the agent writes. Consult other paths as inputs; write to the assigned paths. |
| `## 操作` | `## Operation` | Numbered operations, in execution order. |
| `## 完了条件` | `## Done when` | List items, each one a check the hook or a command can decide: a file exists, a command exits 0, a count equals N. For 探索, require `python3 harness/research_task.py explore FILE` with the record path and follow [the exploration procedure](../skills/project-work/references/exploration.md). |
| `## 返却` | `## Return` | The report path and the statement that the report follows `runtime/REPORT.md`. Specify the central judgment and its decisive evidence together, and any decision needed for integration. |

```markdown
## 目的
> 集計に使うデータの識別子が一意になるよう、取込時の検査を追加してください。

出典：ユーザー（2026-11-20）

重複した識別子で観測の行数が増える事態を取込時に防ぐ。

## 区分
定型：既存の取込検査とその回帰テストを使う。

## 論点と仮説
- 論点：識別子が重複した原票の取込を停止できるか。
- 仮説：取込時の一意性検査で重複を検出できる。
- 判定条件：一意な識別子の原票を受理し、重複した識別子の原票を拒否する。

## 確定事項
- 2026-11-20 ユーザー: 識別子の単位は観測主体と年の組である。

## 入力
- `data/input.csv`（識別子と年の列）
- `round4` 981991e（取込検査）

## 担当範囲
- `harness/check_research_smoke.py`
- `harness/tests/test_report_forms.py`

## 操作
1. 一意な原票と重複した原票を使うテストを作る。
2. 取込検査で識別子の一意性を確かめる。

## 完了条件
- 両方の原票を使う回帰テストが終了コード0で終わる。

## 返却
`work/intake-report.md`、`runtime/REPORT.md` の形式。
取込の判定結果と検査が扱う識別子の単位を報告する。
```

## Template

Copy the block below into the brief file and replace each `<...>`. Keep the nine headings in this order. For an exploratory task, write the 論点 and 決めること lines under 論点と仮説 and the `research_task.py explore` check under 完了条件, as the table above describes.

```markdown
## 目的
> <ユーザーの依頼を一字一句そのまま引用する>

出典：ユーザー（<YYYY-MM-DD>）

<実施する作業と、それによって決めることを書く。>

## 区分
定型：<既存の型の場所と、その検査>

## 論点と仮説
- 論点：<1つの問い>
- 仮説：<1つの仮説>
- 判定条件：<仮説を支持する条件と、修正する条件>

## 確定事項
- <YYYY-MM-DD> <決めた人>: <決定>

## 入力
- `<パスまたはハッシュ、判断に用いる箇所>`

## 担当範囲
- `<書いてよいファイルとディレクトリ>`

## 操作
1. <実行順の操作>

## 完了条件
- <終了コード0で終わるコマンド、そろうファイル、Nに等しい件数>

## 返却
`<報告のパス>`、`runtime/REPORT.md` の形式。
<返却する判断・結果とその根拠。>
```

## Return

Start the work report with the central judgment and its decisive evidence in the same paragraph. Develop the findings in the order needed for the lead's decision. For a research task, put hypothesis verdicts, issue IDs and the history of adopted decisions in the exploration record and cite the relevant entries. For a delivery or implementation task, give counts in the opening when they establish acceptance. Name the brief's open operations, open done-when items and assigned integration, with the receiving owner, and list the choices that belong to the lead or the user, each with the recommended option. Give the lead the answer, evidence and report path in the conversation; keep the formal report at the return path.

## Settled decisions

A settled decision stays as given in the brief. The agent applies it, and a conflict between a settled decision and the data is a decision item in the report.
