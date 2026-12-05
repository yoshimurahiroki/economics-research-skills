<a id="econ-12"></a>

## ECON-12　Sketched least squares

### 行数を縮小した最小二乗法

\(n\) 行 \(K\) 列の説明変数行列 \(X\) と結果の列ベクトル \(y\) に同一の \(m\) 行 \(n\) 列の写像 \(\Psi\) を施す。\(\tilde X=\Psi X,\ \tilde y=\Psi y,\ B=\tilde X'\tilde X\) とおくと、縮小標本の最小二乗推定量（sketched least squares）は \(\tilde\beta=B^{-1}\tilde X'\tilde y\) である。全標本の残差 \(e=y-X\hat\beta\)、薄い特異値分解 \(X=U\Sigma V'\) を用いると、
\[
\tilde\beta-\hat\beta=V\Sigma^{-1}[(\Psi U)'\Psi U]^{-1}(\Psi U)'\Psi e.
\]
したがって \(\|(\Psi U)'\Psi U-I\|_2\le 1/2\)、\(\|(\Psi U)'\Psi e\|^2\le\epsilon\|e\|^2/4\) が成立するとき、\(\|X(\tilde\beta-\hat\beta)\|^2\le\epsilon\|e\|^2\) を得る。正規方程式の直交性により残差平方和の比は \(1+\epsilon\) 以下である。係数の差のノルムの上界は \(\sqrt\epsilon\|e\|/\sigma_{\min}(X)\) となる (Lee and Ng 2020, pp. 61–62)。写像の構成と埋込み条件は NUM-09（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/33-numerical-simulation.md#num-09`） を参照されたい。

\(X\) を列フルランクの固定行列とし、\(y=X\beta+u\)、\(E[u]=0\)、\(\Omega=E[uu']\) を対角正定値行列と定める。誤差から独立な \(\Psi\) を抽出し、各縮小標本で列ランクが \(K\) であるとき、条件付き平均と共分散は
\[
E[\tilde\beta\mid\Psi]=\beta,\qquad
V_\Psi=\operatorname{Var}(\tilde\beta\mid\Psi)
=B^{-1}\tilde X'\Psi\Omega\Psi'\tilde X B^{-1}
\]
となる。等分散 \(\Omega=\sigma_e^2 I\) の下、\(\Psi\Psi'=(n/m)I_m\) の場合には \(V_\Psi=\sigma_e^2(n/m)B^{-1}\) である (Lee and Ng 2020, pp. 63–64)。

PI2の仮定は誤差からの写像の独立性と、確率 \(1-\delta_\sigma\) 以上で成立する埋込み条件 \((1-\epsilon_\sigma)X'X\preceq B\preceq(1+\epsilon_\sigma)X'X\)（\(0<\epsilon_\sigma<1\)）である。逆行列をとり任意のベクトル \(c\ne0\) で二次形式を作ると、
\[
\left|\frac{c'B^{-1}c}{c'(X'X)^{-1}c}-1\right|
\le \frac{\epsilon_\sigma}{1-\epsilon_\sigma}.
\]
PI3の追加条件は \(\Psi'\Psi\) が対角、\(\Psi\Psi'=(n/m)I_m\) となることである。等確率非復元抽出がこの例である。全標本の共分散を \(V_n=(X'X)^{-1}X'\Omega X(X'X)^{-1}\) とおく。等分散の場合に係数の線形結合 \(c'\tilde\beta\) の分散の比は
\[
\frac{n}{m(1+\epsilon_\sigma)}
\le\frac{c'V_\Psi c}{c'V_n c}
\le\frac{n}{m(1-\epsilon_\sigma)}
\]
となる。説明変数の値が \(x_0\) のときの条件付き平均の予測には \(c=x_0\) を用いる。不均一分散の場合、上界として \(\frac n m \frac{\max_i\Omega_{ii}}{\min_i\Omega_{ii}}\frac{1+\epsilon_\sigma}{(1-\epsilon_\sigma)^2}\) を用いることができる (Lee and Ng 2020, pp. 63–66)。

CountSketchを用いたときは変換誤差の共分散 \(\Psi\Omega\Psi'\) を上の分散式に代入する。PI2に加えるCS条件は、\(A=\Omega+[\operatorname{tr}(\Omega)I-\Omega]/m\) として、確率 \(1-\delta_\Psi\) 以上で
\[
\|U'\Psi'\Psi\Omega\Psi'\Psi U-U'AU\|_2
 \le (n/m)\epsilon_\Psi
\]
が成立することである。等分散の場合には \(\|(m/n)A-\Omega\|_2=\sigma_e^2(m-1)/n\) となる。\(m/n\to0\) で埋込み誤差が小さい場合、線形結合の分散の比は主として \(n/m\) によって定まる (Lee and Ng 2020, pp. 66–67)。

Gaussian線形モデルで \(H_0:c'\beta=c'\beta_0\) という一つの制約を考える。\(c'\beta=c'\beta_1\) における効果を \(\Delta=c'(\beta_1-\beta_0)\) とおく。非心度の二乗は \(\Delta^2/(c'V_\Psi c)\) である。分散の比を \(R=c'V_\Psi c/(c'V_n c)\) とおけば、全標本と縮小標本の非心度の二乗の比は \(R\) となる。相対精度が \(R^{-1}\ge(m/n)(1-\epsilon_\phi)\) を満たす場合の実効標本数は少なくとも \(m(1-\epsilon_\phi)\) である (Lee and Ng 2020, pp. 67–68)。検出力の定義は STAT-06（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/02-probability-statistics.md#stat-06`） を参照されたい。

固定設計 \(X\) の行を非重複に \(J\) 組に分け、各組の \(m\) 行で推定した係数の平均を \(\bar\beta=J^{-1}\sum_j\tilde\beta_j\) とする。互いに独立な誤差の下で、写像を所与とした分散は \(J^{-2}\sum_j V_{\Psi_j}\) である。有限の \(J>1\) に対して論文の補正を用いる場合、係数の平均の分散推定量は \(\sum_j s_j^2/[J(J-1)]\)（\(s_j\) は各推定量の標準誤差）である。各組の同一制約に対する \(t_j\) を用いる方法では、\(t_j\) の標本平均をその標本標準偏差の \(1/\sqrt J\) 倍で割り、自由度 \(J-1\) の分布を用いる。PI-Avgの仮定は誤差から独立な写像、\(\Psi_j\Psi_j'=(n/m)I_m,\ \Psi_j\Psi_k'=0\ (j\ne k)\) と全 \(J\) 組で同時に成立する埋込み条件である。等分散の下でこれらの条件が成り立つとき、\(E[(c'(\bar\beta-\beta))^2\mid\Psi_1,\ldots,\Psi_J]/E[(c'(\hat\beta-\beta))^2]\) の上界は \(n/[mJ(1-\epsilon_\sigma)]\) となる (Lee and Ng 2020, pp. 69–70)。

#### 縮小標本の行数の設計

\(X'X/n\) の最小固有値が正の定数以上に保たれ、各成分の \(r\) 次絶対モーメントが一様に有界である場合を考える。行の最大レバレッジの大きさから求めた初期の行数は \(m_1=\Omega(K(nK)^{2/r}\log K)\) となる。成分の二乗に関する指数モーメントが一様に有界な場合の行数の次数は \(\Omega(K\log(nK))\) である (Lee and Ng 2020, pp. 72–73)。

一方向の線形制約の標本数を定める場合には、内部判断に用いる誤棄却確率を \(\alpha\)、目標検出力を \(\gamma\)、\(S=\Phi^{-1}(\gamma)+\Phi^{-1}(1-\alpha)\) とする。初期の \(m_1\) 行で得た \(c'\tilde\beta\) の標準誤差を \(s_1\) とおくと、分散の \(1/m\) への比例を用いて必要な行数を \(m_2=m_1 S^2s_1^2/\Delta^2\) と推定できる。全標本での標準化効果 \(\tau_2(\infty)=\Delta/\sqrt{c'V_n c}\) を事前に定める方式では、\(m_3=nS^2/\tau_2(\infty)^2\) を用いる。行数は埋込み条件から求めた必要数と精度から求めた必要数の大きい方から定める (Lee and Ng 2020, pp. 73–75)。

例えば \(n=10000,\ m=1000,\ \epsilon_\sigma=0.1\) では、等分散・PI3の下で単独の縮小標本の分散比は \(9.09\) から \(11.11\) となる。10組に分けてPI-Avgの条件の下で平均した係数の平均二乗誤差の比の上界は \(1.11\) である。Lee and Ng (2020, p. 72) の \(n=10^6,\ K=9,\ m=1000\) の実験では、等確率抽出の単独の係数標準誤差は0.032、10組の平均では0.010となった。CountSketchではそれぞれ0.031と0.010であった。

