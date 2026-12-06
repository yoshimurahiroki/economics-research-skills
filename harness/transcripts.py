#!/usr/bin/env python3
"""Count where agents stalled in their transcripts: failed commands, gate blocks and oversized reads.

A trial of an ERS procedure is judged by reading its transcript: which commands the agent ran, which
gates blocked it and how often, which commands it guessed wrongly, and which reads overflowed the
host's output limit. This reads Claude Code transcripts (session or subagent JSONL) and Codex
rollouts (~/.codex/sessions/.../rollout-*.jsonl) and counts each tool result once.

  transcripts.py summary FILE...              one block per transcript: calls, errors and the counts below
  transcripts.py summary FILE... --examples 3 the same with up to 3 commands for each count
  transcripts.py summary FILE... --json       the full record as JSON

Counts: ERS commands (script and subcommand, for scripts the ERS tree holds), gate codes (one per code
per tool result), argument errors, tracebacks, outputs the host cut or saved for being too large, whole
reads of ERS documents, missing commands and missing files. Tracebacks and oversized outputs of calls
that neither ran an ERS command nor read an ERS document are counted apart (*_outside_ers), and so is a
traceback whose frames lie outside the ERS source files (an inline script in the same call).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ERS_ROOT = Path(__file__).resolve().parents[1]
ERS_COMMAND = re.compile(r'(?<![\w.-])((?:harness|hooks|scripts|skills/[\w-]+/scripts)/[\w-]+\.py)(?:\s+([a-z][\w-]*))?')
GATE_CODE = re.compile(r'"code":\s*"([A-Z][A-Z_]+)"')
USAGE_ERROR = re.compile(r'usage: (\S+)[^\n]*\n(?:[^\n]*\n){0,6}?[^\n]*?: error: ([^\n]+)')
EXCEPTION = re.compile(r'^(?:\w+\.)*(\w+(?:Error|Exception)\b[^\n]*)', re.M)
FRAME = re.compile(r'File "([^"]+)", line \d+')
SOURCE_AREAS = ('hooks', 'harness', 'skills', 'scripts')
OVERSIZED = re.compile(r'Output too large|output truncated|\[\.\.\. *\d+ (?:lines|chars|bytes) truncated', re.I)
NOT_FOUND = re.compile(r"[^\n]*(?:command not found|No such file or directory|can't open file)[^\n]*")
ERS_DOCUMENT = re.compile(r'(?:^|/)(?:AGENTS\.md|runtime/[\w-]+\.md|skills/[\w-]+/(?:SKILL\.md|references/[\w/.-]+\.md)|docs/ai/[\w-]+\.md)$')
WHOLE_READ = re.compile(r'\bcat\s+((?:\S*/)?(?:AGENTS\.md|runtime/[\w-]+\.md|skills/[\w-]+/(?:SKILL\.md|references/[\w/.-]+\.md)))')
CODEX_COMMAND = re.compile(r'\bcmd:\s*"((?:[^"\\]|\\.)*)"')
CODEX_EXIT = re.compile(r'(?:exit(?:_code|ed with code)|Exit code)["\s:=]*([1-9]\d*)')


def text_of(content) -> str:
    """The text of a tool result or message content, which hosts store as a string or a list of parts."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return '\n'.join(text_of(part.get('text', part.get('content', ''))) if isinstance(part, dict) else str(part)
                         for part in content)
    return '' if content is None else str(content)


def claude_events(lines):
    """(command, result, failed) for each tool call of a Claude Code transcript, in order."""
    pending = {}
    for record in lines:
        content = (record.get('message') or {}).get('content')
        if not isinstance(content, list):
            continue
        for part in content:
            if part.get('type') == 'tool_use':
                given = part.get('input') or {}
                command = given.get('command') or given.get('file_path') or json.dumps(given, ensure_ascii=False)
                if part.get('name') == 'Read' and given.get('file_path') and not (given.get('offset') or given.get('limit')):
                    command = 'Read ' + given['file_path']
                pending[part.get('id')] = command
            elif part.get('type') == 'tool_result':
                yield pending.pop(part.get('tool_use_id'), ''), text_of(part.get('content')), bool(part.get('is_error'))


def codex_events(lines):
    """(command, result, failed) for each tool call of a Codex rollout, in order."""
    pending = {}
    for record in lines:
        payload = record.get('payload') if record.get('type') == 'response_item' else None
        if not isinstance(payload, dict):
            continue
        kind = payload.get('type')
        if kind in ('custom_tool_call', 'function_call'):
            raw = payload.get('input') or payload.get('arguments') or ''
            found = CODEX_COMMAND.findall(raw)
            command = '; '.join(json.loads(f'"{item}"') for item in found) if found else raw
            if not found and kind == 'function_call':
                try:
                    arguments = json.loads(raw)
                    command = text_of(arguments.get('cmd') or arguments.get('command') or raw)
                except (ValueError, AttributeError):
                    pass
            pending[payload.get('call_id')] = command
        elif kind in ('custom_tool_call_output', 'function_call_output'):
            result = text_of(payload.get('output'))
            yield pending.pop(payload.get('call_id'), ''), result, bool(CODEX_EXIT.search(result))


def first_prompt(lines) -> str:
    for record in lines:
        message = record.get('message') or {}
        if record.get('type') == 'user' and message.get('role', 'user') == 'user':
            return text_of(message.get('content'))
        payload = record.get('payload') or {}
        item = payload.get('item') or {}
        if item.get('type') == 'UserMessage':
            return text_of(item.get('content'))
    return ''


def ers_frame(path: str) -> bool:
    """A traceback frame in an ERS source file (any copy of the tree), as opposed to an inline script,
    the trial's own file or the Python environment."""
    parts = Path(path).parts
    if path.startswith('<') or '.pixi' in parts or 'site-packages' in parts:
        return False
    return any(part in SOURCE_AREAS and (ERS_ROOT / Path(*parts[index:])).is_file()
               for index, part in enumerate(parts))


def summarize(path: Path) -> dict:
    lines = []
    for raw in path.read_text(encoding='utf-8', errors='replace').splitlines():
        try:
            lines.append(json.loads(raw))
        except ValueError:
            continue
    codex = any(record.get('type') == 'response_item' for record in lines)
    counts = defaultdict(Counter)
    examples = defaultdict(lambda: defaultdict(list))
    calls = failed_calls = 0

    def count(group, key, command):
        counts[group][key] += 1
        examples[group][key].append(command)

    for command, result, failed in (codex_events if codex else claude_events)(lines):
        calls += 1
        failed_calls += failed
        short = ' '.join(command.split())[:240]
        # A trial's own scripts/NAME.py is no ERS command: count the scripts the ERS tree holds.
        ers = [(script, sub) for script, sub in ERS_COMMAND.findall(command) if (ERS_ROOT / script).is_file()]
        for script, sub in ers:
            count('ers_commands', f'{script} {sub}'.strip(), short)
        reads = WHOLE_READ.findall(command) + ([command[5:]] if command.startswith('Read ') and ERS_DOCUMENT.search(command[5:]) else [])
        outside = '' if ers or reads else '_outside_ers'
        for code in sorted(set(GATE_CODE.findall(result.replace('\\"', '"')))):
            count('gate_codes', code, short)
        for program, message in USAGE_ERROR.findall(result):
            count('usage_errors', f'{program}: {message[:160]}', short)
        if 'Traceback (most recent call last)' in result:
            raised = EXCEPTION.findall(result)
            # The frames say whose code raised: a call that ran an ERS command can also run its own script.
            frames = FRAME.findall(result)
            where = outside if not frames or outside else ('' if any(map(ers_frame, frames)) else '_outside_ers')
            count('tracebacks' + where, (raised[-1] if raised else 'Traceback')[:160], short)
        if OVERSIZED.search(result):
            count('oversized_outputs' + outside, short.split(';')[0][:120], short)
        for target in reads:
            count('whole_document_reads', target.split('/ers/')[-1], short)
        for line in NOT_FOUND.findall(result):
            count('not_found', ' '.join(line.split())[:160], short)
    return {'file': str(path), 'host': 'codex' if codex else 'claude', 'request': ' '.join(first_prompt(lines).split())[:200],
            'calls': calls, 'failed_calls': failed_calls,
            **{group: dict(counter.most_common()) for group, counter in counts.items()},
            'examples': {group: {key: values for key, values in rows.items()} for group, rows in examples.items()}}


def render(summary: dict, examples: int) -> str:
    out = [f"{summary['file']} ({summary['host']}): {summary['calls']} calls, {summary['failed_calls']} failed",
           f"  request: {summary['request']}"]
    for group in ('gate_codes', 'usage_errors', 'tracebacks', 'oversized_outputs', 'whole_document_reads',
                  'not_found', 'tracebacks_outside_ers', 'oversized_outputs_outside_ers', 'ers_commands'):
        rows = summary.get(group) or {}
        if not rows:
            continue
        out.append(f'  {group} ({sum(rows.values())}):')
        for key, value in rows.items():
            out.append(f'    {value:4d}  {key}')
            out.extend(f'          $ {command}' for command in summary['examples'][group][key][:examples])
    return '\n'.join(out)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    commands = parser.add_subparsers(dest='command', required=True)
    report = commands.add_parser('summary', help='count stalls in one or more transcripts')
    report.add_argument('files', nargs='+', type=Path, help='Claude Code JSONL transcripts or Codex rollout files')
    report.add_argument('--examples', type=int, default=0, help='commands to show for each count (default 0)')
    report.add_argument('--json', action='store_true', help='print the full records as JSON')
    args = parser.parse_args(argv)
    missing = [str(path) for path in args.files if not path.is_file()]
    if missing:
        parser.error('no such transcript: ' + ', '.join(missing) + '. Claude Code keeps transcripts under '
                     '~/.claude/projects/PROJECT/ (subagents/agent-*.jsonl); Codex under ~/.codex/sessions/.')
    summaries = [summarize(path) for path in args.files]
    if args.json:
        print(json.dumps(summaries, ensure_ascii=False, indent=1))
    else:
        print('\n\n'.join(render(summary, args.examples) for summary in summaries))
    return 0


if __name__ == '__main__':
    sys.exit(main())
