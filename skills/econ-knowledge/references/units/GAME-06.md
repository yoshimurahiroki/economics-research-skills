<a id="game-06"></a>

## GAME-06 例題：混合均衡と繰返し協調

二者がそれぞれ $A,B$ を選び、行主体の利得が $(A,A)=2$、$(A,B)=0$、$(B,A)=0$、$(B,B)=1$、列主体も同じ利得を得ると定める。相手が $A$ を選ぶ確率を $q$ として、$A$ の期待利得は $2q$、$B$ は $1-q$ である。無差別条件 $2q=1-q$ より $q=1/3$ で、両者が $A$ を確率 $1/3$ で選ぶ混合均衡がある。純粋均衡は $(A,A)$ と $(B,B)$ である。

別の繰返しゲームで協調利得 $R=3$、一度の逸脱利得 $T=5$、逸脱後の罰 $P=1$ と定める。永続協調の条件 $3/(1-\delta)\ge5+\delta/(1-\delta)$ は $\delta\ge1/2$ に等しい。上の割引因子の範囲で将来の協調喪失の現在価値が、逸脱による当期の利益2以上となる。

### 二社参入ゲームの均衡領域

企業 $p=1,2$ が $Y_p\in\{0,1\}$ を選ぶ。非参入利得を0、参入利得を $a_p+\Delta_pY_{-p}-\varepsilon_p$、$a_p=X_p'\beta_p$、$\Delta_p<0$ と置く。純粋戦略ナッシュ均衡の潜在領域 $R_P(y)$ は、参入企業について $\varepsilon_p\le a_p+\Delta_py_{-p}$、非参入企業について $\varepsilon_p\ge a_p+\Delta_py_{-p}$ を課した集合である (Aradillas-López 2020, p. 143)。

両社が内点の参入確率を選ぶ混合均衡は、無差別条件から
\[
\sigma_1(1)=\frac{a_2-\varepsilon_2}{-\Delta_2},\qquad
\sigma_2(1)=\frac{a_1-\varepsilon_1}{-\Delta_1}
\]
となる。混合均衡が存在する領域 $D=\prod_p(a_p+\Delta_p,a_p)$ では純粋均衡 $(1,0),(0,1)$ も存在する。連続な $\varepsilon$ の下で行動組 $y$ がいずれかのナッシュ均衡で正の確率をもつ領域は $R_P(y)\cup D$ である (Aradillas-López 2020, pp. 143–144)。例えば $a_1=a_2=2,\Delta_1=\Delta_2=-1,\varepsilon_1=1.25,\varepsilon_2=1.5$ のとき、混合均衡で両社参入の確率は $.5\times .75=.375$ となる。

純粋均衡に従う二社の戦略的代替モデルでは、参入数 $0,1,2$ の確率はそれぞれ $\Pr(R_P(0,0)\mid X)$、$\Pr(R_P(1,0)\cup R_P(0,1)\mid X)$、$\Pr(R_P(1,1)\mid X)$ となる。したがって参入数の尤度を作れる。対称な利得の下でこの方法を多人数に拡張する (Aradillas-López 2020, p. 145)。識別集合の構成には STRUCT-02（Economics Research Skills (2026), 経済学知識ライブラリ, `skills/econ-knowledge/references/chapters/14-structural-estimation.md#struct-02`） を用いる。

