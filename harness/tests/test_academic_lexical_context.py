"""R7: lexical diagnostics in economic writing, not automatic claim revision."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile
import unittest

from harness import local_checks, slop


# Each source feature has an economic example that needs consultation and a
# valid example. In many valid cases the same word occurs in its technical
# meaning: these test contextual discrimination rather than only regex coverage.
FEATURE_RULES = {
    'L014': ('ja-academic-ornament',),
    'L015': ('ja-academic-metaphor-verb',),
    'L016': ('ja-academic-premise-collapse',),
    'L017': ('ja-academic-translated-term',),
    'L019': ('ja-academic-conversation-filler', 'g2-ja-greeting', 'ja-offer-more'),
    'L020': ('ja-academic-exaggerated-ending',),
    'L021': ('ja-academic-calque-subject',),
    'L022': ('ja-academic-calque-place',),
    'L023': ('ja-academic-calque-phrase',),
    'L024': ('ja-academic-calque-kanji',),
    'L025': ('ja-academic-calque-term',),
    'L026': ('ja-academic-metaphor-heading',),
    'L027': ('ja-tentative-conclusion',),
    'L028': ('ja-academic-thin-evaluation',),
    'L029': ('ja-academic-katakana', 'g2-ja-business-jargon'),
    'L030': ('ja-academic-renyo-noun',),
    'L031': ('ja-academic-ai-phrase', 'G1-ja-ai_slop-forms'),
}


class AcademicLexicalContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.policy = slop.delivery_policy()
        cls.ids = {r['id'] for r in cls.policy['rules']}
        cls.project = slop.resolve(cls.root)
        cls.rules = frozenset(rule for ids in FEATURE_RULES.values() for rule in ids)

    def policy_for(self, ids):
        self.assertLessEqual(set(ids), self.ids, 'Every diagnostic uses the registry')
        return {**self.policy, 'rules': [r for r in self.policy['rules'] if r['id'] in ids]}

    def scan(self, raw, ids, *, genre='paper', project=None, path='draft.md'):
        policy = self.policy_for(ids)
        view = slop.source_view(raw, path, policy, genre=genre)
        found = list(slop.prose_matches(view.source, policy, spans=view.protected_spans,
                                        genre=genre, project=project))
        for rule, match in found:
            start, end = slop.match_span(rule, match)
            self.assertGreater(end, start)
            self.assertFalse(any(left < end and right > start for left, right in view.protected_spans),
                             (rule['id'], view.source[start:end]))
        return found

    def require(self, feature, text, *, genre='paper'):
        hits = self.scan(text, FEATURE_RULES[feature], genre=genre)
        self.assertTrue(hits, (feature, text))
        return hits

    def permit(self, feature, text, *, genre='paper'):
        hits = self.scan(text, FEATURE_RULES[feature], genre=genre)
        self.assertEqual([(rule['id'], match.group()) for rule, match in hits], [], (feature, text))

    def contrasting_examples(self, feature, consult, keep, *, genre='paper'):
        for s in consult:
            with self.subTest(feature=feature, consult=s):
                self.require(feature, s, genre=genre)
        for s in keep:
            with self.subTest(feature=feature, keep=s):
                self.permit(feature, s, genre=genre)

    def test_apostrophe_leaves_later_sentences_checked(self):
        policy = slop.dictionary()
        source = "Player $i$'s choice is set.\n\nThis result is not significant.\n\nThe patients' records stay.\n"
        rules = {rule['id'] for rule, _ in slop.prose_matches(source, policy) if rule['action'] == 'flag'}
        self.assertIn('en-negation', rules)
        quoted = "He said 'this is not a test' today.\n"
        self.assertFalse([rule for rule, _ in slop.prose_matches(quoted, policy) if rule['action'] == 'flag'])

    def test_L014_ornamental_words_versus_defined_terms(self):
        self.contrasting_examples('L014', [
            '識別の手触りが得られた。',
            '政策評価の熱量を高める。',
            '需要分析の解像度が高い。',
        ], [
            '財集合の閉包はコンパクトである。',
            '総勘定元帳と会計台帳から取引額を取得した。',
            '衛星画像の解像度は10 mである。',
            '製造装置の取得費用を集計した。',
            '図2の基準線は処置前の平均賃金を示す。',
        ])

    def test_L015_metaphorical_verbs_have_an_economic_outcome(self):
        self.contrasting_examples('L015', [
            '割引率が効く。',
            'データが壊れた。',
        ], [
            '割引率が投資需要に効く。',
            '投資需要に割引率が効く。',
            '自動車のブレーキが効く時間を測定した。',
            '設備が壊れた企業の修繕費用を集計した。',
            '新規参入後に価格調整が収束した。',
        ])

    def test_L016_premise_collapse_consults_specific_assumption(self):
        hits = self.require('L016', 'この結果によって前提が崩れた。')
        self.assertTrue(any('仮定' in rule.get('advice', '') or '仮定' in rule.get('note', '')
                            for rule, _ in hits))
        self.permit('L016', '処置前の雇用率を用いた検定で平行トレンド仮定を棄却した。')
        # A valid institutional description of actual physical failure is not
        # equivalent to the metaphor about losing identification conditions.
        self.permit('L016', '洪水で工場の基盤が崩れた企業の復旧費用を調査した。')

    def test_L017_regression_and_software_versions(self):
        self.contrasting_examples('L017', [
            '推定コードの更新後にソフトの回帰が発生した。',
            '推定に用いるソフトウェアの版を更新した。',
        ], [
            '固定効果回帰を用いて雇用率を推定した。',
            '所得の平均回帰を考慮した。',
            '論文の改訂版は2024年に刊行された。',
            '標準誤差はソフトウェアの旧バージョンで計算した。',
        ])

    def test_L019_conversation_residue_depends_on_genre(self):
        text = '推定結果がご参考になれば幸いです。'
        self.require('L019', text, genre='paper')
        self.require('L019', text, genre='referee_report')
        self.permit('L019', text, genre='coauthor_request')
        self.require('L019', 'ご希望があれば表2も作成します。', genre='paper')
        self.permit('L019', 'ご希望があれば表2も作成します。', genre='coauthor_request')
        self.permit('L019', 'ご質問ありがとうございます。', genre='referee_correspondence')
        self.require('L019', 'ご希望があれば続けて解説します。', genre='coauthor_request')
        self.permit('L019', 'お世話になっております。', genre='coauthor_request')
        self.require('L019', 'お世話になっております。', genre='paper')
        self.permit('L019', '表2に推定値と標準誤差を示した。')
        policy = self.policy_for(FEATURE_RULES['L019'])
        paper = slop.review_report(text, 'draft.md', self.project, policy=policy, genre='paper')
        mail = slop.review_report(text, 'draft.md', self.project, policy=policy, genre='coauthor_request')
        self.assertTrue(paper['candidates'])
        self.assertFalse(mail['candidates'])
        self.assertTrue(mail['excluded']['lexical_context'])

    def test_L020_exaggeration_asks_for_quantities_and_comparison(self):
        self.contrasting_examples('L020', [
            '政策効果が大きいと言っても過言ではない。',
            '最大規模の調査といっても過言ではない。',
        ], [
            '市の支出に占める補助金の比率は62％、他項目はすべて15％未満であり、'
            '最大の支出項目と言っても過言ではない。',
            '調査の標本数は2000件で比較対象より500件多く、最大規模と言っても過言ではない。',
            '著者は「政策効果が大きいと言っても過言ではない」と述べた。',
            '表3の係数差は0.21、標準誤差は0.05であった。',
        ])

    def test_L021_nonhuman_subject_versus_accepted_predicates(self):
        self.contrasting_examples('L021', [
            'モデルがデータを拾う。',
            '制度が家計を拾う。',
        ], [
            'モデルが翌年の需要を予測する。',
            '推定器が線形モーメント条件を満たす。',
            '調査員が街頭で落とした調査票を拾う。',
            '制度は低所得世帯の受給資格を定める。',
        ])

    def test_L022_place_calques_versus_market_and_physical_places(self):
        self.contrasting_examples('L022', [
            '地域差が識別の入口になる。',
            '政策の出口を考える。',
            'データの受け口を設けた。',
        ], [
            '中央銀行の出口戦略を分析した。',
            '市場参入が価格に与える影響を推定した。',
            '役所の申請窓口で交付申請を受理する。',
            '工場の入口で労働者の通勤時間を測定した。',
        ])

    def test_L023_word_for_word_calques_versus_policy_effect_and_value(self):
        self.contrasting_examples('L023', [
            '施策が翌月から効く。',
            '補助金の選択肢はテーブルにある。',
            'この推定式に足すものがない。',
            '申請期限後は許可の失効が効く。',
        ], [
            '施策は翌月に発効する。',
            '選択肢は補助金と減税である。',
            '政策の付加価値を推定した。',
            '調査票は窓口のテーブルにある。',
        ])

    def test_L024_single_kanji_versus_code_names_and_publications(self):
        self.contrasting_examples('L024', [
            'Gitの枝に推定コードを保存した。',
            '設定ファイルの頭に推定条件を記述した。',
            'レビューの印が付いた推定コードを確認した。',
            '再現コードのPRの題を変更した。',
            'CSSの罫を修正して推定結果を掲載した。',
            'パイプラインの第2段で賃金率を集計する。',
            'レビューの門を通過した推定仕様を保存した。',
        ], [
            'Gitのブランチに推定コードを保存した。',
            '報告書の第2版では標準誤差を修正した。',
            '操作変数法の第1段階で労働供給を推定した。',
            '数学記号の印を説明した。',
            '推定器の名称は `Gate` とする。',
        ], genre='replication_readme')

    def test_L025_compound_kanji_versus_statistical_terms(self):
        self.contrasting_examples('L025', [
            '政策失敗の根因を推定した。',
            '時間窓に基づいて雇用率を推定した。',
            '集計処理を背景実行した。',
            'データ移行の台本を作成した。',
        ], [
            '図2の基準線は導入前の平均雇用率を示す。',
            'イベント窓を4四半期に設定した。',
            '対照群には導入前の自治体を用いた。',
            '基準年は2019年である。',
            '再現コードのスクリプト名は `RootCause` である。',
        ])

    def test_L026_headings_compare_own_body_and_allow_introduction(self):
        self.require('L026', '## 価格の番\n\n補助金の雇用効果を推定した。\n')
        self.permit('L026', '## Introduction\n\n補助金の雇用効果を推定した。\n')
        self.permit('L026', '## 需要の価格弾力性\n\n価格弾力性は0.12であった。\n')
        self.permit('L026', '## 価格の番\n\n制度上の価格の番は取引番号を表す。\n')
        self.require('L026', '## 価格の番\n\n補助金の雇用効果を推定した。\n\n'
                             '## 制度\n\n価格の番は取引番号を表す。\n')
        self.require('L026', '## 価格の番\n\n```r\n# 価格の番\n```\n\n雇用率を推定した。\n')

    def test_tex_heading_review_is_not_a_tex_rewrite(self):
        policy = self.policy_for(FEATURE_RULES['L026'])
        raw = '\\section{価格の番}\n\n補助金の雇用効果を推定した。\n'
        result = slop.review_report(raw, 'draft.tex', self.project, policy=policy, genre='paper')
        self.assertEqual(len(result['candidates']), 1)
        hit = result['candidates'][0]
        self.assertEqual(raw[hit['raw_start']:hit['raw_end']], '価格の番')
        self.assertEqual(hit['section'], '価格の番')
        self.assertIsNone(hit.get('suggested_edit'))
        self.assertFalse(hit['applied'])
        self.assertEqual(slop.fix(raw, 'draft.tex', policy, inspect=True)[0], raw)
        for hidden in (
            '```tex\n' + raw + '```\n',
            '\\begin{equation}\n\\section{価格の番}\n\\end{equation}\n',
            '\\footnote{\\section{価格の番}}\n雇用率を推定した。\n',
        ):
            with self.subTest(hidden=hidden):
                found = slop.review_report(hidden, 'draft.tex', self.project, policy=policy, genre='paper')
                self.assertFalse(found['candidates'])

    def test_L027_tentative_conclusion_blocks_in_every_context(self):
        self.require('L027', '補助金は雇用を増やすと言えるでしょう。')
        self.require('L027', '法令上の要件を満たすのでこの契約は雇用契約と言えるでしょう。',
                     genre='institution_note')
        self.permit('L027', '推定値0.12の95％信頼区間は−0.05から0.29である。')
        uncertain = '補助金は雇用を増やす可能性があると言えるでしょう。'
        self.require('L027', uncertain)
        policy = self.policy_for(FEATURE_RULES['L027'] + ('ja-r3-hedges',))
        self.assertIn('ja-r3-hedges', {r['id'] for r, _ in slop.prose_matches(uncertain, policy)})
        self.assertEqual(slop.delete_flagged(uncertain, policy), (uncertain, []))

    def test_L028_thin_evaluation_versus_real_comparisons(self):
        self.contrasting_examples('L028', [
            'この推定量の優位性が優れている。',
            '補助金の利点が魅力的である。',
        ], [
            'この推定量の平均二乗誤差は比較対象より0.03小さい。',
            '補助金の利点は受給世帯の事務費用が月500円低い点である。',
        ])

    def test_L029_vague_katakana_versus_quantified_impact(self):
        self.contrasting_examples('L029', [
            'この政策はインパクトがある。',
            '調査に新たなアプローチを用いた。',
        ], [
            '賃金に対する訓練のインパクトは対照群に比べて2％であった。',
            'IVとDIDを用いてパネルデータのモーメント条件を検証した。',
            'パネル調査の推定期間は2018年から2020年である。',
        ])

    def test_L030_verbal_nouns_versus_established_nominal_forms(self):
        self.contrasting_examples('L030', [
            '仮説の確かめを行った。',
            '推定結果の確かめを行った。',
        ], [
            '仮説の検証を行った。',
            '商品の値上げによる需要減少を調べた。',
            '資金集めの費用を記録した。',
            '支給要件の見直しが受給率に与える影響を調べた。',
        ])
        hits = self.require('L030', '仮説の確かめを行った。')
        self.assertTrue(any('検証' in rule.get('advice', '') for rule, _ in hits))

    def test_L031_ai_formulae_versus_attributed_request_and_causal_claim(self):
        self.contrasting_examples('L031', [
            'モデルにリスクが潜む。',
            '補助金が失業を招く。',
            '政策の見直しが求められている。',
            '分析対象は多岐にわたる。',
            '効果が大きいという見立てである。',
            '財政支援は欠かせない存在である。',
            '推定値が変わるという挙動を排除した。',
            '補助金が重要なんよ。',
            '標準誤差を計算して、推定値を報告。',
        ], [
            '財務省は課税率の見直しを求めている。',
            '労働組合から最低賃金の引上げが求められている。',
            '研究会が労働経済学の研究者を招いた。',
            '企業別の倒産確率を推定した。',
            'ランダム割付により、補助金が失業を招く効果は2％と推定した。',
            '日銀の見立てである。',
            '測定誤差のリスクが潜む。',
            '分析対象は賃金、雇用、消費と多岐にわたる。',
        ])

    def test_contextual_exemptions_are_local_not_document_wide(self):
        for feature, first, second in (
            ('L015', '割引率が投資需要に効く。', '割引率が効く。'),
            ('L029', '賃金に対する訓練のインパクトは対照群に比べて2％であった。',
             'この政策はインパクトがある。'),
            ('L031', '労働組合から最低賃金の引上げが求められている。',
             '政策の見直しが求められている。'),
        ):
            with self.subTest(feature=feature):
                combined = first + second
                hits = self.require(feature, combined)
                self.assertTrue(all(slop.match_span(rule, match)[0] >= len(first)
                                    for rule, match in hits), combined)

    def test_unrelated_clauses_do_not_supply_evidence_or_authority(self):
        # Same sentence does not mean same claim. A preceding quantified or
        # attributed claim cannot waive a vague evaluation in a new clause.
        for feature, text in (
            ('L029', '賃金は対照群より2％上昇したが、この政策はインパクトがある。'),
            ('L029', 'この政策はインパクトがある（`賃金は対照群より2％上昇`）。'),
            ('L029', '分析期間は2020年であり、インパクトがある。'),
            ('L027', '法令上の要件を照合したが、補助金は成功した制度と言えるでしょう。'),
            ('L031', '労働組合から調査票を取得したが、政策の見直しが求められている。'),
        ):
            with self.subTest(feature=feature):
                self.require(feature, text)

    def test_legacy_sentence_deletion_retains_claim_requiring_consultation(self):
        policy = self.policy_for(FEATURE_RULES['L016'] + ('ja-r3-hedges',))
        text = '平行トレンドの前提が崩れた可能性がある。'
        hits = {r['id'] for r, _ in slop.prose_matches(text, policy)}
        self.assertIn('ja-academic-premise-collapse', hits)
        self.assertIn('ja-r3-hedges', hits)
        self.assertEqual(slop.delete_flagged(text, policy), (text, []))

    def test_conservative_inspector_shares_contextual_diagnostics(self):
        policy = self.policy_for(FEATURE_RULES['L015'] + FEATURE_RULES['L029'])
        text = ('割引率が投資需要に効く。割引率が効く。\n'
                '賃金に対する訓練のインパクトは対照群に比べて2％であった。\n'
                'この政策はインパクトがある。\n')
        expected = {(rule['id'], *slop.match_span(rule, match))
                    for rule, match in slop.prose_matches(text, policy)}
        actual = {(hit['rule_id'], hit['start'], hit['end'])
                  for hit in local_checks.scan({'draft.md': text.encode()}, policy, inspect=True)}
        self.assertTrue(expected)
        self.assertEqual(expected, actual)

    def test_review_proposes_no_autocorrection_and_preserves_source_coordinates(self):
        source = ('\ufeff# 識別\r\n推定値は−0.12、標準誤差は0.04である。\r\n'
                  '識別の前提が崩れた可能性がある。\r\n'
                  'この政策はインパクトがあると言えるでしょう。\r\n'
                  '会社の識別子は `impact_wage` であり、$\\beta=-0.12$ とする。\r\n')
        raw = source.encode()
        ids = self.rules
        policy = self.policy_for(ids)
        before = deepcopy(policy)
        path = self.root / 'draft.qmd'
        path.write_bytes(raw)
        stamp = path.stat().st_mtime_ns
        result = slop.review_report(raw, path, self.project, policy=policy, genre='paper')
        self.assertEqual(result['input_sha256'], sha256(raw).hexdigest())
        self.assertEqual(result['mode'], 'read-only')
        self.assertEqual(result['lexicon']['base_sha256'], self.project['base_sha256'])
        self.assertIn('scientific-validity', result['checks']['not_run'])
        findings = [hit for hit in result['candidates'] if hit['rule_id'] in ids]
        self.assertLessEqual(set(FEATURE_RULES['L016'] + FEATURE_RULES['L027']),
                             {hit['rule_id'] for hit in findings})
        for hit in findings:
            with self.subTest(hit=hit['rule_id']):
                self.assertEqual(source[hit['raw_start']:hit['raw_end']], hit['original_text'])
                self.assertTrue(hit['candidate_id'])
                self.assertTrue(hit['reason'])
                self.assertEqual(hit['basis'], 'academic-lexical-context')
                self.assertTrue(hit['context'])
                self.assertEqual(hit['decision'], 'consult')
                self.assertFalse(hit['applied'])
                self.assertIn(hit['line'], (3, 4))
                self.assertEqual(hit['section'], '識別')
                self.assertGreater(hit['column'], 0)
                self.assertIn(hit['action'], ('review', 'flag'))
                self.assertIsNone(hit.get('suggested_edit'))
        self.assertEqual(len(findings), len({(h['rule_id'], h['start'], h['end']) for h in findings}))
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), (raw, stamp))
        cleaned, log = slop.fix(source, path, policy, inspect=True)
        self.assertEqual(cleaned, source)
        self.assertEqual(log['fixed'], [])
        self.assertEqual(policy, before)

    def test_academic_protections_do_not_hide_same_visible_phrase(self):
        phrase = '前提が崩れた'
        raw = (f'---\ntitle: {phrase}\n---\n# 識別\n'
               f'引用「{phrase}」、コード `{phrase}`、数式 ${phrase}$。\n'
               f'```python\n# {phrase}\n```\n'
               f'推定対象 | 判定\n--- | ---\n雇用率 | {phrase}\n\n'
               f'識別の{phrase}。\n')
        ids = FEATURE_RULES['L016']
        view = slop.source_view(raw, 'draft.md', self.policy)
        last = raw.rindex(phrase)
        hits = self.scan(raw, ids)
        self.assertEqual(len(hits), 1)
        self.assertTrue(slop.match_span(*hits[0])[0] <= last < slop.match_span(*hits[0])[1])
        result = slop.review_report(raw, 'draft.md', self.project, policy=self.policy_for(ids),
                                    genre='paper')
        found = [h for h in result['candidates'] if h['rule_id'] in ids]
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0]['raw_start'] <= last < found[0]['raw_end'])
        self.assertTrue(any(left <= raw.index(phrase) < right for left, right in view.protected_spans))

    def test_project_allowance_does_not_waive_inference_diagnostic(self):
        # Use the R2 project overlay with the pre-existing business-jargon rule:
        # permitting a term used as an economic measurement must not permit a
        # different inference rule in the same source paragraph.
        lexicon = self.root / 'r7-overlay.json'
        lexicon.write_text(json.dumps({
            'version': 'study-v1', 'entries': [{
                'id': 'term-source', 'term': 'インサイト', 'action': 'allow',
                'rule': 'g2-ja-business-jargon', 'kind': 'variable',
                'positive': 'インサイトは調査票の評価項目名である。',
                'negative': '賃金は調査票の評価項目名である。',
                'reason': '原票で定義された項目名を保持する。',
                'genres': ['paper'],
            }]
        }, ensure_ascii=False), encoding='utf-8')
        project = slop.resolve(self.root, lexicon)
        self.assertFalse(project['diagnostics'])
        ids = ('g2-ja-business-jargon', 'ja-reading-inference-phrasing')
        source = 'インサイトは調査票の評価項目名である。推定値はゼロと整合する。'
        hits = self.scan(source, ids, project=project)
        self.assertNotIn('g2-ja-business-jargon', [r['id'] for r, _ in hits])
        self.assertIn('ja-reading-inference-phrasing', [r['id'] for r, _ in hits])
        self.assertIn('g2-ja-business-jargon',
                      [r['id'] for r, _ in self.scan(source, ids, genre='memo', project=project)])

    def test_dictionary_exemptions_are_examples_under_the_same_rule_id(self):
        entries = [entry for entry in slop.whitelist() if entry['rule'] in self.rules]
        self.assertTrue(entries)
        for entry in entries:
            with self.subTest(rule=entry['rule'], meaning=entry['meaning']):
                self.assertTrue(entry['source'])
                self.assertTrue(entry['pass'])
                self.assertTrue(entry['fail'])
                self.assertIsNotNone(re.search(entry['pattern'], entry['pass'], re.I))
                self.assertIsNone(re.search(entry['pattern'], entry['fail'], re.I))
                # Check actual diagnostic, not merely membership in the whitelist.
                self.assertEqual(self.scan(entry['pass'], (entry['rule'],)), [])
                self.assertTrue(self.scan(entry['fail'], (entry['rule'],)))


if __name__ == '__main__':
    unittest.main()
