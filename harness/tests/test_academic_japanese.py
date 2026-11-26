"""R8: context-dependent Japanese expression review in economic manuscripts."""

from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from harness import japanese_check, slop


FEATURE_RULES = {
    'S1:L032': ('ja-summary-restatement',),
    'S1:L033': ('ja-meta-intro',),
    'S1:L034': ('ja-count-declaration',),
    'S1:L035': ('ja-instruction-residue',),
    'S1:L036': ('ja-short-mochiron',),
    'S1:L038': ('ja-cleft-list',),
    'S1:L039': ('ja-negative-parallelism',),
    'S1:L040': ('ja-negative-density',),
    'S1:L041': ('ja-pause-comma',),
    'S1:L042': ('ja-slide-comma',),
    'S1:L043': ('ja-slide-heading-comma',),
    'S1:L044': ('ja-copy-noun',),
    'S1:L045': ('ja-bare-verb-chain',),
    'S3:R10': ('ja-comma-load',),
    'S3:R13': ('ja-noun-repetition',),
    'S3:R14': ('ja-actor-switch',),
    'S3:R15': ('ja-first-topic',),
    'S3:R16': ('ja-topic-predicate-repeat',),
    'S1:G039': ('ja-auxiliary-form', 'ja-formal-noun'),
    'S1:G040': ('ja-orthography',),
    'S1:G041': ('ja-parenthesis',),
    'S3:R17': ('ja-register-mix', 'ja-potential-verb'),
}
RULE_IDS = frozenset(rid for ids in FEATURE_RULES.values() for rid in ids)


class AcademicJapaneseTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.project = slop.resolve(cls.root)
        cls.policy = slop.delivery_policy()

    def scan(self, raw, *, genre='paper', path='draft.md', project=None,
             profile=None, policy=None, **kwargs):
        policy = self.policy if policy is None else policy
        view = slop.source_view(raw, path, policy, genre=genre)
        result = slop.academic_japanese(
            view, policy, genre=genre, profile=profile,
            project=self.project if project is None else project, **kwargs)
        for hit in result['candidates'] + result['excluded']:
            self.assertIn(hit['rule_id'], RULE_IDS)
            self.assertTrue(hit['reason'])
            self.assertLess(hit['start'], hit['end'])
            position = view.location(hit['start'], hit['end'])
            for field in ('line', 'column', 'raw_start', 'raw_end'):
                self.assertEqual(hit[field], position[field], hit)
        for hit in result['candidates']:
            self.assertEqual(hit['action'], 'review')
            self.assertIsNone(hit['suggested_edit'])
            self.assertTrue(hit['category'])
            self.assertTrue(hit['sentence_id'])
            self.assertEqual(hit['original_text'], view.raw[hit['raw_start']:hit['raw_end']])
        self.assertEqual(view.raw, raw)
        # Diagnostics can be persisted with the common review receipt.
        self.assertEqual(json.loads(json.dumps(result, ensure_ascii=False)), result)
        return result

    @staticmethod
    def candidates(result, rule):
        return [row for row in result['candidates'] if row['rule_id'] == rule]

    @staticmethod
    def excluded(result, rule):
        return [row for row in result['excluded'] if row['rule_id'] == rule]

    def require(self, rule, raw, **kwargs):
        result = self.scan(raw, **kwargs)
        self.assertTrue(self.candidates(result, rule), (rule, raw, result))
        return result

    def permit(self, rule, raw, **kwargs):
        result = self.scan(raw, **kwargs)
        self.assertFalse(self.candidates(result, rule), (rule, raw, self.candidates(result, rule)))
        return result

    def test_L032_summary_only_versus_new_economic_information(self):
        rule = 'ja-summary-restatement'
        body = '補助金は雇用率を上げた。'
        self.require(rule, body + '\n\nまとめると、補助金は雇用率を上げた。')
        self.permit(rule, body + '\n\nまとめると、補助金は雇用率を2.6ポイント上げた。')
        self.permit(rule, body + '\n\nまとめると、補助金は雇用率を上げたが、零細企業では低下した。')
        self.permit(rule, body + '\n\nまとめると、補助金は雇用率を上げたため、追加予算を検討する。')
        self.permit(rule, body + '\n\nまとめると、補助金は雇用率を上げた [@Angrist1994]。')
        self.permit(rule, body + '\n\nまとめると、補助金は雇用率を上げた（$\\beta=0.026$）。')

    def test_L033_meta_introduction_depends_on_new_question_and_genre(self):
        rule = 'ja-meta-intro'
        self.require(rule, '本報告では賃金を比較する。\n\n賃金を比較する。', genre='memo')
        self.permit(rule, '本稿では最低賃金の改定が雇用に及ぼす影響を推定する。')
        self.permit(rule, '本稿では第2節で制度を、第3節で識別戦略を説明する。')

    def test_L034_declared_count_checks_list_and_preserves_research_counts(self):
        rule = 'ja-count-declaration'
        listed = '\n\n- 賃金\n- 雇用\n- 所得'
        result = self.require(rule, 'ポイントは3つある。' + listed, genre='memo')
        hit, = self.candidates(result, rule)
        self.assertEqual((hit['declared_count'], hit['actual_count']), (3, 3))
        self.assertTrue(hit['count_matches'])
        self.assertEqual(len(hit['list_positions']), 3)
        # An inconsistent count may demand review, but must never fabricate a fourth item.
        result = self.require(rule, 'ポイントは4つある。' + listed, genre='memo')
        hit, = self.candidates(result, rule)
        self.assertFalse(hit['count_matches'])
        self.assertEqual((hit['declared_count'], hit['actual_count']), (4, 3))
        self.assertIsNone(hit['suggested_edit'])
        inline = 'ポイントは3つある。第一に賃金、第二に雇用、第三に所得である。'
        hit, = self.candidates(self.require(rule, inline, genre='memo'), rule)
        self.assertEqual((hit['declared_count'], hit['actual_count']), (3, 3))
        self.assertTrue(hit['count_matches'])
        self.permit(rule, '研究上の貢献は3点ある。' + listed)
        self.permit(rule, '識別仮定は3つである。\n\n- 独立性\n- 排除制約\n- 単調性')

    def test_L035_instruction_residue_versus_research_scope(self):
        rule = 'ja-instruction-residue'
        self.require(rule, '箇条書きで回答する。')
        self.permit(rule, '欠測のある企業を除外して雇用率を推定する。')
        self.permit(rule, '本稿は農業を対象としない。制度が他産業と異なるためである。')

    def test_L036_mochiron_requires_question_context(self):
        rule = 'ja-short-mochiron'
        self.require(rule, 'もちろん、推定できる。')
        self.permit(rule, '標準誤差は再計算できますか？もちろん、推定できます。', genre='referee_correspondence')
        self.permit(rule, 'もちろん、分散一定の仮定を満たす場合に限って通常の標準誤差を報告する。')

    def test_L038_cleft_list_retains_premises_and_slide_list(self):
        rule = 'ja-cleft-list'
        text = '変わったのは、賃金、雇用、所得。'
        self.require(rule, text)
        self.permit(rule, '政策変更で何が変わったのか？' + text)
        self.permit(rule, '- ' + text, genre='seminar')

    def test_L039_negative_contrast_versus_logical_negation(self):
        rule = 'ja-negative-parallelism'
        raw = '単なる数字ではない。重要な結果だ。'
        result = self.require(rule, raw)
        hit, = self.candidates(result, rule)
        self.assertEqual(raw[hit['negated']['start']:hit['negated']['end']], '単なる数字ではない。')
        self.assertEqual(raw[hit['contrasted']['start']:hit['contrasted']['end']], '重要な結果だ。')
        self.permit(rule, 'この係数は点識別されない。区間を推定した。')
        self.permit(rule, '帰無仮説は成立しない。対立仮説を採択した。')
        self.permit(rule, '平行トレンド仮定が成立するとは限らない。識別には追加の条件が必要である。')

    def test_L040_negative_density_is_document_evidence_not_repair(self):
        rule = 'ja-negative-density'
        source = ('単なる数字ではない。重要な結果だ。\n\n'
                  '単なる表ではない。有用な資料だ。\n\n'
                  '単なる図ではない。価値のある証拠だ。\n\n'
                  '単なる数字ではない。重要な結果だ。')
        result = self.require(rule, source)
        metric = result['metrics'][rule]
        self.assertEqual(metric['count'], 4)
        self.assertEqual(metric['denominator'], 8)
        self.assertEqual(len(metric['paragraphs']), 4)
        self.assertEqual(sum(p['count'] for p in metric['paragraphs']), 4)
        self.permit(rule, '帰無仮説は成立しない。対立仮説を採択した。\n\n' * 4)

    def test_L041_pause_comma_both_japanese_conventions(self):
        rule = 'ja-pause-comma'
        for punctuation, terminal in [('、', '。'), ('，', '．')]:
            with self.subTest(punctuation=punctuation):
                self.require(rule, '推定値は' + punctuation + '増加した' + terminal)
        self.permit(rule, '所得を、賃金を、そして消費を集計した。')
        self.permit(rule, '平行トレンド仮定が成立する場合、処置群の効果を識別する。')
        self.permit(rule, '処置群の平均賃金を求めるために別途収集した行政記録は、企業別に照合した。')

    def test_L042_short_slide_list_comma_not_redundant_double_candidate(self):
        rule = 'ja-slide-comma'
        raw = '- 雇用率は、上昇した'
        result = self.require(rule, raw, genre='seminar')
        self.assertFalse(self.candidates(result, 'ja-pause-comma'))
        self.permit(rule, raw, genre='paper')
        self.permit(rule, '- 仮定が成立する場合、ATTを識別する', genre='seminar')
        self.permit(rule, '- 対象は1,000社', genre='seminar')
        self.permit(rule, '- 賃金、雇用、所得', genre='seminar')

    def test_L043_slide_heading_and_required_title(self):
        rule = 'ja-slide-heading-comma'
        self.require(rule, '# 推定結果\n\n## 雇用率、上昇\n', genre='seminar')
        self.permit(rule, '# 推定結果、概要\n', genre='seminar')
        self.permit(rule, '# 推定結果\n\n## 雇用率、上昇\n', genre='seminar',
                    required_headings=('雇用率、上昇',))
        self.permit(rule, '# 推定結果\n\n## 標本数1,000社\n\n## 「賃金、雇用」\n', genre='seminar')
        self.require(rule, '\\documentclass{beamer}\n\\begin{frame}{雇用率、上昇}\n'
                           '標準誤差を推定した。\n\\end{frame}\n',
                     genre='seminar', path='slides.tex')

    def test_L044_copy_noun_ending_versus_claim_and_quote(self):
        rule = 'ja-copy-noun'
        self.require(rule, '着実に、賃金上昇。')
        self.permit(rule, '着実に、賃金が上昇した。')
        self.permit(rule, '広告の表記は「着実に、賃金上昇。」であった。')
        self.permit(rule, '- 着実に、賃金上昇', genre='seminar')

    def test_L045_bare_verb_chain_keeps_economic_actor_and_object(self):
        rule = 'ja-bare-verb-chain'
        self.require(rule, '集計し、推定し、比較する。')
        self.permit(rule, '研究者が、集計し、推定し、比較する。')
        self.permit(rule, '賃金を集計し、係数を推定し、仕様を比較する。')
        self.permit(rule, '- 集計し、推定し、比較する', genre='seminar')
        self.permit(rule, '研究者は賃金を分析する。集計し、推定し、比較する。')

    def test_R10_comma_load_and_coefficient_list(self):
        rule = 'ja-comma-load'
        raw = '賃金を集計し、標本を分け、係数を推定し、結果を報告した。'
        result = self.require(rule, raw)
        metric = result['metrics'][rule]
        self.assertGreater(metric['count'], 0)
        hit, = self.candidates(result, rule)
        self.assertEqual(hit['comma_count'], 3)
        self.assertEqual([p['start'] for p in hit['comma_positions']],
                         [i for i, c in enumerate(raw) if c == '、'])
        longer = '賃金を集計し、標本を分け、係数を推定し、標準誤差を計算し、結果を報告した。'
        both = self.require(rule, raw + longer)
        self.assertEqual([hit['comma_count'] for hit in self.candidates(both, rule)], [4, 3])
        self.permit(rule, '共変量は年齢、勤続年数、学歴、産業である。')
        self.permit(rule, '標本数は1,000、2,000、3,000である。')
        self.permit(rule, '賃金を集計し、平均値を報告した。')

    def test_R13_noun_recurrence_and_technical_terms(self):
        rule = 'ja-noun-repetition'
        raw = '調査では調査を実施した。'
        result = self.require(rule, raw)
        hit = next(hit for hit in self.candidates(result, rule) if hit['noun'] == '調査')
        self.assertEqual([raw[o['start']:o['end']] for o in hit['occurrences']], ['調査', '調査'])
        self.assertIn('調査', hit['antecedent_candidates'])
        self.assertFalse(hit['pronoun_allowed'])
        self.require(rule, '調査を開始した。調査を継続した。')
        result = self.require(rule, '調査と報告を開始した。調査を継続した。')
        hit = next(hit for hit in self.candidates(result, rule) if hit['noun'] == '調査')
        self.assertFalse(hit['unique_antecedent'])
        self.permit(rule, '処置群の平均値から対照群の平均値を引いた。')
        self.permit(rule, '処置群の平均賃金と対照群の平均賃金を比較した。')
        self.permit(rule, '名目賃金が増え、実質賃金が落ちた。')

    def test_R14_actor_switch_requires_human_adjudication(self):
        rule = 'ja-actor-switch'
        result = self.require(rule, '研究者は政策効果を分析した。標本を集計すると、企業が投資を増やした。')
        hit, = self.candidates(result, rule)
        self.assertIn('研究者', hit['preceding_actor_candidates'])
        self.assertEqual(hit['following_actor'], '企業')
        self.assertLess(hit['preceding_clause']['end'], hit['following_clause']['start'])
        self.permit(rule, '企業は投資額を増やし、企業が雇用を拡大した。')
        self.permit(rule, '企業は投資額を増やし、雇用を拡大した。')
        self.permit(rule, '研究者は標本を集計した。集計すると、研究者が結果を確認した。')
        self.permit(rule, 'まとめると、補助金は雇用率を上げた。')

    def test_R15_project_term_first_topic_and_definition_order(self):
        rule = 'ja-first-topic'
        project = {**self.project, 'entries': [
            {'id': 'employment-index', 'term': '雇用指数', 'action': 'definition',
             'kind': 'technical', 'positive': '雇用指数を求める。',
             'negative': '失業率を求める。', 'definition_text': '雇用率の前年差',
             'reason': '研究固有の指数を先に定義する。'},
        ]}
        raw = '雇用指数は上昇した。雇用率の前年差を雇用指数と定義する。'
        result = self.require(rule, raw, project=project)
        hit = next(hit for hit in self.candidates(result, rule) if hit['term'] == '雇用指数')
        self.assertIsNotNone(hit['definition_position'])
        self.assertGreater(hit['definition_position']['start'], hit['start'])
        self.permit(rule, '雇用率の前年差を雇用指数と定義する。雇用指数は上昇した。',
                    project=project)
        self.permit(rule, '固定効果は企業別に設定する。係数βは推定値を示す。')

    def test_R16_topic_predicate_echo_versus_definition(self):
        rule = 'ja-topic-predicate-repeat'
        raw = '統計の対象は、調査の対象である。'
        result = self.require(rule, raw)
        hit, = self.candidates(result, rule)
        self.assertEqual(raw[hit['topic_position']['start']:hit['topic_position']['end']], '対象')
        self.assertEqual(raw[hit['predicate_position']['start']:hit['predicate_position']['end']], '対象')
        self.permit(rule, '処置群の平均賃金は、対照群の平均賃金を上回る。')
        self.permit(rule, '労働所得は、賃金所得と事業所得の合計所得と定義する。')

    def test_G039_auxiliary_and_formal_noun_usage(self):
        for raw in ('推定して見る。', 'ご確認下さい。', '検討して頂く。'):
            with self.subTest(raw=raw):
                self.require('ja-auxiliary-form', raw)
        self.require('ja-auxiliary-form', '推定して**見る**。')
        for raw in ('資料を見る。', '給付を頂く。', '所得を見た。'):
            with self.subTest(raw=raw):
                self.permit('ja-auxiliary-form', raw)
        for raw in ('推計する為に標本を集めた。', '推計した事を確認した。'):
            with self.subTest(raw=raw):
                self.require('ja-formal-noun', raw)
        self.permit('ja-formal-noun', '為替相場を集計し、事件の発生を記録した。')

    def test_G040_existing_mixed_orthography_is_preserved(self):
        raw = ('- **ATT** を推定した。\n'
               '（１）標本数は1,000社、（２）係数名は `coef_A` である。\n'
               '賃金率を GDPデフレーターで調整した。GDP デフレーターの改定を記録した。\n'
               '式は $\\beta=-2.6$ で、データは ABC_2024 を用いた。')
        result = self.permit('ja-orthography', raw)
        self.assertTrue(self.excluded(result, 'ja-orthography'))
        # No new formatting/lexical consultation mutates protected data.
        # A policy containing only the new academic review rules must leave
        # all original spaces, widths, markdown delimiters and signs intact.
        policy = {**self.policy, 'rules': [], 'allowlist': []}
        cleaned, repaired = slop.fix(raw, 'draft.md', policy, inspect=True)
        self.assertEqual(cleaned, raw)
        self.assertEqual(repaired['fixed'], [])
        self.assertEqual(repaired['flagged'], [])

    def test_G041_parenthesis_redundancy_order_and_scientific_conditions(self):
        rule = 'ja-parenthesis'
        result = self.require(rule, '価格を推定した（価格を推定した）。')
        self.assertEqual(self.candidates(result, rule)[0]['usage'], 'repeated-parenthesis')
        result = self.require(rule, '推定値を報告する（先に標本を確認する）。')
        hit, = self.candidates(result, rule)
        self.assertEqual(hit['usage'], 'ordered-prerequisite')
        self.assertEqual(hit['preceding'], '推定値を報告する')
        self.permit(rule, '係数は2.6（95％信頼区間：1.0–4.2）である。')
        self.permit(rule, '局所効果を識別する（単調性を仮定する）。')
        self.permit(rule, 'データ（2024年版）を集計した。')
        self.permit(rule, '推定方法は先行研究（Angrist, 1994）に従った。')
        self.permit(rule, '処置群平均効果（ATT）を推定する。')

    def test_R17_register_and_potential_review_distinct_from_feasibility(self):
        result = self.require('ja-register-mix', '平均所得を計算した。賃金の変化が分かります。')
        hit, = self.candidates(result, 'ja-register-mix')
        self.assertEqual((hit['observed_register'], hit['expected_register']), ('polite', 'plain'))
        self.require('ja-potential-verb', '表から推定値が見れる。')
        self.permit('ja-potential-verb', '政府の規制条件を満たす企業は参入できる。')
        self.permit('ja-potential-verb', '均衡では企業が財を売れる。')
        self.permit('ja-potential-verb', '表から推定値が読める。', genre='public_column', profile='general')
        self.permit('ja-register-mix', '平均所得を計算しました。賃金の変化が分かります。',
                    genre='referee_correspondence')

    def test_dictionary_complete_and_separate_from_repair(self):
        rules = self.policy['japanese_prose']['academic_review']['rules']
        self.assertEqual(len(FEATURE_RULES), 22)
        self.assertEqual(set(rules), RULE_IDS)
        self.assertEqual({row['category'] for row in rules.values()},
                         {'argument', 'pragmatics', 'grammar', 'orthography'})
        self.assertTrue(all(row['advice'] for row in rules.values()))
        self.assertFalse(RULE_IDS & {row['id'] for row in self.policy['rules']
                                     if row['action'] != 'review'})

    def test_readonly_integration_offsets_id_and_no_protected_findings(self):
        raw = ('\ufeff# 推定結果\r\n\r\n'
               '推定値は、増加した。\r\n\r\n'
               '> 推定値は、増加した。\r\n\r\n'
               '「推定値は、増加した。」\r\n\r\n'
               '```text\r\n推定値は、増加した。\r\n```\r\n\r\n'
               '$推定値は、増加した。$\r\n\r\n'
               '| ラベル | 推定値 |\r\n|---|---|\r\n| 推定値は、増加した。 | 2.6 |\r\n')
        report = slop.review_report(raw, 'draft.md', self.project, genre='paper')
        hits = [h for h in report['candidates'] if h['rule_id'] == 'ja-pause-comma']
        self.assertEqual(len(hits), 1, hits)
        self.assertEqual(hits[0]['line'], 3)
        self.assertEqual(hits[0]['basis'], 'academic-japanese')
        self.assertEqual(hits[0]['original_text'], raw[hits[0]['raw_start']:hits[0]['raw_end']])
        self.assertEqual(report['input_sha256'], sha256(raw.encode()).hexdigest())
        self.assertIn('japanese', report['metrics'])
        self.assertIn('japanese', report['excluded'])
        self.assertIn('academic-japanese', report['checks']['executed'])
        self.assertEqual(report, slop.review_report(raw, 'draft.md', self.project, genre='paper'))

    def test_sentence_id_binding_and_policy_replay(self):
        raw = '推定値は、増加した。'
        result = self.scan(raw, sentence_ids={0: 's-01'})
        hit, = self.candidates(result, 'ja-pause-comma')
        self.assertEqual(hit['sentence_id'], 's-01')
        # A legacy caller's custom policy with no academic review configuration
        # must remain supported, and must not acquire new implicit findings.
        legacy = {'version': '3.0', 'rules': [], 'allowlist': []}
        self.assertEqual(self.scan(raw, policy=legacy)['candidates'], [])

    def test_legacy_japanese_file_check_still_works(self):
        source = 'value = "係数"\n# コメント\n'
        digest, spans = japanese_check.literal_review('fixture.py', source)
        self.assertTrue(spans)
        match = japanese_check.first_unapproved('fixture.py', source, digest)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(), 'コ')


if __name__ == '__main__':
    unittest.main()
