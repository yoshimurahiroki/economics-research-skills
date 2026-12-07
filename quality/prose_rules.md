# Expression review

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py quality/prose_rules.md SECTION` (its number or title).

- Running the checker
- Read-only manuscript review
- Research-specific terminology
- 規制表現の判定基準
  - 推論の言及
  - 数量・状態・方法の名称
- 日本語の論証・語用・文法・表記の確認候補
- Academic benchmark (explicit operation)
<!-- END GENERATED CONTENTS -->

## Running the checker

[WRITING](../runtime/WRITING.md) governs expression. The [R3/R5 dictionary](slop_rules.json) holds English, Japanese and code rules. Add a pattern and its reason here through the dictionary when the loop finds a recurring expression or mistake. The checker loads the dictionary itself: repair each hit from its rule ID and source coordinates, and read the dictionary entry by rule ID when adding or changing a rule.

Run [slop.py](../harness/slop.py) with `count FILE...` for read-only totals or `fix FILE...` to apply safe edits and return one JSON report per file. Python uses the standard library and Ruff when available. R syntax checking uses `Rscript`. SQL syntax checking uses the DuckDB Python package.

The count report gives `total` and `by_rule` for flags and safe edits, and `block` for flags alone. The `review` total and `review_by_rule` cover advisory matches. `make check` verifies the fixed bilingual probes and the curated-model calibration for unclassified rules.

The finish hook applies safe edits to the final and recorded source artifacts before publishing the answer. It returns unresolved flags together for one repair round. Compare the proposed removal or replacement with the original's scientific meaning before changing the article. The finish review, `finish --inspect`, `fix --inspect` and the [local scanner](../harness/local_checks.md) with `--inspect` distinguish advisory candidates from repair flags.

## Read-only manuscript review

Use the existing rule dictionary for a review without changing the manuscript or recording a revision. For example, from an ERS checkout:

```sh
python harness/slop.py --review --root /path/to/research --genre paper --profile specialist --format json work/estimates.qmd
python harness/slop.py review --root /path/to/research --genre referee-response --fail-on flag --format text - < reply.md
```

`review`, `--review` and `count --review` select the same read-only operation. Ordinary `count` and `fix` retain their original arguments and exit codes. Review accepts UTF-8 Markdown, Quarto, TeX and plain text; `-` reads UTF-8 from standard input (`--stdin-suffix .tex` selects TeX; Markdown is the default). File arguments are relative to the explicit project `--root` (default current directory). Only manuscripts in its `work/` and `data/`, or in a library explicitly named with `--library DIR`, are read. Both the specified path and resolved target must be authorized; hidden paths, settings, credentials, ambiguous drive-relative paths and nonregular files are excluded. The project dictionary is selected separately with `--lexicon`.

JSON format version `1.0` gives the input byte SHA-256, effective rule version and SHA-256, project vocabulary version and SHA-256, genre/profile/field, candidate counts, complete sorted candidates, display metrics, exclusion reasons and executed/unexecuted checks. One file produces an object; multiple files produce an array. Candidate IDs depend on the input hash, rule, action and raw character span. `start`/`end` address the BOM-stripped, LF-normalized Unicode source; `raw_start`/`raw_end` address the decoded original (including BOM and CRLF). Spans are half-open; line and column numbers start at 1. `original_text` reproduces the raw span. The text format lists the same candidates, raw positions and reasons. Neither format authorizes edits.

The shared `slop.source_view` provides the display projection, source/display mappings, block kinds, protected spans and denominators by block kind. Code, formulae, citations, labels, destinations and quoted evidence remain outside expression repair. The conservative local dictionary inspector also checks the raw source and display/whitespace projections to find phrases separated by markup; the source inventory stays intact. Metrics count prose separately from citations, tables, headings and lists. The denominator and genre determine the meaning of each ratio. For example, a work report can contain many parallel entries; a research memo gives its principal comparison greater space than the records of other work. The metrics measure the text actually examined; the quality of the economic argument, the importance of a result and the information a reader needs fall to the writer's judgment.

Actions retain the dictionary distinction: `flag` is an unresolved blocking expression, `replace`/`delete` are proposed deterministic repairs, and `review` is a consultation. Exit 0 means review completed; `--fail-on flag` returns 1 for flags, `--fail-on review` for any candidate, and `--fail-on none` (default) ignores candidate presence. Exit 2 indicates invalid input or configuration, including invalid UTF-8. The review identifies locations; the necessity and validity of the content fall to the writer, and its `checks.not_run` lists comparison of drafts, citation verification, identification judgment and other checks left to the writer. For a finish review of a research memo or paper, reuse the same source projection and applicable review candidates and exclusion reasons. Use the registered genre, explicit selection and profile; an unspecified genre calls for context-independent candidates. Candidate findings from layout, rhythm and lexical review are advisory unless the dictionary establishes a deterministic violation. Preserve required headings, comparison tables, protected source text, formulae and display lists.

The editorial judgment belongs to the writer using the existing question, adopted results and evidence. Read the opening, section sequence, main figures and evidence as the intended reader would. Reconstruct the answer, compare it with the adopted claim, and identify the passages that establish the choice or finding. Examine whether each comparison states its estimand and quantity, each interpretation is supported and each relevant condition remains with the result. Use the existing storyline, claim trace, evidence review and revision correspondence when applicable. Repair a defect in content or the weight and sequence of evidence before a change in wording. That judgment stays with the writer, and the counts in a review support it; reserve a flag for an actual inconsistency or a deterministic expression violation.

## Research-specific terminology

The [common whitelist](lexicon_whitelist.json) keeps its rule, meaning, source, pass and fail examples. `slop.resolve(root, explicit=None)` adds the selected project's vocabulary without altering that whitelist. Its default input is `root/private-config/project-lexicon.json`; `--lexicon PATH` selects a different JSON file inside that root instead. There is no search of parent or sibling projects. The version, base and project byte hashes, effective hash, and invalid/duplicate entries with their source locations are returned with every resolution. A missing default file leaves the common dictionary in effect.

An illustrative private vocabulary:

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

Entries use `allow`, `watch`, `preferred` or `definition`. Each has a unique ID, one literal `term` or bounded `pattern`, matching and nonmatching examples (`positive`/`negative`, or `pass`/`fail`), and a `reason`. `genres`, `fields` and `readers` restrict the scope; `context` restricts the surrounding passage; `case_sensitive` distinguishes capitalization. A preferred term, definition reference, definition already present in the manuscript (`definition_text`), and importance (1–5) can carry author-supplied evidence. Estimands (ITT, ATT, LATE), variable IDs, institution and original source names are classified as protected terminology; a preferred name or missing definition leads to a consultation, and the term stays in place. A definition candidate appears at its first eligible occurrence, with frequency, reader, relevance and reference status. A supplied or expert-reader definition produces no definition candidate.

An `allow` entry affects only matching vocabulary findings at the corresponding interval, optionally limited by `rule`. Findings about a quantity, causal claim, scientific condition, citation or meaning stay in force. Review checks raw and display-projected terms against the same source coordinates, including expressions split by emphasis. Retain the field's standard terminology and explain necessary abbreviations at first use. A project-specific label should help the reader identify the actor, comparison or outcome. For example, specify employment status and hours worked by employed people when those are the two meanings of a margin; established technical translations and the margin of a page retain their respective meanings. Derive the preferred predicate or compound from original passages with the relevant economic meaning, and carry their sources in the existing writing record. Add recurring calques, metalinguistic phrases and formulaic decorations to the common dictionary when the context identifies the problem across research topics.

The dictionary accepts at most 1 MiB, 256 entries, 64 regex entries, 256 characters per term/pattern and 0.10 seconds per regex scan; matching and nonmatching examples must validate. Invalid entries and timeouts are reported explicitly. Candidates include preceding/following text, source, scope, dictionary version and reason. Different definitions in the same scope are a conflict, requiring a distinct context before either term can be preferred. `propose_lexicon_entry(comment, approved=True, consent=True)` accepts an adopted correction (`decision: adopted`, `evidence`, `entry`); it validates and returns a proposal, and a person applies it to the dictionary.

## 規制表現の判定基準

規制表現の判定は、本文の論証に必要な事実を保持し、不要な修辞を除くために行う。語形と構文による分類、文脈における情報の必要性、採る修復を区別する。未使用の手法や操作を述べるだけの否定、既出事項の言い直し、定型の免責や抽象的な評価は、読者の判断に寄与する事実を調べたうえで削る。例えば、`回帰は使わない` を `推定量は回帰の外に置く` と改めても、未使用の手法を述べるだけの文は情報量が同じである。推定対象の定義、識別条件、予測に反する観測、異なる推定値の意味や代替説明を区別する否定・条件・比較は、主張と根拠の間の関係を表すため、本文に残す。

判定単位は表現を成立させる最小の連続区間。構文を判定するには文全体を読み、語尾や演算子で意味が決まる場合はその箇所を採る。辞書が同じ区間に複数の候補を出したときは、文中の働きに即して最も具体的な分類を選ぶ。訂正対比・不明・`有意性` を表す区間の否定は各分類で扱い、独立した表現が重なるときは個別に記録する。分類IDは辞書の `category` と対応する。語形と文脈から用途が確定する不要な修辞を flag・replace・delete の対象とし、条件や研究上の必要性を語形だけで判定できない候補は review（相談）にとどめる。辞書の `academic_context` と原文の前後を読み、技術用法や根拠を確認する。数量、式、引用情報、固有名、コードなどの保護対象については該当する区間を判定から外す。推論の言及の扱いは次の節に定め、本文の言い換えでは推定値、区間の値、基準及び仮定を保つ。

文の削除で失われる量、単位、符号、比較対象、条件、出所、採択済みの命題を調べる。静的削除は、意味を保てる定型の文頭句と独立した埋め草に限定する。該当語を含む箇条項目や表の行ごと削ると、他の文の数量、変数の定義や欠測区分まで消える場合があるので、削除範囲を原文と照合する。科学的な事実を含む候補は原文の位置と修復案を提示し、必要な条件を保つ表現を選ぶ。例えば、処置前の賃金差が拡大した地域で平行トレンドを満たさないという結果は、推定値の解釈に必要な証拠である。数量・条件を明確にして元の事実を回復した修復を認める。内容語の一致率や改訂前後の対応は復唱・同義反復を見つける手段であり、説明の必要性や意味の同一性は採択済みの主張と修復理由から判断する。

繰り返し現れた表現は、最小区間、その文での機能、分類ID、保持する事実、置換文を記録し、固定例に使う。語形で判定が確定する例で辞書を育てるときは `make slop-update` を使う。Markdown の各引用に出典を添える。

以下は語形・構文を分類する例である。文全体の削除や発行停止は、文脈と情報の必要性を調べて決める。

| ID・分類 | 定義 | 和文に含む3例 | 英文に含む3例 | 範囲外の3例 |
|---|---|---|---|---|
| disclaimer 免責 | 話し手が助言、資格、保証、責任を免除する。 | 助言ではありません／一切の責任を負いません／結果を保証しません | This is not advice／We accept no liability／Results are not guaranteed | 所得／標準誤差1.1／p = 0.03 |
| reservation 留保 | 断定や確約を条件、「但し書き」、例外に預ける。 | ただし追加検証を要する／例外を認める場合がある／承認を条件とする | subject to approval／provided that the board agrees／unless otherwise specified | 承認件数23件／標準誤差1.1／回帰係数 |
| concession 譲歩 | 不利な事実、別の主張、反対意見を認めて主張を続ける。 | たしかに高いが／費用を要するものの／小規模とはいえ | although costly／admittedly small／despite the increase | 費用200万円／労働供給／所得 |
| limitation 限定 | 主張や適用範囲を区切る言い回し。 | この範囲に限る／単に観測上の関係／一部にとどまる | applies only to／limited to this sample／merely descriptive | 所得／対象48市町村／2024年 |
| ornamentation 虚飾・抽象的評価 | 誇張、抽象的称賛、曖昧な価値・重要性、装飾的比喩を載せる。読者が事実を見る前に評価を与える語、新聞語、旅行記の決まり文句、陶酔した形容詞（Zinsser 2001, ch. 6, 10, 13, 18）を含む。 | 極めて重要／分析の鍵／画期的な前進 | crucial insight／essential finding／a transformative leap | 推定対象／効果は+4.2pp／鍵交換サービス |
| caution 慎重 | 性急な判断を避けるよう勧める。 | 慎重に解釈する／即断を避ける／慎重を期して | interpret with caution／avoid rushing to judgment／proceed carefully | ΔY／条件付き期待値／p = 0.03 |
| conservatism 保守 | 安全側の推計、現状維持、変更抑制を選ぶ表現。 | 安全側に倒す／控えめに見積もる／現状維持を優先する | a conservative estimate／err on the safe side／favor the status quo | 保守契約／標準誤差1.1／p = 0.03 |
| vagueness 曖昧・抽象 | 程度・主体・量・時点を特定せずぼかす語句。数や比較の代わりに置く程度の修飾語（Zinsser 2001, ch. 10 の little qualifiers）を含む。 | それなりに／何らかの理由／一定程度の改善 | to some extent／quite low／a bit more | 0.71／GDP／所得 |
| tentativeness 弱気・ヘッジ | 推量、可能性、婉曲、自信の弱さを表す。結びで判断を先へ送る逃げ口上（Zinsser 2001, ch. 18）を含む。 | 可能性がある／かもしれない／と考えられる | might raise wages／appears to rise／could plausibly | コードの may()／May 2024／識別 |
| verbosity 冗長 | 既出の繰り返し、不要な前置き、言い直し。一語で足りる所の長い言い回し、動詞が担う意味に足した前置詞（Zinsser 2001, ch. 3 の clutter）を含む。 | 繰り返しになるが／端的に言えば／言い換えれば | as stated above／at this point in time／free up | 影響／95% CI [1, 3]／2019年 |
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
| significance 統計的有意性 | 検定上の有意性、非有意性、統計的な水準、区間・帯・集合・限界と0の位置関係、p値、帰無仮説、検定を言葉で述べる。 | 有意差／有意ではない／5%水準 | statistical significance／insignificant at the 5% level／statistically significant | p = 0.03／標準誤差1.1／95% CI [1, 3] |
| ai_slop AI slop | 定型の文章装飾や会話の埋め草。文脈で機能しない反復、決まり文句、形式的な転換を含む。 | さっそく深掘りしましょう／以下で見ていきましょう／多角的に掘り下げる | let’s delve into／in today’s ever-evolving landscape／here’s the breakdown | 影響／https://example.org/／利益弾力性 |
| impossibility 不可能 | 実行、実現、実施、適用が「できない」、または困難と述べる。 | できない／不可能／困難／しかねる／得ない／わけにはいかない | cannot／impossible／unable to／not possible／beyond the scope | 効果は+4.2pp／対象48市町村／標準誤差1.1 |
| provisional 暫定 | 判断や数値が仮の状態にあり、時点や改訂によって変わると述べる。 | 暫定的／現時点では／仮決定／今のところ／速報値 | tentative／preliminary／provisional／interim results／for now | 2026年4月公表／4月時点の在庫数1,000個／p = 0.03 |
| `connection` 関係の比喩・抽象化 | 知見、制度、行為、人などの関係を、接合、移送、編み込み、合流などの語で述べる。実際の操作、因果、判断または分担を書く。 | `結果を政策に結びつける`／`研究と実務の架け橋`／`知見を計画に落とし込む` | `link evidence to a decision`／`bridge theory and practice`／`weave findings into the plan` | `レコードの接続`／`joint estimation`／`network links` |

`connection` は語形と格助詞、前置詞、修飾語から比喩を判定し、技術用法は 固定例（`hooks/test_check.py`） に従って保護する。一文に両方が現れる場合は、該当箇所ごとに判定する。`結果を政策に結びつける` は `推定値から補助率を決める` と書き、`departments aligned their priorities` は `both departments set the same deadline` と書く。

### 推論の言及

`ja-inference-talk` と `en-inference-talk`（category `significance`）は、本文が次の内容を述べると `flag` になる。引き渡し文書でも `flag` である。

- 区間・帯・集合・上限・下限と0の位置関係。`含む`、`含まない`、`入る`、`外れる`、`またぐ`、`挟む`、`上回る`、`下回る`、`より上`、`より下`、`contains`、`includes`、`excludes`、`straddles`、`spans`、`crosses`、`lies above`、`lies below`、`bounded away from zero`。
- 検定の言及。`p値`、`p-value`、`p < 0.05`、`帰無仮説`、`棄却水準`、`reject the null`、`Wald検定`、`hypothesis test`、`test statistic`。
- `ゼロと区別`、`indistinguishable from zero`、`different from zero`、標準誤差との大小比較。
- `有意`、`significant` の全形。除外は `有意義`、`economic significance`、`practical significance`、`welfare significance`。

`ja-reading-inference-phrasing`、`en-reading-inference-phrasing`、`G1-ja-significance-forms`、`G1-en-significance-forms`、`G1-ja-significance-test-level`、`G1-en-significance-test-level` も引き渡し文書で `flag` になる。助言は日本語規則が `推定値と大きさを本文に書き，区間の値は図表に置く．0との位置関係・p値・有意性は本文に書かない`、英語規則が `State the estimate and its magnitude in the text; put interval values in the exhibit. Leave zero containment, p-values and significance out of the text.` である。

表、図、キャプション、表と図の注（`Notes:`、`Source:`、`注：`、`出典：`、`\caption`、`\floatfoot`、`tablenotes`）は本文の外にあり、二つの `*-inference-talk` 規則は `exhibit_exempt` でこれらを読み飛ばす。他の規則は表と注を従来どおり読む。

### 数量・状態・方法の名称

- 推定精度の名称 Numerical uncertainty・simulation uncertainty・uncertainty interval は標準誤差、区間、シミュレーション精度を表す。Uncertainty remains about future demand は不知を述べる。
- 未知係数・unknown parameter は解く対象の名称。The parameter remains unknown は知識の状態を述べる。
- 条件付き期待値・parallel trends conditional on pre-treatment covariates は分布や識別条件の名称。Maximize surplus subject to the budget constraint の subject to は実行可能集合を定める。The project is conditional on the vote・subject to approval・条件付きで採用する は判断への留保を表す。
- Never-treated・not-yet-treated・excluded instrument・no anticipation は比較群、変数、識別条件の名称。Never treated the request as urgent は行為を否定する。
- Read-only と write-only はアクセス権の名称。Open only the active file は対象の限定を表す。
- 不完全市場・incomplete information はモデルの名称。The report is incomplete は成果物の未完を述べる。
- 推論単位とする は集計・標準誤差の単位の指定。係数をゼロとする はモデルに加える制約の宣言。
- A next state consistent with the recorded firm and action は記録と照合する再現条件である。推定結果と理論の予測を照合する場合は、比較する観測と予測を記し、その一致が成立する条件を述べる。予測との整合は機構の識別とは区別する。
- 犯罪はどれだけ増えるか は量を求める疑問文。交通費だけを集計した は対象を限定する。
- Quarto のショートコードは実行命令として保護する。本文の include the finding は挿入を述べる。
- 0.00159 だけ大きい は差の大きさを述べる。0.00159 だけを集計した は集計対象を絞る。
- Solution note: の note は記録種別の名称。Note: an additional example follows は注記を宣言する。
- 観測データと整合するATE は観測分布に対応する識別集合を表す。結果が政策反応の予測に合うときは、その証拠がどの説明を支持し、どの説明を区別するかを記す。
- Never-taker・never-switcher は割当や処置履歴で定義する比較群。The agency never switched its policy は行為を否定する。
- Excluded selection instrument・excluded-instrument coefficient は除外制約で定義する変数・係数。Officials excluded selection instruments from the asset inventory は対象を除く操作を述べる。
- Compute the Jacobian from central differences の central differences は数値微分法の名称。The central differences between the proposals は差に抽象的な評価を付ける。
- 条件付き平行トレンド、条件付き交換可能性、条件付き最小二乗、条件付き入札分布などは識別条件、推定法、分布の名称。調達契約は条件付きで成立する は確約への留保を表す。
- 実行可能性・交換可能性・微分可能性・観測可能性・到達可能性・比較可能性・積分可能性は、集合、変数または設計の性質。需要が増加する可能性がある は推量を表す。モデルが予測する条件や推定精度を記せる場合は、その根拠と範囲を述べる。
- 本質的上限と本質的下限は測度で定義する量。本質的な課題 は内容への評価を表す。
- 不足座標、不足費用、不足率、在庫不足などは交換公理、損失関数、経済モデルで定義する座標、量または状態。作業時間が不足した は実行状況の否定を述べる。
- 免責額は保険契約の金額。支払不能、観測状態の観測不能・追跡不能、資産価格モデルの複製不能、交渉不成立・取引不成立はモデルや測定の状態。免責を求める・申請の実行は不能である・申請は不成立となった は責任、実行可否、結果を述べる。
- 永続未導入群と未導入トレンドは差の差の比較群と反実仮想トレンドの名称。申請システムは未導入である は実施の進捗を述べる。

- 効果の推定値が+2、基準値が100のとき、+2%の変化を表す。95%信頼区間が[−1, +5]であれば、上限は+6の判断基準を下回る。経済的に重要な大きさの効果の有無は、区間の両端を判断基準に当てて決める。結論を変える精度と識別条件を本文に置く。
- 推定対象は母集団、時点、尺度、重みによって定まる。例えば、取引件数の多い企業に大きな重みを置いた平均と、企業に等しい重みを置いた平均は異なる量を表す。差、否定及び条件は本文に残し、どの企業の行動が各平均に影響するかを書く。
- 理論の反例や `帰無仮説`、識別条件、欠測による識別集合、統計的な精度は論証を構成する。その他・不明を含む表の区分、負号、区間、測定単位及び出典を保護する。採用した推定法、計算結果とともに必要な不採用理由を記す。

## 日本語の論証・語用・文法・表記の確認候補

読み取り専用 review と研究資料の仕上げで `slop.academic_japanese` の該当する候補を用いる。規則ID・助言・閾値は `slop_rules.json` の `japanese_prose.academic_review` に集約する。返す候補は review（相談）であり、原文区間・文ID・分類・理由・関連区間を持つ。密度は観察値として記録する。読点は数と原文順を記録し、検討順は個数の降順とする。R1 の原文・表示座標と R2 の文種・指定見出しを使用する。既存の flag、replace、delete と区別する。文長、短文の連続、名詞の連続、語尾の反復は、文の意味と係り受けを点検する候補である。比較する事実が2つなら二項の列挙も使える。短い定義、図表の参照文、数式の導入やスライドの表題はその文種に沿って扱う。説明の付加と時制の変更は、原文の内容に必要な場合に行う。原稿の修復は候補の文脈を確かめて行う。

| 対象 | 照合・判定 | 保持する例 |
|---|---|---|
| 論証 | 再掲のみの総括・予告、項目数の宣言、否定対比と頻度を周辺の文・列挙と照合する。 | 新規の効果量、研究質問、貢献・識別仮定の個数、帰無仮説、反証・国際比較。 |
| 語用 | 執筆指令の残留、短い「もちろん」、コピー調、初出主題を抽出する。 | 本来の方法の範囲、査読への応答、引用、定義済み用語。 |
| 文法 | 分裂文、主題後の間、発表の短い箇条・見出し、読点過多、動詞列、反復名詞・指示先・主体切替、主題述語の反復。 | 係り受け・比較・条件、数値の桁、式、列ラベル、指定見出し、必要な技術語の反復。 |
| 表記・用法 | `japanese_check.academic_usage` の補助動詞・形式名詞・括弧・文語口語・可能動詞。 | 資料を見る、給付を頂く、事件・為替、信頼区間、出典・仕様・制度の条件、実現可能集合。 |

総括や否定対比の判断は数量・根拠・条件・研究上の意味に照らす。名詞の省略は対象が一意か判断し、主体の変更や新しい用語の定義は前後の経済主体・実証定義・識別条件を確認する。否定・条件・理由の作用域は原文のまま保つ。

原稿の和欧空白、全半角、列挙記号、太字の表示境界は元の規約を優先する。変数名、出典キー・引用文、負号、数式、制度・データ名、区間、千区切りは原文の表記を保ち、個別に確かめて直す。括弧の重複は相談とし、前置き作業を本文へ出す場合はもとの作業順・理由・条件を保つ。命令や条件は原文にあるものだけを保つ。文語・口語・可能動詞は文種と指定 profile に沿って確認し、理論・制度上の可能性や実現可能集合は保持する。候補の採否と意味の保持の記録に、人間の判断を記す欄を設ける。

## Academic benchmark (explicit operation)

Evaluate the actual writing as well as the dictionary matches. For a matched comparison of earlier and revised drafts, hold the research question, sources, adopted judgment, facts and genre constant. Give the reviewer the question and evidence before showing the drafts, with their revision labels concealed for a blind comparison. For each applicable dimension record improved, unchanged, worsened or indeterminate, with source passages and the reason: whether the reader can state the central answer; whether the decisive evidence takes precedence over work records; whether the stated comparison and conditions support the claim; whether magnitude, mechanism, discriminating evidence and implications are explained to the required depth; and whether structure, exhibits and wording improve understanding with the quantitative and scientific meaning preserved. Record passages with deteriorated judgments and repair their cause. Changes to facts, quantities or research decisions belong to the research comparison, and the measured effect of editing covers wording and structure. Keep public fixtures synthetic and treat private examples and independent held-out material separately. Judge an improvement by the reader-facing dimensions above and by the costs and repair rounds of the same writing task.

`harness/slopmine.py benchmark` evaluates saved manuscripts. Use a versioned corpus JSON (`version`, `regex` mapping from rule ID to simple pattern, `records`) and specify both the earlier policy snapshot and the current policy. `harness/tests/fixtures/academic-benchmark.json` is a constructed economic corpus. Keep licensed human excerpts, generated drafts and their citations in the private work area. Each record carries `id`, `source_kind` (`constructed` or `human`), `source` (`citation`, `version`; human also requires `author`, `permission` (permission evidence/reference) and `permission_confirmed: true`), `split` (`train` or `heldout`), `topic`, `genre`, `style`, `text`, optional `path` (format), `labels` (rule ID to Boolean presence) and `label_reviewer` when labeled. A constructed record declares `generation.method` (`manual` with author, or `model` with model, model_version, prompt, prompt_version, task, settings, seed). A matched comparison uses `group` and `variant` (`raw`, `blacklist`, `old`, `new`).

- `benchmark-plan CONFIG --output WORK_PLAN.json` produces 8 economic topics (empirical, theory, referee, reading, policy, seminar, reproduction, correspondence) × 3 styles × 4 conditions. Supply version, model, model_version, prompt_version, settings, seed, regex and `instructions` keyed by the four variants. The optional `native_baseline.generate_comparison(plan, generate)` API takes a caller-provided generator; earlier and additional revision procedures receive the same raw draft. Save the actual prompts, settings, versions and generated drafts in a new corpus file. Generation and evaluation run only by explicit request; the fixture requires no model or exemplar access.
- `benchmark CORPUS --baseline-policy OLD.json --current-policy quality/slop_rules.json --output WORK_RESULT.json` runs raw-source regex and both policy snapshots through their respective matching procedures (the two policy snapshots use the **same current** review engine). All methods use the same document count and current display character denominator. Candidate occurrences are counted separately from document × rule labels. Precision and recall use only labeled units, with undefined ratios serialized as null; false alarms and misses retain opaque document IDs and raw offsets. Absent rules predict no candidate. Origin, split and arm have separate aggregates. Code and input hashes, versions, failure IDs, a reproduction command and limits are saved. Use a fresh output path outside the ERS tree; no existing result or dictionary is overwritten.
- The saved `quality/native_baseline.json` statistics remain a separate diagnostic reference with their original population and denominator, applicable genre, minimum sentence count and thresholds. Compare the observed rate, denominator and candidate passages only for eligible Japanese plain-style economics papers. Use the reference as a diagnostic for the rates of authors as subjects, passive verbs, connectives and endings in eligible papers; correspondence, work reports, memos, slides and short answers fall outside its scope. Optional `--ai-reference` invokes the existing `ai_documents`/training-only mining path (`propose` through `mine_language`) and returns candidate IDs and counts without applying them. Its counts are candidate counts.
- The paired-output check uses `revision_diff.compare_revisions` and `claim_record.review_revision_meaning`. Quantity, citation/protected-range and claim observations retain their distinct categories and positions. Zero observations cannot establish meaning equivalence. Reviewer judgments are optional `annotations`: `meaning` (preserved/changed/ambiguous), `necessity` (necessary/unnecessary/ambiguous), `sufficiency` (sufficient/insufficient/ambiguous), `sentence_readability` and `document_readability` (improved/unchanged/worse/ambiguous), each with status, reviewer and evidence. Unreviewed axes are reported with their own status next to the candidate and decoration counts. These are counts of observations; the reader judges quality and scientific validity.
- `holdout-hashes CORPUS --output PRIVATE_HASHES.json` returns only opaque IDs and full SHA-256 hashes of normalized evaluation sentences and clauses (units of ten or more source characters). `guard PRIVATE_HASHES.json PUBLIC_FILES...` checks whole units, lines, sentences, clauses, table cells and quoted strings, including JSON values and Python string literals. Normalization uses NFKC, removes inline emphasis, whitespace and terminal punctuation. A match prints only path, location and ID and exits 1. Separate training from heldout records; input validation rejects shared normalized document or evaluation-unit hashes across splits. Keep private evaluation examples out of public rules and instructions. Exact normalized matches test whole units; a human checks paraphrases, arbitrary substrings and equivalent examples.

Reproduce the synthetic test with `pixi run --locked python -m unittest discover -s harness/tests -p 'test_academic_benchmark.py'`. Keep the earlier policy snapshot and input corpus unchanged to reproduce a given comparison; select a fresh result path. Supported text formats follow the existing source view (Markdown, Quarto, LaTeX and plain text); OCR, empirical validity and comprehension are evaluated separately. Read the results as properties of the simulated provenance and the artificial reference set.
