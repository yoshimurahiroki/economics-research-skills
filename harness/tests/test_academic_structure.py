"""Genre-aware structural advice retains research content and source coordinates."""
import copy
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from harness import genre_structures, local_checks, slop


RULES = {
    'excess_bold', 'excess_list', 'bold_not_rendered', 'emoji_prohibited',
    'dash_decoration', 'dash_insertion', 'dash_list_ending', 'heading_colon',
    'short_summary_heading', 'redundant_bracket', 'trailing_colon',
    'bold_label_list', 'ja-long-sentence',
}
RESEARCH_SENTENCE = '政策変更が雇用率に与える影響を自治体別の標本から推定した。'


def filler(size):
    """Visible character counts without English word spaces or Markdown tokens."""
    return (RESEARCH_SENTENCE * (1 + size // len(RESEARCH_SENTENCE)))[:size]


def with_bold(size, count):
    label = '雇用率'
    shown = (label + 'を推定した。') * count
    source = ('**' + label + '**を推定した。') * count
    return source + filler(size - len(shown))


class AcademicStructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = slop.delivery_policy()

    def scan(self, raw, genre='paper', *, path='draft.md', policy=None, **kwargs):
        policy = self.policy if policy is None else policy
        view = slop.source_view(raw, path, policy, genre=genre)
        result = slop.academic_structure(view, policy, genre=genre, **kwargs)
        for hit in [*result['candidates'], *result['excluded']]:
            self.assertIn(hit['rule_id'], RULES)
            self.assertTrue(hit['reason'])
            self.assertLess(hit['start'], hit['end'])
            self.assertEqual((hit['raw_start'], hit['raw_end']),
                             (view.location(hit['start'], hit['end'])['raw_start'],
                              view.location(hit['start'], hit['end'])['raw_end']))
            self.assertEqual(hit['line'], view.location(hit['start'], hit['end'])['line'])
        for hit in result['candidates']:
            self.assertEqual(hit['action'], 'review')
        self.assertEqual(view.raw, raw)
        return result

    @staticmethod
    def candidates(result, rule):
        return [hit for hit in result['candidates'] if hit['rule_id'] == rule]

    @staticmethod
    def excluded(result, rule):
        return [hit for hit in result['excluded'] if hit['rule_id'] == rule]

    def assert_detected(self, rule, raw, genre='paper', **kwargs):
        result = self.scan(raw, genre, **kwargs)
        self.assertTrue(self.candidates(result, rule), result)
        return result

    def assert_absent(self, rule, raw, genre='paper', **kwargs):
        result = self.scan(raw, genre, **kwargs)
        self.assertFalse(self.candidates(result, rule), result)
        return result

    def assert_exempt(self, rule, raw, genre='paper', **kwargs):
        result = self.assert_absent(rule, raw, genre, **kwargs)
        self.assertTrue(self.excluded(result, rule), result)
        return result

    def test_dictionary_structural_kind_and_unique_ids(self):
        rows = self.policy['rules']
        self.assertEqual(len({r['id'] for r in rows}), len(rows))
        structural = {r['id'] for r in rows if r.get('kind') == 'structural'}
        self.assertEqual(structural, RULES)
        for row in rows:
            if row['id'] in RULES:
                self.assertEqual(row['action'], 'review')
                self.assertTrue(row['advice'])

    def test_excess_bold_visible_density_strict_thresholds(self):
        # L001: counts rendered groups, not the number of bold characters.
        for size, count, warn in ((300, 2, False), (301, 2, True),
                                  (1000, 3, False), (1000, 4, True)):
            with self.subTest(size=size, count=count):
                body = with_bold(size, count)
                raw = '# **雇用効果**\n\n' + body + '\n'
                result = self.scan(raw)
                self.assertEqual(bool(self.candidates(result, 'excess_bold')), warn)
                m = result['metrics']['excess_bold']
                self.assertEqual(m['count'], count)
                self.assertEqual(m['denominator'], size)
        overloaded = with_bold(350, 4)
        self.assert_exempt('excess_bold', overloaded, 'seminar')
        self.assert_exempt('excess_bold', overloaded, None)
        self.assert_detected('excess_bold', overloaded, 'memo')

    def test_excess_bold_excludes_definitions_tables_and_code(self):
        raw = (filler(400) + '\n\n## 変数の定義\n'
               '**ATT**は処置群平均処置効果である。\n'
               '**対象企業**を従業員十人未満の企業と定義する。\n\n'
               '| 変数 | 推定値 |\n| --- | --- |\n| 雇用 | 0.12*** |\n'
               '| 賃金 | **0.23** |\n\n'
               '```r\n**推定値** <- 0.4\n```\n')
        report = self.assert_absent('excess_bold', raw)
        self.assertEqual(report['metrics']['excess_bold']['count'], 0)
        self.assertTrue(self.excluded(report, 'excess_bold'))
        self.assertFalse(self.candidates(report, 'bold_not_rendered'))

    def test_excess_list_visible_lines_ratio(self):
        lines = [filler(150), filler(150), filler(150)]
        one_list = '- 賃金の政策変更前後の差を求める。'
        two_lists = one_list + '\n- 雇用率の変更前後の差を推定する。'
        exactly = '\n'.join(lines) + '\n\n' + one_list + '\n'
        report = self.assert_absent('excess_list', exactly)
        self.assertEqual(report['metrics']['excess_list']['count'], 1)
        self.assertEqual(report['metrics']['excess_list']['denominator'], 4)
        high = '\n'.join(lines) + '\n\n' + two_lists + '\n'
        report = self.assert_detected('excess_list', high)
        self.assertEqual(report['metrics']['excess_list']['count'], 2)
        self.assertEqual(report['metrics']['excess_list']['denominator'], 5)
        for genre in ('seminar', 'research_meeting', 'referee_report', None):
            with self.subTest(genre=genre):
                self.assert_exempt('excess_list', high, genre)

    def test_excess_list_assumptions_and_collapsed_supplement(self):
        raw = (filler(400) + '\n\n## 識別仮定\n'
               '- 操作変数の独立性を仮定する。\n'
               '- 除外制約を仮定する。\n'
               '- 単調性を仮定する。\n\n'
               '## 補足\n<details>\n<summary>推定仕様</summary>\n\n'
               '- 地域固定効果を含める。\n- 年固定効果を含める。\n'
               '- 自治体別に標準誤差を集計する。\n\n</details>\n')
        report = self.assert_absent('excess_list', raw)
        self.assertEqual(report['metrics']['excess_list']['count'], 0)
        self.assertTrue(self.excluded(report, 'excess_list'))

    def test_bold_rendering_boundaries_and_original_coordinates(self):
        malformed = '雇用率を** 強調 **して報告した。'
        raw = '\ufeff# 推定結果\r\n\r\n' + malformed + '\r\n'
        report = self.assert_detected('bold_not_rendered', raw, path='draft.qmd')
        findings = self.candidates(report, 'bold_not_rendered')
        self.assertEqual(len(findings), 1)
        hit = findings[0]
        self.assertEqual(hit['line'], 3)
        self.assertIn('**', raw[hit['raw_start']:hit['raw_end']])
        self.assertEqual(hit['raw_start'] - hit['start'], 3)
        punct = '推定対象は**「処置群」**である。'
        self.assert_detected('bold_not_rendered', punct)
        for valid in ('推定対象は **「処置群」** である。',
                      '**雇用率を\n標本別に集計した。** 次に**賃金率**を推定した。',
                      '係数は **−0.12** と推定された。',
                      '推定値は0.12***である。',
                      r'原票には \*\* と記されている。',
                      '`** 推定式 **`を実行した。',
                      '| 変数 | 推定値 |\n| --- | --- |\n| 雇用 | 0.12*** |\n'):
            with self.subTest(valid=valid):
                self.assert_absent('bold_not_rendered', valid)

    def test_bold_repair_cannot_modify_estimates_or_math(self):
        raw = '推定値は** $\\beta=-0.12$ **となった。'
        result = self.scan(raw)
        self.assertTrue(self.candidates(result, 'bold_not_rendered') or
                        self.excluded(result, 'bold_not_rendered'))
        for hit in self.candidates(result, 'bold_not_rendered'):
            edit = hit.get('suggested_edit')
            if edit is not None:
                changed = raw[:edit['start']] + edit['replacement'] + raw[edit['end']:]
                self.assertIn('$\\beta=-0.12$', changed)
                edited_view = slop.source_view(changed, 'draft.md', self.policy)
                original_view = slop.source_view(raw, 'draft.md', self.policy)
                self.assertEqual(''.join(edited_view.display.split()),
                                 ''.join(original_view.display.split()))

    def test_bold_density_suggestions_keep_visible_prose(self):
        raw = with_bold(350, 4)
        report = self.assert_detected('excess_bold', raw)
        for hit in self.candidates(report, 'excess_bold'):
            edit = hit.get('suggested_edit')
            self.assertIsNotNone(edit)
            revised = raw[:edit['start']] + edit['replacement'] + raw[edit['end']:]
            self.assertEqual(slop.source_view(revised, 'draft.md', self.policy).display,
                             slop.source_view(raw, 'draft.md', self.policy).display)

    def test_emoji_sequences_and_economic_symbols(self):
        for emoji in ('📈', '🇯🇵', '👩🏽‍💻', '1️⃣'):
            with self.subTest(emoji=emoji):
                raw = f'政策効果を推定した。{emoji} 雇用率を示した。'
                report = self.assert_detected('emoji_prohibited', raw, 'referee_report')
                hits = self.candidates(report, 'emoji_prohibited')
                self.assertEqual(len(hits), 1)
                hit = hits[0]
                self.assertEqual(raw[hit['raw_start']:hit['raw_end']], emoji)
        valid = ('賃金率が上昇 ↑、雇用率が低下 ↓。標準誤差は0.03、係数は−0.12。\n'
                 '有意水準は5%。該当する項目に✓を記した。\n'
                 '`📈`は原票の表示記号である。\n'
                 '[資料](https://example.org/📈)に基づく。\n')
        self.assert_absent('emoji_prohibited', valid)
        self.assert_exempt('emoji_prohibited', '雇用率を報告する。📈', 'seminar')

    def test_dash_decoration_insertion_and_list_ending(self):
        cases = {'dash_decoration': '―― 雇用率の推定結果を示す。',
                 'dash_insertion': '補助金――雇用維持に使途を限る――の効果を推定した。',
                 'dash_list_ending': '雇用率、賃金率、離職率――'}
        for rule, raw in cases.items():
            with self.subTest(rule=rule):
                result = self.assert_detected(rule, raw)
                self.assertEqual({hit['rule_id'] for hit in result['candidates'] if 'dash_' in hit['rule_id']},
                                 {rule})
        valid = ('対象期間は2018–2020年、推定値は−0.12であった。\n'
                 '東京―大阪間の通勤費用を比較した。\n'
                 '「――原票の質問文――」と記されていた。\n'
                 '―― 出典：労働力調査\n\n'
                 '| 指標 | 推定値 |\n| --- | --- |\n| 雇用率 | — |\n'
                 '――――――\n')
        report = self.scan(valid)
        self.assertFalse({r for r in cases if self.candidates(report, r)}, report)

    def test_heading_colon_and_specified_headings(self):
        raw = '## 雇用政策とは：補助金の設計\n補助金の適用条件を説明した。\n'
        self.assert_detected('heading_colon', raw)
        self.assert_exempt('heading_colon', raw, required_headings=['雇用政策とは：補助金の設計'])
        self.assert_absent('heading_colon', '## 雇用政策の設計\n適用条件を説明する。')
        self.assert_exempt('heading_colon', raw, None)
        self.assert_detected('heading_colon', r'\section{雇用政策とは：補助金の設計}' + '\n', path='draft.tex')

    def test_w3_selected_template_and_inferred_genre(self):
        heading = '雇用政策とは：補助金の設計'
        raw = '## ' + heading + '\n補助金の適用条件を説明する。\n'
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'policy-note.json').write_text(json.dumps({
                'id': 'policy-note', 'version': 'v1', 'genre': 'memo', 'research_type': 'general',
                'headings': {'evidence': {'ja': heading}},
            }, ensure_ascii=False), encoding='utf-8')
            selection = genre_structures.resolve_template('memo', template='policy-note', user_root=root)
            report = self.assert_exempt('heading_colon', raw, None, selection=selection)
            self.assertEqual(report['genre']['genre'], 'memo')
            self.assertTrue(any(hit['reason'] == 'required-heading'
                                for hit in self.excluded(report, 'heading_colon')))
            with self.assertRaises(ValueError):
                self.scan(raw, 'paper', selection=selection)
        manuscript = ('# Introduction\n補助金の効果を推定した。\n\n# Identification\n'
                      '操作変数を用いる。\n\n# Results\n' + with_bold(350, 4) + '\n')
        report = self.assert_detected('excess_bold', manuscript, None)
        self.assertEqual(report['genre']['genre'], 'paper')
        self.assertEqual(report['genre']['provenance'], 'inferred')

    def test_short_summary_requires_redundancy_and_preserves_conclusion(self):
        sentence = '雇用補助金の導入後に処置群の雇用率は上昇した。'
        body = '## 結果\n' + sentence + '\n\n## まとめ\n' + sentence + '\n'
        self.assert_detected('short_summary_heading', body, 'memo')
        self.assert_exempt('short_summary_heading', body, 'memo', required_headings=['まとめ'])
        novel = '## 結果\n' + sentence + '\n\n## まとめ\n離職率の低下は新規採用率の変化より大きい。\n'
        self.assert_absent('short_summary_heading', novel, 'memo')
        quantitative = body.replace('## まとめ\n' + sentence,
                                    '## まとめ\n' + sentence + '雇用率は2.6 pp上昇した。')
        self.assert_absent('short_summary_heading', quantitative, 'memo')
        decimals = ('## 結果\n雇用率は2.6％上昇した。\n\n'
                    '## まとめ\n雇用率は26％上昇した。\n')
        self.assert_exempt('short_summary_heading', decimals, 'memo')
        formulas = ('## 結果\n推定値は $\\beta=2.6$ である。\n\n'
                    '## まとめ\n推定値は $\\beta=26$ である。\n')
        self.assert_exempt('short_summary_heading', formulas, 'memo')
        conclusion = body.replace('## まとめ', '## 結論')
        self.assert_absent('short_summary_heading', conclusion, 'paper')
        self.assert_absent('short_summary_heading', filler(2000) + '\n\n' + body, 'memo')

    def test_redundant_heading_brackets_and_economic_distinctions(self):
        self.assert_detected('redundant_bracket', '## 処置効果の推定（概要）\n雇用率を集計する。')
        self.assert_exempt('redundant_bracket', '## 処置効果の推定（概要）\n雇用率を集計する。',
                           required_headings=['処置効果の推定（概要）'])
        for heading in ('推定値（操作変数法）', '標本（2018–2020年）',
                        '平均処置効果（ATT）', '労働力調査（第2版）'):
            with self.subTest(heading=heading):
                self.assert_absent('redundant_bracket', f'## {heading}\n雇用率を集計した。')

    def test_trailing_colon_only_without_a_value_or_continuation(self):
        self.assert_detected('trailing_colon', '自治体別に雇用率を推定した：\n')
        for valid in ('推定仕様は次のとおり：\n- 市区町村固定効果\n- 年固定効果\n',
                      '係数：0.12\n標準誤差：0.04\n',
                      '係数：\n0.12\n',
                      '証明：\n操作変数の独立性を用いる。\n',
                      '出典：\n[労働力調査](https://example.org/data)\n',
                      '## 推定値：\n差分の推定値を記す。\n',
                      '| 推定値： | 標準誤差 |\n| --- | --- |\n| 0.12 | 0.04 |\n',
                      '推定式は $\\beta:\\delta$\n'):
            with self.subTest(valid=valid):
                self.assert_absent('trailing_colon', valid)

    def test_bold_label_lists_and_referee_numbering(self):
        raw = ('- **雇用率**：補助金が雇用継続に与える影響を推定した。\n'
               '- **離職率**：補助金が離職に与える影響を推定した。\n'
               '- **賃金率**：補助金が賃金の変化に与える影響を推定した。\n')
        self.assert_detected('bold_label_list', raw)
        self.assert_absent('bold_label_list', '\n'.join(raw.splitlines()[:2]))
        numbered = '\n'.join(str(i) + '. ' + line[2:] for i, line in enumerate(raw.splitlines(), 1))
        self.assert_exempt('bold_label_list', numbered, 'referee_report')
        self.assert_exempt('bold_label_list', raw, 'research_meeting')

    def test_sentence_length_visible_only_and_stable_sentence_ids(self):
        short = '賃金率が上昇した。'
        medium = '地域別の労働需要の変動を標本内で比較するために雇用率を推定した。'
        long = ('地域別の労働需要の変動を標本内で比較するために雇用率を推定し、'
                '補助金の対象となる企業と対象外の企業に同じ産業の企業が含まれることを確認した。')
        raw = short + '\n\n' + medium + '\n\n' + long + '\n'
        ids = {raw.index(medium): 's-iv', raw.index(long): 's-population'}
        result = self.scan(raw, sentence_limit=15, sentence_ids=ids)
        hits = self.candidates(result, 'ja-long-sentence')
        self.assertEqual([hit['sentence_id'] for hit in hits], ['s-population', 's-iv'])
        self.assertEqual([hit['visible_chars'] for hit in hits], [len(long) - 1, len(medium) - 1])
        self.assertTrue(all(hit['threshold'] == 15 for hit in hits))
        self.assertTrue(all(hit.get('suggested_edit') is None for hit in hits))
        self.assertEqual([raw[hit['raw_start']:hit['raw_end']] for hit in hits], [long, medium])
        # Hidden formula and citation commands cannot cause a warning or shift the
        # author-supplied ID. Bold markup characters are not visible characters.
        tex = ('推定値は\\textbf{正}である。\n\n'
               '政策効果を $\\beta_{' + 'i' * 70 + '}$ と記す \\citep{Angrist1994}。\n')
        self.assert_absent('ja-long-sentence', tex, path='draft.tex', sentence_limit=20)
        formula = '政策変更が雇用率に与える影響は $\\beta_{' + 'i' * 70 + '}$ である。'
        excluded = self.assert_exempt('ja-long-sentence', formula, path='draft.tex', sentence_limit=30)
        self.assertTrue(any('non-prose-length' in hit['reason'] and hit['visible_chars'] <= 30
                            for hit in self.excluded(excluded, 'ja-long-sentence')))
        self.assert_absent('ja-long-sentence', medium, sentence_limit=len(medium) - 1)
        self.assert_exempt('ja-long-sentence', medium, 'seminar', sentence_limit=15)

    def test_valid_bold_after_digits_nested_and_wrapped(self):
        raw = '2024**年の推定値**を報告した。\n**有意な結果**を得た。\n'
        report = self.assert_absent('bold_not_rendered', raw)
        self.assertEqual(report['metrics']['excess_bold']['count'], 2)
        for valid in ('***推定値** を報告する*。',
                      '- **標準誤差は\n  企業単位で集計する。**'):
            with self.subTest(valid=valid):
                self.assert_absent('bold_not_rendered', valid)

    def test_bold_label_list_preserves_numeric_results(self):
        raw = '- **ATT**：2.3pp\n- **ATE**：1.6pp\n- **SE**：0.1pp\n'
        self.assert_exempt('bold_label_list', raw)

    def test_visible_body_outside_details_retains_denominator(self):
        first = '雇用率を推定した。'
        last = ['標準誤差は企業単位で集計した。', '補助金の雇用効果を評価した。']
        raw = ('\n'.join([first, '<details>', '<summary>補足</summary>',
                          '- 賃金率を推定した。', '</details>', *last]) + '\n')
        report = self.assert_absent('excess_list', raw)
        self.assertTrue(self.excluded(report, 'excess_list'))
        self.assertEqual(report['metrics']['excess_list']['count'], 0)
        self.assertEqual(report['metrics']['excess_list']['denominator'], 3)
        self.assertEqual(report['metrics']['excess_bold']['denominator'], len(first + ''.join(last)))

    def test_single_spaced_dash_and_definition_preservation(self):
        raw = '係数は正であった — ただし標準誤差は大きい。'
        self.assert_detected('dash_decoration', raw)
        raw = '東京―大阪間の通勤費用を比較した。\n— 出典：労働力調査\n'
        self.assert_absent('dash_decoration', raw)
        self.assert_exempt('heading_colon', '## ATTとは：処置群平均処置効果\n処置群の効果を示す。')

    def test_review_exposes_inferred_genre_and_handles_invalid_marker(self):
        policy = {**self.policy, 'rules': [r for r in self.policy['rules'] if r['id'] in RULES]}
        manuscript = ('# Introduction\n補助金の効果を推定した。\n\n# Identification\n'
                      '操作変数を用いる。\n\n# Results\n' + with_bold(350, 4) + '\n')
        invalid = '<!-- ers-structure {"genre":"paper",} -->\n' + with_bold(350, 4)
        with tempfile.TemporaryDirectory() as folder:
            project = slop.resolve(Path(folder))
            report = slop.review_report(manuscript, 'draft.md', project, policy=policy)
            selection = report['structural_genre']
            self.assertEqual((selection['genre'], selection['provenance']), ('paper', 'inferred'))
            self.assertTrue(selection['reason'])
            self.assertTrue(self.candidates(report, 'excess_bold'))
            report = slop.review_report(invalid, 'draft.md', project, policy=policy)
            selection = report['structural_genre']
            self.assertEqual((selection['genre'], selection['provenance']), (None, 'unknown'))
            self.assertTrue(selection['reason'])
            self.assertFalse(self.candidates(report, 'excess_bold'))

    def test_read_only_review_integration_preserves_legacy_rule_api(self):
        raw = '\ufeff# 雇用政策とは：補助金の設計\r\n雇用率を** 強調 **して報告した。\r\n'
        data = raw.encode('utf-8')
        # Use real dictionary metadata and structural rule rows without loading
        # the lexical language models for every repeated structural fixture.
        policy = {**self.policy, 'rules': [r for r in self.policy['rules'] if r['id'] in RULES]}
        before = copy.deepcopy(policy)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'draft.qmd'
            path.write_bytes(data)
            stamp = path.stat().st_mtime_ns
            project = slop.resolve(Path(folder))
            direct = self.scan(raw, path=path, policy=policy)
            result = slop.review_report(data, path, project, genre='paper', policy=policy)
            expected = {(h['rule_id'], h['start'], h['end']) for h in direct['candidates']}
            findings = [(h['rule_id'], h['start'], h['end']) for h in result['candidates']]
            self.assertEqual(set(findings), expected)
            self.assertEqual(len(findings), len(set(findings)))
            self.assertEqual(result['input_sha256'], sha256(data).hexdigest())
            self.assertTrue(any('structur' in name for name in result['checks']['executed']))
            self.assertIn('scientific-validity', result['checks']['not_run'])
            for hit in result['candidates']:
                self.assertEqual(hit['original_text'], raw[hit['raw_start']:hit['raw_end']])
                self.assertTrue(hit['candidate_id'])
            self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), (data, stamp))
            # A structural policy entry must not turn the general pattern matcher
            # into a second detector or generate a destructive lexical edit.
            self.assertEqual(list(slop.lexicon_matches(raw, policy)), [])
            self.assertEqual(local_checks.scan({str(path): data}, policy, inspect=True), [])
            self.assertEqual(slop.fix(raw, path, policy)[0], raw)
        self.assertEqual(policy, before)
        # The pre-existing Japanese rhythm ID remains usable by its old caller.
        long = filler(95).replace('。', '、') + '。'
        self.assertTrue(any(hit['rule'] == 'ja-long-sentence' for hit in slop.long_sentences(long)))


if __name__ == '__main__':
    unittest.main()
