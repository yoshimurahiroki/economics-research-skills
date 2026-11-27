"""G6: constructed empirical research examples for conversation checks."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'harness'))
import slop


def rules(text):
    return {hit['rule'] for hit in slop.prose_problems(text)}


class ConversationProse(unittest.TestCase):
    def test_writing_form(self):
        writing = (ROOT / 'runtime/WRITING.md').read_text()
        form = writing.split('## 4. Form', 1)[1].split('## 5. Finish', 1)[0]
        self.assertIn('Give the answer in one line, then give the evidence with the decisive procedure and actual quantities, then state the next action', form)
        self.assertIn('scientific conditions and measured precision sit inside the evidence they qualify', form)

    def test_caveat_phrases(self):
        rule = 'ja-conversation-caveat'
        for bad in ('## 言えないこと',
                    '## **留保・限界**',
                    'この分解から言えないことがある。',
                    'この分解からは処方の因果効果を言えない。',
                    'ただし、平均の変化は因果効果ではない。'):
            with self.subTest(bad=bad):
                self.assertIn(rule, rules(bad))
        for good in ('処置群の平均調剤日数は0.2日増えた。',
                     '差の差法では処置前の平行トレンドを識別条件とする。',
                     '各群の調剤日数を年別に集計する。'):
            with self.subTest(good=good):
                self.assertNotIn(rule, rules(good))
        self.assertIn('en-conversation-caveat', rules('What we cannot conclude'))
        self.assertNotIn('en-conversation-caveat', rules('Estimate the change in dispensing days.'))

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
                self.assertIn(rule, rules(f'基準は{quoted}であり、処置群だけを集計する。'))
        self.assertIn(rule, rules(f'基準は{criterion}である。'))
        self.assertNotIn('G1-en-limitation-forms', rules('The criterion is “whether only objective deviation sufficed.”'))
        self.assertIn('G1-en-limitation-forms', rules('The criterion is “whether only objective deviation sufficed”; use only the treated group.'))


if __name__ == '__main__':
    unittest.main()
