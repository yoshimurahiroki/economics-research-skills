"""Regression tests for the F1 count and unused-argument findings."""
import ast
from contextlib import redirect_stdout
import inspect
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import slop


class SlopCountOnceTest(unittest.TestCase):
    SOURCE = 'It is important to note that the result is robust.\nただし、推定値は変わる。\n'
    SUMMARY = '{"total": 6, "block": 6, "by_rule": {"G1-en-caveat_notice-forms": 1, "G1-en-ornamentation-forms": 1, "G1-en-propositional_inclusion-forms": 1, "G1-ja-caveat_notice-forms": 1, "G1-ja-reservation-forms": 1, "en-important-to-note": 1}, "review": 0, "review_by_rule": {}}\n'
    HITS = (
        '<stdin>:1: en-important-to-note: It is important to note\n'
        '<stdin>:1: G1-en-propositional_inclusion-forms: note that\n'
        '<stdin>:1: G1-en-ornamentation-forms: important\n'
        '<stdin>:2: G1-ja-reservation-forms: ただし\n'
        '<stdin>:1: G1-en-caveat_notice-forms: note that\n'
        '<stdin>:2: G1-ja-caveat_notice-forms: ただし\n'
    )

    def test_count_once(self):
        for options in ([], ['--hits'], ['--advice']):
            with self.subTest(options=options), patch('sys.stdin', io.StringIO(self.SOURCE)), \
                    patch.object(slop, 'semantic_matches', wraps=slop.semantic_matches) as scan, \
                    patch.object(slop, 'file_text', wraps=slop.file_text) as read, \
                    redirect_stdout(io.StringIO()):
                slop.main(['count', *options, '-'])
                self.assertEqual(scan.call_count, 1)
                self.assertEqual(read.call_count, 1)

    def test_count_output(self):
        for options, expected in (([], self.SUMMARY), (['--hits'], self.HITS + self.SUMMARY)):
            with self.subTest(options=options), patch('sys.stdin', io.StringIO(self.SOURCE)), \
                    redirect_stdout(io.StringIO()) as output:
                slop.main(['count', *options, '-'])
                self.assertEqual(output.getvalue(), expected)

    def test_polite_end(self):
        tree = ast.parse(Path(slop.__file__).read_text())
        assignments = [node for node in ast.walk(tree) if isinstance(node, ast.Assign)
                       and any(isinstance(t, ast.Name) and t.id == 'POLITE_END' for t in node.targets)]
        self.assertEqual(len(assignments), 1)
        self.assertEqual(slop.POLITE_END.pattern, r'(?:です|ます|でした|ました|ません|でしょう)$')
        for ending in ('です', 'ます', 'でした', 'ました', 'ません', 'でしょう'):
            self.assertTrue(slop.POLITE_END.search('結果' + ending))
        for ending in ('である', 'ましょう', 'ませんでしたか'):
            self.assertFalse(slop.POLITE_END.search('結果' + ending))

    def test_native_metrics_removed(self):
        for function in (slop.ja_rhythm, slop.delivery_rhythm):
            self.assertNotIn('native_metrics', inspect.signature(function).parameters)

    def test_inspect_removed(self):
        self.assertNotIn('inspect', inspect.signature(slop.prose_exemptions).parameters)
