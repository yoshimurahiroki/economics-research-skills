---
title: "研究ミーティング：18歳でのSSI打ち切りと犯罪，医療保険拡大後への延長"
date: ""
lang: ja
---

公表値とその公表値から計算した数値を用いた研究会議の見本．[英語版](meeting-en.md)．

<!-- ers-structure {"genre":"research_meeting","research_type":"empirical","language":"ja","format":"meeting","exhibit_ids":["ssi_sample","fiscal_ledger","benefit_and_crime_gaps"],"storyline_id":"ssi_removal"} -->

## 今日の議題：メディケイド比較と申請を決める

<!-- ers-slot {"slot":"agenda","primary_message_id":"agenda","message_role":"agenda","exhibit_ids":[],"quantities":[]} -->

- 前回までの合意：公表論文のコホートを比較の基準にする．
- 新しい事実：拡大年を州×年で記録した．
- 今日の問い：何を比較し，何の記録を申請するか．
- 現在の答え：拡大の有無を州×年で比較し，SSAとCJARSの接続を申請する．

## 前回の決定：公表論文のコホートを比較の基準にする

<!-- ers-slot {"slot":"previous","primary_message_id":"previous","message_role":"management_decision","exhibit_ids":[],"quantities":[]} -->

- 比較の基準：Deshpande and Mueller-Smith (2022) の1996年コホートの推定値．

## 前回からの作業：財政収支を再計算しSSA申請を準備中

<!-- ers-slot {"slot":"previous-todos","primary_message_id":"previous-todos","message_role":"management_action","exhibit_ids":[],"quantities":[]} -->

- 公表値から財政収支を再構成する：完了．
- メディケイド拡大州の一覧を作る：完了（拡大年を州×年で記録）．
- SSAへのデータ申請書の作成を続ける．

## 完了：財政費用を再計算し給付と犯罪の差を集計

<!-- ers-slot {"slot":"completed","primary_message_id":"completed","message_role":"status","exhibit_ids":[],"quantities":[]} -->

- 公表された費用項目から，打ち切り1件あたりの財政収支を再構成した．
- 公表値の時期ごとの差（受給率と所得目的の訴追確率）を表にした．

## 現在の結果：SSAとCJARSの接続申請を準備中

<!-- ers-slot {"slot":"active","primary_message_id":"active","message_role":"status","exhibit_ids":[],"quantities":[]} -->

- SSA記録とCJARSの接続申請．

## 仮説：拡大州で効果が小さければ医療保険が経路

<!-- ers-slot {"slot":"hypotheses","primary_message_id":"hypotheses","message_role":"comparison","exhibit_ids":[],"quantities":[]} -->

- 論点：医療保険の喪失は訴追の増加を説明するか．
- 現在の仮説：拡大州で打ち切り後の訴追の増加が小さい．
- 判定条件：拡大州で増加幅が小さい場合は支持．同じ増加幅では現金給付の経路を検討する．
- 検証状況：拡大年を取得し，訴追記録との接続を申請中．

## 問い：メディケイド拡大後もSSI喪失で犯罪は増えるか

<!-- ers-slot {"slot":"question","primary_message_id":"question","message_role":"question","exhibit_ids":[],"quantities":[],"meeting_evidence":{"premise_required":false}} -->

医療保険改革法（ACA）によるメディケイド拡大の後でも，18歳での補足的保障所得（SSI）の打ち切りは成人後の犯罪を増やすか．

## 記述統計：打ち切りで年10,000ドルの給付を失う

<!-- ers-slot {"slot":"descriptive_summary","primary_message_id":"descriptive_summary","message_role":"definition","exhibit_ids":["ssi_sample"],"quantities":[{"id":"annual_benefit_loss","role":"main"}],"meeting_evidence":{"premise_required":false,"reading":"direct","panel":"single"}} -->

| 項目 | 値 |
|---|---:|
| 18歳の再審査で受給を失う割合 | 約40% |
| 失う給付額 | 年10,000ドル近く |
| 成人後に刑事司法に関与する割合（近年のコホート） | 約40% |
| CJARSがカバーする人口 | 約50% |

## 識別：境界を維持し拡大の有無を州×年で比べる

<!-- ers-slot {"slot":"identification","primary_message_id":"identification","message_role":"comparison","exhibit_ids":[],"quantities":[],"meeting_evidence":{"premise_required":true}} -->

- 前提：公表推定との比較には1996年8月22日の境界をそのまま使い，延長部分はメディケイド拡大の州×年の違いで比較する．

## 主な推定結果：執行費用が節約の84%を相殺する

<!-- ers-slot {"slot":"main_estimate","primary_message_id":"main_estimate","message_role":"estimate","exhibit_ids":["fiscal_ledger"],"quantities":[{"id":"ssi_saving","role":"main"},{"id":"medicaid_saving","role":"main"},{"id":"tax_gain","role":"main"},{"id":"gross_saving","role":"main"},{"id":"police_court_cost","role":"main"},{"id":"incarceration_cost","role":"main"},{"id":"enforcement_cost","role":"main"},{"id":"net_government_saving","role":"main"},{"id":"victim_cost","role":"main"},{"id":"social_loss","role":"main"},{"id":"enforcement_offset","role":"main"}],"meeting_evidence":{"premise_required":false,"reading":"direct","panel":"single"}} -->

打ち切り1件あたりの財政収支を，公表された項目から再構成した．

| 項目 | 金額 |
|---|---:|
| 節約（SSI 37,700 + メディケイド 8,400 + 税収 3,000） | 49,100ドル |
| 執行費用（警察・裁判 10,800 + 収監 30,200） | 41,000ドル |
| 政府の純節約 | 8,100ドル |
| 執行費用が相殺する節約の割合 | 84% |
| 被害者費用 | 85,600ドル |
| 社会全体の純損失 | 77,500ドル |

執行費用が節約の84%を相殺する．

## 効果の時間構造：給付の差が縮む間に犯罪の差は広がる

<!-- ers-slot {"slot":"event_study","primary_message_id":"event_study","message_role":"estimate","exhibit_ids":["benefit_and_crime_gaps"],"quantities":[{"id":"early_income_crime_gap","role":"main"},{"id":"late_income_crime_gap","role":"main"}],"meeting_evidence":{"premise_required":false,"reading":"interpretation","panel":"exhibit_interpretation"}} -->

| 時期 | SSI受給率の差 | 所得目的の訴追確率の差 |
|---|---:|---:|
| 1997–2001年 | 45%ポイント | 3.6%ポイント |
| 2007–2012年 | 14%ポイント | 5.7%ポイント |

- 観測：受給率の差は縮み，所得目的の訴追確率の差は広がる．
- 解釈：犯罪の差は当期の受給率の差と逆方向に動く．
- 研究上の含意：打ち切り時とその後の所得の経路を比較する．

## 経済機構：犯罪は打ち切り時の所得喪失に反応

<!-- ers-slot {"slot":"mechanism","primary_message_id":"mechanism","message_role":"mechanism","exhibit_ids":[],"quantities":[],"meeting_evidence":{"premise_required":true}} -->

犯罪の反応は打ち切り時の所得喪失から生じる．現在の受給の差が縮まる間も犯罪の差は拡大する．

- 前提：1996年コホートはメディケイド拡大の前に打ち切られたため，打ち切りは現金と医療保険を同時に奪った．SSIの打ち切り廃止が直接の政策手段となる．

## 追加の仕様比較：複数の帯域幅で推定結果が一致する

<!-- ers-slot {"slot":"additional","primary_message_id":"additional","message_role":"comparison","exhibit_ids":[],"quantities":[],"meeting_evidence":{"premise_required":false}} -->

- 公表論文の頑健性：共変量調整前の推定，ノンパラメトリック推定，幅広いバンド幅で結果が一致する．
- 後期の効果は3分の1ずつ，所得目的の犯罪の訴追歴がある者，それ以外の訴追歴がある者，訴追歴ゼロで正規就労していた者から生じる．

## 議論：メディケイド拡大の有無を州×年で比較

<!-- ers-slot {"slot":"discussion","primary_message_id":"discussion","message_role":"management_decision","exhibit_ids":[],"quantities":[]} -->

- 延長の比較単位：州×年のメディケイド拡大の有無．
- 主な帰結：所得目的の訴追と年間の収監確率．

## 採用した判断：所得目的の訴追件数を主な帰結にする

<!-- ers-slot {"slot":"decisions","primary_message_id":"decisions","message_role":"management_decision","exhibit_ids":[],"quantities":[]} -->

- 採用する主張：1996年の境界で識別する．主な帰結は所得目的の訴追件数．
- 修正する主張・論拠：現金と医療保険の経路を州×年の比較で調べる．
- 追加検証の論点：拡大州で訴追の増加は小さいか．
- 継続する作業：SSAへの接続申請と拡大年の対応表．
- 中止・変更する作業：年間収監確率を副次的な帰結に移す．
- 次の担当・期限・成果物：研究チーム，2026-12-18，申請書と対応表．
- 次回までに達成する状態：接続を申請し，州×年の比較対象が確定する．

## 次のTo Do：データを申請し拡大州×年を整理

<!-- ers-slot {"slot":"next","primary_message_id":"next","message_role":"management_action","exhibit_ids":[],"quantities":[]} -->

- 作業：SSAへのデータ申請書を提出
- 担当：研究チーム
- 期限：2026-12-18
- 成果物：提出済み申請書

- 作業：拡大年と公表推定値を照合
- 担当：研究チーム
- 期限：2026-12-18
- 成果物：州×年の対応表
