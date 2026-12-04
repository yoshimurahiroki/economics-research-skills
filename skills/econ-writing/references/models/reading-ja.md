# 読解資料：Deshpande and Mueller-Smith (2022), "Does Welfare Prevent Crime? The Criminal Justice Outcomes of Youth Removed from SSI," *Quarterly Journal of Economics* 137(4): 2263–2307

見本の読解資料（日本語）．構成は読解の観点に従い，[reading-en.md](reading-en.md) と同じ内容を持つ．

<!-- ers-structure {"genre":"reading_notes","research_type":"empirical","language":"ja","format":"markdown","exhibit_ids":[],"storyline_id":"ssi_removal"} -->

## 1. 研究の問い

<!-- ers-slot {"slot":"question","primary_message_id":"question","message_role":"question","exhibit_ids":[],"quantities":[]} -->

18歳で若者が福祉による所得を失うと，成人後の犯罪は財政上の節約を打ち消すほど増えるか．

## 2. 経済と政策の帰結

<!-- ers-slot {"slot":"economic_importance","primary_message_id":"economic_importance","message_role":"motivation","exhibit_ids":[],"quantities":[{"id":"annual_benefit_loss","role":"main"}],"supporting_slots":["policy_importance","case_selection"]} -->

**（ア-a）経済学の問題と政策の問題．** 政策では，補足的保障所得（Supplemental Security Income，SSI）の受給者が18歳で再審査を受ける．児童受給者の約40%が受給資格を失い，年10,000ドル近い給付を失う．経済学では，福祉が所得効果を通じて何を変えるかが問題になる．就労を減らすという通常の所得効果は，現金給付に反対する定番の論拠である．本論文は，所得目的の犯罪を減らすという第二の所得効果を測り，こちらの方が大きいことを示した．この問いは，流動性制約に直面する若者が所得源を選ぶ問題として犯罪を捉えるBecker（1968）のモデルを検証する．

**（ア-b）政策評価を超える点．** 本論文は，若者が失った所得をどの経路で補うか，すなわち合法的な就労か違法な所得獲得かを特定した．この経路が，労働市場での見通しが弱い若年成人へのあらゆる移転の社会的価値を決める．犯罪の外部性による社会費用は，通常の福祉評価の外にある．

**（イ）なぜこの対象か．** SSIを受給した児童は，犯罪の帰結を測るうえで検出力の高い集団である．近年のコホートの約40%が成人後に刑事司法に関与する．1996年の改革は生年月日で18歳時の再審査を割り当て，規則に基づく鋭い比較を生んだ．接続した行政記録では，同じ個人を20年間追跡できる．

## 3. どのように答えたか

<!-- ers-slot {"slot":"model","primary_message_id":"model","message_role":"assumption","exhibit_ids":[],"quantities":[{"id":"steady_employment_threshold","role":"main"}],"supporting_slots":["data_type","observation_unit","data_collection","estimation","variables","identification"]} -->

**（ア）理論．** 著者は，打ち切りが犯罪を増減させる四つの経路を示した．

- 就労の増加を通じた間接的所得効果は，犯罪を減らす．
- 所得喪失そのものによる直接的所得効果は，所得目的の犯罪を増やす．
- 収監による給付喪失の費用がゼロになる誘因効果により，犯罪が増える．
- 医療保険の喪失によるメディケイド効果により，犯罪が増える．

各経路は，就労と犯罪の同時分布，所得目的とそれ以外の訴追の比較，収監リスクごとの訴追，メディケイドと地域医療センターの利用可能性による違いの四つの検定で調べられる．

**（イ）データ．** 刑事司法行政記録システム（Criminal Justice Administrative Records System，CJARS）に，社会保障局の記録を接続する．接続するのはSSIと所得の記録で，氏名・生年月日・州の完全一致を使う．CJARSは米国人口の約50%をカバーし，成人司法の訴追記録と収監記録を収録する．観察単位は元児童受給者の個人であり，1997–2017年，18–38歳の年次の帰結を観察する．

**（ウ）推定．**

$$
Y_i=\alpha+\beta D_i+f(B_i)+X_i{}^{\top}\gamma+\varepsilon_i
$$

ここで $i$ は受給者，$Y_i$ は訴追件数などの帰結，$D_i$ は改革後の再審査に割り当てられたかを表す．$B_i$ は生年月日，$f$ は生年月日の関数，$X_i$ は性別や障害の種類などの属性である．$\alpha$ は切片，$\beta$ は割当ての効果，$\gamma$ は属性の係数，$\varepsilon_i$ は誤差項を指す．

生年月日が1978年8月22日の境界の直前と直後にある受給者を比べる．1996年法は18歳を迎える時期で適用する審査手続を定めたため，生年月日の境界によって成人基準で再審査を受ける割合が変わる．

境界で医学的再審査の確率は85.3ポイント，不利な審査による打ち切り確率は36ポイント上がる．潜在帰結の連続性，排除制約，単調性の下で，割当効果を0.36で割ると境界で制度によって打ち切られる者の平均効果を識別できる．

## 4. 結果

<!-- ers-slot {"slot":"summary","primary_message_id":"summary","message_role":"answer","exhibit_ids":[],"quantities":[{"id":"charges_kept","role":"main"},{"id":"charges_removed","role":"main"},{"id":"incarceration_kept","role":"main"},{"id":"incarceration_removed","role":"main"},{"id":"men_incarceration_kept","role":"main"},{"id":"men_incarceration_removed","role":"main"},{"id":"women_incarceration_kept","role":"main"},{"id":"women_incarceration_removed","role":"main"},{"id":"illicit_income_charge_change","role":"main"},{"id":"steady_employment_change","role":"main"},{"id":"early_income_crime_gap","role":"main"},{"id":"late_income_crime_gap","role":"main"},{"id":"gross_saving","role":"main"},{"id":"ssi_saving","role":"main"},{"id":"medicaid_saving","role":"main"},{"id":"tax_gain","role":"main"},{"id":"enforcement_cost","role":"main"},{"id":"net_government_saving","role":"main"},{"id":"victim_cost","role":"main"},{"id":"social_loss","role":"main"},{"id":"mvpf","role":"main"},{"id":"mvpf_with_victims","role":"main"}],"supporting_slots":["results","interpretation","policy_implication"]} -->

**（ア）主な結果と解釈．**

| 帰結 | 受給継続 | 打ち切り | 変化 |
|---|---:|---:|---:|
| 1人あたり刑事訴追件数（1997–2017年） | 2.04 | 2.50 | +20% |
| 所得目的の訴追 | | | +60% |
| それ以外の訴追 | | | +10% |
| 年間の収監確率 | 4.7% | 7.6% | +60% |
| 男性 | 7.2% | 10.8% | +50% |
| 女性 | 0.7% | 2.4% | +220% |

IV推定値（標準誤差）は訴追件数0.464（0.249），所得目的0.380（0.105），その他0.098（0.205）．年間収監確率の効果は全体2.9（1.0）ポイント，男性3.6（1.5），女性1.6（0.7）．絶対尺度での男女差は2.0ポイントであり，差の区間は二つの推定値の共同共分散から求める．

打ち切りは，所得目的の違法行為で訴追される確率を9.3%ポイント，最低賃金水準の安定就労に就く確率を4.4%ポイント高める．著者はこれを直接的所得効果と解釈し，若者は失ったSSI所得を，就労よりも犯罪で補う．

所得目的の訴追に対する打ち切りの効果は，両群の受給率の差が縮小した後も持続した．1997–2001年から2007–2012年にかけて，SSI受給率の差は45%ポイントから14%ポイントへ縮むが，所得目的の訴追確率の差は3.6%ポイントから5.7%ポイントへ広がる．著者は持続の原因を大不況と経路依存に求めた．

後期の効果の3分の1ずつが，所得目的の犯罪で訴追歴のある者，それ以外の犯罪で訴追歴のある者，訴追歴ゼロで正規就労していた者から生じる．

**（イ）政策的含意．** 打ち切り1件あたり，政府は49,100ドル（SSI 37,700ドル，メディケイド8,400ドル，税収3,000ドル）を節約する．一方，警察・裁判・収監に41,000ドルを支出するため，政府に残る節約は8,100ドルである．被害者費用85,600ドルを加えると，社会は77,500ドルを失う．若年SSIの公的資金の限界価値（marginal value of public funds，MVPF）は5.6，被害の回避額を加えると16.1である．収監への効果は黒人の若者と親の所得が低い若者に集中し，打ち切りは収監の格差を広げる．18歳での打ち切りをやめれば，この損失を避けられる．

## 5. なぜトップジャーナルに載ったか

<!-- ers-slot {"slot":"publication_verdict","primary_message_id":"publication_verdict","message_role":"judgment","exhibit_ids":[],"quantities":[],"supporting_slots":["design_evaluation"]} -->

本論文は，福祉の経済学の定番の議論を，信頼できるデザインで覆す．福祉の犯罪抑止的な所得効果が就労抑制的な所得効果を上回ることを示し，不利な立場の若年成人へのあらゆる現金移転の評価を変える．識別の根拠は打ち切り確率が36ポイント上がる規則ベースの境界であり，データはSSA記録とCJARS記録を20年間にわたり初めて接続したものである．厚生計算（MVPF）は推定値を財政学上の結論に変える．持続性の結果は，先行研究に欠けていた動学的事実を加える．
