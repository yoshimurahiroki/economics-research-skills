<a id="num-02"></a>

## NUM-02 行列、微分と条件数

多数の状態が移動先が少数の隣接状態に集中するとき、遷移行列は大部分がゼロの疎行列になる。連続時間の発生率行列 $Q$ は非対角要素が非負、各行の和がゼロで、$Q_{ij}$ が $i$ から $j$ への遷移率を表す。行ベクトルで表す分布は $\dot\pi=\pi Q$ に従い、定常分布は $\pi Q=0$、$\sum_i\pi_i=1$、$\pi_i\ge0$ を満たす。有限状態で閉じた通信類が一つのとき、零固有方程式の一つを総和1の制約で置き換え、疎線形系を解く。複数の閉じた通信類がある場合は、DYN-01（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/09-dynamic-computation.md#dyn-01`） の類別定常分布と混合を用いる。

方程式 $F(x,\theta)=0$ のヤコビアン $F_x$ が正則のときは、解の感応度は $dx/d\theta=-F_x^{-1}F_\theta$ である。逆行列を記述する代わりに $F_xv=-F_\theta$ を解く。例えば $F(x,\theta)=x^2-\theta$、$(x,\theta)=(2,4)$ では元の残差0、$4v=1$ から $v=0.25$ である。発生率行列の二状態定常分布はNUM-08に示す。行列の条件数 $\kappa(A)=\|A\|\|A^{-1}\|$ が大きいと、入力や残差の小さな変化が解の大きな変化を伴う。残差とともに尺度、特異値、対象となる解の単位を確認する。

自動微分は計算を構成する演算の連鎖律を適用し、中央差分は $[f(x+h)-f(x-h)]/(2h)$ で傾きを近似する。差分幅が大きいと曲率による近似誤差が増え、小さすぎると引き算の丸め誤差が増える。変数の大きさに合わせた複数の幅で差分と自動微分を比較し、得た解を元の方程式に代入する。境界や行動の切替点では左右の変化率も計算する。

### 行列の無作為縮小（algorithmic subsampling）

$n$ 行 $d$ 列のデータ行列 $A$ に対し、$m<n$ となる $m$ 行 $n$ 列の行列 $\Psi$ を選び、$\tilde A=\Psi A$ を作る。この行方向の縮小をスケッチとよぶ。$K$ 個の説明変数を持つ回帰では、$O(nK^2)$ の最小二乗計算を行数 $m$ の回帰に置き換える。sieve 回帰の基底関数を並べた行列にも同じ方法を適用する (Lee and Ng 2020, pp. 46–48)。

二つの行列 $A,B$ の積 $C=A'B$ を近似するため、行番号 $k_s$ を確率 $p_i$ で $m$ 回独立に復元抽出し、$\tilde C=m^{-1}\sum_{s=1}^m A_{k_s}'B_{k_s}/p_{k_s}$ とおく。ここで $i$ 行の外積が正のノルムを持つ全ての $i$ について $p_i>0$ とする。$E[\tilde C]=C$ であり、
$$
E\|\tilde C-C\|_F^2=\frac1m\left(\sum_{i=1}^n\frac{\|A_i\|^2\|B_i\|^2}{p_i}-\|A'B\|_F^2\right)
$$
となる。この右辺を最小にする抽出確率は $p_i\propto\|A_i\|\|B_i\|$ である。これを用いれば $m\ge1/(\delta\epsilon^2)$ で、確率 $1-\delta$ 以上で $\|\tilde C-C\|_F\le\epsilon\|A\|_F\|B\|_F$ を得る (Lee and Ng 2020, pp. 51–54)。

Johnson–Lindenstrauss の補題によれば、$0<\epsilon<1$、$d$ 個の点に対し $m\ge8\log(d)/\epsilon^2$ の次元へ写して任意の二点間の二乗距離を元の $1-\epsilon$ 倍以上 $1+\epsilon$ 倍以下とする線形写像が存在する (Lee and Ng 2020, p. 54)。

行列 $A$ の列空間に対する埋込み（subspace embedding）は、全ての $x\in\mathbb R^d$ で
$$
(1-\epsilon)\|Ax\|^2\le\|\Psi Ax\|^2\le(1+\epsilon)\|Ax\|^2
$$
を満たす写像である。特異値分解 $A=U\Sigma V'$ で $U$ の列を $A$ の列空間の正規直交基底に取る。この条件は $\|(\Psi U)'\Psi U-I\|_2\le\epsilon$、または $\Psi U$ の全特異値の二乗が $[1-\epsilon,1+\epsilon]$ に属することと同値である。$\epsilon<1$ のとき元の列空間の次元が保たれる (Lee and Ng 2020, pp. 54–56, 62)。

無作為行抽出では第 $s$ 行を $\Psi_{si}=1/\sqrt{mp_i}$、$i=k_s$ とし、他の要素はゼロである。等確率抽出は $p_i=1/n$ で重みが $\sqrt{n/m}$ となる。復元抽出と非復元抽出の両方でこの重みを用いる。Bernoulli抽出では各行を独立に確率 $m/n$ で残すから、残る行数の期待値は $m$ である (Lee and Ng 2020, pp. 52, 56–57)。

列階数 $d$ の $A$ の第 $i$ 行のレバレッジを $\ell_i=\|U_i\|^2=[A(A'A)^{-1}A']_{ii}$ とおく。$\sum_i\ell_i=d$ となるので、レバレッジに比例する抽出は $p_i=\ell_i/d$ を用いる。$\ell_{\max}=\max_i\ell_i$ は情報の行への集中度（coherence）を表す (Lee and Ng 2020, pp. 56–57)。

無作為射影では元の各行の線形結合を作る。Gaussian射影は $\Psi$ の要素を独立な $N(0,1/m)$ から取り、Rademacher射影は $\pm1/\sqrt m$ を等確率で取る。SRHT（subsampled randomized Hadamard transform）は符号の無作為化と直交変換を施した行から抽出する。疎な無作為射影は確率 $1-1/s$ でゼロを、各々確率 $1/(2s)$ で $\pm\sqrt{s/m}$ を取る要素を用いる (Lee and Ng 2020, pp. 57–58)。

CountSketch は各入力行 $i$ に対し $\{1,\ldots,m\}$ から一様な行番号 $h(i)$、等確率の符号 $a(i)=\pm1$ を互いに独立に抽出し、$\Psi_{h(i),i}=a(i)$、他の行の同じ列の要素はゼロである。初期値ゼロの出力に $\tilde A_{h(i)}\leftarrow\tilde A_{h(i)}+a(i)A_i$ を施す。元の行列を一巡して集計する費用は非ゼロ要素数を $\operatorname{nnz}(A)$ として $O(\operatorname{nnz}(A))$ である (Lee and Ng 2020, pp. 58–59)。

$n$ 行 $K$ 列の説明変数行列から等確率非復元抽出で $J$ 個のスケッチを作るとき、同時に埋込みの歪みを $\epsilon_\sigma$ 以下に保つ確率 $1-\delta_\sigma$ を得るための行数の十分条件は $m\ge6\epsilon_\sigma^{-2}n\ell_{\max}\log(2JK/\delta_\sigma)$ である。CountSketch の一つのスケッチでは $m\ge K(K+1)/(\delta\epsilon^2)$ が歪み $\epsilon$ と確率 $1-\delta$ に対する十分条件となる (Lee and Ng 2020, pp. 72, 75)。

等確率抽出では、少数の行に集中する指標の列がスケッチで全てゼロになることがある。1940年米国国勢調査の約2400万人の白人男性の賃金回帰で、経験年数の5年刻みの指標を用いた $K=14$、$m=100$ の計算では、100回のうち等確率抽出で77回、CountSketch で1回の行列が特異となった (Lee and Ng 2020, pp. 48–50)。総資産利益率の回帰でも、全562,170行のうち等確率抽出約8,158行では説明変数132列が落ち、CountSketch 約8,147行では2列が落ちた (Lee and Ng 2020, pp. 75–76)。

抽出による推定の共分散行列のトレースを最小にする設計を A-optimal design という。ロジット回帰の近似的な A-optimal 抽出では、予備推定で得た確率 $\hat p_i$ に対し、抽出確率を $|y_i-\hat p_i|\|x_i\|$ に比例させる。D-optimal design は情報行列の行列式を大きくする設計で、各説明変数の両端の値を持つ行を順次採る抽出法がある (Lee and Ng 2020, p. 77)。

例えば $A=\begin{pmatrix}1&0\\1&0\\0&1\\0&1\end{pmatrix}$ の二つの列は直交し、各行のレバレッジは $1/2$ である。$m=2$ の等確率非復元抽出で第1行と第3行を選ぶと、$\tilde A=\sqrt2 I_2$ となり $\tilde A'\tilde A=A'A=2I_2$ を得る。この場合の埋込みの歪みは0である。第1行と第2行を選ぶと $\tilde A'\tilde A=\operatorname{diag}(4,0)$ となり、埋込みの歪みは1である。

ノルムと特異値分解は MATH-02（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/01-mathematics.md#math-02`）、無作為抽出の分散は STAT-04（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/02-probability-statistics.md#stat-04`）、元の目的関数と近似の対応は [NUM-07](#num-07) に示した。最小二乗推定量の定義と共分散は ECON-01（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/10-econometrics.md#econ-01`） を用いる。

