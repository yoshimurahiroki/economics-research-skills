"""Body prose never states zero containment, p-values, significance or tests; exhibits keep them."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'harness'))
import slop

INFERENCE = {'ja-inference-talk', 'en-inference-talk', 'G1-ja-significance-forms', 'G1-en-significance-forms',
             'G1-ja-significance-test-level', 'G1-en-significance-test-level',
             'ja-reading-inference-phrasing', 'en-reading-inference-phrasing'}
SIGNIFICANCE = INFERENCE - {'ja-inference-talk', 'en-inference-talk'}

FIRE_EN = [
    'Both simultaneous bands contain zero.',
    'The 95 percent interval excludes zero.',
    'Every band lies above zero in 2018.',
    'The robust set first contains zero at M = 0.05.',
    'The confidence interval includes zero.',
    'The interval does not include 0.',
    'The estimate is statistically significant at the 5 percent level.',
    'The coefficient is not significant.',
    'The p-value is 0.03.',
    'A randomization p-value of 1/3.',
    'The estimate is significant (p < 0.05).',
    'We reject the null hypothesis of no effect.',
    'The effect is indistinguishable from zero.',
    'The estimate is insignificant.',
    'The upper limit lies below zero.',
    'The estimate is significantly different from zero.',
    'The interval straddles zero.',
    'The interval spans zero.',
    'The estimate is precisely estimated zero.',
    'Zero lies inside the confidence interval.',
    'The Wald test gives a joint test of the pretrend coefficients.',
    'The estimate is smaller than its standard error.',
]
FIRE_JA = [
    '両方の同時信頼帯が0を含む。',
    '95%信頼区間は0を含まない。',
    '信頼区間に0が入る。',
    '信頼集合から0が外れる。',
    '信頼区間が0をまたぐ。',
    '区間がゼロをまたぐ。',
    '推定値は5%水準で有意である。',
    '係数は統計的に有意でない。',
    'p値は0.03である。',
    'p<0.05で有意である。',
    '帰無仮説を棄却する。',
    '区間の上限は0を下回る。',
    '信頼帯は0より上にある。',
    '推定値はゼロと区別できない。',
    '効果は有意に正である。',
    '区間は0を挟む。',
    '頑健な集合は M=0.05 で初めて0を含む。',
    'Wald検定で係数が等しいという仮説を検定する。',
    '推定値は標準誤差より小さい。',
]
PASS_EN = [
    'The estimate is 0.53 points, with a 95 percent interval of [0.16, 2.51].',
    'The robust set at M = 1 is [-3.33, 3.35] points.',
    'The share rose by 0.53 points after the ruling.',
    'The welfare significance of the transfer is 12 percent of income.',
    'Economic significance follows from a 4 percent change in wages.',
    'The board sets the status to completed at zero and running above zero.',
    'The model includes zero-income households and 0.5 percent of firms.',
]
PASS_JA = [
    '推定値は0.53ポイント、95%信頼区間は[0.16, 2.51]である。',
    '判決後に割合は0.53ポイント上がった。',
    '有意義な政策変更である。',
    '時間帯別の売上は0.5ポイント上がった。',
]
EXHIBIT_LINES = [
    'The interval contains zero and p < 0.05.',
    'The band contains zero; p < 0.05.',
    '区間は0を含み，p<0.05である。',
]


def ids(text):
    return {rule['id'] for rule, _ in slop.prose_matches(text, slop.delivery_policy(), 'flag')}


def markdown(body):
    return f'# Results\n\n{body}\n'


def tex(body):
    return f'\\section{{Results}}\n\n{body}\n'


class InferenceTalk(unittest.TestCase):

    def test_must_fire_in_markdown_and_tex(self):
        for text in FIRE_EN + FIRE_JA:
            for wrap in (markdown, tex):
                with self.subTest(text=text, wrap=wrap.__name__):
                    hit = ids(wrap(text)) & INFERENCE
                    self.assertTrue(hit, text)

    def test_significance_cases_hit_the_dedicated_rules(self):
        talk = {'en': 'en-inference-talk', 'ja': 'ja-inference-talk'}
        for language, cases in (('en', FIRE_EN), ('ja', FIRE_JA)):
            for text in cases:
                with self.subTest(text=text):
                    self.assertIn(talk[language], ids(markdown(text)))

    def test_must_pass(self):
        for text in PASS_EN + PASS_JA:
            for wrap in (markdown, tex):
                with self.subTest(text=text, wrap=wrap.__name__):
                    self.assertFalse(ids(wrap(text)) & INFERENCE, text)

    def test_block_actions_and_advice(self):
        rules = {rule['id']: rule for rule in slop.dictionary()['rules']}
        delivery = {rule['id']: rule for rule in slop.delivery_policy()['rules']}
        advice = {'ja': '推定値と大きさを本文に書き，区間の値は図表に置く．0との位置関係・p値・有意性は本文に書かない',
                  'en': 'State the estimate and its magnitude in the text; put interval values in the exhibit. '
                        'Leave zero containment, p-values and significance out of the text.'}
        for rid in sorted(INFERENCE):
            with self.subTest(rule=rid):
                rule = rules[rid]
                self.assertEqual(rule['action'], 'flag')
                self.assertNotIn(rule.get('delivery_action', 'flag'), ('review', 'replace', 'delete'))
                self.assertEqual(delivery[rid]['action'], 'flag')
                self.assertEqual(rule['advice'], advice[rule['language']])
        for rid in ('ja-inference-talk', 'en-inference-talk'):
            self.assertTrue(rules[rid]['exhibit_exempt'])
            self.assertNotIn('delivery_only', rules[rid])
            self.assertNotIn('delivery_action', rules[rid])

    def test_markdown_exhibits_are_exempt(self):
        for line in EXHIBIT_LINES:
            source = ('# Results\n\nThe estimate is 0.53 points.\n\n'
                      f'| Term | Estimate | Note |\n|---|---|---|\n| Effect | 0.53 | {line} |\n\n'
                      f'Table 1: {line}\n\n'
                      f'Notes: {line}\n\n'
                      f'![Figure 1. {line}](figure.png)\n\n'
                      f'Figure 1: {line}\n\n'
                      f'Source: {line}\n\n'
                      f'注：{line}\n\n'
                      f'表1：{line}\n\n'
                      f'Term | Note\n--- | ---\na | {line}\n\n'
                      f': {line} {{#tbl-notes}}\n')
            with self.subTest(line=line):
                self.assertFalse(ids(source) & {'en-inference-talk', 'ja-inference-talk'}, line)

    def test_tex_exhibits_are_exempt(self):
        for line in EXHIBIT_LINES:
            source = ('\\section{Results}\nThe estimate is 0.53 points.\n\n'
                      '\\begin{table}\n'
                      f'\\caption{{{line}}}\n'
                      '\\begin{tabular}{ll}\n'
                      f'a & {line} \\\\\n'
                      '\\end{tabular}\n'
                      f'\\floatfoot{{Notes: {line}}}\n'
                      '\\begin{tablenotes}\n'
                      f'\\item {line}\n'
                      '\\end{tablenotes}\n'
                      '\\end{table}\n'
                      f'Notes: {line}\n\n'
                      '\\begin{figure}\n\\includegraphics{a.png}\n'
                      f'\\caption{{{line}}}\n\\end{{figure}}\n'
                      f'Source: {line}\n\n'
                      f'\\captionof{{table}}{{{line}}}\n')
            with self.subTest(line=line):
                self.assertFalse(ids(source) & {'en-inference-talk', 'ja-inference-talk'}, line)

    def test_body_prose_next_to_exhibits_still_fires(self):
        table = '| Term | p |\n|---|---|\n| Effect | p < 0.05 |\n\n'
        for body, rid in (('The interval contains zero.', 'en-inference-talk'),
                          ('区間は0を含む。', 'ja-inference-talk'),
                          ('Table 2 shows that the band contains zero.', 'en-inference-talk')):
            with self.subTest(body=body):
                self.assertIn(rid, ids(f'# Results\n\n{table}Notes: Standard errors in parentheses.\n\n{body}\n'))
                self.assertIn(rid, ids(f'# Results\n\n{body}\n\n{table}'))
        # A notes-style paragraph that does not follow an exhibit is body text.
        self.assertIn('en-inference-talk', ids('# Results\n\nThe sample is large.\n\nNotes: the band contains zero.\n'))
        self.assertIn('en-inference-talk',
                      ids('\\section{Results}\n\\begin{table}\n\\caption{Estimates.}\n\\end{table}\n\n'
                          'Later body text: the band contains zero.\n'))

    def test_exhibit_exemption_is_limited_to_the_inference_talk_rules(self):
        exempt = [rule['id'] for rule in slop.dictionary()['rules'] if rule.get('exhibit_exempt')]
        self.assertEqual(sorted(exempt), ['en-inference-talk', 'ja-inference-talk'])
        self.assertIn('G1-en-significance-forms', ids('| a | b |\n|---|---|\n| x | significant |\n'))

    def test_cases_file_matches_when_present(self):
        cases = Path(__file__).resolve().parents[4] / 'ers-improve/w5/cases.json'
        if not cases.is_file():
            self.skipTest('measurement cases are outside this checkout')
        data = json.loads(cases.read_text(encoding='utf-8'))
        for key in ('fire_en', 'fire_ja'):
            for text in data[key]:
                with self.subTest(text=text):
                    self.assertTrue(ids(markdown(text)) & INFERENCE, text)
        for key in ('pass_en', 'pass_ja'):
            for text in data[key]:
                with self.subTest(text=text):
                    self.assertFalse(ids(markdown(text)) & INFERENCE, text)


if __name__ == '__main__':
    unittest.main()
