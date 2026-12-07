"""slop_rule.py add writes a rule and its sentences only when every recorded sentence behaves as declared."""
import inspect
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import slop_rule  # noqa: E402

RULE = {'id': 'en-test-key-role', 'language': 'en', 'action': 'flag', 'category': 'vagueness',
        'pattern': r'\bplays a (?:key|crucial) role\b', 'advice': 'Name the effect and its size.'}


class AddRule(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        self.rules, self.cases = tmp / 'rules.json', tmp / 'cases.json'
        shutil.copy(slop_rule.RULES, self.rules)
        self.cases.write_text('{"cases": []}\n')
        self.patches = [mock.patch.object(slop_rule, 'RULES', self.rules), mock.patch.object(slop_rule, 'CASES', self.cases),
                        mock.patch.dict(os.environ, {'ERS_EXEMPLARS': str(tmp / 'absent.sqlite')})]
        for patch in self.patches:
            patch.start()
        self.spec = tmp / 'spec.json'

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        self.tmp.cleanup()

    def add(self, fire, keep, rule=RULE):
        self.spec.write_text(json.dumps({'rule': rule, 'fire': fire, 'pass': keep}))
        return slop_rule.add(self.spec, False)

    def test_rule_and_sentences_are_written_in_canonical_form(self):
        result = self.add(['Credit plays a key role in investment.'], ['Credit raises investment by 3 percent.'])
        self.assertEqual(result['status'], 'added')
        self.assertIn('en-test-key-role', {r['id'] for r in slop_rule.load_rules()['rules']})
        self.assertEqual(len(slop_rule.load_cases()['cases']), 2)
        self.assertEqual(self.rules.read_text(), slop_rule.canonical(slop_rule.load_rules()))

    def test_a_pass_sentence_that_fires_rejects_the_rule_and_writes_nothing(self):
        before = self.rules.read_text()
        result = self.add(['Credit plays a key role in investment.'], ['Trade plays a crucial role here.'])
        self.assertEqual(result['status'], 'rejected')
        self.assertTrue(any('must pass' in e for e in result['errors']))
        self.assertEqual(self.rules.read_text(), before)

    def test_add_has_no_max_native_parameter(self):
        self.assertEqual(list(inspect.signature(slop_rule.add).parameters), ['spec_path', 'dry_run'])

    def test_existing_cases_are_checked_before_add_or_dry_run(self):
        existing = [{'text': 'Credit plays a key role in investment.', 'pass': [RULE['id']]},
                    {'text': 'An estimate.', 'pass': ['unknown-test-rule']}]
        self.cases.write_text(slop_rule.canonical({'cases': existing}))
        self.spec.write_text(json.dumps({'rule': RULE, 'fire': ['Trade plays a crucial role here.'],
                                         'pass': ['Credit raises investment by 3 percent.']}))
        before = self.rules.read_bytes(), self.cases.read_bytes()
        for dry_run in (True, False):
            with self.subTest(dry_run=dry_run):
                args = ['add', str(self.spec)] + (['--dry-run'] if dry_run else [])
                with mock.patch('sys.stdout', new_callable=io.StringIO) as output:
                    code = slop_rule.main(args)
                self.assertEqual(code, 1)
                self.assertEqual((self.rules.read_bytes(), self.cases.read_bytes()), before)
                report = json.loads(output.getvalue())
                self.assertTrue(any('must pass' in e for e in report['errors']))
                self.assertTrue(any('unknown rule' in e for e in report['errors']))

    def test_native_hits_use_language_regex_flags(self):
        path = self.spec.with_suffix('.sqlite')
        with sqlite3.connect(path) as db:
            db.execute('create table sentences (lang text, text text)')
            db.executemany('insert into sentences values (?, ?)', [('en', 'KEY'), ('en', 'Key'),
                                                                   ('ja', 'KEY'), ('ja', 'Key')])
        with mock.patch.dict(os.environ, {'ERS_EXEMPLARS': str(path)}):
            for lang, expected in [('en', (1, ['KEY'])), ('ja', (2, ['KEY', 'Key']))]:
                with self.subTest(lang=lang):
                    self.assertEqual(slop_rule.native_hits({'language': lang, 'pattern': 'key'}, show=5), expected)

    def test_bad_pattern_and_existing_id_are_named(self):
        existing = slop_rule.load_rules()['rules'][0]['id']
        result = self.add(['x'], ['y'], rule={**RULE, 'id': existing, 'pattern': '(?<'})
        self.assertTrue(any('exists' in e for e in result['errors']))
        self.assertTrue(any('compile' in e for e in result['errors']))


if __name__ == '__main__':
    unittest.main()
