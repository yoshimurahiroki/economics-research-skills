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

    def test_context_reports_reads_missing_paths_and_older_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for d in ('work/p/paper/draft-v1', 'work/p/paper/draft-v2', 'work/p/revision/consult', 'tools'):
                (root / d).mkdir(parents=True)
            (root / 'tools/run.py').write_text('x\n')
            (root / 'work/p/revision/notes.md').write_text('# notes\n' + 'n' * 50 + '\n')
            (root / 'work/p/README.md').write_text(
                '# entry\n\nDraft `paper/draft-v2/`, compared with `paper/draft-v1/`.\n'
                'Records in `revision/` (talks `consult/`), notes [here](revision/notes.md).\n'
                'Tool `tools/run.py`, gone `revision/gone.md`, request `analysis/PKG-prompt.md`.\n')
            entry = root / 'work/p/README.md'
            found = wa.context(entry, [root])
            self.assertEqual(len(found['files']), 1)
            self.assertEqual([name for _, name in found['missing']], ['revision/gone.md'])
            self.assertEqual([(name, newer.name) for _, name, newer in found['older']],
                             [('paper/draft-v1/', 'draft-v2')])
            deeper = wa.context(entry, [root], depth=1, budget=100)
            self.assertEqual(len(deeper['files']), 2)
            self.assertTrue(deeper['over_budget'])
            self.assertEqual(wa.main(['--root', tmp, 'context', str(entry)]), 1)
            (root / 'work/p/revision/gone.md').write_text('back\n')
            self.assertEqual(wa.main(['--root', tmp, 'context', str(entry)]), 0)


if __name__ == '__main__':
    unittest.main()
