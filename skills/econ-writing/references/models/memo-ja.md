# メモ：18歳でのSSI打ち切りを廃止する

見本の政策メモ（日本語）．根拠：Deshpande and Mueller-Smith (2022), *Quarterly Journal of Economics* 137(4)．[memo-en.md](memo-en.md) と同じ内容である．

**宛先：** 障害福祉政策委員会　**差出：** 研究チーム

<!-- ers-structure {"genre":"memo","research_type":"general","language":"ja","format":"markdown","exhibit_ids":["fiscal_ledger"],"storyline_id":"ssi_removal"} -->

## 提言

<!-- ers-slot {"slot":"recommendation","primary_message_id":"recommendation","message_role":"answer","supporting_slots":["decision_requested"],"exhibit_ids":[],"quantities":[{"id":"monthly_earnings_threshold","role":"main"},{"id":"net_government_saving","role":"summary"},{"id":"social_loss","role":"summary"}]} -->

18歳時の医学的再審査で補足的保障所得（SSI）を打ち切る制度を廃止し，給付の終了は既存の所得基準に委ねる．所得が基準額（2021年に視覚障害者以外で月1,310ドル）を超えると給付は終わる．打ち切り1件で政府は20年間に執行費用を差し引いて8,100ドルを節約するが，打ち切られた若者が所得を得るために犯罪に向かうため，社会全体では77,500ドルの損失となる．

## 犯罪・就労への影響

<!-- ers-slot {"slot":"evidence","primary_message_id":"evidence","message_role":"estimate","supporting_slots":["comparison"],"exhibit_ids":[],"quantities":[{"id":"charges_kept","role":"main"},{"id":"charges_removed","role":"main"},{"id":"incarceration_kept","role":"main"},{"id":"incarceration_removed","role":"main"},{"id":"illicit_income_charge_change","role":"main"},{"id":"steady_employment_change","role":"main"},{"id":"late_income_crime_gap","role":"main"},{"id":"early_income_crime_gap","role":"main"}]} -->

推定では，成人基準の再審査を割り当てた誕生日の境界をはさんで，直前と直後の若者を比較する．18歳で打ち切られた若者は，以後20年間に20%多く刑事訴追され（1人2.04件から2.50件），年間の収監確率は60%上がった（4.7%から7.6%）．

これらは境界で制度によって打ち切られる受給者を対象としたIV推定値であり，第一段階は打ち切り確率の36ポイントの上昇である．

打ち切られた若者は，失った所得を就労よりも犯罪で補った．打ち切りは，所得目的の違法行為で訴追される確率を9.3%ポイント，最低賃金水準の安定就労に就く確率を4.4%ポイント高めた．

効果は持続した．受給率の差は45%ポイントから14%ポイントへ縮み，所得目的の訴追確率の差は最初の5年間の3.6%ポイントから20年後の5.7%ポイントへ拡大した．そのため，犯罪の増加は打ち切り時の所得喪失に由来する．

## 打ち切り1件あたりの財政収支（1997–2017年）

<!-- ers-slot {"slot":"fiscal","primary_message_id":"fiscal","message_role":"estimate","exhibit_ids":["fiscal_ledger"],"quantities":[{"id":"ssi_saving","role":"main"},{"id":"medicaid_saving","role":"main"},{"id":"tax_gain","role":"main"},{"id":"gross_saving","role":"main"},{"id":"police_court_cost","role":"main"},{"id":"incarceration_cost","role":"main"},{"id":"net_government_saving","role":"main"},{"id":"victim_cost","role":"main"},{"id":"social_loss","role":"main"}]} -->

警察・裁判・収監の費用は節約の84%を相殺し，被害者の費用を加えると，政府の純節約8,100ドルは社会全体で77,500ドルの損失になる．

| 項目 | 金額 |
|---|---:|
| SSIの節約 | 37,700ドル |
| メディケイドの節約 | 8,400ドル |
| 税収の増加 | 3,000ドル |
| **節約の合計** | **49,100ドル** |
| 警察・裁判の費用 | −10,800ドル |
| 収監の費用 | −30,200ドル |
| **政府の純節約** | **8,100ドル** |
| 被害者の費用 | −85,600ドル |
| **社会全体の純損益** | **−77,500ドル** |

## 負担の分布と費用対効果

<!-- ers-slot {"slot":"incidence","primary_message_id":"incidence","message_role":"consequence","exhibit_ids":[],"quantities":[{"id":"mvpf","role":"main"},{"id":"mvpf_with_victims","role":"main"}]} -->

打ち切りで増える収監は，黒人の若者と親の所得が低い若者に集中し，収監の既存の格差を広げる．

若年SSIの公的資金の限界価値（marginal value of public funds，MVPF）は5.6である．政府の純費用1ドルあたり，受給者に5.6ドルの価値が届き，被害の回避額を加えると16.1になる．
