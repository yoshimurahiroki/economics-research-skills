# First-pass routes for formulation models

Consult this table in G5 or G7. Select a primary pattern from the choice or observation, then use the subsidiary variables to compare it with the listed rivals. Use the corresponding `MC-form-Mnn` contract to retrieve a single knowledge card. The catalog identifies theory and observations. Run an implementation through econ-data when the task calls for execution.

Use the [source table](formulation-sources.md#%E5%AE%9A%E5%BC%8F%E5%8C%96%E3%81%AB%E4%BD%BF%E3%81%86%E5%8E%9F%E8%B3%87%E6%96%99%E3%81%A8%E6%93%8D%E4%BD%9C) for S71–S100 and the specific model combinations below.

| Phenomenon or question in Japanese | First model | Rival models | Observations for comparing the models |
|---|---|---|---|
| 参加・退出・登録・制度利用 | M01 | M10/M21/M29 | Observations near the cutoff, pretreatment fit, destinations after exit |
| 報酬と成果・手抜き・不正 | M02/M14 | M23/M26 | Monitoring, manipulation of indicators, quality |
| 価格と取引量の同時変化 | M03/M04 | M08/M09/M30 | Inventory, margins, entry, quality |
| 賃金上昇と横ばいの労働供給 | M05 | M06/M24 | Participation or hours, nonmonetary costs |
| 求人・失業の併存 | M06 | M05/M21 | Vacancy filling, search duration, wages |
| 信用・保険の供給制約 | M07/M11/M12 | M03 | Interest rates, screening and collateral, rejection rates |
| 価格変動・セール | M08 | M09/M21 | Buyer information, advertising, day of week or timing |
| 競争企業の価格・数量 | M09 | M03/M10/M15 | Price-cost margins, entry, competitor responses |
| 参入障壁・企業数 | M10 | M01/M09 | Fixed costs, entry timing, competitive structure |
| 投資・設備更新の遅延 | M11 | M07/M24 | Dispersion of future returns, sunk costs and interest rates |
| 品質の低下・良品の退出 | M12 | M13/M14 | Inspection or warranties, prices, quality distribution |
| 学歴・資格の賃金差 | M13 | M24/M28 | Productivity, credential costs, employer information |
| 委託先・従業員の低い努力 | M14 | M02/M23 | Monitoring, observability of effort, contracts, risk |
| 同調・社会的模倣 | M15/M16 | M30/M29 | Order of action, private information, networks |
| 他社利用者が増えると利用価値が増加 | M15 | M16/M10 | Network density, switching costs |
| 公害・予防・共用資源 | M17/M18 | M27 | Who bears harm, rights, marginal damage, monitoring |
| 割当・マッチングの失敗 | M19 | M14/M21 | Preference ranks, capacity, rejection, waiting |
| 店・住居が空間的に集積 | M20 | M09/M15 | Distance costs, land prices, commuting, access |
| 政策選択が内生 | M21 | M01/M17 | Interest groups, support base, adoption process |
| 行列・配給・供給上限 | M22 | M03/M09 | Waiting time, capacity, priority rules |
| 違反・犯罪・脱税 | M23 | M14/M26 | Detection rates, penalties, opportunities and enforcement capacity |
| 短期利益と長期利益の乖離 | M24 | M11/M28 | Missed renewals, cancellations, procrastination |
| 成長・投資の停滞 | M25 | M07/M15/M11 | Cost of capital, rate of return, adjustment capacity |
| 家事・育児・有給労働 | M26 | M05/M24 | Time, childcare and eldercare services, wages |
| 補助金・税・規制の厚生 | M27 | M17/M29 | Prices, quantities, public finances and distribution |
| 事前の予期、政策実施前の反応 | M28 | M11/M30 | Announcement date, effective date, expectations |
| 個人の値が一定のときの平均値の変化 | M29 | M01/M10 | Composition shares, entry and exit, cohorts |
| 学習・探索・情報の取得 | M30 | M16/M08 | Search costs, order of observations, disclosure |


## Adopting or extending a card

For individual choice, begin with utility, profit, participation or time allocation. For strategically dependent choices, begin with games, contracts, asymmetric information or matching. For price and quantity adjustments, use clearing, market power, external effects or networks. For information problems, use search, attention, learning, cascades or reference dependence. For policy, use public goods, compliance or political incentives. For changes in productive capacity, use investment, adoption, growth or spatial choice. Choose one main model. Retain the actual decision, the change in prices, rules or information, a discriminating implication, fitting premises and measured counterparts for its concepts. Extend from market clearing to oligopoly when firms' reactions change prices. Add dynamics for anticipation, heterogeneity near a boundary, entry and exit for composition, and strategic complementarity for clustering. Use multitask incentives for proxy manipulation and search or asymmetric information for exposure-dependent effects. Give the observed reason to use the card, the chooser and choice, the equation, its derivation, the rival implication, a falsifier and the next source.

## Representative derivations

- Participant exit. With a fixed benefit, the participant exits exactly when `K(r0) ≤ B < K(r1)`. When costs rise for every firm, participation weakly falls. Strict decline requires a firm in the crossing interval. With endogenous benefits, compare the change in net benefits.
- Consumer choice. For `max_{x≥0} u(x)−px` with `u''<0`, the interior condition is `u'(x*)=p` and `dx*/dp=1/u''(x*)<0`. Compare with the boundary at zero and add income or quality when those margins drive the comparison.
- Competitive clearing. With `D(p;α)=S(p;κ)` and `D_p<0<S_p`, `dp/dα=−D_α/(D_p−S_p)>0` for a positive demand shift. Supply expansion gives `dp/dκ=S_κ/(D_p−S_p)<0`. Quantity rises in both cases through the unchanged curve.
- Direct and induced effects. For `Y(a(r),r)`, `dY/dr=Y_r+Y_a da/dr`. Represent an induced price through `a(r,p(r))` and through `Y` when price also determines that outcome directly.

## Model choices for specific sources

- Use M10/M14 for Coase (S76) and M24 for Kahneman–Tversky (S82).
- Use M09/M15 for Rosen (S85), M25 for Kremer (S86) and M30/M03 for Jensen (S87).
- Use M02/M05/M09 for Card–Krueger (S91) and M23/M26 for Becker (S99).
