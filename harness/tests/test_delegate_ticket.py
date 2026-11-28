#!/usr/bin/env python3
"""Exercise series creation, ticket validation, brief rendering and status."""

import contextlib
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'harness'))
import delegate
import delegate_ticket as ticket

SPEC = """## Goal
> Add a duplicate identifier check.

Source: user (2026-11-27)

Reject duplicate identifiers during intake.

## Mode
Routine: use the existing intake test.

## Issues and hypotheses
- Question: Does intake reject duplicate identifiers?
- Hypothesis: The check rejects duplicates.
- Decided by: the intake test accepts unique identifiers and rejects duplicates.

## Settled
- 2026-11-27 user: An identifier consists of unit and year.

## Inputs
- `data/intake.csv`

## Operation
1. Add the check.

## Done when
- The intake test exits 0.
"""


class DelegateTicketTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.series = self.root / 'R'
        self.row = ['R1', '1', 'Intake check', 'harness/intake.py',
                    'python harness/tests/test_intake.py', '']

    def table(self, *rows, **options):
        with (self.series / 'packages.tsv').open('w', encoding='utf-8', newline='') as stream:
            writer = csv.writer(stream, delimiter='\t', lineterminator=options.get('newline', '\n'))
            writer.writerow(ticket.COLUMNS)
            writer.writerows(rows)

    def test_new_and_collision(self):
        self.assertEqual(delegate.main(['new', str(self.series)]), 0)
        self.assertEqual(ticket.load_packages(self.series), {})
        for name in ('reports', 'impl', 'status'):
            self.assertTrue((self.series / name).is_dir())
        with contextlib.redirect_stderr(io.StringIO()) as output:
            self.assertEqual(delegate.main(['new', str(self.series)]), 1)
        self.assertIn('R-2', output.getvalue())
        (self.root / 'U0-prompt.md').touch()
        with self.assertRaisesRegex(ValueError, 'U-2'):
            ticket.new_series(self.root / 'U')

    def test_ticket_validation(self):
        ticket.new_series(self.series)
        peer = ['R2', '1', 'Peer', 'harness/intake.py', 'python test.py', 'R1']
        self.table(self.row, peer)
        self.assertEqual(ticket.load_packages(self.series)['R2']['depends'], 'R1')
        peer[5] = ''
        self.table(self.row, peer)
        with self.assertRaisesRegex(ValueError, 'overlaps'):
            ticket.load_packages(self.series)
        # A different stage without a dependency does not order two writers of the same path.
        peer[1] = '2'
        self.table(self.row, peer)
        with self.assertRaisesRegex(ValueError, 'declare a dependency'):
            ticket.load_packages(self.series)
        peer[1], peer[3], peer[5] = '1', 'harness', 'R1'
        self.table(self.row, peer)
        self.assertIn('R2', ticket.load_packages(self.series))
        self.table(self.row, newline='\r\n')
        with self.assertRaisesRegex(ValueError, 'CRLF'):
            ticket.load_packages(self.series)
        self.table([*self.row[:4], '', ''])
        with self.assertRaisesRegex(ValueError, 'tests is empty'):
            ticket.load_packages(self.series)
        self.table([*self.row[:-1], 'unknown'])
        with self.assertRaisesRegex(ValueError, 'unknown dependency'):
            ticket.load_packages(self.series)

    def test_ticket_needs_only_owner_done_when_and_dependencies(self):
        ticket.new_series(self.series)
        (self.series / 'packages.tsv').write_text(
            'package\tfiles\toutputs\ttests\tdepends\n'
            'R1\tharness/a.py;data\tdata\tpython t.py\t\n'
            'R2\tdocs\t\tpython t.py\tR1\n', encoding='utf-8')
        rows = ticket.load_packages(self.series)
        self.assertEqual((rows['R1']['title'], rows['R1']['stage']), ('R1', '1'))
        self.assertEqual([str(path) for path in ticket.output_paths(rows['R1'])], ['data'])
        (self.series / 'packages.tsv').write_text('package\tfiles\ttests\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'required columns'):
            ticket.load_packages(self.series)
        (self.series / 'packages.tsv').write_text(
            'package\tfiles\toutputs\ttests\tdepends\nR1\tdocs\tdata\tpython t.py\t\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'outside the owned paths'):
            ticket.load_packages(self.series)

    def test_brief_requires_only_inputs_and_done_when(self):
        ticket.new_series(self.series)
        self.table(self.row)
        (self.root / 'ers').symlink_to(REPO, target_is_directory=True)
        (self.series / 'R1.md').write_text('## Inputs\n- `data/intake.csv`\n', encoding='utf-8')
        prompt = self.series / 'R1-prompt.md'
        with self.assertRaisesRegex(ValueError, 'missing sections: Done when'):
            ticket.render_brief(self.series, 'R1')
        (self.series / 'R1.md').write_text('## Inputs\n- `data/intake.csv`\n\n## Done when\n- The test exits 0.\n',
                                           encoding='utf-8')
        self.assertEqual(delegate.main(['brief', str(self.series), 'R1']), 0)
        text = prompt.read_text(encoding='utf-8')
        self.assertIn(str(REPO / 'harness/intake.py'), text)
        self.assertIn(str(self.series / 'reports/R1.md'), text)
        self.assertNotIn('## Mode', text)
        # A full nine-section brief is accepted unchanged.
        (self.series / 'common.md').write_text(SPEC, encoding='utf-8')
        (self.series / 'R1.md').write_text('# Intake plan\nImplement the check.\n', encoding='utf-8')
        self.assertEqual(delegate.main(['brief', str(self.series), 'R1']), 0)
        self.assertIn('> Add a duplicate identifier check.\n\nSource: user (2026-11-27)', prompt.read_text(encoding='utf-8'))
        (self.series / 'common.md').unlink()
        # An invalid brief leaves no prompt behind.
        prompt.unlink()
        (self.series / 'R1.md').write_text('## Mode\nArbitrary mode.\n', encoding='utf-8')
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(delegate.main(['brief', str(self.series), 'R1']), 1)
        self.assertFalse(prompt.exists())

    def test_status_and_dispatch(self):
        ticket.new_series(self.series)
        record = dict(zip(ticket.STATE_COLUMNS, ('R1', 'done', 123, 1, 0, 'start', 'end', None)))
        (self.series / 'status/R1.json').write_text(json.dumps(record), encoding='utf-8')
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(delegate.main(['status', str(self.series)]), 0)
        self.assertIn('R1\tdone\t123\t1\t0\tstart\tend\t', output.getvalue())
        with patch('delegate.importlib.import_module') as load:
            load.return_value.main.return_value = 7
            self.assertEqual(delegate.main(['run', str(self.series), 'R1']), 7)
            load.assert_called_once_with('delegate_run')
            load.return_value.main.assert_called_once_with(['run', str(self.series), 'R1'])
        with patch('delegate.importlib.import_module') as load:
            load.return_value.main.return_value = 8
            self.assertEqual(delegate.main(['gate', str(self.series)]), 8)
            load.assert_called_once_with('delegate_gate')
            load.return_value.main.assert_called_once_with([str(self.series)])
        with patch('delegate.importlib.import_module') as load:
            load.return_value.main.return_value = 9
            self.assertEqual(delegate.main(['wait', str(self.series)]), 9)
            load.return_value.main.assert_called_once_with(['wait', str(self.series)])


if __name__ == '__main__':
    unittest.main()
