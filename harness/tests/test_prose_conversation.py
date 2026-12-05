"""G6: constructed empirical research examples for conversation checks."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'harness'))
import slop


def rules(text):
    return {hit['rule'] for hit in slop.prose_problems(text)}


def candidates(text):
    return {(rule['id'], rule['action']) for rule, _ in
            slop.prose_matches(text, slop.delivery_policy())}


class ConversationProse(unittest.TestCase):

    def test_caveat_phrases(self):
        rule = 'ja-conversation-caveat'
        for bad in ('## 言えないこと',
                    '## **留保・限界**',
                    'この分解から言えないことがある。'):
            with self.subTest(bad=bad):
                self.assertIn(rule, rules(bad))
        for good in ('処置群の平均調剤日数は0.2日増えた。',
                     '差の差法では処置前の平行トレンドを識別条件とする。',
                     '各群の調剤日数を年別に集計する。',
                     'この分解からは処置の因果効果を言えない。',
                     'ただし、平均の変化は因果効果ではない。'):
            with self.subTest(good=good):
                self.assertNotIn(rule, rules(good))
        self.assertIn('en-conversation-caveat', rules('What we cannot conclude'))
        self.assertNotIn('en-conversation-caveat', rules('Estimate the change in dispensing days.'))
        self.assertNotIn('en-conversation-caveat', rules('This comparison cannot identify the causal effect.'))
        self.assertNotIn(rule, {hit['rule'] for hit in slop.prose_problems(
            '## 限界\n\n標本は既存企業である。', genre='paper', required_headings=('限界',))})

    def test_empirical_judgments_require_numbers(self):
        rule = 'ja-unmeasured-result-judgment'
        for bad in ('慢性痛の調剤日数はほぼ横ばいだった。',
                    '処置前の推移は平らだった。',
                    '共変量を加えると処置前の傾きは消えた。',
                    '2021年の処方率は横ばいだった。',
                    '2022年6月26日まで調剤日数は横ばいだった。',
                    '図4では処方率は横ばいだった。',
                    '処方率は横ばいだった。別の推定値は0.2だった。'):
            with self.subTest(bad=bad):
                self.assertIn(rule, rules(bad))
        for good in ('慢性痛の調剤日数はほぼ横ばいだった（変化幅0.02日）。',
                     '処置前の推移は平らだった（p=0.73）。',
                     '処置前の推移は平らだった（$p=0.73$）。',
                     '共変量を加えると処置前の傾きは消えた（推定値0.001）。',
                     '処方率の変化は0.1ポイントだった。',
                     '出力ファイルが消えた。',
                     '平らな土地の地価を比較した。'):
            with self.subTest(good=good):
                self.assertNotIn(rule, rules(good))
        self.assertIn('en-unmeasured-result-judgment', rules('The pre-trend was flat.'))
        self.assertNotIn('en-unmeasured-result-judgment', rules('The pre-trend was flat (p = 0.73).'))
        self.assertNotIn('en-reading-imprecision', rules('The estimates were flat (p = 0.73).'))
        self.assertNotIn(rule, {hit['rule'] for hit in slop.fix('処置前の推移は平らだった（p=0.73）。', 'draft.md', inspect=True)[1]['flagged']})

    def test_number_enumeration_not_noun_chain(self):
        for good in ('第4・5・11巡回区を処置群に指定した。',
                     '第４、第５、第１１巡回区を比較した。',
                     '第1・2・3・4・5・6・7巡回区を調べた。'):
            with self.subTest(good=good):
                self.assertFalse(slop.noun_chains(good))
        for bad in ('推定後は係数、標準誤差、標本、単位、比較対象を結果に残す。',
                    '標本処方件数第4・5・11巡回区平均係数標準誤差推定結果を保存した。'):
            with self.subTest(bad=bad):
                self.assertTrue(slop.noun_chains(bad))

    def test_quoted_criterion_protection(self):
        rule = 'G1-ja-limitation-forms'
        criterion = '通常診療からの逸脱だけで医師を有罪にすることを認めたか'
        for quoted in (f'「{criterion}」', f'＂{criterion}＂',
                       '「「通常診療」からの逸脱だけで有罪にするか」',
                       f'『{criterion}』'):
            with self.subTest(quoted=quoted):
                self.assertNotIn(rule, rules(f'基準は{quoted}である。'))
                self.assertNotIn((rule, 'flag'), candidates(f'基準は{quoted}である。'))
                self.assertIn((rule, 'flag'), candidates(f'基準は{quoted}であり、処置群だけを集計する。'))
        self.assertIn((rule, 'flag'), candidates(f'基準は{criterion}である。'))
        self.assertNotIn(('G1-en-limitation-forms', 'flag'), candidates('The criterion is “whether only objective deviation sufficed.”'))
        self.assertIn(('G1-en-limitation-forms', 'flag'), candidates('The criterion is “whether only objective deviation sufficed”; use only the treated group.'))


    def test_hedges_and_unidentified_mechanisms_block(self):
        examples = [
            ('処置前に賃金差が拡大した地域では、平行トレンドを満たさない。', 'ja-affirmative-predicate'),
            ('この差は低所得世帯の流動性制約と整合する。', 'ja-uncertainty-review'),
            ('欠測件数17件をゼロとすると推定値が反転する。', 'p4b-ja-conditional-assumption'),
            ('The effect may reflect changes in the composition of the sample.', 'G1-en-tentativeness-forms'),
            ('The treated population differs from the population of continuing firms.', 'G1-en-distinction-forms'),
        ]
        for source, rid in examples:
            with self.subTest(source=source):
                self.assertIn((rid, 'flag'), candidates(source))
                self.assertIn(rid, rules(source))
        # An explicit, content-free disclaimer still calls for a repair.
        self.assertIn('ja-r3-disclaimers', rules('念のため断っておく。'))
        # Zero containment, p-values, tests and significance never appear in body
        # text: the inference-talk and significance rules block them in delivery.
        for source, rid in (('推定値は−2で、95%信頼区間は0を含む。', 'ja-inference-talk'),
                            ('帰無仮説は維持される。', 'ja-inference-talk'),
                            ('The coefficient is not statistically significant.', 'G1-en-significance-forms')):
            with self.subTest(source=source):
                self.assertIn(rid, rules(source))
                self.assertIn((rid, 'flag'), candidates(source))
        # The observed population is named affirmatively; a limiting predicate is a reservation.
        self.assertIn('G1-ja-limitation-forms', rules('観測対象は取引が成立した企業に限る。'))
        self.assertEqual(rules('観測対象は取引が成立した企業である。'), set())

    def test_repair_preserves_scientific_units(self):
        examples = [
            '念のため、投資額の推定値は−2%、95%信頼区間は[−4%,+1%]である。',
            '念のため、処置前の平行トレンドを仮定する場合に限り、平均効果を識別できる。',
            '念のため、先行研究は「効果は観測されない」と記した（Smith, 2020）。',
            '| 分類 | 人数 |\n|---|---:|\n| その他・不明 | 17 |\n',
            '- 念のため断っておく。処置群の重み1.8%の企業が減少の70%を占める。',
            r'念のため、帰無仮説は $H_0: \beta=0$ である。',
        ]
        for source in examples:
            with self.subTest(source=source):
                cleaned, deleted = slop.delete_flagged(source, slop.delivery_policy())
                self.assertEqual(cleaned, source)
                self.assertEqual(deleted, [])
        # Local static deletion of a filler opener must preserve the measured fact.
        source = '念のため、雇用率は2ポイント低下した。'
        cleaned, _ = slop.fix(source, 'draft.md', slop.delivery_policy())
        self.assertEqual(cleaned, '雇用率は2ポイント低下した。')

    def test_genre_and_parallel_facts(self):
        source = '同じ期間の雇用率を比べる。\n\n- 処置群は65%である。\n- 比較群は60%である。'
        self.assertNotIn('ja-list-length', {h['rule'] for h in slop.bullet_rhythm(source)})
        self.assertNotIn('ja-list-length', {h['rule'] for h in slop.delivery_rhythm(source, 'draft.md')})
        for short in ('標本は企業である。', '投資は増えた。資本費用は下がった。参入は増えた。'):
            self.assertFalse({h['rule'] for h in slop.delivery_rhythm(short, 'draft.md')} &
                             {'ja-short-run', 'ja-thin-sentence', 'ja-ending-run'})
        self.assertFalse(slop.native_style_metrics('標本は企業である。', genre='paper')['applicable'])
        text = '\n'.join(['著者は処置を受けた企業の投資額を比較群と比較した。'] * 20)
        metrics = slop.native_style_metrics(text, genre='paper')
        self.assertTrue(metrics['applicable'])
        self.assertEqual(metrics['metrics']['author_opening']['denominator'], 20)
        self.assertGreater(metrics['metrics']['passive_ending']['reference_rate'], 0)
        hits = slop.native_style(text)
        self.assertIn('ja-author-subject', {h['rule'] for h in hits})
        self.assertEqual({h['action'] for h in hits}, {'review'})
        for genre in (None, 'memo', 'research_update', 'seminar'):
            self.assertFalse(slop.native_style_metrics(text, genre=genre)['applicable'])
        polite = text.replace('した。', 'しました。')
        self.assertFalse(slop.native_style_metrics(polite, genre='paper')['applicable'])

    def test_abstract_states_one_answer(self):
        many = ('---\ntitle: T\nabstract: |\n  Receipts were 1,309 billion yen in 2025, gifts 348 billion and costs 281 billion;'
                ' 498 places lost and income rose 0.43 log points.\n---\n')
        hits = slop.delivery_rhythm(many, 'paper.md')
        self.assertEqual([h['rule'] for h in hits], ['abstract-number-count'])
        one = '\\begin{abstract}\nThe 2019 cap raised other places\' receipts by 4.2 percent in 2019 and 2020.\n\\end{abstract}\n'
        self.assertEqual(slop.abstract_numbers(one), [])
        self.assertEqual(slop.abstract_numbers('# Results\n\nIncome rose 1, 2, 3, 4 and 5 percent.\n'), [])

    def test_contextual_calques_preserve_literal_terms(self):
        rid = 'ja-academic-margin-calque'
        self.assertIn((rid, 'flag'), candidates('雇用の変化は二つの余白で起きた。'))
        for source in ('図の余白は20mmである。', '就業率と就業者の労働時間を比較する。',
                       '労働供給の外延的調整と内包的調整を区別する。'):
            self.assertNotIn(rid, {r for r, _ in candidates(source)})
        rid = 'ja-academic-argument-metaphor'
        self.assertIn((rid, 'flag'), candidates('主張の背骨を作る。'))
        self.assertNotIn(rid, {r for r, _ in candidates('方程式の解の枝を求める。')})

    def test_meaning_and_form_are_distinct(self):
        # The two answers fit different requests, independent of keyword counts.
        # A reader chooses the result for the investment question and the count
        # for the completion question; neither requires a new fixed heading.
        result = '設備投資額は6%増えた。既存企業の設備更新が増加の大半を占める。'
        completion = '図を3枚保存した。'
        for answer in (result, completion):
            self.assertFalse(slop.reply_structure(answer, '結果を教えてください。'))
        self.assertIn('reply-restatement', {h['rule'] for h in slop.reply_structure(
            'ご質問は投資額が変わったかです。', '投資額が変わったか。')})
        self.assertIn('reply-recap', {h['rule'] for h in slop.reply_structure(
            result + '\n\n' + result, '投資額が変わったか。')})
        self.assertNotIn('reply-recap', {h['rule'] for h in slop.reply_structure(
            result + '\n\nまとめると、投資額の増加は6%だが、新設企業の参入は減った。',
            '投資額が変わったか。')})
        long_reply = '\n\n'.join([result] + [f'第{i}地域の基準年の投資には地域差がある。' for i in range(80)] + [result])
        self.assertGreater(len(long_reply), 1200)
        self.assertIn('reply-recap', {h['rule'] for h in slop.reply_structure(long_reply, '投資額が変わったか。')})

    def test_semantic_review_does_not_overwrite_artifact(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            artifact = root / 'draft.md'
            source = '念のため、投資は2%増加した。'
            artifact.write_text(source, encoding='utf-8')
            body = '念のため断っておく。\n投資は2%増加した。'
            cleaned, reports = slop.fix_deliverables(body, root / 'answer.md', [artifact])
            self.assertEqual(cleaned, body)
            self.assertEqual(reports[0]['deletion']['deleted'], ['念のため断っておく。'])
            self.assertEqual(artifact.read_text(encoding='utf-8'), source)
            self.assertEqual(reports[1]['artifact_update']['after'], '投資は2%増加した。')
            prior = {str(root / 'answer.md'): reports[0]['deletion']}
            _, (report,) = slop.fix_deliverables(body, root / 'answer.md', previous=prior)
            self.assertIn('prose-paraphrase-return', {h['rule'] for h in report['review']})
            self.assertNotIn('prose-paraphrase-return', {h['rule'] for h in report['flagged']})
            # The reappearance of relevant data (or a different quantity) is
            # not evidence of a repetition merely because content words recur.
            previous = {'deleted': ['家計の消費は1%増加した。'], 'retained': []}
            self.assertFalse(list(slop.returned_sentences('家計の消費は2%増加した。', previous)))

    def test_finish_reuses_read_only_editorial_review(self):
        source = '## 結果\n\n設備投資はどの余白で増えたか。\n\n- **初年度**：資本費用\n- **翌年度**：設備更新\n'
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'memo.md'
            project = slop.resolve(folder)
            explicit = slop.review_report(source, path, project, genre='memo')
            cleaned, (report,) = slop.fix_deliverables(source, path, genre='memo', project=project)
            self.assertEqual(cleaned, source)
            self.assertEqual(explicit['candidates'], report['editorial_review']['candidates'])
            self.assertEqual(explicit['excluded'], report['editorial_review']['excluded'])
            observed = {h['rule_id'] for h in explicit['candidates'] if h['action'] == 'review'}
            self.assertTrue(observed)
            self.assertTrue(observed.isdisjoint(h['rule'] for h in report['flagged']))
            # A long manuscript still gains a recap candidate from the
            # Japanese argument review, without changing the scope of the
            # legacy short-summary-heading observation.
            finding = '企業の設備投資は前年に比べて6%増加した。'
            middle = '\n\n'.join(f'第{i}地域で観測した経済活動は季節ごとに異なる。' for i in range(100))
            long_memo = finding + '\n\n' + middle + '\n\n## まとめ\n\n' + finding
            self.assertGreater(len(long_memo), 2000)
            long_review = slop.review_report(long_memo, path, project, genre='memo')
            self.assertIn('ja-summary-restatement', {h['rule_id'] for h in long_review['candidates']})


if __name__ == '__main__':
    unittest.main()
