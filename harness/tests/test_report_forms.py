"""Constructed report, handoff and outlet regressions for N1."""
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'harness'))
import outlet

spec = importlib.util.spec_from_file_location('ers_conduct', ROOT / 'hooks/conduct.py')
conduct = importlib.util.module_from_spec(spec)
spec.loader.exec_module(conduct)


def runtime(name):
    return (ROOT / 'runtime' / name).read_text(encoding='utf-8')


def example(name):
    return re.search(r'```markdown\n(.*?)\n```', runtime(name), re.S)[1]


def codes(problems):
    return {p['code'] for p in problems}


class ReportForms(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        target = self.root / 'harness/check_research_smoke.py'
        target.parent.mkdir()
        target.touch()
        (self.root / 'results.md').write_text('Projected revenue: 12; cost: 10.\n')
        self.repo = (self.root, 'round4', '3dd81fb' + '0' * 33, {})
        # These cases cover the lead and form in both languages; test_conduct covers REPORT_LANGUAGE.
        language = patch.dict('os.environ', {'ERS_REPORT_LANGUAGE': 'en'})
        language.start()
        self.addCleanup(language.stop)
        self.runs = {'5f0c2a91': {'start': 1, 'command': 'make check',
                                  'exit': 0, 'cwd': str(self.root)}}

    def lint(self, body):
        return conduct.lint_report(body, self.root, repository=self.repo, runs=self.runs)

    def test_routine_example_matches_form(self):
        body = example('REPORT.md')
        names = [name for name, _ in conduct.sections(body)]
        self.assertEqual(names, [name for name in conduct.REPORT['ja'] if name in names])
        self.assertEqual(self.lint(body), [])
        self.assertIn('RUN_EXIT', codes(conduct.lint_report(
            body, self.root, repository=self.repo,
            runs={'5f0c2a91': dict(self.runs['5f0c2a91'], exit=1)})))

    def test_research_report_and_conversation_are_distinct(self):
        # Fixed facts: revenue 12, cost 10. The decision changes at a net gain of 0.
        answer = 'Expand service at current prices. Revenue of 12 exceeds cost of 10 by 2 per period.'
        findings = ('The expansion earns 2 per period. Revenue of 10 is the break-even point; '
                    'a lower estimate would favor retaining current capacity.')
        report = f"""## Result
{answer}

## Findings
{findings}

## Work
| Operation | Target | Result | Evidence |
|---|---|---|---|
| Calculation | `results.md` | Net gain of 2 | `results.md` |

## Saved
round4 3dd81fb, working-tree changes: 0

## Remaining
0 items

## Decisions
0 items
"""
        self.assertTrue(conduct.report_shaped(report))
        self.assertFalse(conduct.report_shaped(answer))
        self.assertEqual(self.lint(report), [])
        counted = report.replace('## Findings\n', '## Findings\n1 items\n- ')
        self.assertEqual(self.lint(counted), [])
        explored = counted.replace('- The expansion', '- R1 (hypothesis supported): The expansion')
        self.assertEqual(self.lint(explored), [])
        self.assertIn('MISSING_PATH', codes(self.lint(report.replace('results.md', 'absent.md'))))

    def test_handoff_example_and_exploratory_contract(self):
        brief = example('HANDOFF.md')
        self.assertEqual([name for name, _ in conduct.sections(brief)], conduct.BRIEF['ja'])
        self.assertEqual(conduct.lint_brief(brief), [])
        # The decision turns on revenue relative to a known cost, not the number of models run.
        exploratory = """## Goal
> Analyse the service expansion and recommend a capacity choice.

Source: user (2026-11-20)

Estimate the additional revenue and compare it with the cost.

## Mode
Exploratory: compare revenue with the expansion cost.

## Issues and hypotheses
Question: What additional revenue will service expansion yield?
Decision: Expansion requires additional revenue above 10 per period.

## Settled
- 2026-11-20 user: Expansion cost is 10 per period.

## Inputs
- `data/demand.csv` (quantities and prices)

## Scope
- `work/expansion.md`

## Operation
1. Estimate revenue at the proposed capacity.
2. Compare revenue with the cost and recommend the capacity.

## Done when
- `python3 harness/research_task.py explore work/expansion.md` exits 0.

## Return
`work/expansion-report.md`, in the form of `runtime/REPORT.md`.
Return the recommended capacity and the revenue estimate.
"""
        self.assertEqual(conduct.lint_brief(exploratory), [])

    def test_report_and_handoff_link_the_outlet_sheet(self):
        for body in map(runtime, ('REPORT.md', 'HANDOFF.md')):
            self.assertIn('[OUTLET](OUTLET.md)', body)


class OutletForms(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.sheet = outlet.create(self.root, 'test', 'work_report', '報告')

    def fill(self, entries):
        self.sheet.write_text('# 要注意点一覧\n\n成果物: 報告\n' + ''.join(
            '\n## ' + category + '\n\n' + '\n'.join(entries.get(category, [outlet.EMPTY])) + '\n'
            for category in outlet.CATEGORIES), encoding='utf-8')

    def test_caveat_sections_hold_content_and_checks_may_reference_body(self):
        self.fill({'置いた仮定': ['- 推定結果: 本文参照']})
        hits = outlet.cross_check(self.sheet, '## 推定結果\n\n推定値は+0.1%です。')
        self.assertEqual(codes(hits), {'OUTLET_CAVEAT_IN_BODY'})
        self.assertIn('本文から削除', hits[0]['instruction'])
        self.fill({'確認した事項': ['- 推定結果: 本文参照'],
                   '頑健性の確認': ['- 図1: 本文参照']})
        body = ('## 推定結果\n\n推定値は+0.1%です。\n'
                '![図1: 推定区間](result.png)')
        self.assertIsNone(outlet.check(self.sheet))
        self.assertEqual(outlet.cross_check(self.sheet, body), [])
        self.assertEqual(outlet.cross_check(self.sheet, '研究報告を保存しました。',
                                            reference_bodies=[body]), [])
        missing = outlet.cross_check(self.sheet, '図1を参照する。')
        self.assertEqual({h['reference'] for h in missing}, {'推定結果', '図1'})
        self.assertEqual(codes(missing), {'OUTLET_REFERENCE_MISSING'})

    def test_reference_to_label_and_hidden_heading(self):
        self.fill({'確認した事項': ['- fig:estimate: 本文参照']})
        body = r'\caption{推定区間}\label{fig:estimate}'
        self.assertEqual(outlet.cross_check(self.sheet, body), [])
        self.fill({'確認した事項': ['- 推定結果: 本文参照']})
        for body in ('<!--\n## 推定結果\n-->', '```markdown\n## 推定結果\n```'):
            with self.subTest(body=body):
                self.assertEqual(codes(outlet.cross_check(self.sheet, body)), {'OUTLET_REFERENCE_MISSING'})

    def test_supplementary_repetition_in_prose_table_and_caption(self):
        detail = '並べ替え順を変えて同じ集計値を得た。'
        self.fill({'確認した事項': ['- 第3節: ' + detail]})
        for body in (detail, f'| 実施 | {detail} |', f'![{detail}](check.png)'):
            with self.subTest(body=body):
                hits = outlet.cross_check(self.sheet, body)
                self.assertIn('OUTLET_DUPLICATE', codes(hits))
                self.assertIn('本文からこの文を削除', hits[0]['instruction'])

    def test_cue_and_shared_topic_are_not_sufficient(self):
        self.fill({'確認した事項': ['- 第2節: 給付申請の記録を確認した。']})
        body = '確認後に給付の縮小を議会で審議する。'
        self.assertEqual(outlet.cross_check(self.sheet, body), [])
        # Lexical resemblance across distinct quantitative claims does not imply duplication.
        self.fill({'頑健性の確認': ['- 第2節: 企業の売上の前年比は+3%だった。']})
        for body in ('企業の売上の前年比は−3%だった。', '家計の売上の前年比は+3%だった。'):
            with self.subTest(body=body):
                self.assertEqual(outlet.cross_check(self.sheet, body), [])
                self.assertIn('OUTLET_DUPLICATE_REVIEW', codes(outlet.duplicate_candidates(self.sheet, body)))

    def test_six_sections_and_disposal_preserve_counts(self):
        self.assertEqual(outlet.check(self.sheet)['missing_sections'], list(outlet.CATEGORIES))
        self.fill({'置いた仮定': ['- 第2節: 処置前の平行トレンドを仮定した。'],
                   '確認した事項': ['- 第3節: 原票と集計表の件数が一致した。']})
        self.assertIsNone(outlet.check(self.sheet))
        expected = dict.fromkeys(outlet.CATEGORIES, 0)
        expected.update({'置いた仮定': 1, '確認した事項': 1})
        with patch.dict(os.environ, {'ERS_OUTLET': ''}):
            self.assertEqual(outlet.dispose(self.root, 'test', turn=1), expected)
        self.assertFalse(self.sheet.exists())
        record = json.loads((self.root / outlet.STORE).read_text())
        self.assertEqual(record['test']['1'], expected)

    def test_stray_copy_next_to_deliverable(self):
        deliverable = self.root / 'work/answer.md'
        deliverable.parent.mkdir(parents=True)
        deliverable.write_text('価格は10円です。', encoding='utf-8')
        self.assertEqual(outlet.stray_lists({deliverable}), [])
        stray = deliverable.parent / '要注意点一覧.md'
        stray.write_text('# 要注意点一覧\n', encoding='utf-8')
        self.assertEqual(outlet.stray_lists({deliverable}), [stray.resolve()])
        self.assertEqual(outlet.stray_lists({self.sheet}), [])

    def test_keep_retains_list_and_counts(self):
        self.fill({'置いた仮定': ['- 第2節: 処置前の平行トレンドを仮定した。']})
        with patch.dict(os.environ, {'ERS_OUTLET': 'keep'}):
            saved = outlet.dispose(self.root, 'test', turn=2)
        self.assertTrue(self.sheet.is_file())
        self.assertEqual(saved['置いた仮定'], 1)
        self.assertEqual(json.loads((self.root / outlet.STORE).read_text())['test']['2'], saved)

    def test_client_applicability(self):
        configuration = outlet.settings()
        self.assertIn('work_report', outlet.enabled_names(configuration, 'codex'))
        self.assertNotIn('work_report', outlet.enabled_names(configuration, 'claude'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
