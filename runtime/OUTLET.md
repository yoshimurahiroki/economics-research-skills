# 要注意点一覧

要注意点一覧の提出と検査は ChatGPT（Codex）のセッションで行います。

書き手は成果物を渡す際に、本文と照合できるよう要注意点一覧も提出します。フックは文書の種類に応じて、一覧の場所と成果物名を一行で知らせます。次に、書き手は `- 節番号: 内容` の形で一件ずつ記入し、空欄に当たる節には `- 該当なし` と記します。

| 種類 | 成果物名 | 一覧のファイル名に使う識別子 | 指示を表示する場所 |
| --- | --- | --- | --- |
| `reading_notes` | 論文解説 | `reading_notes` | フックと解説の各工程 |
| `reading_deck` | 論文解説スライド | `reading_deck` | フックとスライドの各工程 |
| `research_meeting` | 会議資料 | `research_meeting` | フックと会議資料の各工程 |
| `seminar`、`short_talk` | スライド | `seminar`、`short_talk` | フックと発表の各工程 |
| `memo` | メモ | `memo` | フックとメモの各工程 |
| `paper` | 論文 | `paper` | フックと論文の各工程 |
| `public_column` | 一般向けコラム | `public_column` | フックとコラムの各工程 |
| `data_verification_sheet` | データ確認票 | `data_verification_sheet` | フックと確認票の各工程 |
| `research_handback` | 引き継ぎ書 | `research_handback` | フックと引き継ぎの各工程 |
| `work_report` | 報告 | `work_report` | フックと [REPORT](REPORT.md) |
| `handoff` | 引き継ぎ書 | `handoff` | フックと [HANDOFF](HANDOFF.md) |
| `freeform` | 回答 | `freeform`（セッション単位） | フックとチャット回答の各工程 |

一覧はプロジェクト直下の `.agents/outlet/<session>/要注意点一覧-<deliverable-slug>.md` に置きます。フックは文書を種類ごとに照合できるよう、種別の識別子を一覧のファイル名に使います。同じ種別で複数のファイルを提出するときは、ファイルごとに下のコマンドを使います。ファイルを指定すると、識別子はファイル名の拡張子を除いた部分とパスのハッシュから作られます。

```sh
ERS_CLIENT=codex python3 harness/outlet.py path --session S --deliverable work/result.md
ERS_CLIENT=codex python3 harness/outlet.py check --list LIST
ERS_CLIENT=codex python3 harness/outlet.py cross-check --list LIST --deliverable work/result.md
```

Stop は一覧の六つの節が埋まったことを確かめ、次に従来の成果物検査を実行します。その後、成果物の本文、表の各セル、図の説明に対し、一覧の各項目との共通性を調べます。文字三連と、合図語および内容を表す名詞が判定に使われます。

文書をチャットで納める場合は、フックが応答の本文と一覧の各項目を照合します。

ファイルを納める場合は、執筆票に元のファイルを記すか、返却文でその場所を示すか、成果物として登録します。Google スライドや画像化した PDF を納める場合も、会議資料や論文の元になった編集用ファイルを照合します。

Stop が成果物を受理すると、一覧の項目数を節ごとに数え、セッションのフォルダを処分します。集計先は `.agents/state/outlet-counts.json` です。同じ節に三つのセッションで項目が入ると、FX1 がその節を作業ボードに載せます。評価では `ERS_OUTLET=keep` を指定すると一覧が残ります。
