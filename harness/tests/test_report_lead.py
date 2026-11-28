"""Regression checks for the research lead and the formal report's execution record."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('conduct', ROOT / 'hooks/conduct.py')
conduct = importlib.util.module_from_spec(spec)
spec.loader.exec_module(conduct)


class ReportLead(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / 'results.tsv').write_text('treated\tcomparison\n12\t10\n')
        self.repo = (self.root, 'research', 'abcdef0' + '1' * 33, {})
        self.runs = {}

    def report(self, lang):
        result, findings, work, saved, remaining, decisions = conduct.REPORT[lang]
        lead, detail, row, status, zero = {
            'ja': ('処置後の平均売上は処置群で比較群より2円高くなりました。'
                   '処置群は12円、比較群は10円です。',
                   '比較群の売上10円を基準にすると、処置群の売上は20%高くなります。',
                   '| 集計 | `results.tsv` | 2群の平均を算出 | `results.tsv` |',
                   'research abcdef0、作業ツリー差分 0件', '0件'),
            'en': ('Average sales after treatment were 2 dollars higher in the treated group '
                   'than in the comparison group (12 versus 10 dollars).',
                   'Relative to comparison sales of 10 dollars, treated sales were 20 percent higher.',
                   '| Calculation | `results.tsv` | Two group means | `results.tsv` |',
                   'research abcdef0, working-tree changes: 0', '0 items'),
        }[lang]
        table = '| ' + ' | '.join(conduct.COLUMNS[lang]) + ' |\n|---|---|---|---|\n' + row
        return '\n\n'.join(f'## {name}\n{body}' for name, body in zip(
            (result, findings, work, saved, remaining, decisions),
            (lead, detail, table, status, zero, zero))) + '\n'

    def lint(self, report, **kwargs):
        return conduct.lint_report(report, self.root, repository=self.repo, runs=self.runs, **kwargs)

    def codes(self, report, **kwargs):
        return {p['code'] for p in self.lint(report, **kwargs)}

    def test_research_lead_in_both_languages_and_six_section_gate(self):
        for lang in ('ja', 'en'):
            with self.subTest(lang=lang):
                report = self.report(lang)
                self.assertEqual(self.lint(report), [])
                self.assertEqual([name for name, _ in conduct.sections(report)], conduct.REPORT[lang])
                self.assertIn('SECTIONS', self.codes(report.rsplit('\n## ', 1)[0]))
                self.assertIn('MISSING_PATH', self.codes(report.replace('results.tsv', 'missing.tsv')))
                self.assertIn('SAVED_CHANGES', self.codes(report.replace('0件' if lang == 'ja' else 'changes: 0',
                                                                         '1件' if lang == 'ja' else 'changes: 1', 1)))

    def test_execution_count_as_result(self):
        report = self.report('en')
        old = dict(conduct.sections(report))['Result']
        report = report.replace(old, 'Both files contain the requested group means: 2 of 2 files.')
        self.assertEqual(self.lint(report), [])

    def test_authorized_handover_count_stays_in_remaining(self):
        report = self.report('ja').replace('## 残り\n0件', '## 残り\n1件\n- lead（引継ぎ）：コミットを担当します。')
        brief = '\n\n'.join('## ' + name + '\n' + {
            '確定事項': 'コミットは lead が担当する。', '担当範囲': '- `results.tsv`',
        }.get(name, '本文') for name in conduct.BRIEF['ja'])
        state = {'original_prompt': brief}
        self.assertEqual(self.lint(report, state=state), [])
        registered = brief.replace('コミットは lead が担当する。',
                                   'コミット，`registry/resources.json` の更新は lead が `harness/register_changes.py` で行う。')
        self.assertEqual(self.lint(report, state={'original_prompt': registered}), [])
        self.assertIn('REMAINING_RESULT', self.codes(report))
        unfinished = report.replace('1件\n- lead', '2件\n- 集計表を作成します。\n- lead')
        self.assertIn('REMAINING_RESULT', self.codes(unfinished, state=state))
        self.assertIn('REMAINING_ITEMS', self.codes(report.replace('1件\n- lead', '2件\n- lead'), state=state))

    def test_saved_snapshot_keeps_the_dirty_count_and_checks_current_changes(self):
        paths = {'existing.txt': [['?'], 'old']}
        self.repo = (*self.repo[:3], paths)
        report = self.report('en').replace('changes: 0', 'changes: 1')
        state = {'snapshot': {'head': self.repo[2], 'paths': paths.copy()}}
        self.assertEqual(self.lint(report, state=state), [])
        self.assertIn('SAVED_CHANGES', self.codes(report.replace('changes: 1', 'changes: 0'), state=state))
        self.assertIn('UNCOMMITTED', self.codes(report))
        self.repo = (*self.repo[:3], {'existing.txt': [['?'], 'new']})
        self.assertIn('UNCOMMITTED', self.codes(report, state=state))

    def test_conversation_uses_answer_from_valid_saved_report(self):
        report = self.report('en')
        path = self.root / 'report.md'
        path.write_text(report)
        state = {'original_prompt': 'Write a work report to `report.md` using runtime/REPORT.md form.',
                 'snapshot': {'head': self.repo[2], 'paths': {}}}
        reply = dict(conduct.sections(report))['Result'] + '\n\n`report.md`'
        with patch.object(conduct, 'repository_state', return_value=self.repo), \
                patch.object(conduct, 'receipts', return_value={}), \
                patch.object(conduct, 'scope_read', return_value={}):
            result = conduct.stop(reply, self.root, state)
        self.assertEqual(state.get('validated_report_path'), str(path))
        self.assertNotEqual(result.get('decision'), 'block', result)
        self.assertFalse(conduct.report_shaped(reply))


if __name__ == '__main__':
    unittest.main(verbosity=2)
