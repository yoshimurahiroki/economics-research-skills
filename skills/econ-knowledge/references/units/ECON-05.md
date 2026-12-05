<a id="econ-05"></a>

## ECON-05　測定誤差、選択、打切り

構造式を \(Y=\alpha+\beta X^*+u\) とし、真の説明変数 \(X^*\) を \(X=X^*+v\) と観測する。\(v\) が \(X^*,u\) と独立で、さらに \(\operatorname{Cov}(X^*,u)=0\) では、切片付き単回帰OLSの極限は \(\beta\operatorname{Var}(X^*)/[\operatorname{Var}(X^*)+\operatorname{Var}(v)]\) となる。独立な反復測定や妥当なIVから真の変動を回収する。

例えば真の傾きが2、真の説明変数の分散が4、独立な測定誤差の分散が1のときは、測定された説明変数によるOLSの極限は \(2\times4/(4+1)=1.6\) である。同じ真値を別の独立な誤差で測った \(X_2=X^*+v_2\) があり、\(v_2\) が最初の測定誤差と構造誤差にも無相関のときは、\(\operatorname{Cov}(X_2,Y)=8\)、\(\operatorname{Cov}(X_2,X)=4\) なのでIV比は2を回復する。測定誤差の共通成分や真の説明変数と構造誤差の相関が残る場合は、反復測定に加えて誤差の共通成分と構造誤差の相関を扱う条件が要る。

潜在結果 \(Y^*=X'\beta+\varepsilon\)、\(\varepsilon|X\sim N(0,\sigma^2)\)、観測 \(Y=\max(0,Y^*)\) を指定すると、Tobit尤度はゼロ観測の確率と正観測の密度を組み合わせる。観測選択 \(R=1\{Z'\gamma+\nu>0\}\) とし、両方の説明変数に条件付けた同時分布 \((\varepsilon,\nu)\mid X,Z\sim N(0,\Sigma)\) を置く。ここで \(\Sigma\) は \(X,Z\) の全域で共通の共分散行列で、\(\operatorname{Var}(\nu\mid X,Z)=1\)、\(\sigma_{\varepsilon\nu}=\operatorname{Cov}(\varepsilon,\nu\mid X,Z)\) と定める。選択後の平均誤差は
\[
E[\varepsilon\mid X,Z,R=1]=\sigma_{\varepsilon\nu}\lambda(Z'\gamma),\qquad
\lambda(v)=\frac{\phi(v)}{\Phi(v)}
\]
である。選択構造の識別には観測を動かす変数を使い、除外制約はその変数が結果式の外にあることである。

打切りでは閾値を越えた値の記録は閾値で打ち切られ、その単位と閾値超過の事実を観測する。切断では対象範囲外の単位自体が標本の外にあり、観測される密度を標本入り確率で条件付ける。別の選択過程による欠測は、その観測選択の過程に対応する。

調査の所得が上限超過時の記録が超過フラグとなるときは右打切りの尤度、抽出対象が上限以下の人となるときは標本入り確率で条件付けた切断尤度を選ぶ。賃金の観測対象が就業者の場合は就業選択と賃金の同時モデルを指定し、選択に作用する制度と結果に対する排除条件を調べる。所得が実際にゼロの人も観測される場合は参加確率の式と参加時の正の所得の式を推定するECON-03のtwo-partモデルが候補になる。調査票、記録上限と調査範囲の規則を確認し、「censoring truncation sample selection」「two part model observed zeros」「repeated measurements errors in variables」を検索する。

生存時間のハザードは \(h(t|X)=f(t|X)/S(t|X)\) である。比例ハザード \(h_0(t)e^{X'\beta}\) で、生存時間と右打切り時間が共変量条件付きで独立のときは、リスク集合内の発生順序から部分尤度を得る。右打切り観測は生存確率で尤度へ入り、終了事由ごとに競合リスクを定義する。

### 区間観測と一般化された操作変数法

区間で結果を観測したとき、観測値から定めたランダム閉集合を \(S=[Y_L,Y_U]\) と書く。真の値 \(Y\) は \(S\) から選ばれる確率変数である。実数上のランダム閉集合に対し、候補の条件付き分布 \(F(\cdot\mid x)\) がある選択の分布として実現されるためのArtsteinの条件は、すべてのコンパクト集合 \(K\) について
\[
F(K\mid x)\le P_0(S\cap K\ne\varnothing\mid X=x)
\]
がほとんどすべての \(x\) で成り立つことである。例えば \(S=[0,1]\) が確率0.4、\(S=[2,3]\) が確率0.6で生じるとき、真の値の分布は各区間にそれぞれ0.4、0.6の確率を置く (Kline and Tamer 2023, p. 136)。

構造式 \(f(Y,Z,\varepsilon;\theta)=0\) では、各観測に適合する誤差の集合 \(S_\theta(Y,Z)=\{e:f(Y,Z,e;\theta)=0\}\) を作る。ここでは非空のランダム閉集合を扱う。誤差と操作変数 \(Z\) の独立性を課したときは、\(Z\) の各値に共通の誤差分布 \(F_\varepsilon\) について、全コンパクト集合 \(K\) に対し \(F_\varepsilon(K)\le P_0(S_\theta\cap K\ne\varnothing\mid Z)\) を課す。集合の包含確率を用いると \(P_0(S_\theta\subseteq K\mid Z)\le F_\varepsilon(K)\) も必要となる。分布の実行可能性を通じて \(\theta\) の集合を定める (Kline and Tamer 2023, p. 137)。

平均制約の例はECON-02の操作変数法である。例えば \(Y=X^*\beta+\varepsilon\)、\(\beta\ge0\)、\(X_L\le X^*\le X_U\) のもとで、誤差の集合は \([Y-X_U\beta,Y-X_L\beta]\) である。両端が可積分な場合、Aumannの期待値（可積分な選択の条件付き平均の集合）は両端の条件付き平均を端点とする区間になる。\(E[\varepsilon\mid Z]=0\) より
\[
E[Y-X_L\beta\mid Z]\ge0,\qquad E[X_U\beta-Y\mid Z]\ge0
\]
が得られる。例えば操作変数のある値について \(E[Y\mid Z]=6,E[X_L\mid Z]=2,E[X_U\mid Z]=3\) のとき、その値が課す制約は \(2\le\beta\le3\) である。他の値から得られる制約との共通部分を求める (Kline and Tamer 2023, p. 137)。モーメント不等式の推論については ADVCAUSAL-07（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/12-causal-extensions.md#advcausal-07`） を参照。

