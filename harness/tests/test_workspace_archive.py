"""harness/workspace_archive.py: reference check, manifest move with undo, package index."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import workspace_archive as wa


class WorkspaceArchive(unittest.TestCase):
    def test_refs_move_undo_and_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'work/p/S2').mkdir(parents=True)
            (root / 'work/p/S10').mkdir()
            (root / 'work/p/S10/report.md').write_text('# S10 推定の表\n')
            (root / 'work/p/old.md').write_text('old notes\n')
            (root / 'work/p/plan.md').write_text('see work/p/old.md\n')
            (root / 'work/p/other.md').write_text('see work/p/old.md.bak and work/p/oldish/x.md\n')
            rows = [{'src': 'work/p/old.md', 'dst': 'work/arc/old.md'},
                    {'src': 'work/p/gone.md', 'dst': 'work/arc/gone.md'}]
            self.assertEqual(wa.refs(root, rows, ['work']), [('work/p/plan.md', 'work/p/old.md')])
            log = root / 'move.log'
            self.assertEqual(wa.move(root, rows, log), (1, 1))
            self.assertTrue((root / 'work/arc/old.md').is_file())
            self.assertIn('MISSING\twork/p/gone.md', log.read_text())
            self.assertEqual(wa.move(root, wa.read_manifest(str(log) + '.undo.tsv'), root / 'undo.log'), (1, 0))
            self.assertTrue((root / 'work/p/old.md').is_file())
            # An occupied destination is skipped and counted.
            self.assertEqual(wa.move(root, [{'src': 'work/p/S2', 'dst': 'work/p/S2'}], root / 'again.log'), (0, 1))
            table = wa.index(root / 'work/p')
            self.assertLess(table.index('| S2 |'), table.index('| S10 | S10 推定の表 |'))


if __name__ == '__main__':
    unittest.main()
