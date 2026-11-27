# Writing

Writing expresses the adopted economic result from worksheet stages 1–6. Apply section 3 from the first visible message. Research judgment belongs to ECONOMIST and the task skill; this file governs expression, exemplars and form.

## The exemplar library

Use source wording throughout drafting and revision. The worksheet supplies the economic claims and evidence. Retrieve the expression needed at the current unit, copy its wording and syntax, and adapt economic names and actual quantities. Record the source IDs, page locators, query and copied expressions in Exemplars used. Batch lookups for changed terms or relations and reuse the retrieved passages.

Choose search terms from the actor and action in the adopted claim. Use the economic names in the request and batch lookups for the same language and writing unit with repeated `--query` flags.

On an empty result, retry once with the main term from the claim. Record the query that returned the passage you used.

## 1. Borrow the argument from English originals

Use `exemplars.py borrow --lang en --level paragraph --query "<adopted finding or mechanism>"` for the argument's move and economic reasoning. For a document or section, `outline --lang en --doc DOC_ID` supplies the original sequence of paragraph claims. Use that sequence to organize the established answer. Economic claims and assumptions come from the worksheet.

## 2. Borrow Japanese wording while composing and revising

For a long manuscript or an explicit request for sentence-level planning or review, establish the [writing brief and requirements](../skills/econ-writing/references/paragraph-workflow.md#g1a-versioned-writing-requirements-w1) with the reader, outlet, author authority, evidence, economic scope and manuscript version. Bind the adopted requirements to the argument and paragraph design. Use the existing ParagraphRun for [detailed composition or import](../skills/econ-writing/references/paragraph-workflow.md#g2a-versioned-sentence-composition-and-import-w2): freeze each sentence's intended contribution, claim, source and design binding with `freeze_sentence_intent` before writing; confirm the text with `accept_sentence` using the frozen hash. A supplied manuscript uses import and preserves the original. Record the intent’s origin and status: author report, inference or unavailable (`unknown`). Retain the stable unit IDs, generations and lineage of sentences, equations, tables and notes. Ordinary short answers and paragraph tasks continue through the existing brief and exemplar procedure.

First state the paragraph's intended answer in the economic names used by the question. For a comparison, name both observations, choices or periods and the same outcome for each. Select one economic point that changes the requested judgment. Write it with verbs and complete clauses; technical labels and nested comparison nouns stay in the derivation. Query exemplars from this plain statement and borrow expression for that meaning.

Use the same retrieval tool at the unit being written:

| Unit | Source retrieval | Borrow |
|---|---|---|
| Vocabulary, phrases and expressions | `borrow --lang ja --level phrase --query "<actor and action>"` | Original collocation and its full sentence; noun–verb combination and particles |
| Sentences and syntax | `borrow --lang ja --level sentence --query "<economic relation>"` | Complete sentence, predicate, clause order, before/after context and connective |
| Paragraph | `borrow --lang ja --level paragraph --query "<judgment and economic reason>"` | The original claim, explanation and consequence in their order |
| Document or section | `outline --lang ja --doc DOC_ID` | Sequence of paragraph claims for the requested artifact |

1. Select the draft format in section 5. Select a source paragraph expressing the plain judgment or mechanism and use its sentences to start the draft. Consult the retrieved full sentence and context before borrowing its language. Use economic objects and actions as query terms. Variable definitions serve requests for those definitions.
2. Look up new technical compounds, predicates and noun–verb combinations for the changed passages. For a revised subject–predicate–object relation, run `borrow --relation FIRST SECOND THIRD --limit 2` for passages from two originals. Supply terms in source order, such as `借り手 担保 差し入れる` (Japanese subject, object, predicate) or `borrowers pledge collateral` (English subject, predicate, object). Adopt a new compound from an actual source or express its meaning as an ordinary clause. Compose from the retrieved phrases and sentence structure, using the adopted quantities and evidence.
3. During rewriting, search again at the changed unit. A new compound noun, predicate or noun–verb combination receives a phrase lookup; a changed subject–predicate–object relation receives a sentence lookup; a changed paragraph argument receives a paragraph lookup. Copy the returned wording with the same kind of subject, action and object. Adapt the actual actors and quantities while expressing the economic relationship established in the worksheet. Reuse unchanged source expressions.
4. Complete the existing finish review from the original question: a reader using its named objects can identify the two sides of every comparison, the outcome and the resulting action or finding. Replace compressed noun chains with those complete clauses. Delete tangential methodological discussion and warnings about claims or interpretations outside the request. Check each sentence against the adopted result and the source's full sentence. Use the task's economic names to state who acts, what the actor does or compares, the object and the resulting finding. Lead with the interpretation, scope or analytical result. Check each technical compound with its governing verb and name each pronoun's referent. Record the source IDs and copied expressions for each paragraph in Exemplars used; remove source comments from the public draft. Publish the edited draft through section 5. A marked passage follows the same local lookup and editing procedure.

Settle the content, structure and order of the whole document and of each section before the wording, then write each sentence from that content in the composition of [native Japanese](#native-japanese-composition). The delivery checks compare author openers, open connectives, passives and copular and past endings with native economists' rates.

Run retrieval sequentially. Papers use 「，．」, conversational answers 「、。」; slides follow the selected originals.

## 3. Expression rules

**Detailed editorial review.** Use the same genre, profile, dictionary and protected source coordinates on both versions. Start with [G3a's frozen diagnosis](../skills/econ-writing/references/paragraph-workflow.md#g3a-diagnose-the-detailed-manuscript-before-proposing-repairs); consult the adopted claim, evidence and sentence intent, freeze the diagnosis, then attach repair options. Use `slop.review_report` for lexical and structure candidates, and `revision_diff.compare_revisions` for complete old/new correspondence. Classify each candidate by its effects: typography, context-dependent wording or scientific content. For example, changing “2.6 percentage points in treated districts” to “2.6 percent in all districts” changes the unit and population. A connective replacement with the propositions preserved changes expression. Preserve identifying conditions, scope, signs, confidence intervals, qualification, quantities, source editions, quotations and protected blocks. Record author decisions and rechecks against the affected generations through the [versioned editorial revision](../skills/econ-writing/references/paper-workflow.md#versioned-editorial-revision); reopen affected research decisions upon changes to the adopted meaning. The ordinary local review of a short passage remains available.

**All-stage record.** Apply the [regulated-expression definitions](../quality/prose_rules.md#規制表現の判定基準) from the first worksheet entry and visible message. Use affirmative clauses and state the source-backed result, its determining reason and actual quantities. Record the strongest supported conclusion before drafting. Progress gives the current operation or saved finding.

1. Use affirmative predicates. State what the comparison identifies, what the adopted specification does and which action follows. Express a detected error as its exact corrected result or replacement. Preserve scientific meaning by choosing the concrete supported claim. Lead with the answer in direct replies. In artifacts, use the [genre registry](../registry/genre_structures.json) for structural defaults and projections, and place the answer where it serves the argument. State the answer and magnitude in the abstract. A recommendation states the adopted action and its economic intuition. A review states its strongest derived conclusion and the economic reason that establishes it. A quantitative request receives the quantity and its specification. Deliver the requested artifact itself.
2. Preserve evidence and saved measures of precision. Each number retains its source, population, unit and saved interval. Present computed values themselves. Section 5 selects `publish-brief` for two-page decision and implementation briefs with signed results, `publish-referee` for English referee reports with labeled quantities, `publish-labeled` for other labeled quantity lines, and `finish-table` for estimates that require the sample and period on each row. For other numerical passages in documents and slides, compose the wording and project the numerical draft through [Artifact scope](../skills/econ-writing/references/result-artifacts.md#artifact-scope) before the existing finish transaction. Routine statements promising a confidence interval, standard error or estimate belong in the worksheet. A design review leads with its strongest substantive judgment and the economic derivation that establishes it. Use precise work-specific names and specification labels; standard methods and software need their names. The result's actual scope and evidence determine the claim.
3. For Japanese, retrieve and copy wording at the unit being composed or changed under section 2: vocabulary, phrase, sentence, paragraph or document. Adapt economic names and quantities to the adopted finding and use the original predicates, particles and clause structure. State each sentence's relation to the one before it with a connective of cause, consequence, restatement or sequence (したがって, そのため, その結果, すなわち, 次に), and vary the sentence-final forms. In だ・である style, use である, となる, past forms, 体言止め and, where the sentence is a plain assertion, だ. The finish review flags three consecutive sentences with the same final form (`ja-ending-run`). Write explanatory sentences in the manner of economists' Japanese prose: put the subject in the first half, state each relation with a verb, open a list of nouns into clauses with their own verbs, and give a sentence room for its reason. The finish review also flags eight or more consecutive nouns (`ja-noun-chain`) and three consecutive sentences of 30 characters or fewer (`ja-short-run`). Choose the Japanese verb for the actual operation. Use 「読み込む」 to load a file, 「取得する」 to retrieve a value, 「参照する」 to consult a document for guidance, 「解釈する」 to interpret a result, 「確かめる」 to check a match, and 「読む」 to read a text. Use 「出力する」 when a command outputs a result and 「得られる」 when a calculation yields one. Use 「与える」 to supply a value and 「登録する」 to register a record. Use 「調べる」 to look up information. Write a sequence as a sentence (取得したデータから推定値を作り、その結果を保存する) in place of arrows. The finish review flags these carried-over verbs and arrows in sentences (`ja-read-calque`). Complete the existing finish review against the source expressions used in each paragraph. For choice requests, name the contrasting economic settings, explain their induced behavior and different recommendations, then adopt one action under ECONOMIST Selecting an action. Omit self-evident premises and restatements of the objective. Keep derivation details and measurement plans in the worksheet.

   In every genre, turn three consecutive short sentences into a bullet list. Give parallel facts, attributes, findings, steps or conditions one grammatical form and open the list with a sentence stating the claim the items support. Use at least three items. Give each item a subject and predicate or a noun phrase with its measure. Combine two items in one sentence. Keep sentences that follow by cause, consequence, restatement or sequence in connected prose, using the connective for that relation. Apply the slide profile to bullets on slides.
   In every genre, give a Japanese prose sentence its reason, size or condition in one clause or move parallel items into a bullet list when the sentence has a numeral count of zero and either has at most 20 characters and ends in a predicate or has at most 40 characters and uses a labelled copula.
4. Apply the [regulated-expression definitions](../quality/prose_rules.md#規制表現の判定基準). Repair marked prose in this order. First test deletion: remove the sentence when the remaining text already gives the reader every fact it carries, as with a method left unused, an action left undone or a sentence whose content is a contrast label between two objects. Otherwise state the existing object concretely: the method used, the value obtained, what each source or actor did. A rewrite that keeps the marked meaning in affirmative wording fails this step; `推定量は回帰の外に置く` for `回帰は使わない` is the example. Preserve every number, unit, sign, fact and supported relationship that the reader needs. Put computed standard errors, confidence intervals and numeric p values in tables. In a paper reading, state the estimate, its unit and its size against the baseline mean. Explain what that size means in the outcome’s terms. State the effect directly, as in 「配属は武力行使率を高める」. Use 「著者は…と解釈する」 when attributing a mechanism to the authors. Give the paper’s factual reason for the variation in the identification slot. For a figure, state what it plots and answer the question with the direction and size of the pattern.

   Render the delivered reading with `claim_record.py render RECORD GENRE LANGUAGE --output FILE`, keeping claim marks in the accompanying `*-marked.md` draft.

| 指摘する表現 | 言い換え |
| --- | --- |
| `別の`（another の意味） | `他の`が平明な表現。他の対象を指す名詞の前では`別の`も通る。 |
| `〜のない X` | 状態を肯定文で述べる。例は「初めて収監された被告人」。 |
| `〜しうる`、`〜こともある` | 動詞で言い切るか，理論が予測する関係を述べる。 |
| 値や推定についての`動かす` | `変える`または`変わる`を使う。 |

For the magnitude of an empirical result, give the signed estimate and its standard error in the table. In prose, state the direction of the point estimate and explain the magnitude in the outcome’s terms. Give the measured change, estimate or test statistic in the sentence that describes an empirical series as flat or an effect as disappearing. For example, report the change in dispensing days or the p value of the joint pre-trend test.

### Native Japanese composition

Japanese research prose written from an English draft has a measurable shape. The baseline in `quality/native_baseline.json` counts it in 51,045 sentences of 174 Japanese economics documents written in である style, and the delivery checks compare a finished document with it.

| Feature | Native economists | Readings written from English |
|---|---|---|
| Sentences that open with the authors as subject | 0.01% | 23% |
| Sentences that open with a connective the lexicon leaves open | 9% | 0.3% |
| Sentences that end in the passive | 7.9% | 0.3% |
| Sentences that end in である, となる or に当たる | 13% | 6% |
| Sentences that end in the past form | 12% | 20% |

#### Content first, wording second

Settle the content before the wording, for the whole document and again for each section: the question each section answers, the claims in their order, the relation of each claim to the one before it, and the numbers with their sources. Freeze that content. Then write each sentence in Japanese from the content, with the English draft out of view. A change of content reopens the first step, and a change of wording stays in the second.

#### Composition

- Call the paper itself 本稿 or 本論文. Name the authors once in a paragraph, and open at most one sentence in ten with 著者は.
- Say what the authors did by making the object the topic or by the passive: 「データは…から作られた」「推定値は…と比べられる」. The subject can stay unwritten when the previous sentence supplies it.
- Join sentences with the connectives that the lexicon leaves open: したがって, そのため, このため, ここで, 例えば, すなわち, つまり, ところが, これに対して, まず, 次に, そこで. The lexicon regulates `また`, `さらに`, `なお`, `ただし`, `しかし`, `一方` and `同時に`, and the count leaves them out.
- State definitions, classifications and states of affairs with である: 「比較の対象は，終電を据え置いた路線である」. Write what the authors did and observed in the past form, and mechanisms, definitions and the content of an exhibit in the present form.
- Keep a sentence within 90 characters and join at most four noun phrases with の. Put a computation in an equation block.

#### Calques to avoid

| Written form | Source in English | Write instead |
|---|---|---|
| `記録を追う` | follow, track | 調べる，確かめる，把握できる |
| 〜と結びつける | link, connect | 対応させる，突き合わせる，並べて測る |
| ゼロに近づく | approach zero | 推定値と標準誤差を述べる |
| 論点は…である | The issue is | 行為者を主語にして述べる |
| 〜は…ことである | the point is that | 動詞で言い切る |

New calques go to the lexicon with advice and a pair of fixtures. Measure the cost of a candidate first: `python3 harness/native_baseline.py build` rebuilds the baseline from the exemplar library, and `python3 harness/regulated_prose.py --hits` lists every place in the repository that a new rule would stop.

## 4. Form

Use the [Japanese](../profiles/academic-ja/PROFILE.md) or [English](../profiles/top-five-en/PROFILE.md) profile for document form and the matching template in `tex/`. A conversation follows the user’s requested length and headings. Give the answer in one line, then give the evidence with the decisive procedure and actual quantities, then state the next action that follows from the finding. End with the finding when the answer completes the request. Present a necessary identifying condition with the result it qualifies. Each section of a reply states a finding with its evidence; scientific conditions and measured precision sit inside the evidence they qualify. Profiles and templates specify presentation.

In the work report and handoff brief, use prose lists with lead sentences for parallel findings within an issue. The report's operation log uses its table. The report and brief keep the entries required by their forms.

For a short reply, give the result, its determining evidence or the path to the deliverable, and the resulting action in that order. Use the freeform finish in section 5 when the request calls for a short prose draft.

## 5. Finish

1. Complete the worksheet headings, knowledge IDs, expression entry and closing header. Completed work uses Status: closed, Current step: 7, Next action: none. For a three-paragraph Japanese empirical policy introduction, use the [introduction recipe](#three-paragraph-japanese-empirical-policy-introductions). Use the matching recipe below for other structured drafts. Save freeform drafts with:

   ```sh
   python3 hooks/check.py finish work/TOPIC.md --session SESSION < work/TOPIC-draft.md
   ```

2. The hook supplies the concrete session argument. To select settled work before edits, use `python3 hooks/check.py bind-worksheet work/TOPIC.md --session SESSION`. Finish records the worksheet under the active task.
3. The body is UTF-8 text with terminal CR/LF characters removed; every other character is preserved. Finish saves the answer and hash receipt and returns their paths, hashes and finished status. Report the complete saved body.
4. Finish loads the genre metadata in the body and the recorded source deliverables. It reports structural repairs in one list. A successful finish records the outline with the body hash and reports the frame titles and message IDs, or the first sentence of each paragraph in a paper or memo, on the first finish of that version.
5. For a revision with saved results, add `Revision evidence: {…}` to the worksheet with the project-relative `original` and `contract` paths. The JSON contract gives `results` with `id`, `labels`, `unit`, `population`, and `period`, and `fixed` passages with `text` and `sha256`.
6. For an explicit manuscript revision review, use the existing [integrated review and replay](../skills/econ-writing/references/revise.md#explicit-integrated-finish-review-and-replay-r19r20) with the original and draft, pinned sources, contract and current ParagraphRun or registration where supplied. Run `hooks/check.py revise-check --root . --request work/revision-input.json --output work/revision-review.json`. Record the candidate dispositions under the current unit versions. Pass `--revise-check work/revision-input.json --revision-output work/revision-review.json` to the same finish command when releasing that draft; the reviewed draft must match the finished body. The receipt binds the input, rule and implementation hashes; replay or recheck after a dependency changes. The legacy worksheet revision evidence and ordinary finish commands retain their usual entry points.

7. For a versioned manuscript, complete the [final checklist and publication packet](../skills/econ-writing/references/paper-workflow.md#final-checks-of-a-versioned-manuscript). Use `revision_receipt_provider` with the current review when applicable; require a current review for certification and rerun an expired review against the new draft. Reconfirm changed checks against the new body and evidence. Render the requested static manuscript using the same run. Retain private sentence annotations, comments and editorial records in the writing state; publish the approved Markdown, Quarto or LaTeX body with the existing receipt.

8. Use `finish --inspect` for explicit user instruction or repair of a directly established local error. Finish reports one rewrite request for flagged passages. The revised draft must clear the same rules before publication. Marked passages follow section 2. Inspect rendered pages at explicit user direction or to repair an evident local rendering error.

### Two-page policy briefs with signed results

Use `publish-brief` for a decision on page one and implementation on page two. Save the adopted content as `work/TOPIC-draft.json`.

```sh
python3 hooks/check.py publish-brief work/TOPIC.md work/TOPIC-draft.json --session SESSION --max-words LIMIT
```

```json
{
  "decision": "Fund weekend service on the busiest route.",
  "results": [
    {"label": "Completed trips per weekend", "quantity": "+800", "unit": "trips"},
    {"label": "Operating cost per completed trip", "quantity": "−5", "unit": "percent"}
  ],
  "reason": "Compared with the current timetable, the added departures carry more riders during the busiest hours and lower the operating cost per trip.",
  "implementation": "Assign the added buses to the busiest departure windows.\n\nUse trip counts and the operating ledger to track both outcomes."
}
```

Lead with the action in `decision`. Give the results that determine the choice. Copy each measure name, signed change and unit from the adopted evidence. Use `reason` to explain why those changes favor the action over its alternative. Use `implementation` for concrete steps and how to measure the outcomes. Supply `--max-words` when the request sets a cap. The command saves both Markdown page sections and prints the complete brief. Output that body verbatim for a Markdown brief, the default format. When the user specifies a rendered format, use the same body as the source for rendering.

The `reason` and `implementation` fields accept a lead sentence and Markdown bullets for parallel findings and steps.

### Short replies with a decision and a signed effect

When the user asks for an action and a signed effect in prose, save the adopted results as `work/TOPIC-draft.json`.

```sh
python3 hooks/check.py publish-decision work/TOPIC.md work/TOPIC-draft.json --session SESSION
```

```json
{
  "decision": "Fund repairs to the failing pumps.",
  "mechanism": "Repairs prevent outages by restoring pump capacity. A reserve crew speeds dispatch when a pump fails.",
  "effect": "With a reserve crew, the average wait before dispatch falls by {change}.",
  "change": "30 minutes",
  "derivation": "The reserve crew cuts the average time to dispatch from 75 to 45 minutes."
}
```

Use `decision` for the adopted action and `mechanism` for the economic difference that selects it. Name the outcome the source measures in `effect`, even when the opening question uses a broader term. Put `{change}` where the value and unit belong in that sentence. Give the direction with the predicate or a sign. Use `derivation` for the arithmetic or comparison that yields the effect. The command saves the two paragraphs and prints the complete saved answer. Output that text verbatim.

### Labeled quantities in short replies

Save the adopted results as `work/TOPIC-draft.json` and use the same finish transaction.

```sh
python3 hooks/check.py publish-labeled work/TOPIC.md work/TOPIC-draft.json --session SESSION
```

```json
{
  "results": [
    {"label": "Fare rebate", "quantity": "700", "unit": "riders"},
    {"label": "Extra departures", "quantity": "+120", "unit": "riders", "comparison": {"from": "Current schedule", "to": "Expanded schedule"}}
  ],
  "recommendation": {"label": "Recommendation", "action": "Add departures."},
  "reason": "The fare rebate lowers travel costs and leaves capacity at 700 seats. Extra departures add 120 seats to the full route."
}
```

Copy the requested labels and write each computed value or range as text with its sign and precision. Use a dedicated field for the measurement unit, such as `riders`. When a quantity identifies a specific pair, supply its two names as `comparison.from` and `comparison.to` in the order used to derive the result. The command prints the pair after the unit, as in `(Current schedule–Expanded schedule)`. State any scope shared by the results in the explanation. For a requested labeled decision, fill `recommendation`. Use `reason` for the decisive mechanism and implementation. For a policy choice, name what each option changes, what determines the outcome, and how to carry out the preferred action. The command saves the finished body and prints it to stdout. Output that text verbatim. With `--inspect`, the inspection receipt goes to stderr.

### Referee reports with labeled quantities

Use `publish-referee` for an English referee report that asks for labeled quantities, an editorial decision and an economic implication. Save the adopted content as `work/TOPIC-draft.json`.

```sh
python3 hooks/check.py publish-referee work/TOPIC.md work/TOPIC-draft.json --session SESSION
```

```json
{
  "finding": "The paper's pooled result masks a ridership decline on the peak routes targeted for expansion.",
  "evidence": "Table 3 shows that off-peak routes account for the entire pooled gain.",
  "results": [
    {"label": "Pooled effect on ridership", "quantity": "+3", "unit": "percent"},
    {"label": "Effect on peak-route ridership", "quantity": "−4", "unit": "percent"}
  ],
  "decision": "Major revision. Center the paper on the peak-route decline that governs the expansion decision.",
  "implication": "During the trial, free fares cut peak ridership by four trips per 100 trips at the current fare. Keep the current fare on peak routes."
}
```

Lead with the issue that decides the paper's fate. In `evidence`, show how the source comparison establishes that finding and, for a demonstrated error, why it changes the headline result by the reported amount. Give each requested quantity its own label, sign and unit. State the verdict and its reason in `decision`. In `implication`, use the decisive result to say how much the outcome changes relative to the relevant alternative in the named population and period. Give the action that follows when the report asks for one. Write each prose field on one line. Output the finished text from stdout.

### Estimates with sample and period on each row

Use this recipe when a short report or memo asks for each estimate with its sample and period. Put the recommendation and the evidence source before the table. Give each outcome a short label and put the signed estimate and its unit in the next cell. Report computed thresholds and give each quantity its own definition in the surrounding prose. Name each row’s sample and period. State the measurement window as each year or the full follow-up. Use the observed margins to explain the recommendation.

```sh
python3 hooks/check.py finish-table work/TOPIC.md work/TOPIC-draft.json --session SESSION
```

```json
{
  "before": "Keep the fare rebate on off-peak routes. Table 2 estimates its effects.",
  "results": [
    {"label": "Ridership", "quantity": "+800", "unit": "trips per week", "sample": "12 off-peak routes", "period": "May–June 2025, weekly"}
  ],
  "after": "The additional trips use seats already available on those routes."
}
```

`before` and `after` are optional Markdown blocks for the report text. Set `headings` with `label`, `estimate`, `sample` and `period` to supply custom or translated column headings. The command renders the table and runs the same finish transaction. Output the complete saved answer.

### Three-paragraph Japanese empirical policy introductions

Use `publish-targeted-intro` when a signed subgroup effect gap determines which group to prioritize. The opening paragraph gives the constraint, the signed gap and the allocation decision in that order. Use the sources authorized by the request. Use 「，．」. The interpretation can use a Markdown lead sentence and bullets within the evidence part. Write the other prose fields on one line each.

```sh
python3 hooks/check.py publish-targeted-intro work/TOPIC.md work/TOPIC-draft.json --session SESSION
```

```json
{
  "stakes": "郊外への終電が早いと，夜間勤務を終えた労働者は鉄道で帰宅しにくい．",
  "policy_contrast": {"label": "終電延長による深夜の鉄道利用率の効果差", "quantity": "+2.6", "unit": "ポイント", "comparison": {"from": "乗継便の少ない地区", "to": "乗継便の多い地区", "from_quantity": "+3.2", "to_quantity": "+0.6"}},
  "decision": "深夜の鉄道利用を増やすため，市は次期の終電延長で乗継便の少ない地区を優先する．",
  "design": "終電を延長した地区と従来の時刻を維持した地区を差の差法で比較し，延長初年度の効果を推定した．",
  "results": [
    {"label": "延長地区の深夜の鉄道利用率への平均効果", "quantity": "+2.0", "unit": "ポイント", "precision": "地区単位でクラスタ化した標準誤差は0.6ポイント"},
    {"label": "夜間勤務者の帰宅時の平均待ち時間への効果", "quantity": "−5", "unit": "分"}
  ],
  "interpretation": "待ち時間が短くなり，夜間勤務を終えてから鉄道で帰宅するまでの時間が縮まった．",
  "contribution": "甲（2021）は増便に伴う日中の利用率の上昇を示し，乙（2023）は夜間勤務者の帰宅時刻を記録した．本稿は，終電延長が深夜の利用率をどれだけ高めたかを乗継便の本数別に推定する．"
}
```

In `stakes`, state the policy and the constraint it changes. Put the decisive comparison in `policy_contrast`. In `decision`, name the policy actor, objective, action and group to prioritize. Put the sample and period in `design` or the relevant result label. Put the overall effect first in `results`, followed by any mechanism estimate that explains the decision. Each `label` names the outcome and the estimate. Copy signed quantities and units as text. Use `precision` for that row’s saved standard error, interval or p value. A comparison prints the signed gap with both group names in `from` minus `to` order, followed by the group estimates when supplied. Use `interpretation` to explain what the measured mechanism outcome says about the constraint in `stakes`. In `contribution`, pair each prior study's finding with the new policy margin or comparison. Output the saved introduction printed by the command.

Use `publish-intro` for other Japanese empirical policy introductions with the same three parts. Reuse the shared fields, omit `policy_contrast`, and put any comparisons in `results`.
