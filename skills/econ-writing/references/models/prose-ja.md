# 福祉は犯罪を防ぐか：18歳でSSIを打ち切られた若者

見本文章（日本語）。出典：Deshpande and Mueller-Smith (2022), *Quarterly Journal of Economics* 137(4), 2263–2307．段落と数値は [prose-en.md](prose-en.md) と対応する．

## 要旨

<!-- ers-slot {"slot":"abstract","primary_message_id":"abstract","message_role":"answer","exhibit_ids":[],"quantities":[{"id":"incarceration_kept","role":"main"},{"id":"incarceration_removed","role":"main"},{"id":"mvpf","role":"main"}]} -->

本稿は，1996年の福祉改革を用いて受給打ち切りの効果を推定する．改革は，補足的保障所得（Supplemental Security Income，SSI）を受給する若者のうち，1996年8月22日以降に18歳となる者に成人基準の審査を課した．それ以前の対象者には，従来の移行手続きを適用した．この誕生日の境界に回帰不連続デザインを適用し，社会保障局の記録と刑事司法の行政記録を接続して分析すると，18歳での受給打ち切りは以後20年間の刑事訴追を20%増やす．所得目的の犯罪による訴追は60%増え，年間の収監確率は4.7%から7.6%へ上昇する．打ち切られた若者の刑事訴追の増加は，両群のSSI受給率の差が縮んだ後も続く．不利な立場の若者が失った所得を合法的な手段で補えば，給付を削減した政府は財政支出を節約できる．警察・裁判・収監の費用は打ち切りによる財政上の節約の84%を相殺し，若年SSIの公的資金の限界価値（marginal value of public funds，MVPF）は5.6である．

## 1. はじめに

<!-- ers-slot {"slot":"introduction","primary_message_id":"introduction","message_role":"question","exhibit_ids":[],"quantities":[]} -->

<!-- ers-move {"slot":"intro_motivation","primary_message_id":"intro_motivation","message_role":"question","exhibit_ids":[],"quantities":[{"id":"annual_benefit_loss","role":"main"}]} -->

政府は，若年成人への現金給付を削減すれば，削減が誘発する行動の費用を上回る財政上の節約が得られるという前提に立つ．若者が失った所得を犯罪で補うと，刑事司法の支出が増え，政府に残る節約は小さくなる．節約は警察・裁判・収監の支出として公的予算に戻り，残りの損失は犯罪被害者が負担する．米国のSSIは，この前提を直接検証できる制度である．SSIは，障害のある低所得の児童120万人の家計を支えている．受給者は18歳で成人の医学的基準により再審査され，約40%が受給資格を失い，年10,000ドル近い給付を失う．

<!-- ers-move {"slot":"intro_method","primary_message_id":"intro_method","message_role":"comparison","exhibit_ids":[],"quantities":[]} -->

識別には1996年の福祉改革を用いる．1996年8月22日以降に18歳となった若者は成人基準で受給資格を再審査され，それ以前に18歳となった若者は成人のSSIへ移行し，審査率はほぼゼロであった．誕生日は改革の18年前に決まっており，家計の割当は生年月日で決まった．境界を越えると，18歳での医学的再審査を受ける確率はほぼ0%から約90%へ上がり，受給を打ち切られる確率は36%ポイント上がる．本稿は，刑事司法行政記録システム（Criminal Justice Administrative Records System，CJARS）を使う．社会保障局の給付・所得記録をこの記録と接続し，各コホートを18歳から38歳まで追跡する．

<!-- ers-move {"slot":"intro_findings","primary_message_id":"intro_findings","message_role":"answer","exhibit_ids":[],"quantities":[{"id":"charges_kept","role":"main"},{"id":"charges_removed","role":"main"},{"id":"incarceration_kept","role":"summary"},{"id":"incarceration_removed","role":"summary"}]} -->

本稿は，18歳での受給打ち切りが，財政上の節約の大半を打ち消すほど犯罪を増やすことを示す．打ち切られた若者の刑事訴追は，以後20年間で20%増え，1人あたり2.04件から2.50件となる．増加は窃盗，住居侵入，詐欺，売春など所得を目的とする犯罪に集中し，これらの訴追は60%増える．それ以外の訴追の増加は10%である．年間の収監確率は4.7%から7.6%へ60%上昇し，女性では220%上昇する．

<!-- ers-move {"slot":"intro_findings","primary_message_id":"intro_findings","message_role":"answer","exhibit_ids":[],"quantities":[{"id":"illicit_income_charge_change","role":"main"},{"id":"steady_employment_change","role":"main"},{"id":"early_income_crime_gap","role":"main"},{"id":"late_income_crime_gap","role":"main"},{"id":"ssi_saving","role":"main"},{"id":"medicaid_saving","role":"main"},{"id":"tax_gain","role":"main"},{"id":"gross_saving","role":"main"},{"id":"police_court_cost","role":"main"},{"id":"incarceration_cost","role":"main"},{"id":"net_government_saving","role":"main"},{"id":"victim_cost","role":"main"},{"id":"social_loss","role":"main"},{"id":"mvpf","role":"summary"},{"id":"mvpf_with_victims","role":"main"}]} -->

打ち切り後に所得を補う手段では，犯罪が就労を上回る．打ち切りは，所得目的の違法行為で訴追される確率を9.3%ポイント高め，最低賃金水準の安定就労に就く確率は4.4%ポイント高める．所得目的の訴追確率に現れた打ち切りの効果は，両群の受給率の差が縮小した後も続く．2007–2012年にはSSI受給率の差は14%ポイントまで縮むが，所得目的の訴追確率の差は3.6%ポイントから5.7%ポイントへ広がる．若年期の所得喪失が成人期の犯罪の経路を決める．

打ち切りの財政収支は，政府が給付と医療保険で節約した額と税収の増加額から，刑事司法の支出を差し引いて求める．打ち切り1件あたり，政府はSSIで37,700ドル，メディケイドで8,400ドルを節約し，税収は3,000ドル増え，節約は計49,100ドルとなる．打ち切りによって警察・裁判の費用が10,800ドル，収監の費用が30,200ドル生じる．政府に残る節約は8,100ドルである．被害者費用85,600ドルを差し引くと，打ち切り1件で社会は77,500ドルを失う．若年SSIのMVPFは5.6，被害の回避額を加えると16.1である．

<!-- ers-move {"slot":"contribution","primary_message_id":"contribution","message_role":"contribution","exhibit_ids":[],"quantities":[{"id":"mvpf","role":"summary"}]} -->

この結果は，18歳での受給打ち切りを支える財政上の根拠を覆す．先行研究は，公的扶助の受給資格が元受刑者の再犯を減らすこと（Yang 2017）や，一時的な現金給付が暴力犯罪を減らすこと（Palmer ほか 2019）を示してきた．本稿は，犯罪の増加が続く期間と，犯罪と就労が失った所得を補う手段としてどれほど選ばれたかを示す．福祉の喪失に対する犯罪の反応は20年にわたり持続し，その大きさは打ち切りの根拠となる労働供給の反応（Deshpande 2016）を上回る．成人への移行期に不利な立場の若者から所得を奪う政策は，わずかな財政上の節約と引き換えに，大きく持続的な犯罪の増加を招く．18歳での打ち切りを止めれば，純公的費用1ドルあたり5.6ドルの価値が受給者に届く．
