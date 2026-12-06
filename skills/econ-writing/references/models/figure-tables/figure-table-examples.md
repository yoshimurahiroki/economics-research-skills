# 雇用と職業選択の図表例

雇用率の年次推移、職業選択、時間給の分布と訓練時間、雇用への推定効果、地区別の雇用率を、ERSの合成標本で作図する。分析結果は未丸めの値で保存する。Gallery登録で描画要素と結果行を対応させ、紙面と投影の表示仕様に同じ座標を渡す。

## 実行と改訂

リポジトリのルートで実行する。`.cache/employment-exhibits-run.json` の `display.outputs.paper` と `display.outputs.slides` が原稿とスライドの入口になる。

```sh
mkdir -p .cache
pixi run --locked python skills/econ-writing/references/models/figure-tables/figure-table-example.py manifest .cache/employment-exhibits.json
pixi run --locked python harness/research.py --root . .cache/employment-exhibits.json > .cache/employment-exhibits-run.json
```

`compute` は [計算仕様](figure-table-compute.json) から保存結果を作る。職業選択の標本を `eligible` に替えると分母は6人から4人に変わる。時間給の境界を `[0, 5, 10, 30]` に替えると階級度数を集計し直す。`confidence_level` を `0.90` に替えると保存ブートストラップ複製値の5・95パーセンタイルを採る。六角形ビンの標本生成には `scatter_seed=412` を使い、計算仕様と `pixi.lock` を工程の入力にする。出典は H §15.4、E `docs/workflow/reproducible_code.md:53–103,133–155,213–238`。

`coordinates` は `gallery register --no-render` で保存結果を読み、座標表と結果指紋を登録する。`display` は [表示仕様](figure-table-display.json) と座標表を読む。`fig-trend.colors.control` を `"#006B96"` に替えて再実行すると `compute` と `coordinates` は `reused`、`display` は `executed` になる。紙面と投影の `fig-trend.coordinates.json` には同じ座標と結果指紋が残る。

出力した原稿は紙面版のPDF図と回帰表のTeX、スライドは投影版のSVG図と回帰表のHTMLを読む。各QMDと図表を同じ配置で作業フォルダへ取り出し、Quartoで組版する。

```sh
pixi run --locked quarto render path/to/paper/paper.qmd --to pdf
pixi run --locked quarto render path/to/projection/slides.qmd --to revealjs
```

図表の自動生成と原稿参照の出典は H §6.2、§22.1、E `docs/workflow/reporting_pipeline.md:22–87`。再実行境界の出典は H §7.3、§29.1–29.5、§30.2–30.3、§33.4。

## 折れ線と棒

- `fig-trend` は群×年をキーにし、年次頻度を `period_step=1` で保存する。対照群には2020年の行が欠け、2023年の値は `null`。座標表には、2018年から2019年、2021年から2022年、2024年から2025年をそれぞれ結ぶ3本の線分が並ぶ。観測点は一時点一行、線分は両端の結果行を参照する。月次図では `12 × 年 + 月 - 1` を保存時点に使い、表示軸に年月を割り当てる。出典は H §6.4、§22.2。
- `fig-choices` は一回答者一行・一選択肢一列の0/1行列から列和 `[3, 1, 2]` と標本N `6` を保存する。列平均 `[3/6, 1/6, 2/6]` が棒の終点になる。表示は `category_order` の求職・訓練・就業の順で、各棒の起点は0。度数ゼロの選択肢は件数0と分母6で保存する。出典は H §6.5、§21.2、E `scripts/r/simulate.R:25–45`、`report/simulate.qmd:20–57`。
- `fig-composition` は各群の回答者3人を分母にし、保存済みの三つの比率を `component_order` の順に積む。群ごとに分母の一致と比率の和1を判定する。凡例順と矩形の積み順を対応させる。出典は H §6.5、§21.2。

## ヒストグラムと散布図

- `fig-wages` は境界 `[0, 5, 15, 30]`、各階級は左閉・右開で最終階級は両端閉、単位ウェイト、N=11、欠損数0を保存する。各矩形の面積は度数に等しく、高さは `count / (bin_high - bin_low)`。例えば `[5, 15)` の度数5は高さ0.5。Rで座標表を読む場合は `geom_rect(aes(xmin=x_left, xmax=x_right, ymin=y_base, ymax=y_end))` を使う。群を並べる際は共通の階級境界と縦軸単位を使う。出典は H §6.6、§22.3。
- `fig-hours` は一労働者一行、有効ペア数を5と保存し、透明度0.34の点を描いて右上に `N = 5` を出す。対数軸を使う結果では、採用範囲とゼロ・負値の件数を計算側に記録する。出典は H §6.7、§20.8、§22.4。
- `fig-hours-dense` は有効5,000対を固定した横28×縦16の六角形格子に集計し、一六角形一行で中心、輪郭、度数を保存する。図の凡例は六角形の件数を示す。散布図の点を維持する場合はRの `ggrastr::rasterise(geom_point(alpha=.18), dpi=300)` で点層をラスタ化し、軸・文字をベクターで出す。出典は H §6.7、§20.8、§22.4。

## 係数、イベント時間、地図

- `fig-coefficients` は係数の項、推定値、SE、上下限を保存する。訓練の推定値は4.8百分率ポイント。百分位区間の左右の距離に差があり、その端点を水平線分にする。縦のゼロ基準線で効果の符号を読む。出典は H §6.8、§22.5。
- `fig-event` の導入年は0、基準期は−1年。−1の `role=reference` 行の推定値と上下限は `null`。描画要素は基準期の縦線、ゼロ線、導入線、処置前後の推定点と区間。処置前は丸、導入後は三角。横軸目盛りは整数、区間水準と方式は保存結果から取得する。採用したATT集約を指定し、比較群、コホート、推論クラスタは推定仕様を引き継ぐ。出典は H §6.9、§22.6。
- `fig-regions` は文字列キー `district_code`、境界版 `district-grid-2025-v1`、投影座標と単位を保存する。結果の001・002は境界に結合し、004は境界未照合1地域として記録する。境界の003は観測値欠損1地域となり灰色で描く。塗色は地区の調査対象労働者を分母とした雇用率。離島のポリゴンにも一行を割り当て、地区キーと結果値を対応させる。出典は H §22.7。

## 記述表と回帰表

次のRコードは `compute.outputs.result` が指すJSONから未丸めの記述統計を読み、表頭・行群・表示桁を指定する。保存値のNと分母を列に保つ。`path/to/result.json` をランナーの出力パスに置き換える。

```r
saved <- jsonlite::read_json("path/to/result.json", simplifyVector = TRUE)
d <- saved$records[["employment-worked-example"]]$source_result$displays$descriptive$rows
d <- d[, c("variable", "sample", "unit", "n", "denominator", "mean", "sd", "min", "median", "max")]
names(d) <- c("Variable", "Sample", "Unit", "Observed N", "Denominator", "Mean", "SD", "Min", "Median", "Max")
tab <- tinytable::tt(d)
tab <- tinytable::format_tt(tab, j = 6:10, digits = 2, num_fmt = "decimal")
tab <- tinytable::style_tt(tab, i = 0, bold = TRUE)
tinytable::save_tt(tab, "descriptive.html")

tex <- kableExtra::kbl(d, format = "latex", booktabs = TRUE, digits = c(rep(0, 5), rep(2, 5)))
tex <- kableExtra::pack_rows(tex, "Wages", 1, 1)
tex <- kableExtra::pack_rows(tex, "Training", 2, 2)
kableExtra::save_kable(tex, "descriptive.tex")
```

`tab-regression` と `fig-coefficients` は同じ保存推定を使う。Galleryの回帰表では列キーを仕様ID・結果版に結び、係数、SE、区間を数値で表示する。列見出しには地区と年の固定効果を示す。仕様行には観測数2,400と標本を記し、地区のクラスタ数が24であることを示す。区間の方式と水準を記録し、単位は百分率ポイントで表示する。複数仕様では `model_order` で採用順、`column_groups` で共通アウトカムの列群、`term_labels` で経済的意味を持つ行名を指定する。列別の `formats` で、推定値と標準誤差、区間の両端を小数第2位まで表示する。表の出典は H §7.1–7.2、§23.2–23.5、E `report/make_table_figure.Rmd:31–92`。

## 媒体別の掲載仕様

紙面は6.3×3.9インチと11 pt、投影は12.8×7.2インチと28 pt。両媒体で対照群を青・破線・丸、処置群を朱・実線・三角に固定する。補助罫を省いた白地のテーマを共有し、地図と六角形の連続量にはViridisを使う。各媒体のフォルダに `figure_id.pdf`、`figure_id.svg`、`figure_id.png` を生成する。PNGは300 dpi。日本語ラベルはNoto Sans CJK JP系の字形をPDF・SVGに収録する。Rで同仕様を再現する場合は `theme_classic(base_family="Noto Sans CJK JP", base_size=11)`、PDFに `cairo_pdf`、SVGに `svglite::svglite`、PNGに `ragg::agg_png` を使う。投影は `base_size=28` と12.8×7.2インチを指定する。出典は H §6.3、§6.10、§21.3–21.4、§22.8、§24.1–24.3、E `report/make_table_figure.Rmd:115–132,172–176`。
