#!/usr/bin/env python3
"""Project board status tests with constructed prescription-research records."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HARNESS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS))

import project_board
from research_task import board_section, board_sections, board_tables

BODY = """# 処方の変化（合成例）

## 目的

- 処置前後の処方日数を群別に比較する。

## サマリ

| 問い | 現在の主張 | 論理の骨格 |
|---|---|---|
| 処方日数は変化したか | 群別に処方日数を集計する | 記述統計とDiDから処方日数の差を測る |

## 観点

| ID | 観点 | 目的 | 論点ID |
|---|---|---|---|
| describe | 記述 | 群別の処方日数を集計する | E1 |
| estimation | 推定 | 処方日数のDiDを推定する | E2 |

## 論点

| ID | 問い | 決める判断 | 未解決性 | 重要性 | 解決可能性 | 影響 | 不確実性 |
|---|---|---|---|---|---|---|---|
| E1 | 群別の処方日数の推移はどう変わったか | 主結果の系列 | 群別集計 | 標本の構成で平均が変わる | 処方者別のパネルで集計する | 影響大 | 不確実性大 |
| E2 | 処置後の処方日数は増えたか | DiDの仕様 | 推定前の比較 | 効果量を測る | 郡別のパネルで推定する | 影響大 | 不確実性大 |

## 仮説

| 論点ID | 現在の仮説 | 理由 | 検証項目 | 判定条件 | 検証状況 | 次の作業 |
|---|---|---|---|---|---|---|
| E1 | 群平均の差が広がる | 処方日数の変化 | 年別平均 | 群間差が正なら支持 | 集計中 | D1 |
| E2 | 処置後の処方日数は増える | 処方費用の低下 | DiD | 係数が正なら支持 | 推定前 | D2 |

## ストーリー

| 論拠 | 根拠 | 検証状況 | ワークプランID |
|---|---|---|---|
| 処方日数の変化 | 年別平均 | 要検証 | D1 |
| 処方日数の効果 | DiD | 要検証 | D2 |

## アイデア

| ID | 種類 | 内容 | 観点 | 影響 | 解決可能性 | 状態 | ワークプランID | 出典 |
|---|---|---|---|---|---|---|---|---|
| I1 | 仮説 | 群平均を比べる | describe | 5 | 4 | 対応中 | D1 | E1 |

## ワークプラン

| ID | 論点ID | 観点 | 検証内容 | 成果物 | 判定条件 | 情報源 | 担当 | 期限 | 状態 | 次に分かること |
|---|---|---|---|---|---|---|---|---|---|---|
| D1 | E1 | describe | 処方日数の群別記述統計 | means.tsv | 6年の群平均 | Part D | Codex | 2026-11-27 | 停止 | 処方日数の群間差 |
| D2 | E2 | estimation | 郡別のDiD | did.tsv | 処置係数 | CDC | Codex | 2026-11-27 | 実行中 | 処置後の効果 |

## 決定

| ID | 内容 | 決定者 | 日付 | 根拠 |
|---|---|---|---|---|

## フィードバック

| 受付 | 対象 | 内容 | 対応 |
|---|---|---|---|
"""


def statuses(body):
    return {row['ID']: row['状態'] for row in board_tables(body)['ワークプラン']}


class ProjectBoardStatusTest(unittest.TestCase):
    def test_entry_context_reports_absent_paths_of_the_project_readme(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'work' / 'p'
            (root / 'notes').mkdir(parents=True)
            self.assertEqual(project_board.entry_context(root), {})
            (root / 'README.md').write_text('Start at `notes/` and `notes/plan.md`.\n')
            self.assertEqual(project_board.entry_context(root)['entry_context']['missing'], ['notes/plan.md'])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / project_board.RECORDS
        self.source.write_text(BODY, encoding='utf-8')
        self.fixed = '2026-11-27T09:00:00+09:00'

    def update(self):
        return project_board.update(self.root, now=self.fixed)

    def read(self, name):
        return (self.root / name).read_text(encoding='utf-8')

    def test_stopped_visible_in_boards_but_not_running(self):
        self.update()
        overall = self.read('board.md')
        perspective = self.read('board/describe.md')
        self.assertEqual(statuses(overall), {'D1': '停止', 'D2': '実行中'})
        self.assertIn('### 停止（1件）', perspective)
        self.assertIn('| D1 | E1 | describe |', perspective)
        self.assertIn('0/1', perspective)
        lines, headings = board_sections(overall)
        running = ''.join(board_section(lines, headings, '実行中の作業'))
        self.assertNotIn('| D1 |', running)
        self.assertIn('| D2 |', running)
        summaries = {row['ID']: row for row in board_tables(overall)['観点']}
        self.assertEqual(summaries['describe']['実行中'], '—')
        self.assertEqual(summaries['describe']['次に分かること'], '—')
        self.assertEqual(self.source.read_text(encoding='utf-8'), BODY)
        self.assertEqual(project_board.validate_board(overall, self.root / 'board.md')['ワークプラン'][0]['状態'], '停止')

    def test_completion_report_keeps_stopped_state(self):
        reports = self.root / 'reports'
        reports.mkdir()
        (self.root / 'did.tsv').write_text('coef\n1\n', encoding='utf-8')
        for count in (1, 0):
            with self.subTest(remaining=count):
                for task in ('D1', 'D2'):
                    (reports / f'{task}.md').write_text(
                        f'## 分かったこと\n\n1件\n- 処方日数の群別集計\n\n## 残り\n\n{count}件\n',
                        encoding='utf-8')
                self.update()
                overall = self.read('board.md')
                self.assertEqual(statuses(overall),
                                 {'D1': '停止', 'D2': '実行中' if count else '完了'})
                self.assertIn('処方日数の群別集計', overall)

    def write_report(self, task, count):
        reports = self.root / 'reports'
        reports.mkdir(exist_ok=True)
        (reports / f'{task}.md').write_text(
            f'## 分かったこと\n\n- 処方日数の群別集計\n\n## 残り\n\n{count}件\n', encoding='utf-8')

    def test_completion_needs_deliverable_and_dropped_stays_dropped(self):
        self.write_report('D2', 0)
        self.update()
        self.assertEqual(statuses(self.read('board.md'))['D2'], '実行中')
        (self.root / 'did.tsv').write_text('coef\n1\n', encoding='utf-8')
        self.update()
        self.assertEqual(statuses(self.read('board.md'))['D2'], '完了')
        self.source.write_text(BODY.replace('| 停止 |', '| 打切り |'), encoding='utf-8')
        for count in (0, 1):
            self.write_report('D1', count)
            (self.root / 'means.tsv').write_text('mean\n1\n', encoding='utf-8')
            self.update()
            self.assertEqual(statuses(self.read('board.md'))['D1'], '打切り')

    def test_all_existing_states_and_stopped(self):
        for status in ('待ち', '実行中', '完了', '差し戻し', '打切り', '停止'):
            with self.subTest(status=status):
                source = BODY.replace('| 停止 |', f'| {status} |')
                self.source.write_text(source, encoding='utf-8')
                self.update()
                self.assertEqual(statuses(self.read('board.md'))['D1'], status)
                self.assertIn(f'### {status}（1件）', self.read('board/describe.md'))

    def test_unknown_status_rejected_before_publishing(self):
        self.update()
        paths = ('board.md', 'board/describe.md', 'board/estimation.md')
        snapshots = {name: self.read(name) for name in paths}
        for invalid in ('中断', ''):
            with self.subTest(status=invalid):
                source = BODY.replace('| 停止 |', f'| {invalid} |')
                self.source.write_text(source, encoding='utf-8')
                result = subprocess.run(
                    [sys.executable, str(HARNESS / 'project_board.py'), 'update', '--root', str(self.root)],
                    capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                for expected in ('project-board.md', 'D1', repr(invalid), '許容値', '停止'):
                    self.assertIn(expected, result.stderr)
                self.assertEqual({name: self.read(name) for name in paths}, snapshots)
                self.assertEqual(self.source.read_text(encoding='utf-8'), source)

    def test_stopped_still_requires_valid_deadline(self):
        source = BODY.replace('2026-11-27 | 停止', '2026-02-30 | 停止')
        self.source.write_text(source, encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'board_plan:.*D1'):
            self.update()
        self.assertFalse((self.root / 'board.md').exists())

    def test_stopped_status_in_backticks_and_nonstatus_cell(self):
        source = BODY.replace('| 停止 |', '| `停止` |').replace('群別記述統計', '群別記述統計（処方停止を含む）')
        self.source.write_text(source, encoding='utf-8')
        self.update()
        self.assertEqual(statuses(self.read('board.md'))['D1'], '停止')
        self.assertIn('群別記述統計（処方停止を含む）', self.read('board.md'))
        self.assertEqual(self.source.read_text(encoding='utf-8'), source)


if __name__ == '__main__':
    unittest.main()
