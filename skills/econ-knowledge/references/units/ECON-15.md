<a id="econ-15"></a>

## ECON-15　単一操作変数の弱識別と頑健な推論

### 単一操作変数の弱識別と区間推定

操作変数1個による構造係数、CAUSAL-02（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/11-causal-designs.md#causal-02`） のLATE、独立の測定誤差を持つ二つの代理変数を使った係数、fuzzy RD及びfuzzy regression kinkの効果は、いずれも共分散、平均の差または傾きの差の比で表される (Lee and Porter 2026, p. 195)。

\(Y=\alpha+\beta X+u,\ X=\gamma+\pi Z+v\) とし、同じ統制変数を用いて誘導形 \(Y=\delta_0+\delta Z+\varepsilon\) を推定する。誘導形の係数は \(\delta=\pi\beta\)、残差は \(\varepsilon=u+\beta v\) である。第一段階の母集団における強さは \(E[F]\)、内生性の程度は \(\rho=\operatorname{Corr}(u,v)\) によって表される。弱い操作変数の漸近理論では通常のIVの \(t\) 統計量は正規変数の非線形関数となり、その分布は \(E[F]\) と \(\rho\) に依存する。\(E[F]\) を固定したまま標本数を千から百万に増やしても非正規性は残る。標本から求める \(F=(\hat\pi/s_\pi)^2\) と残差相関 \(\hat r\) はいずれも標本変動を伴う。正規近似では \(F\) は自由度1、非心度 \(E[F]-1\) のカイ二乗分布に従う。例えば \(F=10\) における密度は母集団の \(E[F]=5\) で約 .032、\(E[F]=20\) で約 .031 となる (Lee and Porter 2026, pp. 197–200)。

#### 五つの統計量からの復元

同一標本、統制変数及び分散推定方式の下で、\((\hat\beta,s_\beta,\hat\pi,s_\pi,s_\delta)\) を保存すれば \(\hat\delta=\hat\beta\hat\pi\) を復元できる。\(V_j=s_j^2\ (j=\beta,\pi,\delta)\)、\(C=\widehat{\operatorname{Cov}}(\hat\delta,\hat\pi)\) とおく。
\[
\hat\pi^2 V_\beta=V_\delta+\hat\beta^2V_\pi-2\hat\beta C,\qquad
\hat r=\frac{C-\hat\beta V_\pi}{|\hat\pi|s_\beta s_\pi}.
\]
\(\hat\beta\ne0\) の場合は左の式から \(C\) が求まる。\(\hat\beta=0\) の場合は誘導形と第一段階の共分散を直接推定する。分散が正のとき第二式から標準化された相関を得る (Lee and Porter 2026, pp. 201–202)。

#### Anderson–Rubin集合と長さ

候補 \(b\) に対する統計量は \(AR(b)=(\hat\delta-b\hat\pi)^2/(V_\delta+b^2V_\pi-2bC)\) である。漸近95%集合は \(z=1.96\) として
\[
(\hat\pi^2-z^2V_\pi)b^2-2(\hat\delta\hat\pi-z^2 C)b+\hat\delta^2-z^2 V_\delta\le0
\]
の解である。\(F>z^2\) のとき有界な区間を得る。両端を \(\hat\beta+k_l s_\beta,\ \hat\beta+k_u s_\beta\) と書くと
\[
k_{l,u}=\frac{z[-z\hat r/\sqrt F\mp\sqrt{1-z^2(1-\hat r^2)/F}]}{1-z^2/F}.
\]
\(F\) の増大につれて両倍率は \(-z,z\) に近づく。\(F<z^2\) のとき二つの半直線または実数全体を得る。\(F=z^2\) では一次不等式として解く。任意に弱い識別の下で所定の被覆率を保つ集合推定法には、非有界な集合を値として取り得ることが必要であるというDufour (1997) の結果がある (Lee and Porter 2026, pp. 202–204)。

有界な場合の通常の区間長 \(2zs_\beta\) に対するAR区間長の比は
\[
L=\frac{\sqrt{1-z^2(1-\hat r^2)/F}}{1-z^2/F}.
\]
\(F=10\) では \(L\) は1.27から1.62となる。\(F\downarrow z^2\) で \(L\) は発散し、\(F>z^2\) に条件付けたAR区間長の期待値も弱識別の漸近分布の下で無限大である (Lee and Porter 2026, pp. 204–206)。

Card (1995) の教育収益率の例では、標本3,010人、近隣大学を操作変数とした第一段階 .322（標準誤差 .083）、誘導形 .045（.018）、IV係数 .140（.055）である。再計算では \(F=15.086,\ \hat r=-.319\)、AR区間は [.037, .291]、通常の区間長の1.18倍、後述のtFによる標準誤差換算は .080 である (Lee and Porter 2026, pp. 196, 202–205)。

五つの経済学誌の89仕様とCardの1仕様を使い、各論文に等しい重みを付けた集計で \(F\) の中央値は17.32である。AERの2013–2019年の61論文、1,311仕様に関する別の集計では、約4分の1が2SLSの係数と標準誤差の2統計量を示し、ARの使用は4%未満であった (Lee and Porter 2026, pp. 204–205, 210)。

#### tF、Conditional Wald及びVtF

tFでは、第一段階の \(F\) に対応する臨界値 \(\sqrt{c(F)}\) を文献の表から取り、\(\hat\beta\pm\sqrt{c(F)}s_\beta\) を求める。95%の区間について \(F\ge104.67\) では \(\sqrt{c(F)}=1.96\) となる。係数、標準誤差、第一段階の \(F\) の3統計量から求められ、有界となる標本に条件付けた区間長の期待値は有限である (Lee and Porter 2026, pp. 205–207)。

Conditional Waldは候補 \(b\) のWald統計量 \(t(b)^2\) を、五つの統計量及び \(b\) の関数である臨界値 \(c_{\rm CW}(b)\) と比較し、解集合を数値的に求める。VtFは同じ入力を用いるtFの一般化である。格子の間隔を縮めて端点を求める。ARより短い区間が得られることは、特に小さな \(F\) における数値計算で示されている (Lee and Porter 2026, pp. 207–208)。

操作変数及び区間推定の規則を事前に定める。実現した \(F\) による選別は選ばれた標本の参照分布を変える。例えば単一IVでStock–Yogoの16.38を境とし、それ以下で実数全体、それ以上で通常の95%区間を採る手続の被覆率は論文の概算で85%、注11の精密計算で90.7%である (Lee and Porter 2026, pp. 208–209)。標本の選択については ECON-13（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/10-econometrics.md#econ-13`） を参照されたい。

