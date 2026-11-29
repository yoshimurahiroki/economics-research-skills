#!/usr/bin/env python3
"""Finding import into the standard project-board template."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

HARNESS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS))

import project_board
import research_dashboard
from research_task import BOARD_EXAMPLE, board_tables

BODY = BOARD_EXAMPLE.read_text(encoding='utf-8').partition('\n## 探索記録\n')[0]
STUB = {'schema': 'ers-dashboard-finding-v1', 'finding_id': None, 'observation': '州間差は全店舗で正'}


def fake_validate(root, stub, gallery, *, spec=None, finding_id=None):
    return {'observation': stub['observation']}


class FindingImportTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'analysis/dashboard').mkdir(parents=True)
        (self.root / 'analysis/dashboard/spec.json').write_text('{}', encoding='utf-8')
        (self.root / 'gallery.json').write_text('{}', encoding='utf-8')
        (self.root / 'stub.json').write_text(json.dumps(STUB), encoding='utf-8')
        patcher = mock.patch.object(research_dashboard, 'validate_finding', fake_validate)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_import(self, body):
        (self.root / project_board.RECORDS).write_text(body, encoding='utf-8')
        return project_board.update(self.root, now='2026-11-27T09:00:00+09:00', finding_stub=self.root / 'stub.json',
                                    finding_gallery='gallery.json', hypothesis='H-001')

    def findings(self):
        return sorted((self.root / 'analysis/dashboard/findings').glob('F-*.json'))

    def test_standard_template_imports_and_links_the_finding(self):
        result = self.run_import(BODY)
        self.assertEqual(result['finding_id'], 'F-001')
        self.assertEqual([path.name for path in self.findings()], ['F-001.json'])
        hypotheses = board_tables((self.root / project_board.RECORDS).read_text(encoding='utf-8'))['仮説']
        self.assertEqual(hypotheses[0]['発見ID'], '[F-001](analysis/dashboard/findings/F-001.json)')
        self.assertIn('州間差は全店舗で正', (self.root / 'board.md').read_text(encoding='utf-8'))
        self.assertEqual(self.run_import((self.root / project_board.RECORDS).read_text(encoding='utf-8'))['finding_id'],
                         'F-001')

    def test_board_without_id_columns_fails_and_leaves_nothing(self):
        old = BODY.replace(' 仮説ID | 発見ID |', '').replace('|---|---|---|---|---|---|---|---|---|', '|---|---|---|---|---|---|---|', 1)
        old = '\n'.join(line.rsplit(' | H-00', 1)[0] + ' |' if ' | H-00' in line else line for line in old.split('\n'))
        with self.assertRaises(ValueError):
            self.run_import(old)
        self.assertEqual(self.findings(), [])
        self.assertEqual((self.root / project_board.RECORDS).read_text(encoding='utf-8'), old)
        self.assertFalse((self.root / 'board.md').exists())

    def test_failed_publication_removes_the_new_finding(self):
        with mock.patch.object(project_board, 'publish', side_effect=OSError('disk')):
            with self.assertRaises(OSError):
                self.run_import(BODY)
        self.assertEqual(self.findings(), [])
        self.assertEqual((self.root / project_board.RECORDS).read_text(encoding='utf-8'), BODY)


if __name__ == '__main__':
    unittest.main()
