# Writing

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py runtime/WRITING.md SECTION` (its number or title).

- Common core
- Imitate exemplar documents
- 1. Look up wording
- 2. Japanese wording while composing and revising
- 3. Expression rules
- 4. Form
- 5. Finish
- Two-page policy briefs with signed results
- Short replies with a decision and a signed effect
- Labeled quantities in short replies
- Referee reports with labeled quantities
- Estimates with sample and period on each row
- Three-paragraph Japanese empirical policy introductions
<!-- END GENERATED CONTENTS -->

Writing expresses the adopted economic result from worksheet stages 1–6. Apply section 3 from the first visible message. Research judgment belongs to ECONOMIST and the task skill. This file governs the selection and order of established claims and evidence, exemplars and expression.

## Common core

This core applies at every stage and to every reply. Full recipes and exemplars apply to a deliverable that is a text (paper, section, memo, slides, referee report, translation, revision) and load at the compose and review stages (`scripts/route_registry.py read prose.all`).

- Treat every default LLM expression as slop (R5 in AGENTS.md). Take the wording, vocabulary, phrases, expressions and notation of each text a person reads from human-written documents of the same kind: the exemplar documents open beside the draft, the project's literature and the user's own documents. LLM house style and its standard notation are prohibited.
- Apply the [regulated-expression definitions](../quality/prose_rules.md#規制表現の判定基準) from the first worksheet entry and visible message. Delete by function any sentence that disclaims, hedges, concedes, limits, defers, annotates or pads. State the supported fact directly.
- Lead with the answer to the actual question: what the comparison identifies, what the adopted specification does, which action follows. Give each number its source, population, unit, period, sign and saved interval, and a reference such as a baseline mean or decision threshold.
- Explain the actors, margins or constraints that produce the result, and report which predictions the observed outcomes support.
- Write complete clauses, define technical terms and abbreviations at first use, and name each outcome, group and sample.
- Japanese uses natural economists' prose; papers use 「，．」 and conversational answers 「、。」. Choose each verb for the actual operation.

## Imitate exemplar documents

Every text a person reads is written by imitating published documents of the same kind, part by part: top-journal papers for a paper, economists' talks for slides, central bank, ministry and institute reports for a memo. Measured norms, ERS templates and passing checks measure compliance; the exemplars decide whether the text is good.

Whether a matter is written, where and at what length is decided by the exemplars. What their unit of the same job omits stays out of the draft, true or false. What they cover sits at their position with about their length. Being true, being part of the method or being available is no reason to write anything; ERS sets no rule that keeps a passage for being a fact.

1. **Collect.** Choose five to ten exemplars of the same kind for a reader of the same kind: for a paper, top-journal papers with a question and design of the same kind. Their topic can vary: what a part shows, in what order and in which sentences carries across topics. Japanese slides imitate council and study-group materials (審議会・研究会の資料), RIETI and Bank of Japan decks; a Japanese report imitates white papers (白書) and institute reports. A delegate (Codex or a subagent) searches and saves candidates in `data/literatures` or `work/<topic>/exemplars` with their source; the reading stays with the writer. `harness/exemplar_pages.py` reads a library document from the library by the ID `skills/econ-writing/scripts/exemplars.py list` prints first.
2. **Read them through.** The writer prints and reads each exemplar in full with `harness/exemplar_pages.py read FILE --record RECORD` (`--pages N-M` for a long one), every page from the abstract to the conclusion; summaries, abstracts, search snippets and excerpts are lookups. Read how it moves from problem to setting, data, result and channel; its first figure and main table; how a results paragraph carries an estimate to its economic size; what a slide shows and what the speaker says. Name them in worksheet section 7.
3. **Write section by section, paragraph by paragraph and sentence by sentence beside the counterparts.** Open the corresponding unit of at least three exemplars at each level and compare them before writing that unit:
   - **Section** (abstract, introduction, setting, data, design, each results section, conclusion; a slide; a memo's opening): which content the exemplars select for it and which they leave out, and the order in which they show it. `python3 harness/exemplar_pages.py open PART PDF...` prints the part of each document with its pages; `map PDF...` lists the parts each document prints.
   - **Paragraph**: for each paragraph of the draft, the exemplar paragraphs that do the same job (`open PART PDF... --paragraphs` numbers them ¶1, ¶2 ...): what the paragraph claims, the evidence it gives and the order of its moves from claim to reason to consequence.
   - **Sentence**: for each sentence, the exemplar sentences that do the same job (`open PART PDF... --sentences` numbers them ¶2.3): its expression (what the subject is, which verb carries the claim, where the number and its reference sit), its phrasing (connectives, clause order, collocations) and its vocabulary (the field's terms for the actor, the change and the outcome).
   Write the unit by tracing these five things from the exemplars: content selection, argument structure, expression, phrasing and vocabulary. Put the adopted question, data and saved results in place of theirs; a number, interval or qualifier enters a sentence exactly where its exemplar sentences carry one. The model's default sentences are slop: build every sentence of the draft from an exemplar sentence doing the same job, keeping its structure, connectives and words. Once content and order are settled, write each paragraph with `harness/paragraph_packets.py`: select, write and review each go to a new agent given the packet alone.
4. **Rebuild exhibits after the exemplars' exhibits.** Rebuild the first figure and the main table with the project's own data after the exemplars' figure and table: the kind of figure (raw outcome series, map of treated and comparison units), the axes, the number of columns, the rows shown and the length of the notes. Package output from the runner is appendix material.
5. **Record the trace.** Add each title, paragraph (by its first sentence) and sentence to `work/<topic>/imitation.tsv` as it is written, from units printed by `open PART FILE --sentences --record RECORD`: `python3 harness/exemplar_pages.py trace RECORD UNIT LOCATION "DRAFT TEXT" --from "FILE PART ¶P.S" --from ...` (or `--batch` for a paragraph) copies the exemplar units' text beside the draft's. Name the record on the worksheet line `Exemplar documents read`; finish refuses a delivered document until every unit has its row (`check RECORD --document DRAFT` lists the rest).
6. **Read every unit beside its exemplars.** `beside RECORD` prints each draft unit above its exemplar units; read all rows, one by one, and rewrite each unit whose content, order, expression, phrasing or words depart from them. Finish refuses until every page of each exemplar is read and every current row has been printed by `beside` after its last change. Then read the whole document beside its exemplars. The expression scan, number trace, citation check and build return code are hygiene and are reported as such.

## 1. Look up wording

`skills/econ-writing/scripts/exemplars.py` retrieves single phrases, sentences and paragraph outlines from the expression database. Use it to look up how economists say a specific relation once the part is being written beside its exemplar documents; the documents themselves stay open beside it. `borrow --lang en --level paragraph --query "<adopted finding or mechanism>"` returns a paragraph that states a similar relation; `outline --lang en --doc DOC_ID` returns the sequence of a document's paragraph claims.

## 2. Japanese wording while composing and revising

Design the body through [W1–W2](../skills/econ-writing/references/paper-workflow.md#w1-argument-sheet) and [G1](../skills/econ-writing/references/paragraph-workflow.md#g1-paragraph-sheet) in either language. W1 selects the reader's question, the strongest adopted answer and the evidence that determines it. In W2, take the sequence of topic sentences from the exemplars open beside the draft and adapt their reasoning to the adopted claims. Use G1 to develop the paragraphs and carry the result of each into the question the reader asks next. A short answer can complete the same work in its existing brief, worksheet or sentence. Follow the outlet's requirements and the order in which the exemplars and the reader need the evidence. A memo can give the decision and its decisive comparison in the opening paragraph, then explain the reason and its consequence. A paper establishes the premises its result depends on and develops the argument from that result. Choose headings after planning their substantive answers. Take the voice, tense and register from the exemplars (Zinsser 2001, ch. 8).

For a long manuscript or an explicit request for sentence-level planning or review, establish the [writing brief and requirements](../skills/econ-writing/references/paragraph-workflow.md#g1a-versioned-writing-requirements-w1) with the reader, outlet, author authority, evidence, economic scope and manuscript version. Bind the adopted requirements to the argument and paragraph design. Use the existing ParagraphRun for [detailed composition or import](../skills/econ-writing/references/paragraph-workflow.md#g2a-versioned-sentence-composition-and-import-w2): freeze each sentence's intended contribution, claim, source and design binding with `freeze_sentence_intent` before writing; confirm the text with `accept_sentence` using the frozen hash. A supplied manuscript uses import and preserves the original. Record the intent’s origin and status: author report, inference or unavailable (`unknown`). Retain the stable unit IDs, generations and lineage of sentences, equations, tables and notes. Ordinary short answers and paragraph tasks continue through the existing brief and the exemplars.

State each paragraph's intended answer in the economic names used by the question. For a comparison, name both observations, choices or periods and the same outcome for each. Select the economic point that changes the requested judgment. Write it with verbs and complete clauses; technical labels and nested comparison nouns stay in the derivation. Define needed technical terms and abbreviations at first use. Look up wording for this plain statement when the exemplars open beside the draft leave a phrase undecided.

The database answers a lookup at the unit being written:

| Unit | Source retrieval | Borrow |
|---|---|---|
| Vocabulary, phrases and expressions | `borrow --lang ja --level phrase --query "<actor and action>"` | Original collocation and its full sentence; noun–verb combination and particles |
| Sentences and syntax | `borrow --lang ja --level sentence --query "<economic relation>"` | Complete sentence, predicate, clause order, before/after context and connective |
| Paragraph | `borrow --lang ja --level paragraph --query "<judgment and economic reason>"` | The original claim, explanation and consequence in their order |
| Document or section | `outline --lang ja --doc DOC_ID` | Sequence of paragraph claims for the requested artifact |

1. From the W1–W2/G1 plan, select a source paragraph whose economic relation and function match the intended judgment or mechanism. Read its full context: how the author moves from a result to a comparison, an explanation and consequence. Use economic objects and actions as query terms. Variable definitions serve requests for those definitions. Draft from the adopted judgment and evidence, using the original's argument and expression as a model. Select the requested draft format and publication recipe for delivery.
2. Look up unfamiliar technical compounds, predicates and noun–verb combinations affecting the changed passages. For a revised subject–predicate–object relation, use `borrow --relation FIRST SECOND THIRD` for passages in the applicable context. Supply terms in source order, such as `借り手 担保 差し入れる` (Japanese subject, object, predicate) or `borrowers pledge collateral` (English subject, predicate, object). Adopt the standard term established by the retrieved passages or express its meaning as an ordinary clause. Compose from the retrieved phrases and sentence structure, using the adopted quantities and evidence.
3. During rewriting, retrieve expressions for newly introduced relations: phrases for a new compound or collocation, sentences for a new subject–predicate–object relation and paragraphs for a changed argument. Reuse source expressions already established for the intended relationship. Adapt the actual actors and quantities while preserving the economic relationship established in the worksheet.
4. Start the shared [finish review](#5-finish) with the sequence of topic sentences, reconstruct the answer and compare each transition with W2 and G1 before editing wording. Select evidence by whether its removal would change the conclusion, the strength of the answer or the next decision. Place the comparison, magnitude, relevant conditions and discriminating evidence next to the claim they support; devote more explanation and exhibit space to the decisive results. Keep derivations, other specifications, intermediate results and file history in the worksheet, appendix or work report, with sources the reader can retrieve. Give each main-text figure or table the question raised by the preceding claim and the next proposition it establishes. Replace compressed noun chains with complete clauses, name pronoun referents, and check each technical compound with its governing verb. Record the exemplars and pages in the imitation record; remove source comments from the public draft. Publish the edited draft through the matching recipe or the freeform finish. A marked passage follows the same local lookup and editing procedure.

Settle the content, structure and order of the whole document and of each section through W1–W2/G1 before choosing wording, then write each sentence from that content in the composition of [native Japanese](#native-japanese-composition). Reopen the research judgment when the evidence needed for the conclusion is absent or the proposed edit changes scientific meaning.

Run retrieval sequentially. Papers use 「，．」, conversational answers 「、。」; slides follow the selected originals.

## 3. Expression rules

**Detailed editorial review.** Use the same genre, profile, dictionary and protected source coordinates on both versions. Start with [G3a's frozen diagnosis](../skills/econ-writing/references/paragraph-workflow.md#g3a-diagnose-the-detailed-manuscript-before-proposing-repairs); consult the adopted claim, evidence and sentence intent, freeze the diagnosis, then attach repair options. Use `slop.review_report` for lexical and structure candidates, and `revision_diff.compare_revisions` for complete old/new correspondence. Classify each candidate by its effects: typography, context-dependent wording or scientific content. For example, changing “2.6 percentage points in treated districts” to “2.6 percent in all districts” changes the unit and population. A connective replacement with the propositions preserved changes expression. Preserve identifying conditions, scope, signs, confidence intervals, qualification, quantities, source editions, quotations and protected blocks. Record author decisions and rechecks against the affected generations through the [versioned editorial revision](../skills/econ-writing/references/paper-workflow.md#versioned-editorial-revision). Reopen affected research decisions when the adopted meaning changes. The ordinary local review of a short passage remains available.

**All-stage record.** Apply the [regulated-expression definitions](../quality/prose_rules.md#規制表現の判定基準) from the first worksheet entry and visible message. Record the strongest supported conclusion and the facts that establish it before drafting. Progress gives the current operation or saved finding.

1. Lead with the answer to the actual question in direct replies. State what the comparison identifies, what the adopted specification does and which action follows when relevant. In artifacts, follow the W1–W2/G1 argument taken from the exemplar documents. Place the answer where it serves the argument. Develop connected propositions in prose. Combine information that establishes the same claim, and give the next section or paragraph the question that arises from that claim. State the answer and magnitude in the abstract. A recommendation states the adopted action and its economic intuition. A review states its strongest derived conclusion and the economic reason that establishes it. A quantitative request receives the quantity and its specification. Deliver the requested artifact itself. Name each outcome, group and specification with its actual predicate.
2. Interpret the adopted findings as evidence for a judgment. In empirical work, state the estimand, comparison, direction, magnitude in the outcome's units and a relevant reference (baseline mean, cost or decision threshold). Explain which actors, behavior or institutional constraints account for the pattern when the evidence establishes it. For heterogeneity or a decomposition, explain which actors or margins contribute the difference, how the estimand changes with the unit, sample or weights, and which predictions the observed outcomes support. Where two models predict the same observed outcome, the measurement establishes their common prediction. Compare the observed outcomes with the predicted values that contrast across models. When the comparison determines the claim, return to the research procedure for further evidence. Use the observed comparison to explain how the finding changes the substantive conclusion or choice. For example, an estimated increase of 2 units from a mean of 100 is a 2% increase. Under the adopted identifying conditions, the saved 95% interval [−1, +5] rules out any increase of 6 units or more, the decision threshold, and leaves open zero, increases of up to 5 units and decreases of up to 1 unit. In theory or institutional research, give the assumptions, derivation or institutional relation, relevant comparative statics and domain. For method selection, compare candidate estimands and assumptions and explain the difference for the adopted result. For implementation, explain the practical difference the change makes. Derive the interpretation from the adopted worksheet results and sources. Return to the adopted ECONOMIST stages when a missing comparison or condition determines the answer.

   Each number written traces to its saved source and result; what accompanies it in the text follows the exemplars. Present computed values themselves. Use the matching publication recipe in section 5 for structured drafts. For other numerical passages in documents and slides, compose the wording and project the numerical draft through [Artifact scope](../skills/econ-writing/references/result-artifacts.md#artifact-scope) before the existing finish transaction. Statements that promise measures to come belong in the worksheet. Use precise work-specific names and standard names of methods and software; explain needed internal identifiers when first used. The result's actual scope and evidence determine the claim.
3. For Japanese, write the adopted meaning beside the corresponding Japanese sentences of the exemplar documents. Adapt economic names and quantities, using original predicates, particles and clause structure where appropriate. Show actual cause, consequence, contrast, restatement or sequence with a connective when it clarifies the relation; use the ordering of sentences and topics when that suffices. Match tense and sentence-final forms to the propositions and genre. In a reading, check each predicate against its actor, expand compressed noun chains into clauses and divide long sentences at independent propositions. Endings, sentence length and noun chains follow the exemplar sentences open beside the draft. Choose the Japanese verb for the actual operation. Use 「読み込む」 to load a file, 「取得する」 to retrieve a value, 「参照する」 to consult a document for guidance, 「解釈する」 to interpret a result, 「確かめる」 to check a match, and 「読む」 to read a text. Use 「出力する」 when a command outputs a result and 「得られる」 when a calculation yields one. Use 「与える」 to supply a value and 「登録する」 to register a record. Use 「調べる」 to look up information. Write a sequence as a sentence (取得したデータから推定値を作り、その結果を保存する) in place of arrows. Check the predicates against original usage. For choice requests, name the contrasting economic settings, explain their induced behavior and different recommendations, then adopt one action under ECONOMIST Selecting an action. Put detailed derivations and measurement plans in the worksheet; keep terms and evidence necessary to the choice in the answer.

   Use bullets for genuinely parallel facts, comparison outcomes or steps when they make reading easier; two items can make a useful comparison. Give each item a comparable grammatical form and state the shared claim or question. Keep linked propositions in connected prose. A short answer, definition, figure reference, display title or formula introduction can be complete in one short sentence. For consecutive short sentences, examine how each proposition advances the preceding one. A long sentence can be necessary to state a result and its condition together. Follow the slide profile for display bullets.
4. Remove redundant phrases and sentences whose content is already given or irrelevant to the claim; for a useful passage, state the supported fact and its function directly. For example, delete the unused-method notice `回帰は使わない` and its paraphrase `推定量は回帰の外に置く` when the adopted estimator already identifies the method. When comparing estimands, state the actual quantities and comparison. A declaration of a qualification calls for removal. Report the minimal relevant inferential and robustness results from the analysis's final stage. Precision goes where the exemplars put it. For a paper reading, state the estimate, its unit and its size against the relevant baseline. Use 「著者は…と解釈する」 when attributing a mechanism to the authors. Give the paper's factual reason for the variation in the identification slot. For a figure, state what it plots and answer the question with the direction and size of the pattern.

   Render the delivered reading with `harness/claim_record.py render RECORD GENRE LANGUAGE --output FILE`, keeping claim marks in the accompanying `*-marked.md` draft.

| 指摘する表現 | 言い換え |
| --- | --- |
| `別の`（another の意味） | `他の`が平明な表現。他の対象を指す名詞の前では`別の`も通る。 |
| `〜のない X` | 同じ事実を自然に述べられるときは具体的な名詞や動詞を使う。例は「就業経験のない若者」を「初めて職に就く若者」とする書き換え。技術用語と内容を担う否定は保持する。 |
| `〜しうる`、`〜こともある` | 成立する条件と理論が予測する関係を述べる。根拠に応じて断定の程度を選ぶ。 |
| 値や推定についての`動かす` | `変える`または`変わる`を使う。 |

For the magnitude of an empirical result, give the signed estimate and its saved precision in the table. In prose, state the direction of the point estimate and explain the magnitude in the outcome’s terms. Give the measured change or estimate when describing a series as flat or an effect as disappearing. Compare the interval or observed change with the economically relevant magnitude before characterizing the result.

### Native Japanese composition
<!-- language: ja -->

Write each Japanese sentence beside the corresponding sentences of Japanese economists' documents of the same kind (Imitate exemplar documents): who is the subject, which predicate carries the claim, how the sentence ends and which connective joins it to the last one come from those sentences.

#### Content first, wording second

Freeze the content adopted under W1–W2/G1 for the whole document and again for each section: the question each section answers, the claims in their order, the relation of each claim to the one before it, and the numbers with their sources. Then write each sentence in Japanese from the content, with the English draft out of view. A change of content reopens the affected design, and a change of wording preserves that design.

#### Composition

- Call the paper itself 本稿 or 本論文 in a paper reading. Use 著者は when author attribution matters; the context can supply the subject of later sentences.
- Make the actor or object the topic according to the intended meaning. The passive (「データは…から作られた」「推定値は…と比べられる」) fits some relations; the subject can stay unwritten when context identifies it. Preserve author attribution and the actors’ roles.
- Use したがって, そのため, 例えば, ところが or これに対して when adjacent propositions have that relation. The builder in `harness/native_baseline.py` counts the openings specified by `CONNECTIVE_OPENING` in `harness/slop.py`. The lexicon regulates `また`, `さらに`, `なお`, `ただし`, `しかし`, `一方` and `同時に`. Review a marked connective in its context for the relation it expresses.
- State definitions, classifications and states of affairs with である: 「比較の対象は，終電を据え置いた路線である」. Write what the authors did and observed in the past form, and mechanisms, definitions and the content of an exhibit in the present form.
- Review long sentences and long sequences of nouns for a clear subject, outcome and relation. Use complete clauses when they clarify the relation, and an equation block when it clarifies the calculation. Retain the conditions a proposition needs.

#### Calques to avoid

| Written form | Source in English | Write instead |
|---|---|---|
| `記録を追う` | follow, track | 調べる，確かめる，把握できる |
| `〜と結びつける` | link, connect | 対応させる，突き合わせる，並べて測る |
| ゼロに近づく | approach zero | 推定値と標準誤差を述べる |
| 論点は…である | The issue is | 行為者を主語にして述べる |
| 〜は…ことである | the point is that | 動詞で言い切る |

Add recurring, context-identifiable calques to the lexicon with advice and a pair of fixtures; retain standard technical uses and quotations. For example, express the margin in terms of taking a job or the hours worked by employed people when those are the relevant outcomes. The standard terms for those margins and the layout term for page margins retain their meanings. Define new abbreviations with the economic quantity, actor or comparison they represent. `python3 harness/regulated_prose.py --hits` lists every place in the repository that a new rule would stop.

## 4. Form

Use the [Japanese](../profiles/academic-ja/PROFILE.md) or [English](../profiles/top-five-en/PROFILE.md) profile for document form and the matching template in `tex/`. Apply the selected private or project profile through the existing exemplar and writing brief procedure. A conversation follows the user's requested length and headings. Give the answer first. Explain the decisive comparison, finding and its meaning together; give the next action when the finding calls for one. Each section of a long reply answers a question that advances the central claim. Use space and emphasis for the evidence that most changes the judgment. A sentence can complete a brief answer. Use a list for parallel facts or a table for a useful comparison; choose the presentation to suit the question. End once the answer is established.

Use the [work report](REPORT.md) and [handoff brief](HANDOFF.md) for the required execution records, counts, evidence and paths. Give the research finding, supporting evidence and interpretation in the conversation and research artifact. For delivery, verification or implementation questions, give the completed operation or artifact with the evidence and identifiers the reader needs.

Use [OUTLET](OUTLET.md) for auxiliary checks and work notes; use its body references for evidence in the main text. Use the freeform finish in section 5 for a short prose draft.

## 5. Finish

Before running finish, lay the completed draft beside its exemplar documents and read it as their reader would; a part that reads below its counterparts is written again beside them (Imitate exemplar documents, step 6). Reconstruct its main answer from the opening, titles, section order, paragraph topic sentences and principal exhibits as applicable. Check the topic-sentence sequence against the adopted W2/G1 plan: what each paragraph establishes and what question follows from that result. Read parallel comparisons as answers to the shared question. Compare that answer and its supporting evidence with the current adopted worksheet, storyline or claim record: check units, signs, comparisons, identifying conditions and sources. Resolve content and interpretation defects before repairing expressions. For example, report fifteen saved figures in answer to a question about the number of completed figures; for an investment question, report the adopted estimate and the behavior that determines it. Repair a missing central answer, a displaced decisive result, an irrelevant or duplicated exhibit, an unsupported mechanism or a conflict between an old and adopted specification at the affected unit and its dependents. Use the existing review records for a substantive revision. For missing evidence that determines the claim, return to the owning research stage.

Then strip each sentence to its working words (Zinsser 2001, ch. 2, 3, 6, 7 and 10). Bracket each word, phrase, sentence and paragraph whose deletion leaves the claim, its number, condition and source and the reader's understanding whole, read the text with the bracketed parts taken out, and delete them. The brackets go around a qualifier of degree (`very`, `quite`, `rather`, `a bit`, `sort of`), an adverb or adjective that repeats its word (`smile happily`, `personal friend`), a stock phrase or long word where a short one says the same (`due to the fact that` for `because`, `numerous` for `many`), a newsroom word or coinage (`beef up`, `healthwise`), a word used against its dictionary sense (`comprised of`, `rather unique`), a preposition tacked onto a verb (`free up`), a word that grades a fact before the reader sees it (`surprisingly`, `of course`) and a sentence that restates the one before it. Give each sentence an actor and an active verb in place of a concept noun or an impersonal construction (`there was`, `priorities have been identified`), signal a change of time, place or subject at the start of its sentence, and end it on the word that carries its news. Call each actor, group, measure and source by one name from start to end; a synonym chosen for variety reads as a second object (Zinsser 2001, ch. 17). The `en-zinsser-*`, `verbosity` and `vagueness` rules of the slop dictionary name the recurring English forms; Japanese sentences take their forms from the Japanese exemplars and the Japanese rules.

Then read the order of the words in each sentence and of the sentences in each paragraph (Dudenhefer 2014, sec. 5; Strunk 1918, rules 7, 15 and 16). Keep the grammatical subject short and put what explains it after the verb. Open a sentence with what the reader already holds, a word of the sentence before or its paraphrase, and close it on the new information. Read the first few words of each sentence of a paragraph in a row; when they scatter over many concepts, make the paragraph's actor or object the subject of its sentences. Keep related words together: the subject near its verb, a relative pronoun right after the noun it refers to, and `only` and `also` beside the words they modify; a phrase that separates subject and verb moves to the front. A participial phrase that opens a sentence takes the grammatical subject as its actor. Items that do the same work in a sentence take one grammatical form, with the article or preposition given once for all or repeated for each, and the second half of `both ... and` repeats the construction of the first. A `this` or `these` with two or more candidate nouns in the sentence before takes the noun it means (Nikolov 2022, sec. I).

Opening sentences that warm up before the first claim go (Zinsser 2001, ch. 4). Closing sentences that restate what the reader has just read go too, where the exemplars' counterpart ends on its last needed fact or claim; the closing that the exemplars give their genre, such as a paper's conclusion section, stays (Zinsser 2001, ch. 9). A sentence that resists repair often goes as a whole once its neighbours carry its content. The voice (`we`, `I`, 本稿), tense and register hold from the first page to the last; when the voice settled partway through the draft, write the opening again in it (Zinsser 2001, ch. 8). Read the draft aloud, or at reading speed, as a reader who meets the subject for the first time: each sentence answers the question the sentence before it raised, and at each point the reader knows who acts and what changes.

The checks run by finish are hygiene: the regulated-expression scan, the number and source traces and the file checks. A report cites them as hygiene and judges the text's quality by reading it. Interpret the lexical and layout candidates as locations for editorial review. A candidate signals a possible problem; assess the passage's purpose and facts before changing it. Quantity, protected-text and source consistency checks establish their specified properties. Assess the argument by comparing its adopted premises and evidence with the conclusion and reasoning. A comparison of old and revised prose holds the question, sources, adopted results and genre fixed, then checks whether each version gives the central answer, sufficient evidence and interpretation, and a clear reading order (see [Academic benchmark](../quality/prose_rules.md#academic-benchmark-explicit-operation)). After a local change, review the affected locations against the existing evidence.

1. Complete the worksheet headings, knowledge IDs, expression entry and closing header. Completed work uses Status: closed, Current step: 7, Next action: none. Choose the requested publication recipe: [two-page brief](#two-page-policy-briefs-with-signed-results), [short decision reply](#short-replies-with-a-decision-and-a-signed-effect), [labeled quantities](#labeled-quantities-in-short-replies), [referee report](#referee-reports-with-labeled-quantities), [estimates by sample and period](#estimates-with-sample-and-period-on-each-row) or [Japanese empirical policy introduction](#three-paragraph-japanese-empirical-policy-introductions). Save freeform drafts with:

   ```sh
   python3 hooks/check.py finish work/TOPIC.md --session SESSION < work/TOPIC-draft.md
   ```

2. The hook supplies the concrete session argument. To select settled work before edits, use `python3 hooks/check.py bind-worksheet work/TOPIC.md --session SESSION`. Finish records the worksheet under the active task.
3. The body is UTF-8 text with terminal CR/LF characters removed; every other character is preserved. Finish saves the answer and hash receipt and returns their paths, hashes and finished status. Report the complete saved body.
4. Finish uses the selected genre and existing brief, metadata and recorded source deliverables to review structure and result correspondence. Apply the selected genre's requirements to new and unmarked research artifacts as well as marked drafts; preserve the user-specified format. It reports structural repairs in one list; it returns editorial candidates for review and blocking defects for repair. A successful finish records the outline with the body hash and reports the frame titles and message IDs, or the first sentence of each paragraph in a paper or memo, on the first finish of that version.
5. For a revision with saved results, add `Revision evidence: {…}` to the worksheet with the project-relative `original` and `contract` paths. The JSON contract gives `results` with `id`, `labels`, `unit`, `population`, and `period`, and `fixed` passages with `text` and `sha256`.
6. For an explicit manuscript revision review, use the existing [integrated review and replay](../skills/econ-writing/references/revise.md#explicit-integrated-finish-review-and-replay-r19r20) with the original and draft, pinned sources, contract and current ParagraphRun or registration where supplied. Run `hooks/check.py revise-check --root . --request work/revision-input.json --output work/revision-review.json`. Record the candidate dispositions under the current unit versions. Pass `--revise-check work/revision-input.json --revision-output work/revision-review.json` to the same finish command when releasing that draft; the reviewed draft must match the finished body. The receipt binds the input, rule and implementation hashes; replay or recheck after a dependency changes.

7. For a versioned manuscript, complete the [final checklist and publication packet](../skills/econ-writing/references/paper-workflow.md#final-checks-of-a-versioned-manuscript). Use `revision_receipt_provider` with the current review when applicable; require a current review for certification and rerun an expired review against the new draft. Reconfirm changed checks against the new body and evidence. Render the requested static manuscript using the same run. Retain private sentence annotations, comments and editorial records in the writing state; publish the approved Markdown, Quarto or LaTeX body with the existing receipt.

8. Use `finish --inspect` for explicit user instruction or repair of a directly established local error. Finish reports one rewrite request for flagged passages and existing review candidates for consultation. Before repairing, compare the original passage with its proposed revision or deletion and preserve all necessary quantities, conditions, definitions, citations and the adopted claim. When a defect concerns meaning, repair the claim or interpretation against the adopted evidence. Publication requires repair of each blocking defect. Marked passages follow section 2. Inspect rendered pages at explicit user direction or to repair an evident local rendering error.

## Two-page policy briefs with signed results

Use `publish-brief` for a decision on page one and implementation on page two. Save the adopted content as `work/TOPIC-draft.json`.

```sh
python3 hooks/check.py publish-brief work/TOPIC.md work/TOPIC-draft.json --session SESSION --max-words LIMIT
```

```json
{
  "decision": "Fund weekend service on the busiest route.",
  "results": [
    {"label": "Completed trips per weekend", "quantity": "+800", "unit": "trips", "reason": "Extra peak departures carry riders who would otherwise miss a full bus."},
    {"label": "Operating cost per completed trip", "quantity": "−5", "unit": "percent", "reason": "Completed trips grow faster than operating costs."}
  ],
  "implementation": "Assign the added buses to the busiest departure windows.\n\nUse trip counts and the operating ledger to track both outcomes."
}
```

Lead with the action in `decision`. Give the results that determine the choice and copy each measure name, signed change and unit from the adopted evidence. Each result carries its own `reason`, the cause of that change. A top-level `reason` serves results that share one cause. Use `implementation` for concrete steps and how to measure the outcomes. Supply `--max-words` when the request sets a cap. The command saves both Markdown page sections and prints the complete brief. Output that body verbatim for a Markdown brief, the default format. When the user specifies a rendered format, use the same body as the source for rendering. The command checks each file named under Deliverable and its path. When the task writes or changes such a file after the command, as a rendering of the printed body does, run the command again on the same draft; Stop sends the reply back to it until then.

The top-level `reason` and `implementation` fields accept a lead sentence and Markdown bullets for parallel findings and steps.

## Short replies with a decision and a signed effect

When the user asks for an action and a signed effect in prose, save the adopted results as `work/TOPIC-draft.json`.

```sh
python3 hooks/check.py publish-decision work/TOPIC.md work/TOPIC-draft.json --session SESSION
```

```json
{
  "decision": "Fund a reserve crew for pump repairs.",
  "mechanism": "A reserve crew is on hand when a pump fails, so dispatch starts at once when the fault is reported.",
  "effect": "With a reserve crew, the average wait before dispatch falls by {change}.",
  "change": "30 minutes",
  "derivation": "The reserve crew cuts the average time to dispatch from 75 to 45 minutes."
}
```

Use `decision` for the adopted action and `mechanism` for the economic difference that selects it. Name the outcome the source measures in `effect`, even when the opening question uses a broader term. Put `{change}` where the value and unit belong in that sentence. Give the direction with the predicate or a sign. Use `derivation` for the arithmetic or comparison that yields the effect. The command saves the two paragraphs and prints the complete saved answer. Output that text verbatim.

## Labeled quantities in short replies

Save the adopted results as `work/TOPIC-draft.json` and use the same finish transaction.

```sh
python3 hooks/check.py publish-labeled work/TOPIC.md work/TOPIC-draft.json --session SESSION
```

```json
{
  "results": [
    {"label": "Fare rebate", "quantity": "700", "unit": "riders", "reason": "The rebate lowers travel costs and leaves capacity unchanged at 700 seats."},
    {"label": "Extra departures", "quantity": "+120", "unit": "riders", "comparison": {"from": "Current schedule", "to": "Expanded schedule"}, "reason": "The added departures raise capacity on the full route by 120 seats."}
  ],
  "recommendation": {"label": "Recommendation", "action": "Add departures."}
}
```

Copy the requested labels and write each computed value or range as text with its sign and precision. Use a dedicated field for the measurement unit, such as `riders`. When a quantity identifies a specific pair, supply its two names as `comparison.from` and `comparison.to` in the order used to derive the result. The command prints the pair after the unit, as in `(Current schedule–Expanded schedule)`. State any scope shared by the results in the explanation. For a requested labeled decision, fill `recommendation`. Each result's `reason` gives its cause in one line; a top-level `reason` gives the decisive mechanism and implementation when the results share it. For a policy choice, name what each option changes, what determines the outcome, and how to carry out the preferred action. The command saves the finished body and prints it to stdout. Output that text verbatim. With `--inspect`, the inspection receipt goes to stderr.

## Referee reports with labeled quantities

Use `publish-referee` for an English referee report that asks for labeled quantities, an editorial decision and an economic implication. Save the adopted content as `work/TOPIC-draft.json`.

```sh
python3 hooks/check.py publish-referee work/TOPIC.md work/TOPIC-draft.json --session SESSION
```

```json
{
  "finding": "The paper's pooled result masks a ridership decline on the peak routes targeted for expansion.",
  "evidence": "Table 3 reports the trial estimates by route type.",
  "results": [
    {"label": "Pooled effect on ridership", "quantity": "+3", "unit": "percent", "reason": "Off-peak routes carry the entire gain."},
    {"label": "Effect on peak-route ridership", "quantity": "−4", "unit": "percent", "reason": "The expansion targets peak routes, so the pooled estimate has the wrong sign for the decision."}
  ],
  "decision": "Major revision. Center the paper on the peak-route decline that governs the expansion decision.",
  "implication": "During the trial, free fares cut peak ridership by four trips per 100 trips at the current fare. Keep the current fare on peak routes."
}
```

Lead with the issue that decides the paper's fate. In `evidence`, show how the source comparison establishes that finding and, for a demonstrated error, why it changes the headline result by the reported amount. Give each requested quantity its own label, sign, unit and one-line `reason`. State the verdict and its reason in `decision`. In `implication`, use the decisive result to say how much the outcome changes relative to the relevant alternative in the named population and period. Give the action that follows when the report asks for one. Write each prose field on one line. Output the finished text from stdout.

## Estimates with sample and period on each row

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

## Three-paragraph Japanese empirical policy introductions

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
  "interpretation": "待ち時間が短くなり，帰宅に鉄道を使える人が増えたため，深夜の利用率が上がった．",
  "contribution": "甲（2021）は増便に伴う日中の利用率の上昇を示し，乙（2023）は夜間勤務者の帰宅時刻を記録した．本稿は，終電延長が深夜の利用率をどれだけ高めたかを乗継便の本数別に推定する．"
}
```

In `stakes`, state the policy and the constraint it changes. Put the decisive comparison in `policy_contrast`. In `decision`, name the policy actor, objective, action and group to prioritize. Put the sample and period in `design` or the relevant result label. Put the overall effect first in `results`, followed by any mechanism estimate that explains the decision. Each `label` names the outcome and the estimate. Copy signed quantities and units as text. Use `precision` for that row’s saved standard error, interval or `p_value`. A comparison prints the signed gap with both group names in `from` minus `to` order, followed by the group estimates when supplied. Use `interpretation` to explain what the measured mechanism outcome says about the constraint in `stakes`. In `contribution`, pair each prior study's finding with the new policy margin or comparison. Output the saved introduction printed by the command.

Use `publish-intro` for other Japanese empirical policy introductions with the same three parts. Reuse the shared fields, omit `policy_contrast`, and put any comparisons in `results`.
