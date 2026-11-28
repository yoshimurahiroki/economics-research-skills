#!/usr/bin/env python3
"""The event table for the ERS procedure hooks, and the host configurations generated from it.

Claude and Codex register the same events against the same handler (hooks/check.py).
Each host differs only in its command form:

  claude-plugin   hooks/hooks.json         $PLUGIN_ROOT, Windows launcher, status text
  claude-project  .claude/settings.json    $CLAUDE_PROJECT_DIR
  codex           .codex/hooks.json        absolute paths and PLUGIN_DATA (scripts/setup_ide_mcp.sh)

Usage: python3 hooks/events.py write | check | print HOST
"""
import json
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HANDLER = 'hooks/check.py'
TIMEOUT = 30
EDIT_AND_DELEGATION = ('Write|Edit|MultiEdit|NotebookEdit|apply_patch|'
                       'Agent|Task|spawn_agent|followup_task|start_agent')

# One row per event. `hosts` gives each host's delivery: "native" registers the event on that host;
# "completion" omits the registration and runs the same check at the completion step named in
# `completion`. PreToolUse is the edit gate (worksheet stages 1-3); Stop checks stages 1-7 of the same
# worksheet (hooks/check.py worksheet_problems, upto >= 3 inside upto 7), so a host without
# PreToolUse reaches the same verdict when the answer is completed.
EVENTS = (
    {'event': 'SessionStart', 'matcher': 'startup|resume|clear|compact|fork',
     'status': 'ERS: loading the task context', 'context_limit': 6000,
     'hosts': {'claude': 'native', 'codex': 'native'}},
    {'event': 'UserPromptSubmit', 'matcher': None,
     'status': 'ERS: selecting the research procedure', 'context_limit': 6000,
     'hosts': {'claude': 'native', 'codex': 'native'}},
    {'event': 'PreToolUse', 'matcher': EDIT_AND_DELEGATION,
     'status': 'ERS: checking the worksheet before the edit', 'context_limit': None,
     'hosts': {'claude': 'native', 'codex': 'native'}, 'completion': 'Stop'},
    {'event': 'Stop', 'matcher': None,
     'status': 'ERS: checking completion', 'context_limit': None,
     'hosts': {'claude': 'native', 'codex': 'native'}},
)

FORMS = {
    'claude-plugin': 'claude',
    'claude-project': 'claude',
    'codex': 'codex',
}
DESCRIPTION = ('ERS research procedure hooks generated from hooks/events.py: task context at session '
               'start and prompt submission, the worksheet gate before edits, and the completion check at stop.')


def delivery(host, row):
    """Return "native" or "completion" for the host; a lacking host needs a completion step."""
    mode = row['hosts'][host]
    if mode == 'completion' and not row.get('completion'):
        raise ValueError(row['event'] + ' lacks native support on ' + host + ' and names no completion step')
    return mode


def completion_events(form):
    """Events whose check runs at the completion step on this form's host, with that step."""
    host = FORMS[form]
    return {row['event']: row['completion'] for row in EVENTS if delivery(host, row) == 'completion'}


def _command(form, event, *, root=None, data=None):
    if form == 'claude-plugin':
        return f'python3 "$PLUGIN_ROOT/{HANDLER}" {event}'
    if form == 'claude-project':
        return f'python3 "$CLAUDE_PROJECT_DIR/{HANDLER}" {event}'
    root = Path(root or ROOT)
    return ('env PLUGIN_ROOT=' + shlex.quote(str(root)) + ' PLUGIN_DATA=' + shlex.quote(str(data)) +
            ' python3 ' + shlex.quote(str(root / HANDLER)) + ' ' + shlex.quote(event))


def _windows(event):
    return ('py -3 -c "import os,runpy,sys;sys.argv=[\'check.py\',\'' + event + '\'];'
            'runpy.run_path(os.path.join(os.environ[\'PLUGIN_ROOT\'],\'hooks\',\'check.py\'),'
            'run_name=\'__main__\')"')


def render(form, *, root=None, data=None):
    """Return {'hooks': {event: [entry]}} for one host form; each registered event has one handler."""
    if form not in FORMS:
        raise ValueError('unknown host form: ' + form)
    if form == 'codex' and data is None:
        raise ValueError('the codex form needs the PLUGIN_DATA directory')
    hooks = {}
    for row in EVENTS:
        event = row['event']
        if delivery(FORMS[form], row) != 'native':
            continue
        handler = {'type': 'command', 'command': _command(form, event, root=root, data=data),
                   'timeout': TIMEOUT}
        if form != 'claude-project':
            handler['statusMessage'] = row['status']
            if row['context_limit']:
                handler['additionalContextLimit'] = row['context_limit']
        if form == 'claude-plugin':
            handler['commandWindows'] = _windows(event)
        entry = {'matcher': row['matcher']} if row['matcher'] else {}
        hooks[event] = [{**entry, 'hooks': [handler]}]
    return {'hooks': hooks}


def _dump(document):
    return json.dumps(document, ensure_ascii=False, indent=2) + '\n'


def plugin_file(root=ROOT):
    return _dump({'description': DESCRIPTION, **render('claude-plugin')})


def project_settings(root=ROOT):
    path = Path(root) / '.claude/settings.json'
    settings = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
    settings['hooks'] = render('claude-project')['hooks']
    return _dump(settings)


def outputs(root=ROOT):
    return {'hooks/hooks.json': plugin_file(root), '.claude/settings.json': project_settings(root)}


def main(argv):
    root = ROOT
    if argv[:1] == ['print'] and len(argv) == 2:
        data = '$PLUGIN_DATA' if argv[1] == 'codex' else None
        sys.stdout.write(_dump(render(argv[1], root=root, data=data)))
        return 0
    if argv in (['write'], ['check']):
        stale = []
        for relative, text in outputs(root).items():
            path = root / relative
            if not path.is_file() or path.read_text(encoding='utf-8') != text:
                stale.append(relative)
                if argv == ['write']:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text, encoding='utf-8')
        for relative in stale:
            print(('Wrote ' if argv == ['write'] else 'Out of date: ') + relative)
        return 1 if stale and argv == ['check'] else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
