"""Method guide checklists carry pages, unique ids and runner names that exist (harness/method_guides.py)."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import method_guides as mg  # noqa: E402

GOOD = {'id': 'author2026-did', 'family': 'did', 'citation': {'authors': 'A. Author', 'year': 2026, 'title': 'A guide'},
        'steps': [{'id': 'S1', 'decision': 'Comparison group', 'criterion': 'Use units not yet treated', 'page': 'p. 512'}],
        'diagnostics': [{'id': 'D1', 'what': 'Pre-period estimates', 'page': 'pdf p. 9'}],
        'inference': [{'id': 'I1', 'rule': 'Cluster at the assignment level', 'page': 'pp. 520–521'}],
        'ers': {'runner_methods': ['staggered_did'], 'option_keys': {'S1': 'options.control_group'}}}


class MethodGuides(unittest.TestCase):
    def test_registry_is_valid(self):
        self.assertEqual(mg.problems(mg.load()), [])

    def test_a_valid_card_passes(self):
        self.assertEqual(mg.problems([GOOD]), [])

    def test_missing_page_unknown_runner_and_repeated_id_are_named(self):
        bad = {**GOOD, 'steps': [{'id': 'S1', 'decision': 'x', 'page': 'somewhere'}, {'id': 'S1', 'decision': 'y', 'page': 'p. 3'}],
               'ers': {'runner_methods': ['no_such_method'], 'option_keys': {'S9': 'options.control_group'}}}
        found = '\n'.join(mg.problems([bad]))
        self.assertIn('S1: page must read', found)
        self.assertIn('S1: id repeats', found)
        self.assertIn('runner method no_such_method is absent', found)
        self.assertIn('option_keys names S9', found)


if __name__ == '__main__':
    unittest.main()
