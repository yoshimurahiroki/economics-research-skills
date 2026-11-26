# Expression review

[WRITING](../runtime/WRITING.md) governs expression. The [R3/R5 dictionary](slop_rules.json) holds English, Japanese and code rules. Add a pattern and its reason here through the dictionary when the loop finds a recurring expression or mistake.

Run [slop.py](../harness/slop.py) with `count FILE...` for read-only totals or `fix FILE...` to apply safe edits and return one JSON report per file. Python uses the standard library and Ruff when available. R syntax checking uses `Rscript`. SQL syntax checking uses the DuckDB Python package.

The count report gives `total` and `by_rule` for flags and safe edits, and `block` for flags alone. The `review` total and `review_by_rule` cover advisory matches. `make check` verifies the fixed bilingual probes and the curated-model calibration for unclassified rules.

The finish hook applies safe edits to the final and recorded source artifacts before publishing the answer. It returns unresolved flags together for one repair round. `finish --inspect`, `fix --inspect` and the [local scanner](../harness/local_checks.md) with `--inspect` report advisory matches separately from repair flags.

## Read-only manuscript review

Use the existing rule dictionary for a review without changing the manuscript or recording a revision. For example, from an ERS checkout:

```sh
python harness/slop.py --review --root /path/to/research --genre paper --profile specialist --format json work/estimates.qmd
python harness/slop.py review --root /path/to/research --genre referee-response --fail-on flag --format text - < reply.md
```

`review`, `--review` and `count --review` select the same read-only operation. Ordinary `count` and `fix` retain their original arguments and exit codes. Review accepts UTF-8 Markdown, Quarto, TeX and plain text; `-` reads UTF-8 from standard input (`--stdin-suffix .tex` selects TeX instead of the default Markdown). File arguments are relative to the explicit project `--root` (default current directory). Only manuscripts in its `work/` and `data/`, or in a library explicitly named with `--library DIR`, are read. Both the specified path and resolved target must be authorized; hidden paths, settings, credentials, ambiguous drive-relative paths and nonregular files are excluded. The project dictionary is selected separately with `--lexicon`.

JSON format version `1.0` gives the input byte SHA-256, effective rule version and SHA-256, project vocabulary version and SHA-256, genre/profile/field, candidate counts, complete sorted candidates, display metrics, exclusion reasons and executed/unexecuted checks. One file produces an object; multiple files produce an array. Candidate IDs depend on the input hash, rule, action and raw character span. `start`/`end` address the BOM-stripped, LF-normalized Unicode source; `raw_start`/`raw_end` address the decoded original (including BOM and CRLF). Spans are half-open; line and column numbers start at 1. `original_text` reproduces the raw span. The text format lists the same candidates, raw positions and reasons. Neither format authorizes edits.

The shared `slop.source_view` provides the display projection, source/display mappings, block kinds, protected spans and denominators by block kind. Code, formulae, citations, labels, destinations and quoted evidence remain outside expression repair. The conservative local dictionary inspector also checks the raw source and display/whitespace projections to find phrases separated by markup; this does not remove the source inventory. Metrics count prose separately from citations, tables, headings and lists. They measure the text actually examined, not the quality of the economic argument.

Actions retain the dictionary distinction: `flag` is an unresolved blocking expression, `replace`/`delete` are proposed deterministic repairs, and `review` is a consultation. Exit 0 means review completed; `--fail-on flag` returns 1 for flags, `--fail-on review` for any candidate, and `--fail-on none` (default) ignores candidate presence. Exit 2 indicates invalid input or configuration, including invalid UTF-8. The review does not compare drafts, apply repairs, verify citations, adjudicate identification or validate scientific results; its `checks.not_run` enumerates those operations. The normal finish and its separate structural/rhythm checks remain unchanged.

## Research-specific terminology

The [common whitelist](lexicon_whitelist.json) keeps its rule, meaning, source, pass and fail examples. `slop.resolve(root, explicit=None)` adds the selected project's vocabulary without altering that whitelist. Its default input is `root/private-config/project-lexicon.json`; `--lexicon PATH` selects a different JSON file inside that root instead. There is no search of parent or sibling projects. The version, base and project byte hashes, effective hash, and invalid/duplicate entries with their source locations are returned with every resolution. A missing default file leaves the common dictionary in effect.

An example private vocabulary (illustrative, not a supplied dictionary):

```json
{
  "version": "did-study-v1",
  "entries": [
    {
      "id": "att-definition", "action": "definition", "term": "ATT",
      "kind": "estimand", "readers": ["general"], "importance": 5,
      "positive": "ATT is the target estimand.",
      "negative": "The population mean is reported.",
      "reason": "Explain the target population to a general reader.",
      "definition_ref": "work/design.md#estimand"
    },
    {
      "id": "intervention-name", "action": "preferred", "term": "intervention group",
      "preferred": "treated group", "context": "assigned",
      "positive": "The intervention group was assigned subsidies.",
      "negative": "The comparison group received no subsidy.",
      "reason": "Consult the assignment definition before changing the group name."
    }
  ]
}
```

Entries use `allow`, `watch`, `preferred` or `definition`. Each has a unique ID, one literal `term` or bounded `pattern`, matching and nonmatching examples (`positive`/`negative`, or `pass`/`fail`), and a `reason`. `genres`, `fields` and `readers` restrict the scope; `context` restricts the surrounding passage; `case_sensitive` distinguishes capitalization. A preferred term, definition reference, definition already present in the manuscript (`definition_text`), and importance (1–5) can carry author-supplied evidence. Estimands (ITT, ATT, LATE), variable IDs, institution and original source names are classified as protected terminology; a preferred name or missing definition remains a consultation rather than a replacement. A definition candidate appears at its first eligible occurrence, with frequency, reader, relevance and reference status. A supplied or expert-reader definition need not be proposed.

An `allow` entry affects only matching vocabulary findings at the corresponding interval, optionally limited by `rule`. It does not waive findings about a quantity, causal claim, scientific condition, citation or meaning. Review checks raw and display-projected terms against the same source coordinates, including expressions split by emphasis. The dictionary accepts at most 1 MiB, 256 entries, 64 regex entries, 256 characters per term/pattern and 0.10 seconds per regex scan; matching and nonmatching examples must validate. Invalid entries and timeouts are reported rather than silently treated as a clean review. Candidates include preceding/following text, source, scope, dictionary version and reason. Different definitions in the same scope are a conflict, requiring a distinct context before either term can be preferred. `propose_lexicon_entry(comment, approved=True, consent=True)` accepts an adopted correction (`decision: adopted`, `evidence`, `entry`); it validates and returns a proposal, never updates the dictionary automatically.

## 規制表現の判定基準

規制表現の判定は、読み手に事実を足す文を本文に残すためにある。`negation`・`distinction`・`corrective_contrast` に当たる文の多くは、使う手法、得た値、各資料や主体の操作を具体的に書くと、本文から消える。そのため、修復はまず文を消して読み手が失う事実を確かめ、失う事実がゼロの文を消す。事実が残る文は、実際にある対象を具体的に書く。判定された意味を肯定の語形に移す言い換えは、修復の失敗に当たる。例は、`回帰は使わない` を書き直した `推定量は回帰の外に置く` である。

判定単位は表現を成立させる最小の連続区間。構文を判定するには文全体を読み、語尾や演算子で意味が決まる場合はその箇所を採る。辞書が同じ区間に複数の候補を出したときは、文中の働きに即して最も具体的な分類を選ぶ。訂正対比・不明・統計的有意性を表す区間の否定は各分類で扱い、独立した表現が重なるときは個別に記録する。否定は推定結果の否定を含む。否定の内容の正しさ、表現の出典や執筆者は判定に使わない。数量、式、引用情報、固有名、コードなどの保護対象については該当する区間を判定から外す。統計的有意性を表す語句は、統計的な検定水準と分かる場合を含め、肯否を問わずすべて採る。数値の p 値、標準誤差、信頼区間は範囲外とする。分類IDは辞書の `category` と対応する。静的に削除するのは、数値・単位・符号・本文の事実を保てる定型の文頭句と独立した定型免責文。その他は発行前の一回修復に渡す。書き手や人間文での出現頻度は採否の根拠にしない。

繰り返し現れた表現は、最小区間、その文での機能、分類ID、保持する事実、置換文を記録し、固定例に使う。語形で判定が確定する例で辞書を育てるときは `make slop-update` を使う。Markdown の各引用に出典を添える。

| ID・分類 | 定義 | 和文に含む3例 | 英文に含む3例 | 範囲外の3例 |
|---|---|---|---|---|
| disclaimer 免責 | 話し手が助言、資格、保証、責任を免除する。 | 助言ではありません／一切の責任を負いません／結果を保証しません | This is not advice／We accept no liability／Results are not guaranteed | 所得／標準誤差1.1／p = 0.03 |
| reservation 留保 | 断定や確約を条件、但し書き、例外に預ける。 | ただし追加検証を要する／例外を認める場合がある／承認を条件とする | subject to approval／provided that the board agrees／unless otherwise specified | 承認件数23件／標準誤差1.1／回帰係数 |
| concession 譲歩 | 不利な事実、別の主張、反対意見を認めて主張を続ける。 | たしかに高いが／費用を要するものの／小規模とはいえ | although costly／admittedly small／despite the increase | 費用200万円／労働供給／所得 |
| limitation 限定 | 主張や適用範囲を区切る言い回し。 | この範囲に限る／単に観測上の関係／一部にとどまる | applies only to／limited to this sample／merely descriptive | 所得／対象48市町村／2024年 |
| ornamentation 虚飾・抽象的評価 | 誇張、抽象的称賛、曖昧な価値・重要性、装飾的比喩を載せる。 | 極めて重要／分析の鍵／画期的な前進 | crucial insight／essential finding／a transformative leap | 推定対象／効果は+4.2pp／鍵交換サービス |
| caution 慎重 | 性急な判断を避けるよう勧める。 | 慎重に解釈する／即断を避ける／慎重を期して | interpret with caution／avoid rushing to judgment／proceed carefully | ΔY／条件付き期待値／p = 0.03 |
| conservatism 保守 | 安全側の推計、現状維持、変更抑制を選ぶ表現。 | 安全側に倒す／控えめに見積もる／現状維持を優先する | a conservative estimate／err on the safe side／favor the status quo | 保守契約／標準誤差1.1／p = 0.03 |
| vagueness 曖昧・抽象 | 程度・主体・量・時点を特定せずぼかす語句。 | それなりに／何らかの理由／一定程度の改善 | to some extent／various factors／in some sense | 0.71／GDP／所得 |
| tentativeness 弱気・ヘッジ | 推量、可能性、婉曲、自信の弱さを表す。 | 可能性がある／かもしれない／と考えられる | might raise wages／appears to rise／could plausibly | コードの may()／May 2024／識別 |
| verbosity 冗長 | 既出の繰り返し、不要な前置き、言い直し。 | 繰り返しになるが／端的に言えば／言い換えれば | as stated above／in other words／to put it simply | 影響／95% CI [1, 3]／2019年 |
| deferral 先送り | 今できる判断、説明、作業を後日や別機会に回す。 | 今後の課題とする／別の機会に述べる／後日検討する | left for future work／we defer the decision／to be discussed elsewhere | 2026年4月／識別／p = 0.03 |
| supplementation 補足 | 本題に追加の説明や余談を添える枠を宣言する。 | 補足すると／付け加えると／ちなみに | as an aside／in addition／by way of a supplement | 追加標本40人／稼働率／標準誤差1.1 |
| annotation 注釈 | 脚注・括弧書き・本文後の注記として説明を添える。 | 訳注／脚注として／（ここでいう賃金は月額） | footnote to the reader／parenthetically／(wages here refer to monthly pay) | （標準誤差1.1）／(Smith, 2020)／x[i] |
| warning 注意書き | 警戒、危険、取扱上の注意を告知する。 | 注意事項／警告しておく／リスクに注意 | warning to readers／beware of／exercise care when handling | リスク比／国債／標準誤差1.1 |
| defensiveness 防御 | 誤解・批判を予防し、自分の立場を弁明する。 | 誤解を避けるために／念のため断っておく／批判を先回りすれば | to avoid misunderstanding／before anyone objects／in our defense | 効果／標準誤差1.1／2024年 |
| negation 否定 | 否定演算子や否定述語で非発生・非該当を述べる。 | 効果がない／支給されなかった／対象ではない | did not increase／no payment／never filed | No. 137／所得／p = 0.03 |
| corrective_contrast 訂正対比 | Aを退けてBを出す、または代替を指示する構文。 | 水準ではなく成長率／記録の代わりに推計値／削るのでなく移す | not A but B／rather than averages／instead of reported sales | AとBを計測した／相関係数／(Smith, 2020) |
| distinction 区別 | 差異、非同一、分類上の分離を言い表す。 | 両者は異なる／申請と認定を区別する／別の推定対象 | differs from／distinct from／distinguish A from B | 階差作用素／所得／差分の差分法 |
| propositional_inclusion 挿入・明示 | 内容を入れる、記す、触れる、明言することへの言及。 | 結果を明記する／条件を盛り込む／その旨に触れる | include the finding／state explicitly that／note that | 標本包含確率／ISBN／所得 |
| incompletion 未完 | 作業や成果の未着手、途中、部分完了、未解決。 | 集計が未完了／設置の途中／校正が済んでいない | unfinished installations／work in progress／not yet completed | 完工率82%／完成日2026年4月／p = 0.03 |
| caveat_notice 断り書き | 本文の前置きや参考扱いを宣言して了承を求める。 | あらかじめお断りします／参考にとどめてください／ご了承願います／あくまで／なお／ただし／念のため／この範囲では／本稿では扱わない／留意されたい | a caveat up front／for reference only／please bear in mind／note that／caveat／for illustration only／this does not imply | 参考文献 DOI／出所：総務省／標準誤差1.1 |
| assumption 仮定・前提 | 範囲を伴う明示的な演算子が、条件や命題を設定する。 | 仮に価格が2倍なら／均衡を前提とする／係数をゼロと置く | suppose supply is fixed／let X be income／given that supply is fixed | United States／価格と賃金／X = 1 |
| unknown 不明・不知 | 特定、判断、確認、知識の欠如や不確かさを述べる。 | 分からない／確認できない／判然としない | remains unknown／cannot be determined／remains to be seen | 欠測値17件／標準誤差1.1／p = 0.03 |
| significance 統計的有意性 | 検定上の有意性、非有意性、統計的な水準を言葉で述べる。 | 有意差／有意ではない／5%水準 | statistical significance／insignificant at the 5% level／statistically significant | p = 0.03／標準誤差1.1／95% CI [1, 3] |
| ai_slop AI slop | 定型の文章装飾や会話の埋め草。文脈で機能しない反復、決まり文句、形式的な転換を含む。 | さっそく深掘りしましょう／以下で見ていきましょう／多角的に掘り下げる | let’s delve into／in today’s ever-evolving landscape／here’s the breakdown | 影響／https://example.org/／利益弾力性 |
| impossibility 不可能 | 実行、実現、実施、適用ができない、または困難と述べる。 | できない／不可能／困難／しかねる／得ない／わけにはいかない | cannot／impossible／unable to／not possible／beyond the scope | 効果は+4.2pp／対象48市町村／標準誤差1.1 |
| provisional 暫定 | 判断や数値が仮の状態にあり、時点や改訂によって変わると述べる。 | 暫定的／現時点では／仮決定／今のところ／速報値 | tentative／preliminary／provisional／interim results／for now | 2026年4月公表／4月時点の在庫数1,000個／p = 0.03 |
| `connection` 関係の比喩・抽象化 | 知見、制度、行為、人などの関係を、接合、移送、編み込み、合流などの語で述べる。実際の操作、因果、判断または分担を書く。 | `結果を政策に結びつける`／`研究と実務の架け橋`／`知見を計画に落とし込む` | `link evidence to a decision`／`bridge theory and practice`／`weave findings into the plan` | `レコードの接続`／`joint estimation`／`network links` |

`connection` は語形と格助詞、前置詞、修飾語から比喩を判定し、技術用法は [固定例](../hooks/test_check.py) に従って保護する。一文に両方が現れる場合は、該当箇所ごとに判定する。`結果を政策に結びつける` は `推定値から補助率を決める` と書き、`departments aligned their priorities` は `both departments set the same deadline` と書く。

### 数量・状態・方法の名称

- 推定精度の名称 Numerical uncertainty・simulation uncertainty・uncertainty interval は標準誤差、区間、シミュレーション精度を表す。Uncertainty remains about future demand は不知を述べる。
- 未知係数・unknown parameter は解く対象の名称。The parameter remains unknown は知識の状態を述べる。
- 条件付き期待値・parallel trends conditional on pre-treatment covariates は分布や識別条件の名称。Maximize surplus subject to the budget constraint の subject to は実行可能集合を定める。The project is conditional on the vote・subject to approval・条件付きで採用する は判断への留保を表す。
- Never-treated・not-yet-treated・excluded instrument・no anticipation は比較群、変数、識別条件の名称。Never treated the request as urgent は行為を否定する。
- Read-only と write-only はアクセス権の名称。Open only the active file は対象の限定を表す。
- 不完全市場・incomplete information はモデルの名称。The report is incomplete は成果物の未完を述べる。
- 推論単位とする は集計・標準誤差の単位の指定。係数をゼロとする はモデルに加える制約の宣言。
- A next state consistent with the recorded firm and action は記録と照合する再現条件。The estimates are consistent with the story は判断を弱める。
- 犯罪はどれだけ増えるか は量を求める疑問文。交通費だけを集計した は対象を限定する。
- Quarto のショートコードは実行命令として保護する。本文の include the finding は挿入を述べる。
- 0.00159 だけ大きい は差の大きさを述べる。0.00159 だけを集計した は集計対象を絞る。
- Solution note: の note は記録種別の名称。Note: an additional example follows は注記を宣言する。
- 観測データと整合するATE は観測分布に対応する識別集合。結果は政策の説明と整合する は結論を弱める。
- Never-taker・never-switcher は割当や処置履歴で定義する比較群。The agency never switched its policy は行為を否定する。
- Excluded selection instrument・excluded-instrument coefficient は除外制約で定義する変数・係数。Officials excluded selection instruments from the asset inventory は対象を除く操作を述べる。
- Compute the Jacobian from central differences の central differences は数値微分法の名称。The central differences between the proposals は差に抽象的な評価を付ける。
- 条件付き平行トレンド、条件付き交換可能性、条件付き最小二乗、条件付き入札分布などは識別条件、推定法、分布の名称。調達契約は条件付きで成立する は確約への留保を表す。
- 実行可能性・交換可能性・微分可能性・観測可能性・到達可能性・比較可能性・積分可能性は、集合、変数または設計の性質。需要が増加する可能性がある は結果を推量する。
- 本質的上限と本質的下限は測度で定義する量。本質的な課題 は内容への評価を表す。
- 不足座標、不足費用、不足率、在庫不足などは交換公理、損失関数、経済モデルで定義する座標、量または状態。作業時間が不足した は実行状況の否定を述べる。
- 免責額は保険契約の金額。支払不能、観測状態の観測不能・追跡不能、資産価格モデルの複製不能、交渉不成立・取引不成立はモデルや測定の状態。免責を求める・申請の実行は不能である・申請は不成立となった は責任、実行可否、結果を述べる。
- 永続未導入群と未導入トレンドは差の差の比較群と反実仮想トレンドの名称。申請システムは未導入である は実施の進捗を述べる。

## 日本語の論証・語用・文法・表記の確認候補

明示的な読み取り専用 review で `slop.academic_japanese` を呼び出す。規則ID・助言・閾値は `slop_rules.json` の `japanese_prose.academic_review` に集約する。返す候補は review（相談）であり、原文区間・文ID・分類・理由・関連区間を持つ。密度は観察値であり品質点に加えない。読点は数と原文順を記録し、検討順は個数の降順とする。R1 の原文・表示座標と R2 の文種・指定見出しを使用する。既存の flag、replace、delete、finish のリズム検査とは異なる。原稿の修復は自動実行しない。

| 対象 | 照合・判定 | 保持する例 |
|---|---|---|
| 論証 | 再掲のみの総括・予告、項目数の宣言、否定対比と頻度を周辺の文・列挙と照合する。 | 新規の効果量、研究質問、貢献・識別仮定の個数、帰無仮説、反証・国際比較。 |
| 語用 | 執筆指令の残留、短い「もちろん」、コピー調、初出主題を抽出する。 | 本来の方法の範囲、査読への応答、引用、定義済み用語。 |
| 文法 | 分裂文、主題後の間、発表の短い箇条・見出し、読点過多、動詞列、反復名詞・指示先・主体切替、主題述語の反復。 | 係り受け・比較・条件、数値の桁、式、列ラベル、指定見出し、必要な技術語の反復。 |
| 表記・用法 | `japanese_check.academic_usage` の補助動詞・形式名詞・括弧・文語口語・可能動詞。 | 資料を見る、給付を頂く、事件・為替、信頼区間、出典・仕様・制度の条件、実現可能集合。 |

総括や否定対比の判断は数量・根拠・条件・研究上の意味に照らす。名詞の省略は対象が一意か判断し、主体の変更や新しい用語の定義は前後の経済主体・実証定義・識別条件を確認する。否定・条件・理由の作用域は修辞だけを理由に変更しない。

原稿の和欧空白、全半角、列挙記号、太字の表示境界は元の規約を優先する。変数名、出典キー・引用文、負号、数式、制度・データ名、区間、千区切りを一括正規化しない。括弧の重複は相談とし、前置き作業を本文へ出す場合はもとの作業順・理由・条件を保つ。原文に存在しない命令や条件を加えない。文語・口語・可能動詞は文種と指定 profile に沿って確認し、理論・制度上の可能性や実現可能集合は保持する。候補の採否と意味の保持は人間の判断と区別して記録する。

## Academic benchmark (explicit operation)

`harness/slopmine.py benchmark` evaluates saved manuscripts. Use a versioned corpus JSON (`version`, `regex` mapping from rule ID to simple pattern, `records`) and specify both the earlier policy snapshot and the current policy. `harness/tests/fixtures/academic-benchmark.json` is a constructed economic corpus, not a sample of published writing. Keep licensed human excerpts, generated drafts and their citations in the private work area. Each record carries `id`, `source_kind` (`constructed` or `human`), `source` (`citation`, `version`; human also requires `author`, `permission` (permission evidence/reference) and `permission_confirmed: true`), `split` (`train` or `heldout`), `topic`, `genre`, `style`, `text`, optional `path` (format), `labels` (rule ID to Boolean presence) and `label_reviewer` when labeled. A constructed record declares `generation.method` (`manual` with author, or `model` with model, model_version, prompt, prompt_version, task, settings, seed). A matched comparison uses `group` and `variant` (`raw`, `blacklist`, `old`, `new`).

- `benchmark-plan CONFIG --output WORK_PLAN.json` produces 8 economic topics (empirical, theory, referee, reading, policy, seminar, reproduction, correspondence) × 3 styles × 4 conditions. Supply version, model, model_version, prompt_version, settings, seed, regex and `instructions` keyed by the four variants. The optional `native_baseline.generate_comparison(plan, generate)` API takes a caller-provided generator; earlier and additional revision procedures receive the same raw draft. Save the actual prompts, settings, versions and generated drafts in a new corpus file. Generation and evaluation run only by explicit request; the fixture requires no model or exemplar access.
- `benchmark CORPUS --baseline-policy OLD.json --current-policy quality/slop_rules.json --output WORK_RESULT.json` runs raw-source regex and both policy snapshots through their respective matching procedures (the two policy snapshots use the **same current** review engine). All methods use the same document count and current display character denominator. Candidate occurrences are counted separately from document × rule labels. Precision and recall use only labeled units, with undefined ratios serialized as null; false alarms and misses retain opaque document IDs and raw offsets. Absent rules predict no candidate. Origin, split and arm have separate aggregates. Code and input hashes, versions, failure IDs, a reproduction command and limits are saved. Use a fresh output path outside the ERS tree; no existing result or dictionary is overwritten.
- The saved `quality/native_baseline.json` statistics remain a separate reference, with their original population and denominator. Optional `--ai-reference` invokes the existing `ai_documents`/training-only mining path (`propose` through `mine_language`) and returns candidate IDs and counts without applying them. Its counts are not labeled precision or human-writing results.
- The paired-output check uses `revision_diff.compare_revisions` and `claim_record.review_revision_meaning`. Quantity, citation/protected-range and claim observations retain their distinct categories and positions. Zero observations cannot establish meaning equivalence. Reviewer judgments are optional `annotations`: `meaning` (preserved/changed/ambiguous), `necessity` (necessary/unnecessary/ambiguous), `sufficiency` (sufficient/insufficient/ambiguous), `sentence_readability` and `document_readability` (improved/unchanged/worse/ambiguous), each with status, reviewer and evidence. Unknown or unreviewed axes remain separate from candidate and decoration counts. These are not quality scores or evidence of scientific validity.
- `holdout-hashes CORPUS --output PRIVATE_HASHES.json` returns only opaque IDs and full SHA-256 hashes of normalized evaluation sentences and clauses (units of ten or more source characters). `guard PRIVATE_HASHES.json PUBLIC_FILES...` checks whole units, lines, sentences, clauses, table cells and quoted strings, including JSON values and Python string literals. Normalization uses NFKC, removes inline emphasis, whitespace and terminal punctuation. A match prints only path, location and ID and exits 1. Separate training from heldout records; input validation rejects shared normalized document or evaluation-unit hashes across splits. Never make private evaluation examples public rules or instructions. Exact normalized matches are not a test of paraphrases, arbitrary substrings or equivalent examples; a human checks similarities.

Reproduce the synthetic test with `pixi run --locked python -m unittest discover -s harness/tests -p 'test_academic_benchmark.py'`. Keep the earlier policy snapshot and input corpus unchanged to reproduce a given comparison; select a fresh result path. Supported text formats follow the existing source view (Markdown, Quarto, LaTeX and plain text); OCR, empirical validity and comprehension are evaluated separately. Do not infer human performance from simulated provenance or an artificial reference set.
