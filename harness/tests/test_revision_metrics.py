"""R11: genre/profile-specific usage and formatting comparison for economics prose."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import regulated_prose as metrics
import slop


class RevisionMetricsTests(unittest.TestCase):
    def compare(self, old, new, genre='paper', **kwargs):
        return metrics.compare_revision_metrics(old, new, genre=genre, profile='specialist', **kwargs)

    def test_legacy_shape_and_opt_in_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / 'old.md'
            new = Path(tmp) / 'new.md'
            old.write_text('識別の検証が必要です。', encoding='utf-8')
            new.write_text('識別仮定を検証した。', encoding='utf-8')
            legacy = metrics.compare_deliverables(old, new)
            detailed = metrics.compare_deliverables(old, new, genre='paper', profile='specialist')
            self.assertEqual(set(legacy), {'old', 'new'})
            for side in ('old', 'new'):
                self.assertEqual(set(legacy[side]), {'block', 'forms', 'prerequisites'})
                self.assertEqual({k: detailed[side][k] for k in legacy[side]}, legacy[side])
            result = subprocess.run([sys.executable, str(Path(metrics.__file__)), '--compare-deliverables',
                                     str(old), str(new), '--genre', 'paper', '--profile', 'specialist'],
                                    capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(result.stdout), detailed)

    def test_d040_function_distribution_and_raw_positions(self):
        old = '# 推定結果\r\n推定値は正である。\r\nThe estimate is positive.\r\n'
        new = ('\ufeff# 推定結果\r\nしたがって、仮定が成立する場合、推定値は有意であると考えられる。\r\n'
               'However, if the trend is parallel, the estimated ATT may be positive.\r\n')
        report = self.compare(old, new)
        for key in ('ja:connective', 'ja:condition', 'ja:evaluation', 'ja:inference',
                    'en:connective', 'en:condition', 'en:inference'):
            self.assertGreater(report['delta'][key]['delta'], 0, key)
        loc = report['new']['metrics']['rules']['en:condition']['locations'][0]
        self.assertEqual(new[loc['raw_start']:loc['raw_end']], 'if')
        self.assertEqual(loc['line'], 3)
        self.assertEqual(loc['section'], '推定結果')
        self.assertEqual(report['delta']['en:condition']['added_locations'], [loc])
        self.assertEqual(report['new']['metrics']['languages'], {'ja': 1, 'en': 1})
        self.assertEqual(report['genre'], 'paper')
        self.assertEqual(report['profile'], 'specialist')

    def test_d045_endings_and_intended_policy_advice(self):
        old = '# 推定結果\n処置効果を推定する。\n# 政策含意\n市場参加率が上がる。\n'
        new = '# 推定結果\n標準誤差を報告してください。\n# 政策含意\n最低賃金を引き上げるべきである。\n'
        report = self.compare(old, new)
        m = report['new']['metrics']
        self.assertEqual(m['endings']['ja:request'], 1)
        self.assertEqual(m['endings']['ja:recommendation'], 1)
        self.assertEqual(len(m['stance_mismatches']), 1)
        self.assertEqual(m['stance_mismatches'][0]['ending'], 'request')
        self.assertEqual(m['stance_exclusions'][0]['location']['section'], '政策含意')
        self.assertEqual(self.compare(old, new, 'review_response')['new']['metrics']['stance_mismatches'], [])

    def test_d046_commas_exclude_nonbody_and_thousands(self):
        body = '標本数は1,200,000である。処置効果は、正である。'
        excluded_old = '\n> 収入、価格。\n\n| 推定値 | 標準誤差 |\n|---|---|\n| 2.6 | 0.4 |\n'
        excluded_new = ('\n> 収入、価格、雇用、支出、保険。\n\n| 推定値 | 標準誤差 |\n|---|---|\n| 2,600 | 0.4 |\n'
                        '\n```r\nx <- c(1,2,3,4)\n```\n\n$x=(1,2,3)$\n')
        report = self.compare(body + excluded_old, body + excluded_new)
        observed = report['new']['metrics']
        self.assertEqual(observed['commas'], 1)
        self.assertEqual(observed['exclusions']['thousands_separator']['ranges'], 2)
        self.assertEqual(observed['sentences'], 2)
        for kind in ('quote', 'table', 'equation', 'code'):
            self.assertIn(kind, observed['exclusions']['non_body_blocks'])
        self.assertFalse(any(c['subkind'] == 'comma_increase' for c in report['candidates']))

    def test_d046_threshold_and_affected_sentences(self):
        old = '処置群は所得が増加した。対照群は変化しなかった。標準誤差を報告する。'
        new = '処置群は、所得が、増加した。対照群は，変化しなかった。標準誤差を報告する。'
        report = self.compare(old, new)
        candidate = next(c for c in report['candidates'] if c['subkind'] == 'comma_increase')
        self.assertEqual(candidate['affected'][0]['added'], 2)
        self.assertEqual(report['measures_delta']['commas'], 3)
        self.assertEqual(report['new']['metrics']['comma_rates']['ja'], 1)
        self.assertFalse(any(c['subkind'] == 'comma_increase' for c in self.compare(old, new.replace('，', ''))['candidates']))

    def test_d047_reuses_long_sentence_noun_chain_and_native_style_checks(self):
        old = '価格を推定した。'
        new = ('地域の所得の構成の変化の推移の比較の評価を行う。\n'
               '都道府県別産業別就業者数構成比推計結果統計表を作成した。\n' +
               '処置群の所得分布が変化し対照群の所得分布との違いを比較して政策効果を推定し' * 4 + 'た。')
        result = self.compare(old, new)
        m = result['new']['metrics']
        for rule, checker in (('ja-noun-chain', slop.noun_chains), ('ja-no-chain', slop.no_chains),
                              ('ja-long-sentence', slop.long_sentences)):
            self.assertEqual(m['rules'][rule]['count'], len(checker(new)))
        self.assertGreater(m['rules']['ja-no-chain']['count'], 0)
        self.assertGreater(m['rules']['ja-long-sentence']['count'], 0)
        self.assertGreater(result['measures_delta']['mean_sentence_length'], 0)
        # A registered set of prose, large enough for native_style's denominator.
        manuscript = '\n'.join('著者は効果の推定値を報告する。' for _ in range(20))
        report = self.compare(old, manuscript)
        count = report['new']['metrics']['rules']['ja-author-subject']['count']
        self.assertEqual(count, len([h for h in slop.native_style(manuscript) if h['rule'] == 'ja-author-subject']))
        self.assertGreater(count, 0)

    def test_d048_tone_and_heading_length_distribution(self):
        old = '# 雇用政策の推定についての研究成果\n極めて重要な結果だ！次の政策は何か？\n'
        new = '# 雇用政策\n推定結果である。次の政策を考える。\n'
        report = self.compare(old, new, 'short_talk')
        for key in ('ja:emphasis', 'ja:exclamation', 'ja:question_mark'):
            self.assertEqual(report['delta'][key]['delta'], -1)
        self.assertLess(report['measures_delta']['heading_chars'], 0)
        self.assertTrue(any(c['subkind'] == 'usage_shift' for c in report['candidates']))

    def test_d049_register_switch_unification_and_conversion(self):
        old = '処置効果は正である。所得が増加した。標準誤差を報告する。'
        new = '処置効果は正です。所得が増加しました。標準誤差を報告します。'
        self.assertTrue(any(c['subkind'] == 'register_switch' for c in self.compare(old, new)['candidates']))
        extra = '係数を説明します。政策を議論します。結果を共有します。雇用を検討します。'
        self.assertTrue(any(c['subkind'] == 'register_unification' for c in self.compare(extra + old, extra + new)['candidates']))
        conversion = self.compare(old, new, 'short_talk', intended_conversion=True)
        self.assertFalse(any(c['subkind'].startswith('register_') for c in conversion['candidates']))
        self.assertTrue(conversion['exclusions'])
        en = self.compare('We do not impose that assumption.', "We don't impose that assumption.")
        self.assertEqual(en['delta']['en:register:informal']['delta'], 1)

    def test_d051_contact_only_and_language_specific(self):
        old = '推定結果を共有する。標準誤差を報告する。\nThe estimate is attached. We respond to the referee.\n'
        new = ('推定結果をご確認ください。標準誤差を報告いたします。\n'
               'Please review the estimate. Thank you for your response.\n')
        report = self.compare(old, new, 'review_response')
        changes = [c for c in report['candidates'] if c['subkind'] == 'honorific_change']
        self.assertEqual({c['language'] for c in changes}, {'ja', 'en'})
        for c in changes:
            self.assertGreaterEqual(c['changes']['honorific_rate'], .2)
            self.assertEqual(c['severity'], 'review')
        self.assertFalse(any(c['subkind'] == 'honorific_change' for c in self.compare(old, new)['candidates']))
        polite = self.compare('推定結果を報告する。', '推定結果を報告します。', 'mail')
        c = next(c for c in polite['candidates'] if c['subkind'] == 'honorific_change')
        self.assertEqual(c['changes']['polite_rate'], 1)
        self.assertEqual(c['changes']['honorific_rate'], 0)
        self.assertEqual(c['new']['line'], 1)

    def test_no_changes_and_empty_body(self):
        report = self.compare('# 推定結果\n\n| 係数 | 標準誤差 |\n|---|---|\n', '# 推定結果\n\n| 係数 | 標準誤差 |\n|---|---|\n')
        self.assertEqual(report['new']['metrics']['sentences'], 0)
        self.assertEqual(report['new']['metrics']['comma_rate'], 0)
        self.assertEqual(report['candidates'], [])
        self.assertTrue(all(change['delta'] == 0 for change in report['delta'].values()))


if __name__ == '__main__':
    unittest.main()
