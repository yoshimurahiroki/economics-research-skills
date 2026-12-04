"""Vocabulary and verbs a reader of Japanese or English economics finds unnatural (W3 audit, 2026-12-04; each rule fires on at most 17 of 641,976 native exemplar sentences)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'harness'))
import slop

NEW = {'ja-ai-vocabulary-seihon', 'ja-no-split-compound', 'ja-vague-run-verb', 'en-vague-move-outcome',
       'en-one-thing-that', 'en-numeral-teaser', 'en-section-signpost', 'en-text-meta'}
FIRE = [
    "原稿の正本は draft-v21 である。",
    "参考文献の正本を S37 の bib に置いた。",
    "推定の正本として表5を使う。",
    "各件に回帰のテストを足した。",
    "処理は正常の終了で止まった。",
    "完全なケースの標本で推定した。",
    "変更のたびにテストを回した。",
    "新しい分析は票を足して委任の系列に流す。",
    "推定のコードを回して表を作った。",
    "The ruling moved prescribing in the treated circuits.",
    "The decision moves outcomes in court.",
    "The one thing that changes is the mens rea standard.",
    "Two magnitudes govern that number.",
    "Two families of thresholds enter.",
    "Two further conditions complete the design.",
    "Section 7 turns to the physicians themselves.",
    "The text leads with the restriction that matches the pre-ruling path.",
    "We lead with the relative-magnitude restriction."
]
PASS = [
    "判決の正本を裁判所から取り寄せた。",
    "回帰テストを足した。",
    "資金を設備投資に回した。",
    "家計は所得の一部を貯蓄に回す。",
    "完全な標本で推定した。",
    "処理は正常に終了した。",
    "川の水を農地に流す権利が争点になった。",
    "実績は推定を上回る。",
    "得票を上回る。",
    "検査を2回した。",
    "時系列に沿って資金が流れる。",
    "分析を3回した。",
    "推定を下回った。",
    "票が他党に流れた。",
    "The ruling moved prescribing toward lower doses.",
    "Prescribing moved down by 3.1 percent.",
    "Workers move to cities with higher wages.",
    "Firms move production abroad when tariffs rise.",
    "Dropping these controls can move the estimates in magnitude and sign.",
    "Their post-move behavior is unobserved.",
    "Two of the four estimates fall within 1 percent of each other.",
    "Two features of the ruling matter for physicians who prescribe at high doses because their exposure is largest.",
    "Section 9 estimates a 3 percent decline among high-volume prescribers.",
    "Section 2 describes the law, and Section 3 the model.",
    "The paper studies how courts change medical decisions.",
    "Two papers estimate this elasticity.",
    "Section 6 studies the long-run legacy of the diaspora on racial inequity.",
    "We begin with descriptive evidence of the differential impact of the new zoning code."
]


def ids(text):
    return {rule['id'] for rule, _ in slop.prose_matches(text, slop.delivery_policy(), 'flag')}


class NaturalVocabulary(unittest.TestCase):
    def test_must_fire(self):
        for text in FIRE:
            with self.subTest(text=text):
                self.assertTrue(ids(text) & NEW)

    def test_must_pass(self):
        for text in PASS:
            with self.subTest(text=text):
                self.assertFalse(ids(text) & NEW)

    def test_each_rule_flags_with_advice(self):
        rules = {rule['id']: rule for rule in slop.dictionary()['rules']}
        for rule_id in NEW:
            self.assertEqual(rules[rule_id]['action'], 'flag')
            self.assertTrue(rules[rule_id]['advice'])


if __name__ == '__main__':
    unittest.main()
