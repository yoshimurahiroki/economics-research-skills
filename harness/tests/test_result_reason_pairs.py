"""Result explanations share their result's argument unit in short publications."""

import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('ers_check', ROOT / 'hooks/check.py')
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

RESULTS = [
    {'result_id': 'R-01', 'label': 'Completed trips per weekend', 'quantity': '+800', 'unit': 'trips'},
    {'result_id': 'R-02', 'label': 'Operating cost per completed trip', 'quantity': '−5', 'unit': 'percent'},
]
REASONS = [
    'Extra peak departures serve riders who would otherwise miss a full bus.',
    'Completed trips grow faster than operating costs.',
]
BRIEF = {
    'decision': 'Fund weekend service on the busiest route.',
    'results': RESULTS,
    'reason': 'The added departures carry more riders at lower cost per trip than the current timetable.',
    'implementation': 'Add buses at peak times.\n\nReconcile trip counts with the operating ledger.',
}
REFEREE = {
    'finding': 'The pooled gain masks a decline on peak routes targeted for expansion.',
    'evidence': 'Table 3 shows that off-peak routes account for the entire pooled gain.',
    'results': [
        {'label': 'Pooled effect on ridership', 'quantity': '+3', 'unit': 'percent'},
        {'label': 'Effect on peak-route ridership', 'quantity': '−4', 'unit': 'percent'},
    ],
    'decision': 'Major revision. Center the paper on the peak-route decline.',
    'implication': 'Free fares cut peak ridership by four trips per 100 trips at the current fare.',
}
REFEREE_REASONS = [
    'Off-peak gains outweigh the losses on peak routes.',
    'Using the pooled estimate for the proposed expansion reverses the sign of the expected effect.',
]
REFEREE_EVIDENCE = 'Table 3 reports both estimates for the trial.'


def paired(rows, reasons):
    return [{**row, 'reason': reason} for row, reason in zip(rows, reasons)]


class ResultReasonPairs(unittest.TestCase):
    def test_two_page_brief_preserves_shared_reason_and_pairs_distinct_reasons(self):
        legacy = (
            '## Page 1 | Decision\n\n'
            'Fund weekend service on the busiest route.\n\n'
            '- Completed trips per weekend — +800 trips\n'
            '- Operating cost per completed trip — −5 percent\n\n'
            'The added departures carry more riders at lower cost per trip than the current timetable.\n\n'
            '---\n\n## Page 2 | Implementation\n\n'
            'Add buses at peak times.\n\nReconcile trip counts with the operating ledger.'
        )
        self.assertEqual(check.brief_body(BRIEF), legacy)
        draft = {**BRIEF, 'results': paired(RESULTS, REASONS)}
        del draft['reason']
        self.assertEqual(check.brief_body(draft), (
            '## Page 1 | Decision\n\nFund weekend service on the busiest route.\n\n'
            '- Completed trips per weekend — +800 trips  \n'
            f'  {REASONS[0]}\n'
            '- Operating cost per completed trip — −5 percent  \n'
            f'  {REASONS[1]}\n\n'
            '---\n\n## Page 2 | Implementation\n\n'
            'Add buses at peak times.\n\nReconcile trip counts with the operating ledger.'
        ))
        mixed = {**BRIEF, 'results': [draft['results'][0], RESULTS[1]]}
        self.assertIn(f'{REASONS[0]}\n- Operating cost', check.brief_body(mixed))
        with self.assertRaisesRegex(ValueError, 'reason'):
            check.brief_body({key: value for key, value in mixed.items() if key != 'reason'})

    def test_referee_and_labeled_pairs_keep_their_context(self):
        draft = {**REFEREE, 'evidence': REFEREE_EVIDENCE,
                 'results': paired(REFEREE['results'], REFEREE_REASONS)}
        body = check.referee_body(draft)
        self.assertEqual(body, (
            f"{REFEREE['finding']} {REFEREE_EVIDENCE}\n\n"
            f'Pooled effect on ridership — +3 percent  \n{REFEREE_REASONS[0]}\n\n'
            f'Effect on peak-route ridership — −4 percent  \n{REFEREE_REASONS[1]}\n\n'
            f"Editorial decision — {REFEREE['decision']}\n\n{REFEREE['implication']}"
        ))
        rows = [
            {'label': '処置群の利用率', 'quantity': '+3', 'unit': 'ポイント',
             'comparison': {'from': '処置群', 'to': '比較群', 'from_quantity': '13', 'to_quantity': '10'},
             'sample': '対象地区', 'period': '2025年', 'precision': '標準誤差1ポイント',
             'reason': '利用時間の延長で利用できる住民が増えた。'},
            {'label': '待ち時間', 'quantity': '−5', 'unit': '分',
             'reason': '混雑時の便数が増えた。'},
        ]
        self.assertEqual(check.labeled_body({'results': rows, 'recommendation': {
                'label': '提言', 'action': '便数を増やす。'}}), (
            '処置群の利用率 — +3 ポイント (処置群: 13 ポイント; 比較群: 10 ポイント) '
            '(対象地区; 2025年; 標準誤差1ポイント)  \n利用時間の延長で利用できる住民が増えた。\n\n'
            '待ち時間 — −5 分  \n混雑時の便数が増えた。\n\n提言 — 便数を増やす。'
        ))
        for reason in ('', '   ', 5, 'First line.\nSecond line.'):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, 'reason'):
                check.labeled_body({'results': [{**rows[0], 'reason': reason}]})

    def test_parallel_table_and_decision_reply_keep_their_forms(self):
        rows = [{**row, 'sample': '12 routes', 'period': '2025'} for row in RESULTS]
        self.assertEqual(check.table_body({'results': rows}), (
            '| Outcome | Estimate | Sample | Period |\n|---|---:|---|---|\n'
            '| Completed trips per weekend | +800 trips | 12 routes | 2025 |\n'
            '| Operating cost per completed trip | −5 percent | 12 routes | 2025 |'
        ))
        self.assertEqual(check.decision_reply_body({
            'decision': '便数を増やす。', 'mechanism': '混雑を緩和できる。',
            'effect': '待ち時間が{change}短くなる。', 'change': '5分',
            'derivation': '20分から15分に短縮する。',
        }), '便数を増やす。混雑を緩和できる。\n\n待ち時間が5分短くなる。20分から15分に短縮する。')

    def test_publication_matches_saved_results_and_rejects_altered_values(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            work = root / 'work'
            work.mkdir()
            worksheet = work / 'topic.md'
            fixture = work / 'topic-draft.json'
            rows = [
                {**RESULTS[0], 'comparison': {'from': 'Expanded timetable', 'to': 'Current timetable',
                                              'from_quantity': '4800', 'to_quantity': '4000'},
                 'sample': '12 routes', 'period': '2025'},
                {**RESULTS[1], 'comparison': {'from': 'Expanded timetable', 'to': 'Current timetable',
                                              'from_quantity': '19', 'to_quantity': '20',
                                              'unit': 'USD', 'transform': 'relative_percent'}},
            ]
            section_six = 'Decision: adopt A [user]\nSpecification changes: 0\n' + ''.join(
                'Adopted result: ' + json.dumps(row) + '\n' for row in rows
            )
            worksheet.write_text('# Topic\nStatus: closed\nCurrent step: 7\nNext action: none\n' +
                                 ''.join('## ' + name + '\n' + (section_six if name.startswith('6.')
                                 else 'Saved calculation MC-TEST-01 [user]\n') for name in check.SECTIONS))
            draft = {**BRIEF, 'results': paired(rows, REASONS)}
            del draft['reason']

            def publish(data, limit='150', recipe='brief'):
                fixture.write_text(json.dumps(data), encoding='utf-8')
                args = [sys.executable, str(ROOT / 'hooks/check.py'), 'publish-' + recipe,
                        str(worksheet), str(fixture), '--session', 's']
                if recipe == 'brief':
                    args += ['--max-words', limit]
                return subprocess.run(args, capture_output=True, text=True, cwd=root)

            with patch.dict(os.environ, {'PLUGIN_DATA': str(root / 'state'), 'ERS_HARNESS_ROLE': 'research',
                                         'ERS_SLOP_HAND_ONLY': '1', 'ERS_CLIENT': 'codex'}):
                with patch.object(sys, 'stdin', io.StringIO(json.dumps({
                        'session_id': 's', 'cwd': str(root), 'prompt': 'question A'}))):
                    check.main('UserPromptSubmit')
                outlet = check.outlet_module()
                if kind := check.load_state('s').get('outlet_genre'):
                    sheet = outlet.list_path(outlet.project(root), 's', kind)
                    sheet.write_text(sheet.read_text(encoding='utf-8').replace('- 節番号: ', '- 該当なし'),
                                     encoding='utf-8')
                proc = publish(draft)
                self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
                self.assertEqual(proc.stdout, check.brief_body(draft) + '\n')
                answer_paths = check.answer_paths(worksheet)
                saved = tuple(path.read_bytes() for path in answer_paths)
                self.assertEqual(saved[0], proc.stdout.rstrip('\n').encode('utf-8'))
                self.assertIn('Expanded timetable: 19 USD; Current timetable: 20 USD', proc.stdout)
                self.assertIn('12 routes; 2025', proc.stdout)

                for field, value, error in [
                    ('quantity', '800', 'explicitly signed quantity'),
                    ('quantity', '±0', 'such as +0, −25'),
                    ('quantity', '+801', 'quantity disagrees'),
                    ('result_id', 'R-99', 'select a result recorded'),
                    ('period', '2026', 'disagrees with section 6: period'),
                ]:
                    with self.subTest(field=field, value=value):
                        changed = [{**draft['results'][0], field: value}, draft['results'][1]]
                        proc = publish({**draft, 'results': changed})
                        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
                        self.assertIn(error, proc.stdout)
                        self.assertEqual(tuple(path.read_bytes() for path in answer_paths), saved)
                changed = {**draft['results'][0], 'quantity': '+801',
                           'comparison': {**rows[0]['comparison'], 'from_quantity': '4801'}}
                proc = publish({**draft, 'results': [changed, draft['results'][1]]})
                self.assertEqual(proc.returncode, 1)
                self.assertIn('disagrees with section 6: quantity, comparison', proc.stdout)
                self.assertEqual(tuple(path.read_bytes() for path in answer_paths), saved)
                proc = publish(draft, '10')
                self.assertEqual(proc.returncode, 1)
                self.assertIn('10 words or fewer', proc.stdout)
                self.assertEqual(tuple(path.read_bytes() for path in answer_paths), saved)
                recipes = {
                    'labeled': {'results': draft['results']},
                    'referee': {'results': draft['results'],
                                'finding': 'Weekend service raises ridership and lowers cost per trip.',
                                'evidence': 'The estimates compare the expanded and current timetables.',
                                'decision': 'Accept.',
                                'implication': 'Expansion carries more riders at lower cost per trip.'},
                }
                for recipe, data in recipes.items():
                    with self.subTest(recipe=recipe):
                        proc = publish(data, recipe=recipe)
                        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
                        self.assertEqual(proc.stdout, getattr(check, recipe + '_body')(data) + '\n')
                        self.assertEqual(answer_paths[0].read_bytes(),
                                         proc.stdout.rstrip('\n').encode('utf-8'))


if __name__ == '__main__':
    unittest.main()
