"""Prose rules keep their recorded must-fire and must-pass sentences, and the rules file stays canonical
(harness/slop_rule.py; sentences in fixtures/rule_cases.json)."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import slop_rule  # noqa: E402


class RuleCases(unittest.TestCase):
    def test_recorded_sentences_and_canonical_file(self):
        self.assertEqual(slop_rule.check(), [])

    def test_recorded_flag_rules_carry_advice(self):
        rules = {rule['id']: rule for rule in slop_rule.load_rules()['rules']}
        ids = {rid for case in slop_rule.load_cases()['cases'] for rid in case.get('fire', [])}
        self.assertEqual([rid for rid in sorted(ids) if rules[rid]['action'] == 'flag' and not rules[rid].get('advice')], [])


if __name__ == '__main__':
    unittest.main()
