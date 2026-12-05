<a id="econ-16"></a>

## ECON-16　Sufficient set の条件付き尤度と仕様検査

### 未観測の選択集合と条件付き尤度

DEMAND-01（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/15-demand-production.md#demand-01`） の多項logitを考える。個人 \(i\) の真の系列集合を \(C_i=\prod_t C_{it}\)、選択列を \(Y_i\) と書く。集合への割当及び全期の属性ごとに、効用の誤差は独立に第1種極値分布に従う。観測列から \(Y_i\in f(Y_i)\subseteq C_i\) なる十分集合を作り、\(f(Y_i)=r\) である列の全体を \(R_r=\{k:f(k)=r\}\) とおく。\(R_r=r\) を満たす対応の下で、\(f(Y_i)=r\) と \(Y_i\in r\) は同じ事象である。効用の確定項の和を \(A_i(k;\theta)=\sum_t V(X_{ik_t t};\theta)\) と書く。十分集合のlogit（Sufficient Set Logit, SSL）の条件付けによる確率は
\[
P(Y_i=j\mid f(Y_i)=r,X_i;\theta)=
\frac{\exp A_i(j;\theta)}{\sum_{k\in R_r}\exp A_i(k;\theta)}
\]
となる。真の集合 \(c\supseteq r\) に関する各項で各期の分母が約分され、その確率はすべての \(c\) について等しく、集合への割当確率も消去される。個人別のこの確率の対数の和を最大化する (Crawford et al. 2021, pp. 12, 31)。

\(R_r=\prod_t r_t\) のとき、分母の和は \(\prod_t\sum_{k\in r_t}\exp V(X_{ikt};\theta)\) となり、条件付き尤度は期別の多項logitの積に分解される。例えば10期に各期5商品の集合を用いると、10個の5項の和で分母を作る (Crawford et al. 2021, pp. 13, 31–33)。

購入履歴の集合によって標本を層別化し、その履歴を生じる列を分母に集める。例えば2期の購入商品集合が \(\{a,b\}\) である条件に属する列は \(ab,ba\) である。逐次拡大する集合の購入履歴 \(H_t=\bigcup_{s\le t}\{Y_s\}\) の全期の値を固定する場合、初出期の候補は新商品1品、\(H_t=H_{t-1}\) の期は \(H_t\) 内の商品が候補となる。系列集合はこれらの期別集合の直積となる (Crawford et al. 2021, pp. 12–13, 20–21, 31)。

選択集合が全期一定で、効用に個人・商品別の固定効果 \(a_{ik}\) が入る場合は、観測列の商品別購入回数を同じくする相異なる順列の全体に条件付ける（Choice Permutations, CP）。\(n_{ik}\) を商品 \(k\) の購入回数と表す。分子と分母の各項から \(\exp(\sum_k n_{ik}a_{ik})\) が消去され、時変属性の係数が推定される。順列が多数ある場合には、他の順列から一定数を一様に非復元抽出し、観測列を加えた集合を分母に用いる (Crawford et al. 2021, pp. 13, 20, 38–39)。

系列集合の要素数が1のとき選択確率は1、対数尤度とスコアは0である。線形効用の情報行列は系列間の属性和の共分散の和となる。購入商品の切替えがある個人を数え、候補列間の属性差が係数の全方向を張ることを確かめる (Crawford et al. 2021, pp. 13, 27, 39)。5商品のうち2商品を選べる個人が30%を占める数値実験では、全商品を選択集合とした最尤推定の偏りは真の係数の57.0%（絶対値）であり、全購入履歴（FPH）、過去購入履歴（PPH）、CPによるSSLの偏りはそれぞれ0.5%、0.7%、0.5%、真の集合による最尤推定の偏りは0.4%であった (Crawford et al. 2021, pp. 12–13, 33–34)。

### 十分集合の仕様検査

大きい十分集合の条件付き尤度を小さい十分集合の尤度と増分に分解できる。小集合の条件付けセル \(Z_i\) が大集合のセル \(L_i\) の細分となる場合、増分の確率は
\[
P(Y_i\in Z_i\mid Y_i\in L_i,X_i;\theta)=
\frac{\sum_{k\in Z_i}\exp A_i(k;\theta)}{\sum_{k\in L_i}\exp A_i(k;\theta)}
\]
となる。対数尤度を \(\ell_L=\ell_Z+\ell_\Delta\) と書く。増分尤度でも係数が識別され、両集合が真の集合の部分集合である場合、Ruudの因子分解定理により小集合と増分から得た最尤推定量は漸近的に独立である。それらを情報行列で加重して得る大集合の最尤推定量の漸近分散は小集合の推定量より小さく、差の分散は \(\operatorname{Var}(\hat\theta_Z-\hat\theta_L)=V_Z-V_L\) となる (Crawford et al. 2021, pp. 24, 36–37)。

Hausmanの統計量は \((\hat\theta_Z-\hat\theta_L)'(\hat V_Z-\hat V_L)^{-1}(\hat\theta_Z-\hat\theta_L)\) である。これと漸近的に同値な尤度比統計量は
\[
LR=2[\ell_Z(\hat\theta_Z)+\ell_\Delta(\hat\theta_\Delta)-\ell_L(\hat\theta_L)].
\]
尤度の正則条件と増分尤度における共通係数の識別の下で、共通係数の数を自由度とする \(\chi^2\) 分布を用いる。選択集合の時点間の安定性はFPHとPPH、または長期の履歴とそれを分割した履歴で比較し、個人・商品別固定効果はCPとFPHで比較する。これらの検査には小集合の指定と比較する選択確率の仮定を与え、上記の因子分解を確かめる (Crawford et al. 2021, pp. 36–39)。

### 選択確率・弾力性の上下界の推論

選択集合の内外の集合から、需要弾力性の上下界 \(B(\theta)=(B_L(\theta),B_U(\theta))'\) を求める（DEMAND-08（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/15-demand-production.md#demand-08`））。\(V_\theta\) を選好係数推定量の共分散、\(J=\partial B/\partial\theta'\) と表す。デルタ法による端点の共分散は
\[
V_B=J V_\theta J'
\]
となる。各端点の標準誤差を \(s_L,s_U\)、標準正規分布の分位点を \(z_q\) とおく。母集団で端点間の幅が正の定数である場合、Imbens–Manskiによる識別集合内の真の弾力性の被覆率 \(1-\alpha\) に対する区間は
\[
[ B_L(\hat\theta)-z_{1-\alpha}s_L,\quad B_U(\hat\theta)+z_{1-\alpha}s_U]
\]
となる。端点関数が一致する場合は共通の値の点推定に対し \(z_{1-\alpha/2}\) を用いる (Crawford et al. 2021, pp. 35–36)。例えば弾力性の端点の推定値が \(-2.0,-1.0\)、両端の標準誤差が0.1のとき、95%の区間は \([-2.1645,-0.8355]\) となる。識別集合全体の被覆については ADVCAUSAL-07（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/12-causal-extensions.md#advcausal-07`） を参照されたい。
