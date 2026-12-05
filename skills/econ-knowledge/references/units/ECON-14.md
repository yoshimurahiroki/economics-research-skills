<a id="econ-14"></a>

## ECON-14　有限母集団のクラスター推論

### 有限母集団のクラスター推論

STAT-04（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/02-probability-statistics.md#stat-04`） の二段階抽出と CAUSAL-02（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/11-causal-designs.md#causal-02`） の処置割当を組み合わせる。\(R_i\) を標本への包含指標、\(W_i\) を処置指標、\(N=\sum_i R_i\) は標本数である。切片と処置指標の回帰による \(\hat\tau\) は処置群と対照群の標本平均の差である。潜在結果が一様に有界、\(mq\to\infty\)、\(\liminf p\min_g n_g>0\)、\(\max_g n_g/\min_g n_g\) が有界であり、平均処置確率が内点にあって分散に関する論文の正則条件が成立するとき、\(\sqrt N(\hat\tau-\tau)/\sqrt v\) は標準正規分布に収束する (Abadie et al. 2023, pp. 11–12)。

\(\alpha=n^{-1}\sum_i y_i(0)\)、\(u_i(1)=y_i(1)-\alpha-\tau\)、\(u_i(0)=y_i(0)-\alpha\)、\(d_i=u_i(1)-u_i(0)\)、\(h_i=u_i(1)/\mu+u_i(0)/(1-\mu)\) とおく。漸近分散 \(v\) は次の5項からなる（同論文式(2)）。
\[
v=\frac1n\left\{
\sum_i\left[\frac{u_i(1)^2}{\mu}+\frac{u_i(0)^2}{1-\mu}\right]
-p\sum_i d_i^2-p\sigma^2\sum_i h_i^2
+p(1-q)\sum_g\left(\sum_{i\in g}d_i\right)^2
+p\sigma^2\sum_g\left(\sum_{i\in g}h_i\right)^2\right\}.
\]
第1項が通常の不均一分散頑健推定量 \(v_{\rm HC}\) の確率極限である。\(q=1,\ \sigma^2=0\) のとき、Neymanの有限母集団の補正は \(v=v_{\rm HC}-(p/n)\sum_i(\tau_i-\tau)^2\) となる。個人の抽出率がゼロに近づく極限、または効果が一定のときには補正が消える。集団抽出による追加分散は \((p(1-q)/n)\sum_g n_g^2(\tau_g-\tau)^2\) である。割当による追加分散は \((p\sigma^2/n)[\sum_g(\sum_{i\in g} h_i)^2-\sum_i h_i^2]\) であり、集団ごとの \(h_i\) の和の変動が大きい設計ではHC分散の過小推定を生じる (Abadie et al. 2023, pp. 12–13, 16)。

通常のクラスター分散推定量の確率極限 \(v_{\rm CL}\) と真の分散の差は
\[
v_{\rm CL}-v=\frac{pq}{n}\sum_g n_g^2(\tau_g-\tau)^2
\]
である（式(7)）。集団の抽出率、集団内の抽出率、集団別の平均処置効果のばらつきがこの差を決める (Abadie et al. 2023, pp. 14–17)。\(q=1\) で集団スコアを \(C_g=\sum_{i\in g}R_i(W_i-\mu)u_i(W_i)\) とおけば、\(E[C_g]=n_gp\mu(1-\mu)(\tau_g-\tau)\) である。全集団の期待値の和は0で、個々の集団の期待値の二乗の和が \(\sum_g E[C_g^2]-\sum_g\operatorname{Var}(C_g)\) を与える (Abadie et al. 2023, pp. 18–19)。

#### 因果クラスター分散（CCV）

\(q=1\) の標本を無作為に二分し、片方から切片と全体の効果 \(\hat\tau^*\) 及び集団別効果 \(\hat\tau_g^*\) を求める。もう片方の指標を \(Z_i\)、その標本平均を \(z\)、前者の回帰から得た後者の残差を \(\hat U_i^*\) とする。全標本の処置率を \(\bar W\)、集団の標本人数を \(N_g\) とおき、
\[
a_i=(W_i-\bar W)\hat U_i^*-(\hat\tau_g^*-\hat\tau^*)\bar W(1-\bar W)
\]
とする。式(13) の正規化された分散推定量は
\[
\widehat v_{\rm CCV}(1)=
\frac{\sum_g\{(\sum_{i\in g}R_i Z_i a_i/z)^2
 -(1-z)\sum_{i\in g}R_i Z_i a_i^2/z^2\}}{N\bar W^2(1-\bar W)^2}
 +(1-p)\sum_g\frac{N_g}{N}(\hat\tau_g-\hat\tau)^2 .
\]
集団内の処置が一定の部分標本では全体の処置効果を代入する。無作為分割を繰り返して分散を平均する（論文の実験では等確率分割4回）。母集団の一部の集団を抽出したときは、抽出集団数を母集団の集団数で割った \(\hat q\) を用い、\(\widehat v_{\rm CCV}(q)=\hat q\widehat v_{\rm CCV}(1)+(1-\hat q)\widehat v_{\rm CL}\) とする（式(14)）。係数の標準誤差は \(\sqrt{\widehat v_{\rm CCV}(q)/N}\) である (Abadie et al. 2023, pp. 19–21)。二段階の因果クラスター・ブートストラップについては ECON-06（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/10-econometrics.md#econ-06`） を参照されたい。

#### 集団固定効果

集団内の偏差で処置係数を推定するときは、\(mq/(pn/m)\to0\)、\(A_g\) の支持が0及び1から離れていること等の条件の下で有限母集団の \(\tau\) を中心とする漸近分布を得る (Abadie et al. 2023, pp. 23–24)。\(e_i(w)=y_i(w)-n_g^{-1}\sum_{j\in g}y_j(w)\)、\(a=A_g\)、\(b=a(1-a)\)、\(H_1=\sum_g(n_g/n)(\tau_g-\tau)^2\)、\(H_2=\sum_g(n_g^2/n)(\tau_g-\tau)^2\) とおく。固定効果推定量の正規化分散は \(f/E[b]^2\) であり、式(16) の分子は
\[
\begin{aligned}
f={}&E[a(1-a)^2]\sum_i e_i(1)^2/n
 + E[a^2(1-a)]\sum_i e_i(0)^2/n\\
 &-pE[b^2]\sum_i(e_i(1)-e_i(0))^2/n\\
 &+(E[b]-(5+p)E[b^2]+2qE[b]^2)H_1
 +p(E[b^2]-qE[b]^2)H_2 .
\end{aligned}
\]
同一の固定効果回帰から求めた通常のクラスター分散と不均一分散頑健分散を、式(20) の重み \(\hat\lambda=1-\hat q\,(\overline b_g)^2/\overline{b_g^2}\)、\(b_g=\bar W_g(1-\bar W_g)\) で結合する。すなわち \(\widehat V_{\rm CCV,FE}=\hat\lambda\widehat V_{\rm CL,FE}+(1-\hat\lambda)\widehat V_{\rm HC,FE}\) である。集団の全数を観測し処置確率が一定の場合にはその重みの極限は0となる (Abadie et al. 2023, pp. 24–27)。

#### 数値例

例えば全数観測で等しい大きさ10の集団が2つ、集団別効果が1と3である。平均効果は2となり、式(7) による正規化分散の差は \([10^2(-1)^2+10^2(1)^2]/20=10\) となる。

2000年の米国人口センサスの52地域、2,632,838人の就学に関する回帰では、HC、クラスター、CCV、二段階法（TSCB）の標準誤差は順に .0012、.0269、.0035、.0036 であり、地域固定効果を加えた回帰では .0012、.0276、.0014、.0014 であった (Abadie et al. 2023, pp. 7–8)。

同センサスから作った母集団による実験で、\(p=q=1\) の場合の \(\sqrt N\) 倍したOLS推定量の標準偏差は5.91であり、HC、クラスター、CCV、TSCBの値は順に1.90、44.86、6.32、5.80であった。個人抽出率を0.1にすると標準偏差は2.61、CCVは3.78、TSCBは2.60となった。個人抽出率0.1、集団抽出率1で集団別効果の標準偏差が0、処置確率の標準偏差が.206のとき、HCは1.90、クラスターは8.20、実際の標準偏差は9.39である。処置確率の分散を0、集団別効果の標準偏差を.480とした実験では、順に1.97、56.42、1.95を得た (Abadie et al. 2023, pp. 28–31)。

