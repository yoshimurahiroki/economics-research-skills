import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import parameters  # noqa: E402

ENTRY = {
    'id': 'housing-supply-us-metro', 'quantity': 'housing supply elasticity', 'value': 1.75, 'unit': 'elasticity',
    'setting': 'US metropolitan areas, 1970-2000', 'design': 'geographic constraints as instruments',
    'citation': 'Saiz (2010), QJE 125(3)', 'page': '1254', 'url': 'https://example.org/saiz2010.pdf',
    'fetched': '2026-12-05', 'quote': 'the population-weighted average elasticity is 1.75', 'tags': ['housing'],
}


class ParameterTest(unittest.TestCase):
    def test_complete_entry_passes_and_is_found(self):
        self.assertEqual(parameters.problems(ENTRY), [])
        self.assertEqual(parameters.find(['housing', 'metro'], [ENTRY]), [ENTRY])
        self.assertEqual(parameters.find(['water'], [ENTRY]), [])

    def test_entry_without_fetched_source_or_quoted_value_is_refused(self):
        self.assertTrue(any('fill url' in p for p in parameters.problems({**ENTRY, 'url': ''})))
        self.assertTrue(any('fetch date' in p for p in parameters.problems({**ENTRY, 'fetched': 'today'})))
        self.assertTrue(any('quote carries the value' in p
                            for p in parameters.problems({**ENTRY, 'value': 2.1})))
        self.assertEqual(parameters.problems({**ENTRY, 'value': [-0.4, -0.1],
                                              'quote': 'estimates range from −0.4 to −0.1'}), [])

    def test_add_refuses_incomplete_entries_and_keeps_the_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = Path(tmp) / 'parameters.json'
            original = parameters.REGISTRY
            parameters.REGISTRY = registry
            try:
                source = Path(tmp) / 'new.json'
                source.write_text(json.dumps([{**ENTRY, 'page': ''}]))
                self.assertEqual(parameters.main(['add', str(source)]), 1)
                self.assertFalse(registry.exists())
                source.write_text(json.dumps([ENTRY]))
                self.assertEqual(parameters.main(['add', str(source)]), 0)
                self.assertEqual([e['id'] for e in parameters.load(registry)], [ENTRY['id']])
            finally:
                parameters.REGISTRY = original


if __name__ == '__main__':
    unittest.main()
