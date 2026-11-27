#!/usr/bin/env python3
"""FX1 fixtures based on EX-2 through EX-6 in the final plan."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch


HARNESS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS))

import promotion
import outlet
from research_task import BOARD_EXAMPLE, validate_board


def run(*command, cwd, **kwargs):
    result = subprocess.run([sys.executable, *map(str, command)], cwd=cwd,
                            text=True, capture_output=True, **kwargs)
    assert result.returncode == 0, (result.args, result.stdout, result.stderr)
    return result.stdout


def entries(root):
    return {row['key']: (identity, row) for identity, row in
            promotion.read(root / promotion.STORE, {})['entries'].items()}


def receipt(root, conduct, number, command, offset, *, session=None, failure=None, exit_code=0):
    start = 1795305600 + offset
    row = {'id': f'{number:08x}', 'command': command, 'cwd': str(root), 'start': start,
           'end': start + 0.5, 'exit': 2 if failure else exit_code, 'output_sha256': '0' * 64}
    if session:
        row['session_id'] = session
    promotion.append(conduct.runs_path(root), row)
    if failure:
        name, line = failure
        promotion.append(root / promotion.MAKE_FAILURES, {'check_name': name, 'first_failing_line': line,
                                                          'start': start + 0.1, 'end': start + 0.4})


def fixtures():
    with tempfile.TemporaryDirectory(prefix='ers-promotion-') as directory:
        base = Path(directory)
        root = base / 'project'
        root.mkdir()
        data = base / 'state'
        board = root / 'board.md'
        body, _, _ = BOARD_EXAMPLE.read_text(encoding='utf-8').partition('\n## \u63a2\u7d22\u8a18\u9332\n')
        (root / 'project-board.md').write_text(body, encoding='utf-8')
        with patch.dict(os.environ, {'PLUGIN_DATA': str(data), 'ERS_HARNESS_ROLE': 'coordinator',
                                     'ERS_CLIENT': 'codex'}):
            sys.path.insert(0, str(HARNESS.parent / 'hooks'))
            import conduct

            def hook(event, session, **payload):
                value = json.dumps({'session_id': session, 'cwd': str(root), **payload})
                return json.loads(run(HARNESS.parent / 'hooks/check.py', event, cwd=root, input=value))

            def count():
                run(HARNESS / 'promotion.py', 'count', '--root', root, cwd=root)
                return entries(root)

            store = root / '.agents/state/team.json'
            store.parent.mkdir(parents=True)
            procedures = {}
            for n in range(1, 4):
                session = f'session-{n}'
                offset = n * 100
                # EX-2 and EX-3: same operation in different sessions, despite changing PIDs and input paths.
                receipt(root, conduct, 10 + n, 'make check', offset, session=session)
                receipt(root, conduct, 20 + n, f'ps -p {12590 + n} -o comm', offset + 1, session=session)
                receipt(root, conduct, 25 + n, f'python3 scripts/export_project.py --output /tmp/stage-{n}',
                        offset + 2, session=session)
                # EX-4: stale generated files fail the same check, with a different first output line.
                receipt(root, conduct, 30 + n, 'make check', offset + 3, session=session,
                        failure=('scripts/export_project.py', f'generated-entry-{n} is out of date'))
                if n <= 2:
                    # EX-5: missing trace patterns reach the candidate threshold only.
                    receipt(root, conduct, 40 + n, 'make check', offset + 4, session=session,
                            failure=('harness/trace.py', f'Missing requirement pattern: check_{n}.py'))
                    promotion.append(conduct.base_dir() / 'violations.jsonl', {
                        'time': 1795305600 + offset, 'rule': 'report-missing-receipt', 'cwd': str(root),
                        'text': 'The report claimed a check without a receipt', 'session_id': session})
                # EX-6: separate check failure despite a shared make command. A receipt without diagnostics is not guessed.
                if n == 3:
                    receipt(root, conduct, 53, 'make check', offset + 5, session=session,
                            failure=('harness/check_empirical_analysis.py', 'AssertionError: expected heading absent'))
                    receipt(root, conduct, 63, 'make check', offset + 6, exit_code=2)
                procedures[f'procedure-{n}'] = {'status': 'completed', 'updated': f'2026-11-22T00:00:0{n}+00:00',
                    'outputs': {'experience:procedure': {'value': {'kind': 'successful_procedure',
                                'steps': [{'argv': ['python3', 'scripts/export_project.py', '--generate-entries']}]}}}}
                store.write_text(json.dumps({'tasks': procedures}), encoding='utf-8')

                if n == 3:
                    hook('UserPromptSubmit', session, prompt='Finish FX1')
                    assert outlet.session_lists(root, session) == []
                    assert hook('Stop', session, last_assistant_message='Use the project board.') == {}
                    assert board.is_file()
                observed = count()
                for key in ('make check', 'ps -p <id> -o comm', 'scripts/export_project.py',
                            'python3 scripts/export_project.py --output <path>',
                            'python3 scripts/export_project.py --generate-entries'):
                    assert observed[key][1]['count'] == n, observed[key]
                    assert observed[key][1]['status'] == ('observed', 'candidate', 'task')[n - 1], observed[key]
                assert board.is_file() == (n == 3)

            assert observed['harness/trace.py'][1]['status'] == 'candidate'
            assert observed['report-missing-receipt'][1]['count'] == 2
            assert observed['harness/check_empirical_analysis.py'][1]['count'] == 1
            identity, row = observed['scripts/export_project.py']
            assert row['occurrences'][0]['date'] == '2026-11-22'
            assert [occ['example'] for occ in row['occurrences']] == [f'generated-entry-{n} is out of date' for n in range(1, 4)]
            title = ('scripts/export_project.py \u3092\u6c7a\u5b9a\u8ad6\u306e\u691c\u67fb\u304b\u30b9\u30ad\u30eb\u306b\u3059\u308b'
                     '\uff083 \u56de\u3001\u4f8b\uff1arun:0000001f generated-entry-1 is out of date')
            published = board.read_text(encoding='utf-8')
            assert title in published and '| make check |' in published
            assert 'Missing requirement pattern:' not in published
            validate_board(published, board)
            first = (root / promotion.STORE).read_bytes()
            assert count() == observed and (root / promotion.STORE).read_bytes() == first
            print('FX1 EX-2 to EX-6: one observation, two a candidate, three a board task, four sources')

            # Stop supplies the session for receipts whose writer has no session field.
            # A formal report request still checks the report's work table.
            hook('UserPromptSubmit', 'plain-receipts', prompt='Write the formal work report.')
            sheet = outlet.list_path(root, 'plain-receipts', 'work_report')
            assert outlet.session_lists(root, 'plain-receipts') == [sheet]
            sheet.write_text(sheet.read_text(encoding='utf-8').replace('- 節番号: ', '- 該当なし'),
                             encoding='utf-8')
            promotion.append(conduct.runs_path(root), {'id': '00000090', 'command': 'ps -p 100 -o comm',
                             'cwd': str(root), 'start': time.time(), 'exit': 0})
            assert hook('Stop', 'plain-receipts', last_assistant_message='Use the project board.')['decision'] == 'block'
            assert entries(root)['ps -p <id> -o comm'][1]['count'] == 4
            assert entries(root)['WORK_TABLE'][1]['source'] == 'conduct'

            artifact = root / 'check_entries.py'
            artifact.write_text('# check fixture\n', encoding='utf-8')
            run(HARNESS / 'promotion.py', 'record-fix', '--fix', identity, artifact.name, cwd=root)
            started = time.time() + 1
            for n in range(1, 21):
                result = promotion.count(root, conduct, report=(f'follow-{n}', started + n, started + n + 0.5, {}))
                assert result[identity]['status'] == ('task' if n < 20 else 'closed')
            assert result[identity]['follow_up']['recurrences'] == 0
            assert f"| {identity} | \u5b8c\u4e86 |" in board.read_text(encoding='utf-8')
            print('FX1 follow-up: open at 19 sessions and closed at 20 with the check present')

            category = '頑健性の確認'
            for n in range(1, 4):
                for turn in range(2):
                    session = f'outlet-{n}'
                    sheet = outlet.create(root, session, 'memo', 'メモ')
                    text = sheet.read_text(encoding='utf-8').replace(
                        f'## {category}\n\n- 節番号: ', f'## {category}\n\n- 2: 表を比較した。')
                    sheet.write_text(text.replace('- 節番号: ', '- 該当なし'), encoding='utf-8')
                    outlet.dispose(root, session, turn=started + n * 10 + turn)
                key, entry = count()[category]
                assert entry['count'] == n and entry['source'] == promotion.OUTLETS
                assert entry['status'] == ('observed', 'candidate', 'task')[n - 1]
            assert key in board.read_text(encoding='utf-8')
            assert '表を比較した。' not in board.read_text(encoding='utf-8')
            print('FS1 FX1: one outlet occurrence per category and session; third session queues a task')


if __name__ == '__main__':
    fixtures()
