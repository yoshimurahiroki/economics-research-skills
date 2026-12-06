import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import transcripts  # noqa: E402

BLOCK = json.dumps({'decision': 'block', 'reason': json.dumps({'code': 'REQUIRED_FIELDS'}), 'code': 'REQUIRED_FIELDS'})
CLAUDE = [
    {'type': 'user', 'message': {'role': 'user', 'content': 'Write the memo.'}},
    {'type': 'assistant', 'message': {'content': [
        {'type': 'tool_use', 'id': 't1', 'name': 'Bash', 'input': {'command': 'cat runtime/ECONOMIST.md'}},
        {'type': 'tool_use', 'id': 't2', 'name': 'Bash', 'input': {'command': 'python3 hooks/check.py finish work/a.md'}},
        {'type': 'tool_use', 'id': 't3', 'name': 'Bash', 'input': {'command': 'python3 scripts/exemplars.py borrow'}},
        {'type': 'tool_use', 'id': 't4', 'name': 'Read', 'input': {'file_path': '/x/ers/runtime/WRITING.md'}},
        {'type': 'tool_use', 'id': 't5', 'name': 'Bash', 'input': {'command': 'python3 harness/slop.py count'}},
        {'type': 'tool_use', 'id': 't6', 'name': 'Bash', 'input': {'command': 'python3 work/t1/scripts/compute.py'}}]}},
    {'type': 'user', 'message': {'content': [
        {'type': 'tool_result', 'tool_use_id': 't1', 'content': 'Output too large (37KB). Full output saved to: x'},
        {'type': 'tool_result', 'tool_use_id': 't2', 'content': BLOCK},
        {'type': 'tool_result', 'tool_use_id': 't3', 'is_error': True,
         'content': "python3: can't open file '/x/ers/scripts/exemplars.py': [Errno 2] No such file or directory"},
        {'type': 'tool_result', 'tool_use_id': 't4', 'content': [{'type': 'text', 'text': '# Writing'}]},
        {'type': 'tool_result', 'tool_use_id': 't5', 'is_error': True, 'content':
         'usage: slop.py count [-h] files [files ...]\nslop.py count: error: the following arguments are required: files'},
        {'type': 'tool_result', 'tool_use_id': 't6', 'is_error': True,
         'content': 'Traceback (most recent call last):\nIndexError: list index out of range'}]}},
]
CODEX = [
    {'type': 'event_msg', 'payload': {'type': 'item_completed', 'item': {'type': 'UserMessage', 'content': [{'type': 'text', 'text': 'Audit C1.'}]}}},
    {'type': 'response_item', 'payload': {'type': 'custom_tool_call', 'call_id': 'c1',
                                          'input': 'text(await tools.exec_command({cmd:"python3 harness/delegate.py gate S1"}))'}},
    {'type': 'response_item', 'payload': {'type': 'custom_tool_call_output', 'call_id': 'c1',
                                          'output': [{'type': 'input_text', 'text': 'Traceback (most recent call last):\nKeyError: \'S1\'\nProcess exited with code 1'}]}},
]


def write(lines):
    handle = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False, encoding='utf-8')
    handle.write('\n'.join(json.dumps(line) for line in lines) + '\n')
    handle.close()
    return Path(handle.name)


class TranscriptTest(unittest.TestCase):
    def test_claude_transcript_counts_each_stall_once(self):
        summary = transcripts.summarize(write(CLAUDE))
        self.assertEqual((summary['host'], summary['calls'], summary['failed_calls']), ('claude', 6, 3))
        self.assertEqual(summary['request'], 'Write the memo.')
        self.assertEqual(summary['gate_codes'], {'REQUIRED_FIELDS': 1})
        self.assertEqual(summary['oversized_outputs'], {'cat runtime/ECONOMIST.md': 1})
        self.assertEqual(summary['whole_document_reads'], {'runtime/ECONOMIST.md': 1, 'runtime/WRITING.md': 1})
        self.assertEqual(list(summary['usage_errors']), ['slop.py: the following arguments are required: files'])
        self.assertNotIn('scripts/exemplars.py borrow', summary['ers_commands'])  # no such ERS script
        self.assertNotIn('scripts/compute.py', summary['ers_commands'])
        self.assertIn('harness/slop.py count', summary['ers_commands'])
        self.assertEqual(summary['tracebacks_outside_ers'], {'IndexError: list index out of range': 1})
        self.assertNotIn('tracebacks', summary)
        self.assertTrue(any("can't open file" in key for key in summary['not_found']))

    def test_codex_rollout_reads_commands_and_failures(self):
        summary = transcripts.summarize(write(CODEX))
        self.assertEqual((summary['host'], summary['calls'], summary['failed_calls']), ('codex', 1, 1))
        self.assertEqual(summary['request'], 'Audit C1.')
        self.assertEqual(summary['ers_commands'], {'harness/delegate.py gate': 1})
        self.assertEqual(summary['tracebacks'], {"KeyError: 'S1'": 1})

    def test_traceback_frames_decide_whose_code_raised(self):
        inline = 'Traceback (most recent call last):\n  File "<stdin>", line 5, in rep\nAssertionError: x'
        stdlib = ('Traceback (most recent call last):\n  File "<string>", line 3, in <module>\n'
                  '  File "/w/ers/.pixi/envs/default/lib/python3.12/json/decoder.py", line 341, in decode\n'
                  'json.decoder.JSONDecodeError: Extra data')
        ers = ('Traceback (most recent call last):\n  File "/home/u/ers-copy/harness/exemplar_pages.py", line 9, in span\n'
               "ValueError: unknown part 'x'")
        lines = [{'type': 'user', 'message': {'content': [{'type': 'text', 'text': 'Run.'}]}},
                 {'type': 'assistant', 'message': {'content': [
                     {'type': 'tool_use', 'id': f'u{n}', 'name': 'Bash',
                      'input': {'command': 'python3 hooks/check.py finish work/a.md; python3 - <<EOF'}} for n in range(3)]}},
                 {'type': 'user', 'message': {'content': [
                     {'type': 'tool_result', 'tool_use_id': f'u{n}', 'content': text}
                     for n, text in enumerate((inline, stdlib, ers))]}}]
        summary = transcripts.summarize(write(lines))
        self.assertEqual(summary['tracebacks_outside_ers'], {'AssertionError: x': 1, 'JSONDecodeError: Extra data': 1})
        self.assertEqual(summary['tracebacks'], {"ValueError: unknown part 'x'": 1})

    def test_render_lists_examples(self):
        text = transcripts.render(transcripts.summarize(write(CLAUDE)), 1)
        self.assertIn('gate_codes (1):', text)
        self.assertIn('$ python3 hooks/check.py finish work/a.md', text)


if __name__ == '__main__':
    unittest.main()
