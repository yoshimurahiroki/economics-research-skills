<a id="econ-11"></a>

## ECON-11　Random sets と generalized IV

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

