#!/usr/bin/env python3
"""Apply the economics task procedure and verify its completion."""
import argparse
import shlex
import tempfile
import hashlib
import importlib.util
import json
import os
import re
import sys
import time
from datetime import datetime
from collections import Counter
from decimal import Decimal, InvalidOperation
from textwrap import shorten
from pathlib import Path

sys.dont_write_bytecode = True
_conduct_spec = importlib.util.spec_from_file_location('ers_conduct', Path(__file__).resolve().parent / 'conduct.py')
conduct = importlib.util.module_from_spec(_conduct_spec)
_conduct_spec.loader.exec_module(conduct)

COORDINATOR = (
    'Coordinator role. Follow AGENTS.md. Run evaluations sequentially in separate directories unless the user or platform allows parallel work. '
    'Code, development and file operations skip the worksheet. Complete authorized steps, decide reversible choices, '
    'and preserve execution evidence. Ask about scope changes, documented external blockers, user choices '
    'and irreversible actions. Use CONDUCT_RUN for cited runs. Commit only when the user or the role authorizes it. '
    'Use runtime/HANDOFF.md for authorized handoffs.'
)
# A launcher may run the hooks from a local copy of the ERS tree; the commands and paths printed for the agent
# name the tree it works in, given as ERS_SOURCE_ROOT.
ERS_ROOT = Path(os.environ.get('ERS_SOURCE_ROOT') or Path(__file__).resolve().parents[1]).resolve()
CHECK_SCRIPT = ERS_ROOT / 'hooks' / 'check.py'
DOC_SECTION = 'python3 ' + str(ERS_ROOT / 'harness/doc_section.py')
CONVERSATION_FORM = (
    f'Use runtime/WRITING.md section 4 ({DOC_SECTION} runtime/WRITING.md 4) for the reply: '
    'answer the question first, explain the evidence and '
    'interpretation that determine the judgment, and include the execution record when it is relevant to the reader.'
)
FORMAL_REPORT_FORM = (
    'Use runtime/REPORT.md for the requested formal report. Lead with the answer and its determining evidence; '
    'retain the six sections, execution receipts and saved state in that report. A separate reply can be concise.'
)
POINTER = (
    'Research role. Commands and paths harness/, hooks/, runtime/, skills/ are under the ERS root ERS_ROOT; '
    'work/ is under the project root.\n'
    'Steps:\n'
    '1. Read the operation rules with the Start command. Read a named section of an ERS file with '
    '`harness/doc_section.py FILE SECTION`; `harness/doc_section.py FILE` lists the sections with their sizes.\n'
    '2. Keep the worksheet at work/<topic>.md and every other file of the task in work/<topic>/. '
    '`hooks/check.py bind-worksheet work/<topic>.md --create --session SESSION` writes it from runtime/WORKSHEET.md '
    'and binds it. Record sources and knowledge IDs in it as you go and reuse settled work.\n'
    '3. Work through the stages in runtime/ECONOMIST.md with the task skill. Apply runtime/WRITING.md section 3 '
    'from the first message.\n'
    '4. Before drafting a text a person reads, read its exemplar documents through and write each part beside them '
    '(WRITING, Imitate exemplar documents): `harness/exemplar_pages.py read FILE --record work/<topic>/imitation.tsv` '
    'prints an exemplar whole (FILE, or the library ID `exemplars.py list` prints first); `open PART FILE... --sentences --record ...` prints the counterpart units in the step '
    'that writes a paragraph; build each sentence from them; `trace` adds each title, paragraph and sentence as it '
    'is written; `beside` reads every row before finish. Use WRITING section 5 to finish the selected genre.\n'
    '5. Name each delivered file (a paper, deck or report) on the section 7 line `Deliverable and its path`, so '
    'finish checks it.\n'
    '6. Save the reply as work/<topic>-draft.md, run `hooks/check.py finish work/<topic>.md --session SESSION < '
    'work/<topic>-draft.md`, repair what it lists, and return the body it writes to work/<topic>-answer.md.\n'
    'Commands: docs/ai/commands.md lists every ERS script with its purpose; run one with --help for its arguments.'
).replace('ERS_ROOT', str(ERS_ROOT))
PAPER_READING = (
    'Use the paper-reading procedure in skills/econ-writing/references/explain.md. '
    'Save the claim record, marked draft and requested reading. Publish with '
    '`harness/claim_record.py check RECORD DRAFT --output FILE`. Use the claim record for the reading’s working notes.'
)


def reading_requested(prompt):
    return (not re.search(request_signal('paper_reading_exclusion'), prompt)
            and conduct.load_component('claim_record').READING_REQUEST.search(prompt))


def route_registry():
    root = Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location('ers_route_registry', root / 'scripts/route_registry.py')
    registry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(registry)
    return registry


def request_signal(name):
    root = Path(__file__).resolve().parent.parent
    return route_registry()._read_registry(root, 'registry/operations.json')['request_signals'][name]


def entry_route(prompt, continued=()):
    root = Path(__file__).resolve().parent.parent
    route = route_registry().select_request_route(root, prompt, continued=continued)
    if not route and reading_requested(prompt):
        route = ['econ-writing:explain', 'paper_reading']
        if re.search(r'実証|\bempirical\b', prompt, re.I):
            route.append('paper_empirical')
    if not route and (depth_requested(prompt) or re.search(request_signal('research'), prompt, re.I)):
        stated = route_registry().purpose_candidates(root, prompt)
        if len({row[0] for row in stated}) == 1:
            route = stated[0]
    return route


def entry_candidates(prompt):
    """Operations to offer when no single operation is decided: the purposes the request states, else the default entries."""
    root = Path(__file__).resolve().parent.parent
    registry = route_registry()
    if not (depth_requested(prompt) or re.search(request_signal('research'), prompt, re.I)):
        return []
    return registry.purpose_candidates(root, prompt) or registry.default_candidates(root)


def index_command(*, current=None):
    """Start command for a research request that matches no operation: read the operation index."""
    root = ERS_ROOT
    layout = ['--layout', 'installed'] if root.name == '.agents' else []
    registry = route_registry()
    argv = ['python3', str(root / 'scripts/route_registry.py'), *layout, 'index']
    return registry.command_in(root.parent if layout else root, registry.reader_environment(current) + argv)


def candidate_context(candidates, session, current):
    """Undecided operation: the candidates with their direct read commands, and the index for the rest."""
    root = Path(__file__).resolve().parent.parent
    operations = {row['id']: row['trigger'] for row in
                  route_registry()._read_registry(root, 'registry/operations.json')['operations']}
    lines = ['Start with `' + index_command(current=current) + '`, or read a candidate operation directly:']
    for route in candidates:
        lines.append('- ' + route[0] + ' (' + shorten(operations.get(route[0], '').split('. ')[0].rstrip('.'), 80, placeholder='') + '): `'
                     + route_command(route, session, current=current) + '`')
    return '\n'.join(lines)


def route_command(route, session, *, stage='entry', restore=False, current=None):
    root = ERS_ROOT
    layout = ['--layout', 'installed'] if root.name == '.agents' else []
    selector, *options = route
    argv = ['python3', str(root / 'scripts/route_registry.py'), *layout, 'read', selector, '--session', session]
    if ':' in selector or '.' not in selector:
        argv.extend(['--stage', stage])
    argv.extend(arg for option in options if not option.startswith(('publish-', 'finish-'))
                for arg in ('--condition', option))
    cwd = root.parent if layout else root
    registry = route_registry()
    return registry.command_in(cwd, registry.reader_environment(current) + argv + (['--restore'] if restore else []))


def project_feedback_context(cwd):
    location = Path(cwd).resolve()
    for root in (location, *location.parents):
        if (root / 'project-board.md').is_file():
            here = Path(__file__).resolve().parent
            module_dir = here.parent / 'harness'
            tools = str(module_dir if (module_dir / 'project_board.py').is_file() else here)
            sys.path.insert(0, tools)
            try:
                return conduct.load_component('project_board').feedback_context(root, location)
            except (OSError, ValueError):
                return 'Rerun feedback import | ' + os.path.relpath(root / 'board.md', location)
            finally:
                sys.path.remove(tools)
        if (root / '.git').exists():
            break
    return ''


def curation_hook(cwd, event):
    module = conduct.load_component('research_curation')
    root = module.project_root(cwd)
    try:
        if root:
            if event == 'Stop':
                problems = module.check(root, queue=True)
                if problems:
                    return {'decision': 'block', 'reason': json.dumps(problems, ensure_ascii=False)}
            else:
                return module.hook_context(root, event)
        elif event == 'SessionStart':
            return module.repository_maintenance(cwd)
    except (OSError, ValueError, KeyError) as exc:
        problem = f'Curation: {exc}'
        return {'decision': 'block', 'reason': problem} if event == 'Stop' else problem
    return ''


def writing_record():
    """WRITING.md's all-stage record: the direct-claim rules every research message follows (sent once per session)."""
    directory = Path(__file__).resolve().parent
    for path in (directory.parent / 'runtime/WRITING.md', directory / 'ECON_WRITING.md'):
        if path.is_file():
            record = re.search(r'^\*\*All-stage record\.\*\* (.+)$', path.read_text(encoding='utf-8'), re.M)
            if record:
                return record.group(1).replace('](../', '](')
    return ''


def outlet_module():
    directory = Path(__file__).resolve().parents[1] / 'harness'
    if not (directory / 'outlet.py').is_file():
        return None
    sys.path.insert(0, str(directory))
    try:
        return conduct.load_component('outlet')
    finally:
        sys.path.remove(str(directory))


def formal_report_request(state, cwd):
    return bool(conduct.requested_report_path(state, cwd)) or any(
               conduct.formal_report_requested(prompt, cwd, question=state.get('question_prompt', False))
               for prompt in (state.get('original_prompt', ''), state.get('prompt', '')))


def outlet_genre(state, role, *, genre=None, selector=None, conditions=(), cwd=None):
    route = state.get('entry_route', ())
    selector = selector or next(iter(route), '')
    prompt = state.get('prompt', '')
    if not genre and (selector == 'report-form.all' or
                      formal_report_request(state, cwd or state.get('project') or os.getcwd())):
        return 'work_report'
    # Questions about an existing document do not request another document.
    # A direct genre selection, a reading operation or a request to produce a
    # deliverable still uses its registered form.
    if (not genre and state.get('question_prompt') and '--genre' not in prompt and
            'paper_reading' not in (*route, *conditions) and
            not re.search(r'\b(?:write|draft|create|prepare|deliver|save)\b|作成|執筆|提出|保存|返却', prompt, re.I)):
        return 'freeform'
    if not genre and (selector in {'team.resumption', 'handoff-form.all'} or selector.startswith('conduct:handoff')
                      or re.search(r'引き継ぎ書|handoff (?:brief|document)', prompt, re.I)):
        return 'handoff'
    root = Path(__file__).resolve().parents[1]
    installed = root.name == '.agents'
    # A paper-reading request names the paper it reads; its genre words do not request a new paper.
    output = route_registry().output_genre(root.parent if installed else root,
                                           'installed' if installed else 'source', genre=genre, prompt=prompt,
                                           writing_genres='paper_reading' not in (*route, *conditions))
    if output['genre'] != 'freeform' or genre:
        return output['genre']
    if 'paper_reading' in (*route, *conditions):
        return 'reading_notes'
    for pattern, kind in ((r'データ確認票|data verification sheet', 'data_verification_sheet'),
                          (r'研究引継ぎ要約|research hand-back', 'research_handback'),
                          (r'論文解説|paper reading', 'reading_notes'),
                          (r'スライド|\bslides\b', 'seminar'),
                          (r'\b(?:memo|memorandum)\b|メモ(?:を|に)', 'memo')):
        if re.search(pattern, prompt, re.I):
            return kind
    return 'freeform'


def outlet_context(cwd, session, state, role, *, genre=None, selector=None, conditions=(), payload=None, start=False):
    outlet = outlet_module()
    if outlet is None:
        return ''
    if payload is None:
        current = outlet.client(recorded=state.get('client'))
    else:
        current = state['client'] = outlet.client(payload.get('transcript_path'))
    if not (names := outlet.enabled_names(outlet.settings(), current)):
        return ''
    if state.get('pause') or ('outlet_accepted' in state and not start):
        return ''
    kind = (state.get('outlet_genre') if selector is None else None) or outlet_genre(
        state, role, genre=genre, selector=selector, conditions=conditions, cwd=cwd)
    if kind not in names:
        return ''
    # Ordinary conversation does not need six empty sections. A registered
    # artifact or a specified audit list retains the existing submission path.
    if kind == 'freeform' and not (state.get('delivery_authorities') or
                                   any(row.get('paths') for row in state.get('completion_conditions', ())) or
                                   state.get('outlet_genre')):
        return ''
    name = names[kind]
    if session is None:
        return outlet.instruction('OUTLET_PATH', name)
    root = outlet.project(cwd)
    state['outlet_genre'] = kind
    path = outlet.create(root, session, kind, name)
    return outlet.instruction(path, name)


EXPLORATION = 'Classify the task as 定型 or 探索 and run 探索 tasks through skills/project-work/references/exploration.md.'
PROBLEM_SETTING_ROUTE = 'project-exploration.all'
PROBLEM_SETTING_CONTEXT = (
    'Problem setting is 探索. Follow skills/project-work/references/exploration.md and its Problem-setting answer form.'
)
PROBLEM_SETTING_REQUEST = re.compile(
    r'研究(?:課題|テーマ|の問い)(?:を|の)?[ \t]*(?:(?:いくつか|一つ|ひとつ|[0-9]+つ)[ \t]*)?'
    r'(?:設定|提案|考え|立て|選|決め|探|挙げ|絞)'
    r'|研究(?:課題|テーマ|の問い)は[ \t]*(?:何|どれ|どの)'
    r'|(?:研究の)?問いを[ \t]*(?:立て|設定|提案|考え|選|決め|絞)'
    r'|問題設定(?:を)?[ \t]*(?:して|せよ|し直|行|考え|提案|お願いします)'
    r'|何に取り組(?:む|めば)|何を(?:研究|調べ|検討)(?:すべき|するべき|すれば|るべき|れば|しましょう)'
    r'|\bwhat (?:to (?:study|research|investigate|work on)|should (?:I|we) (?:study|research|investigate|work on))\b'
    r'|\b(?:propose|suggest|formulate|define|develop|choose|pick|find|set|identify|give me|need|come up with)'
    r'(?:[ \t]+[\w\'-]+){0,5}[ \t]+research (?:questions?|topics?)\b'
    r'|\bwhat (?:is|would be) (?:a|one) (?:[\w-]+[ \t]+){0,3}research (?:question|topic)\b',
    re.I,
)


def problem_setting_requested(prompt):
    request = re.sub(r'^\s*\{#econ\}', '', prompt).strip()
    if re.fullmatch(r'(?:問題設定|research questions?|research topics?)[。.!?！？]?', request, re.I):
        return True
    if not PROBLEM_SETTING_REQUEST.search(request):
        return False
    prose = conduct.load_component('slop').fenced_prose(request)
    prose = re.sub(r'^\s*>[^\n]*|「[^」]+」|『[^』]+』|`[^`\n]+`|“[^”]+”|"[^"\n]+"', '', prose, flags=re.M)
    prose = re.sub(r'(?:\bExamples?|例えば|例)\s*[:：][^\n]*', '', prose, flags=re.I)
    return bool(PROBLEM_SETTING_REQUEST.search(prose))


def context_fragments(role, cwd, session, state, event, payload):
    outlet_line = outlet_context(cwd, session, state, role, payload=payload,
                                 start=event == 'UserPromptSubmit' and not state.get('pause'))
    paper_reading = 'paper_reading' in state.get('entry_route', ())
    common = (COORDINATOR.replace('CONDUCT_RUN',
              'python3 ' + shlex.quote(str(ERS_ROOT / 'hooks' / 'conduct.py')) + ' run -- CMD')
              if role == 'coordinator' else (PAPER_READING + ' Use --session ' + shlex.quote(session) + ' for registry reads and finish.'
                                             if paper_reading else POINTER.replace('SESSION', shlex.quote(session))))
    seen = set(state.get('context_seen', ())) if payload.get('source') not in {'compact', 'clear', 'fork'} else set()
    fragments = [common + '\n' + EXPLORATION,
                 FORMAL_REPORT_FORM if formal_report_request(state, cwd) else CONVERSATION_FORM]
    if role == 'research':
        fragments.append(writing_record())
    if event == 'UserPromptSubmit' and (route := state.get('entry_route')):
        fragments.append('Start with `' + route_command(route, session, current=state.get('client')) + '`.')
        if route[0] == 'econ-workflow':
            fragments.append('担当する操作か、今回納める成果物を指定してください。')
        if route[0] == 'team.resumption':
            fragments.append('Use conduct:handoff-brief via runtime/HANDOFF.md.')
        if route[-1].startswith(('publish-', 'finish-')):
            fragments.append(f'Finish with `{route[-1]}`.')
        elif route[0] == 'econ-writing:explain' and role == 'research' and not paper_reading:
            fragments.append(f'Finish with `{CHECK_SCRIPT} finish --claim-record` and the marked writer draft.')
    elif event == 'UserPromptSubmit' and role == 'research' and not paper_reading and state.get('entry_candidates'):
        fragments.append(candidate_context(state['entry_candidates'], session, state.get('client')))
    fragments.sort(key=lambda part: not part.startswith('Start with `'))
    new = [part for part in fragments if sha(part) not in seen]
    state['context_seen'] = sorted(seen | {sha(part) for part in fragments})
    lines = new or [role.capitalize() + ' role.']
    if event in ('SessionStart', 'UserPromptSubmit'):
        lines.insert(0, 'Today: ' + datetime.now().astimezone().strftime('%Y-%m-%d (UTC%z)') + '.')
    label = role.capitalize() + ' role.'
    if event == 'UserPromptSubmit' and new and not any(part.startswith(label) for part in new):
        lines.insert(1, label)
    if outlet_line:
        lines.append(outlet_line)
    if event == 'UserPromptSubmit' and state.get('problem_setting'):
        lines.append(PROBLEM_SETTING_CONTEXT)
    lines.append(depth_instruction(state.get('depth', False)))
    if feedback := project_feedback_context(cwd):
        lines.append(feedback)
    if materials := curation_hook(cwd, event):
        lines.append(materials)
    if role == 'research' and not paper_reading and (event == 'SessionStart' or state.get('resuming')):
        registered = Path(state['worksheet']) if state.get('worksheet') else None
        if registered and registered.is_file():
            header = worksheet_header(registered.read_text(encoding='utf-8'))
            status = label_value(header, 'Status').lower()
            lines.append(f'Registered worksheet: {registered} ({status}, step {label_value(header, "Current step")}).')
            if status == 'closed' and not answer_problem(registered):
                lines.append('Saved answer: ' + str(answer_paths(registered)[0]))
            elif status == 'open':
                lines.append('Next action: ' + label_value(header, 'Next action'))
                if state.get('reader_restore'):
                    lines.append('Restore with `' + state['reader_restore'] + '`.')
        elif event == 'SessionStart':
            pending = open_worksheets(cwd)
            if pending:
                lead = ' Open worksheets (resume from their next action): '
                limit = max(0, 1600 - len('\n'.join(lines)) - 1)
                lines.append((lead + ' | '.join(pending))[:limit])
    return '\n'.join(lines)


SECTIONS = ['1. Situation and stakes', '2. Question', '3. Model', '4. Estimand and identification',
            '5. Execution', '6. Interpretation and decision', '7. Expression']
EDIT_TOOLS = {'Write', 'Edit', 'MultiEdit', 'NotebookEdit', 'apply_patch'}
MAX_STOP_BLOCKS = 3
CLOSED_WORKSHEET = {'Status': 'closed', 'Current step': '7', 'Next action': 'none'}


SEQUENTIAL_ASK = re.compile(
    r'\b(?:no subagents|without subagents|no child agents|do not (?:start|spawn|use) '
    r'(?:any )?(?:subagents|child agents)|one agent|run sequentially)\b'
    r'|(?:子|サブ)[ -]?エージェント(?:の起動)?(?:は|を)?(?:起動)?(?:禁止|しない)'
    r'|逐次実行|同時実行数\s*1', re.I)


def sequential_requested(prompt):
    """An affirmative instruction to work sequentially; quotations, negations and explanations of the rule are not one."""
    return any(conduct.asked(sentence, SEQUENTIAL_ASK) for sentence in conduct.request_sentences(prompt))


CODE_FILE = r'[\w./-]+\.(?:py|sh|R|js|ts|json|toml|ya?ml|cfg|ini)\b'
EDITING_ASK = re.compile(
    r'実装|改修|リファクタ|コミット|ビルド|バグ|不具合|デバッグ'
    r'|(?:コード|ファイル|スクリプト|設定|リポジトリ|フック|テスト|関数|モジュール|README|hooks?|harness|' + CODE_FILE + r')'
    r'\s*(?:を|の|に).*(?:編集|修正|直す|直し|変更|作成|削除|移動|更新|整え|書き換え|書き直|改良|改善|追加)'
    r'|\b(?:commit|refactor|build)\b|\b(?:fix|edit|update|create|implement|move|delete|rename)\b'
    r'.*\b(?:code|scripts?|files?|repository|hooks?|harness|plugins?|templates?|profile|manifest|registry)\b', re.I)


def editing_requested(prompt):
    """An affirmative code or file operation; negations, quotations and explanations are not one."""
    return any(conduct.asked(sentence, EDITING_ASK) for sentence in conduct.request_sentences(prompt))


def delegation_tool(name):
    return str(name).rsplit('__', 1)[-1].split('.')[-1].lower() in {
        'agent', 'task', 'spawn_agent', 'followup_task', 'start_agent'}



def depth_requested(prompt):
    return prompt.lstrip().startswith('{#econ}')


def depth_instruction(depth):
    if depth:
        return 'R1 depth is on for this turn. Treat the leading {#econ} as a switch and reason from the request that follows it.'
    return 'R1 depth is off for this turn.'


CODEX_HOOK_KEYS = frozenset({'decision', 'reason', 'continue', 'stopReason', 'systemMessage',
                             'suppressOutput', 'hookSpecificOutput'})


def state_path(session):
    base = Path(os.environ.get('PLUGIN_DATA') or os.environ.get('CLAUDE_PLUGIN_DATA')
                or Path.home() / '.local' / 'state' / 'econ-harness')
    return base / (hashlib.sha256(str(session).encode('utf-8')).hexdigest()[:32] + '.json')


class StateError(ValueError):
    """The session state file is corrupt or cannot be written; the hook reports it as an input error."""


def load_state(session):
    path = state_path(session)
    try:
        text = path.read_text(encoding='utf-8')
    except FileNotFoundError:
        return {'start': 0.0, 'blocks': 0}
    except (OSError, UnicodeError) as error:
        raise StateError(f'session state unreadable: {path}: {error}. Restore its readable UTF-8 JSON object contents and permissions, then repeat the same --session command.') from error
    try:
        value = json.loads(text)
    except ValueError as error:
        raise StateError(f'session state corrupt: {path}: {error}. Restore the valid UTF-8 JSON object for the same session from its saved state, then repeat the command.') from error
    if not isinstance(value, dict):
        raise StateError(f'session state corrupt: {path}: expected a JSON object')
    return value


def save_state(session, state):
    path = state_path(session)
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, prefix=path.name + '.',
                                         suffix='.tmp', delete=False) as handle:
            temporary = handle.name
            handle.write(json.dumps(state))
        os.replace(temporary, path)
    except (OSError, TypeError, ValueError) as error:
        if temporary:
            try:
                os.unlink(temporary)
            except OSError:
                pass
        raise StateError(f'session state not saved: {path}: {error}. Ensure its parent directory is writable and the session state is JSON-serializable; repeat the command for the same session.') from error


REVISION_REQUEST = re.compile(
    r'^\s*(?:\{#econ\}\s*)?[/$]?econ-writing(?:[: ]+)revise(?=\s|$)', re.I)


def revision_prompt_payload(payload):
    """Map an explicit native-host prompt to the structured registration request.

    For example: econ-writing revise "work/paper draft.md" followed by a
    revision: {"task_id":"paper-review","draft":"work/paper draft.md"} line.
    A record mentioned outside that operation does not initiate registration.
    """
    prompt = payload.get('prompt')
    match = REVISION_REQUEST.match(prompt) if isinstance(prompt, str) else None
    if not match or 'revision' in payload:
        return payload
    records = list(conduct.records(prompt, 'revision'))
    if not records:
        return payload
    if len(records) != 1 or not records[0]:
        return {**payload, 'revision': {'action': 'invalid'}}
    options = dict(records[0])
    command_target = prompt[match.end():].split('\n', 1)[0].strip()
    action = options.setdefault('action', 'end' if command_target == 'end' else 'start')
    if command_target == 'end':
        if action != 'end':
            return {**payload, 'revision': {'action': 'invalid'}}
    elif command_target:
        if command_target[0] in ('"', "'", '`'):
            end = command_target.find(command_target[0], 1)
            if end < 0 or command_target[end + 1:].strip():
                return {**payload, 'revision': {'action': 'invalid'}}
            command_target = command_target[1:end]
        if action != 'start' or options.get('original', command_target) != command_target:
            return {**payload, 'revision': {'action': 'invalid'}}
        options['original'] = command_target
    return {**payload, 'revision': options}


def revision_hook(event, root, state, payload, *, store=None):
    """Use the existing task binding; never make a revision check a global gate."""
    if event not in {'UserPromptSubmit', 'Stop', 'PreToolUse', 'Finish', 'Revision'}:
        return {}
    request = payload.get('revision')
    explicit = isinstance(request, dict) or (event == 'UserPromptSubmit' and REVISION_REQUEST.match(
        str(payload.get('prompt') or '')))
    registered = state.get('revision_task_id') or state.get('revision_registrations')
    if not (explicit or registered or state.get('state_binding') or state.get('active_task')):
        return {}
    try:
        root = Path(root).resolve()
        module = conduct.load_component('codex_hooks')
        report = module.revision_event(event, root, state, payload, store=store)
        if not isinstance(report, dict) or report.get('status') == 'no-op':
            return {}
        if report.get('status') == 'error' and not (explicit or registered):
            return {}
        return report
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError, RuntimeError, StopIteration):
        # Never echo an exception from a private manuscript, source or payload.
        return {'status': 'error', 'reason': 'revision-hook-failed',
                'message': "Revision registration failed. Check the revision JSON object's action, task_id and file paths "
                           "and the registered task store; rerun python3 hooks/check.py revision --session SESSION "
                           "--root ROOT --store STORE < REQUEST.json after correcting the registered inputs."} if explicit or registered else {}


def revision_previous_body(state, cwd, payload):
    """For an explicit revise, reuse the preceding verified answer, not a new snapshot."""
    request = payload.get('revision')
    prompt = str(payload.get('prompt') or '')
    match = REVISION_REQUEST.match(prompt)
    explicit = (request.get('action') == 'start' if isinstance(request, dict)
                else match and not prompt[match.end():].split('\n', 1)[0].strip())
    if (not explicit or payload.get('previous_body') is not None
            or isinstance(request, dict) and any(request.get(key) is not None
                     for key in ('original', 'previous_body', 'sources', 'source_bodies', 'document_id'))
            or state.get('project') != str(Path(cwd).resolve()) or not state.get('worksheet')):
        return payload
    try:
        worksheet = Path(state['worksheet']).resolve()
        root = Path(cwd).resolve()
        if not worksheet.is_relative_to(root):
            return payload
        answer, receipt = answer_paths(worksheet)
        if any(not path.resolve().is_relative_to(root) for path in (answer, receipt)) or answer_problem(worksheet):
            return payload
        body = answer.read_bytes().decode('utf-8')
        if isinstance(request, dict):
            return {**payload, 'revision': {**request, 'previous_body': body}}
        return {**payload, 'previous_body': body}
    except (OSError, ValueError, TypeError):
        return payload


def revision_response(event, result, revision):
    """Append an advisory observation without replacing prior hook decisions."""
    if not revision:
        return result
    message = 'Revision check: ' + json.dumps(revision, ensure_ascii=False)
    result = {**result, 'revision': revision}
    if event == 'UserPromptSubmit':
        output = result.setdefault('hookSpecificOutput', {'hookEventName': event})
        output['additionalContext'] = '\n'.join(filter(None, (output.get('additionalContext'), message)))
    elif event == 'Stop':
        result['systemMessage'] = '\n'.join(filter(None, (result.get('systemMessage'), message)))
    elif event == 'PreToolUse' and revision.get('status') in {'mismatch', 'unverified', 'ambiguous'}:
        # Only a related, explicit submission yields these statuses. An exact
        # match never grants posting permission or overrides an existing denial.
        output = result.setdefault('hookSpecificOutput', {'hookEventName': event})
        if output.get('permissionDecision') != 'deny':
            output.update(permissionDecision='deny', permissionDecisionReason=message)
    return result


# Explicit revision review is a projection of the existing detectors, not a
# second manuscript, difference or author-decision store.
REVISION_REVIEW_FORMAT = 'ers-revision-review-v1'
REVISION_CHECKS = ('lint-original', 'lint-draft', 'difference', 'meaning', 'evidence')
REVISION_ROOT = Path(__file__).resolve().parent.parent


def revision_modules():
    directory = str(REVISION_ROOT / 'harness')
    if directory not in sys.path:
        sys.path.insert(0, directory)
    import slop
    return slop


def revision_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def revision_hash(value):
    return sha(revision_json(value))


def revision_path(root, name, *, prose=False, libraries=(), output=False):
    slop = revision_modules()
    if prose and not output:
        return slop.review_input_path(name, root, libraries)
    # The R1 text reader owns manuscript admission. JSON/result refs use the
    # same work/data boundary, including the lexical and real path.
    path = root / name
    from pathlib import PureWindowsPath
    if PureWindowsPath(str(name)).drive and os.name != 'nt':
        raise ValueError("foreign revision path: Use a project-relative path or an absolute path valid on the current host for the revision request's input or output path.")
    target = path.resolve(strict=not output)
    forbidden = {'private-config', 'config', 'credentials', 'credential', 'secrets', 'secret',
                 'passwords', 'password', 'tokens', 'token', 'id_rsa', 'id_ed25519',
                 'api-key', 'api_key', 'settings', 'auth', 'authentication'}
    for base in ([root / 'work'] if output else [root / 'work', root / 'data']):
        if base.resolve() != base or not path.is_relative_to(base) or not target.is_relative_to(base):
            continue
        parts = path.relative_to(base).parts + target.relative_to(base).parts
        if any(part.startswith('.') or Path(part).stem.lower() in forbidden for part in parts):
            break
        if (output and target.suffix == '.json' and not path.is_symlink() and target.parent.is_dir()
                or not output and target.is_file()):
            return target
    raise ValueError('revision path outside authorized work/data or hidden/settings path: Use an existing regular file under the project work/ or data/ directory for a revision input; for --output or --revision-output use a distinct .json path in work/ with an existing parent directory. Keep both paths and resolved targets out of hidden/settings paths.')


def revision_read(root, value, *, libraries=()):
    slop = revision_modules()
    spec = {'path': value} if isinstance(value, str) else value
    if not isinstance(spec, dict) or ('path' in spec) == ('body' in spec):
        raise ValueError('give a path or a UTF-8 body')
    if 'path' in spec:
        path = revision_path(root, spec['path'], prose=True, libraries=libraries)
        raw = slop.local_checks_module().regular_bytes(path)
        name = str(path)
        ref = {'path': str(path), 'sha256': hashlib.sha256(raw).hexdigest()}
    else:
        if not isinstance(spec['body'], str):
            raise ValueError('inline manuscript must be text')
        raw = spec['body'].encode('utf-8')
        name = spec.get('name', 'stdin.md')
        if Path(name).name != name or Path(name).suffix.lower() not in slop.PROSE:
            raise ValueError('invalid inline manuscript name: Set the inline manuscript object\'s name to a basename ending in .md, .qmd, .tex or .txt, e.g. "stdin.md".')
        ref = {'name': name, 'sha256': hashlib.sha256(raw).hexdigest(), 'inline': True}
    if len(raw) > slop.local_checks_module().MAX_BYTES or b'\x00' in raw:
        raise ValueError("revision input exceeds text limit or contains NUL: Keep the revision request's original, draft and sources body/path inputs at or below 16 MiB and encode them as UTF-8 text without NUL characters.")
    if spec.get('sha256', ref['sha256']) != ref['sha256']:
        raise ValueError('revision input hash differs: Match sha256 in the original, draft or sources entry to the SHA-256 of the exact UTF-8 body or file bytes, or select the registered version that has the stated hash.')
    return raw.decode('utf-8'), name, ref


def revision_dependency_files(check):
    # These are the owners actually used by each unit, not the whole policy
    # manifest or an unrelated reader profile. Selector values are bound below.
    common = ('harness/slop.py', 'harness/local_checks.py', 'quality/slop_rules.json',
              'quality/lexicon_whitelist.json')
    lint = common + ('harness/japanese_check.py', 'harness/genre_structures.py',
                     'registry/genre_structures.json')
    diff = common + ('harness/revision_diff.py', 'harness/research_artifacts.py',
                     'harness/regulated_prose.py', 'harness/claim_record.py', 'harness/japanese_check.py')
    files = (('harness/paragraph.py', 'harness/sentence_annotation.py',
              'harness/genre_structures.py', 'registry/genre_structures.json', 'harness/state.py')
             if check == 'paragraph' else lint if check.startswith('lint-') else diff if check == 'difference'
             else ('harness/claim_record.py', 'harness/sentence_annotation.py') if check == 'meaning'
             else ('harness/research_evidence.py', 'harness/research_artifacts.py',
                   'harness/paragraph.py', 'harness/state.py', 'harness/codex_hooks.py',
                   'harness/research_search.py', 'harness/claim_record.py'))
    return ('hooks/check.py', *files)


def revision_dependencies(check, root, options, project=None):
    rows = {name: hashlib.sha256((REVISION_ROOT / name).read_bytes()).hexdigest()
            for name in revision_dependency_files(check) if (REVISION_ROOT / name).is_file()}
    if check.startswith('lint-'):
        project = project or revision_modules().resolve(root, options.get('lexicon'))
        rows['project-lexicon'] = project['sha256']
    rows['selection'] = revision_hash({key: options.get(key) for key in
                                      ('genre', 'profile', 'field', 'required_headings', 'selection')})
    rows['hand-rules-only'] = os.environ.get('ERS_SLOP_HAND_ONLY') == '1'
    return rows


def revision_contract_refs(root, value, refs):
    """Pin the existing evidence contract's file references without reading unrelated paths."""
    if isinstance(value, list):
        for row in value:
            revision_contract_refs(root, row, refs)
    elif isinstance(value, dict):
        if 'path' in value and 'sha256' in value:
            path = revision_path(root, value['path'])
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != value['sha256']:
                raise ValueError('revision evidence reference hash differs: For each evidence_contract or contract reference, select path and sha256 for the same exact saved file bytes; restore the version the contract records or regenerate the authorized contract from the current registered evidence.')
            refs[str(path)] = digest
        for row in value.values():
            revision_contract_refs(root, row, refs)


def revision_registration(root, request):
    if not request.get('registration'):
        return None, None
    revision_modules()
    import state as owner
    import codex_hooks
    selection = request['registration']
    store = Path(selection.get('store', '.agents/state/team.json'))
    if store.parts[:2] != ('.agents', 'state'):
        raise ValueError('select an existing revision task state store: Set registration.store to an existing task-state file below .agents/state/ in the selected project, for example ".agents/state/team.json".')
    path = root / owner.relative(root, store.as_posix())
    task = codex_hooks._read_state_store(path)['tasks'][selection['task_id']]
    registered = owner._active_revisions(task, selection['registration_id'])
    if len(registered) != 1:
        raise ValueError('select a unique active revision registration: Set registration.task_id and registration.registration_id to identifiers resolving to exactly one active revision in the chosen registration.store.')
    registration = registered[0]
    status = owner.revision_status(root, task, registration_id=registration['registration_id'])
    if status.get('status') in ('no-op', 'ambiguous', 'error') or any(
            reason in status.get('stale', []) for reason in ('original-changed', 'sources-changed', 'draft-unavailable')):
        raise ValueError('registered revision input differs or is unavailable: For registration.task_id and registration.registration_id, restore the registered original and sources and the available draft; select the active registration for those file versions.')
    return registration, status


def revision_run_record(root, request):
    """Read the already owned, validated ParagraphRun; do not resume or mutate it."""
    registered, _ = revision_registration(root, request)
    if registered:
        if request.get('paragraph_state') not in (None, registered['paragraph_state']):
            raise ValueError('selected paragraph state differs from registration: Set paragraph_state in the revision request to the paragraph_state path in the selected registration, or omit it to use that registered path.')
        import state as owner
        return owner._revision_run(root, registered)
    if not request.get('paragraph_state'):
        return None
    revision_modules()
    from paragraph import ParagraphRun
    path = root / request['paragraph_state']
    resolved = path.resolve(strict=True)
    if (not resolved.is_relative_to(root) or path.is_symlink()
            or not (resolved.is_relative_to(root / 'work')
                    or resolved.is_relative_to(root / '.agents/state'))):
        raise ValueError('paragraph state outside project: Set paragraph_state to a nonsymlink state file in work/ or .agents/state/ within the selected project.')
    if resolved.is_relative_to(root / 'work'):
        revision_path(root, str(path))
    return ParagraphRun.load(resolved, resume=False)


def revision_units_from_run(run, body, path, *, revision=None):
    """Read W6's existing output spans; never infer alignment from matching phrases."""
    if 'sentence_annotations' not in run.state:
        return None
    from genre_structures import render_units
    from sentence_annotation import current
    rows, source_format = run._record_rows(revision, public=True)
    format_name = {'.tex': 'latex', '.qmd': 'quarto'}.get(Path(path).suffix.lower(), 'markdown')
    rendered = render_units(rows, format_name, source_format=source_format)
    if rendered['text'] != body:
        return None
    units = {r['unit_id']: r for r in rows}
    annotation = current(run.state['sentence_annotations'], revision)
    spans = []
    for span in rendered['spans']:
        row = units[span['unit_id']]
        if row['kind'] not in ('sentence', 'heading') or span['end'] <= span['start']:
            continue
        if any(r['parent_id'] == row['unit_id'] for r in rows):
            continue
        # R4 can only read intent for an unchanged, exact unit text.
        text = body[span['start']:span['end']]
        if text != row['text'] or text != annotation['units'][row['unit_id']]['text']:
            continue
        spans.append({**{k: row[k] for k in ('unit_id', 'generation', 'kind', 'paragraph_id')},
                      'claim_ids': row.get('claim_ids', []), 'start': span['start'], 'end': span['end'],
                      'text': text, 'level': row.get('attributes', {}).get('level')})
    return {'units': spans, 'annotations': annotation, 'format': format_name,
            'revision': revision or len(run.state['sentence_annotations']['history']),
            'body_sha256': sha(body)}


def revision_detector(check, payload):
    """One invocation per detector unit, inside a subprocess with a shared deadline."""
    slop = revision_modules()
    root, options = Path(payload['root']), payload['options']
    old, new = payload['old'], payload['new']
    if check.startswith('lint-'):
        side = 'old' if check == 'lint-original' else 'new'
        project = slop.resolve(root, options.get('lexicon'))
        return slop.review_report(payload[side], payload[side + '_path'], project,
                                  **{k: options[k] for k in ('genre', 'profile', 'field',
                                     'required_headings', 'selection') if k in options})
    if check == 'difference':
        from revision_diff import compare_revisions
        return compare_revisions(old, new, old_path=payload['old_path'], new_path=payload['new_path'],
                                 contract=payload.get('contract'),
                                 **{k: options[k] for k in ('genre', 'profile', 'old_units', 'new_units',
                                     'required_ids', 'summary', 'intended_conversion', 'old_citations',
                                     'new_citations', 'anonymized') if k in options})
    if check == 'meaning':
        from claim_record import review_revision_meaning
        return review_revision_meaning(payload['difference'], **{k: options[k] for k in
            ('old_annotations', 'new_annotations', 'adopted_claims', 'aliases', 'brief', 'decision_refs')
            if k in options})
    if check == 'evidence':
        if payload.get('evidence_contract') is not None:
            from research_evidence import compare_revision_evidence
            return compare_revision_evidence(payload['evidence_contract'], root, payload['draft_ref'],
                                             payload['difference'], **{k: options[k] for k in
                ('source_metadata', 'target_context', 'expected_manifest_sha256') if k in options})
        # R5's nonpersistent source-only diagnostic reuses the established
        # quantities reader. A raw occurrence is not an adopted source binding.
        from state import _transient_revision
        return _transient_revision(root, {}, {'mode': 'compose', 'sources': []}, None,
                                   draft_body=new, source_bodies=payload['source_bodies'])
    raise ValueError('unknown revision detector: Use one of lint-original, lint-draft, difference, meaning or evidence in the detector check argument; invoke revision review through python3 hooks/check.py revise-check --root ROOT --request REQUEST.json.')


_REVISION_WORKER = []


def revision_worker_close():
    while _REVISION_WORKER:
        proc = _REVISION_WORKER.pop()
        if proc.poll() is None:
            proc.kill()
        proc.wait()


def revision_worker_call(check, payload, remaining):
    """Run one detector in a resident subprocess, so the heavy imports load once per review."""
    import selectors
    import subprocess
    if not _REVISION_WORKER or _REVISION_WORKER[0].poll() is not None:
        import atexit
        revision_worker_close()
        atexit.register(revision_worker_close)
        _REVISION_WORKER.append(subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), '_revision-worker'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL))
    proc = _REVISION_WORKER[0]
    proc.stdin.write((json.dumps({'check': check, 'payload': revision_json(payload)}) + '\n').encode('utf-8'))
    proc.stdin.flush()
    with selectors.DefaultSelector() as sel:
        sel.register(proc.stdout, selectors.EVENT_READ)
        if not sel.select(max(0.001, remaining)):
            revision_worker_close()
            raise subprocess.TimeoutExpired('_revision-worker', remaining)
    line = proc.stdout.readline()
    if not line:
        revision_worker_close()
        return None
    reply = json.loads(line.decode('utf-8'))
    return json.loads(reply['value']) if reply['ok'] else None


def revision_worker_serve():
    for line in sys.stdin.buffer:
        request = json.loads(line.decode('utf-8'))
        try:
            value = revision_json(revision_detector(request['check'], json.loads(request['payload'])))
            reply = {'ok': True, 'value': value}
        except Exception:
            # No private text from a failing detector.
            reply = {'ok': False}
        sys.stdout.buffer.write((json.dumps(reply) + '\n').encode('utf-8'))
        sys.stdout.buffer.flush()


def revision_execute(check, payload, remaining):
    import subprocess
    started = time.monotonic()
    try:
        result = revision_worker_call(check, payload, remaining)
        if result is None:
            return 'error', None, 'detector-failed', time.monotonic() - started
        status = 'executed'
        if (check.startswith('lint-') and any(row.get('severity') == 'error'
                for row in result['diagnostics'] + result['lexicon']['diagnostics'])):
            status = 'partial'
        if check == 'evidence' and payload.get('evidence_contract') is None:
            status = 'partial'
        return status, result, None if status == 'executed' else 'incomplete-detector-coverage', time.monotonic() - started
    except subprocess.TimeoutExpired:
        return 'timeout', None, 'total-deadline', time.monotonic() - started
    except (OSError, ValueError, TypeError, KeyError):
        return 'error', None, 'detector-output-unavailable', time.monotonic() - started


def revision_locations(value):
    rows = value if isinstance(value, list) else [value]
    return [row for row in rows if isinstance(row, dict)]


def revision_overlap(place, hunk):
    from revision_diff import intersects
    return intersects(place, hunk)


def revision_index(report):
    """Index native findings with version-bound refs and all related R3 hunks."""
    from revision_diff import intersects
    checks = report['checks']
    diff = checks['difference'].get('result') or {}
    pairs, hunks = diff.get('correspondence', []), diff.get('hunks', [])
    rows = []
    for check, entry in checks.items():
        result = entry.get('result') or {}
        findings = result.get('findings', []) if check == 'evidence' else result.get('candidates', [])
        for n, candidate in enumerate(findings):
            native = candidate.get('candidate_id') or candidate.get('id') or candidate.get('finding_id') or str(n)
            # Use the native expression ID verbatim so W19 can refer to it.
            ref = native if candidate.get('candidate_id') else revision_hash([report['version_sha256'], check, native])
            kind = candidate.get('kind', 'expression')
            rule = candidate.get('rule_id') or candidate.get('subkind') or kind
            severity = ('block' if candidate.get('severity') == 'block' or candidate.get('status') == 'contradiction'
                        else 'candidate_info' if (candidate.get('severity') == 'info' and kind != 'expression'
                            or check == 'evidence' and candidate.get('status') == 'candidate'
                            and not any(q.get('finding_id') == native for q in result.get('unresolved', [])))
                        else 'review')
            locations = {side: revision_locations(candidate.get(side)) for side in ('old', 'new')}
            if check.startswith('lint-'):
                locations['old' if check == 'lint-original' else 'new'] = [candidate]
            for side in locations:
                locations[side] = [{**p, 'raw_start': p.get('raw_start', p.get('start')),
                                    'raw_end': p.get('raw_end', p.get('end'))} for p in locations[side]
                                   if type(p.get('raw_start', p.get('start'))) is int
                                   and type(p.get('raw_end', p.get('end'))) is int]
            for side in locations:
                for place in locations[side]:
                    if 'line' not in place:
                        covering = next((u for pair in pairs for u in pair[side] if u['raw_start'] <= place['raw_start'] < u['raw_end']), None)
                        if covering:
                            place['line'] = covering['line']
            related = {h['id'] for h in hunks for side in locations for place in locations[side]
                       if intersects(place, h[side])}
            related.update(candidate.get('hunk_ids', []))
            units = {side: [u for pair in pairs for u in pair[side] if any(
                u['raw_start'] < p['raw_end'] and p['raw_start'] < u['raw_end'] for p in locations[side])]
                     for side in locations}
            ids = {side: sorted({i for u in units[side] for i in u.get('claim_ids', [])}) for side in locations}
            priority = (0 if kind == 'claim' and not re.search('population|condition|quantif', rule)
                        or re.search('causal|certainty|polarity|actor', rule) else
                        1 if kind in ('quantity', 'registered', 'number') and rule not in ('population', 'period')
                        or 'quantity' in rule else
                        2 if re.search('population|period|condition|quantif|scope', rule) else 3)
            rows.append({'candidate_id': ref, 'detector_id': native, 'report_id': report['report_id'],
                         'version_sha256': report['version_sha256'], 'check': check,
                         'detail_path': f'$.checks.{check}.result.{"findings" if check == "evidence" else "candidates"}[{n}]',
                         'classification': severity, 'kind': kind, 'rule': rule, 'priority': priority,
                         'reason': candidate.get('reason') or candidate.get('basis') or candidate.get('status', kind),
                         'locations': {s: [{k: p[k] for k in ('line', 'end_line', 'raw_start', 'raw_end') if k in p}
                                           for p in locations[s]] for s in locations},
                         'sentences': {s: [{'number': u['index']+1, 'ids': u.get('ids', []), 'generation': u.get('generation')} for u in units[s]]
                                       for s in locations}, 'claim_ids': ids,
                         'hunk_ids': [h['id'] for h in hunks if h['id'] in related],
                         'text': candidate.get('text') if check.startswith('lint-') else None})
    return sorted(rows, key=lambda r: (r['priority'], r['classification'] != 'block', r['check'], r['detector_id']))


def revision_adjudication(run, report):
    """Read W19 comments under their own version checks; never record a new decision."""
    if run is None:
        return {'comments': [], 'kept_candidates': [], 'meaning_approval': 'not-established'}
    status = run.revision_status()
    events = run.state.get('writing_review', {}).get('events', [])
    # The existing projection includes diagnostics and external candidate refs.
    comments = [run.comment_status(e['comment_id']) for e in events if e['event'] == 'comment']
    by_id = {row['candidate_id']: row for row in report['candidate_index']}
    # Unchanged raw bytes can produce the same native lint ID on both sides.
    # W19's retained-expression decision refers to the current draft.
    by_id.update({row['candidate_id']: row for row in report['candidate_index']
                  if row['check'] == 'lint-draft'})
    attached = [c for c in comments if c['diagnostic_id'] in by_id]
    kept = []
    for c in attached:
        row = by_id[c['diagnostic_id']]
        units = row.get('sentences', {}).get('new', [])
        known = [u for u in units if u['ids']]
        bound = not known or any(c['target']['id'] in u['ids'] and
                                 u.get('generation') in (None, c['target']['generation']) for u in known)
        if c['status'] == 'rejected' and c['current'] and bound and row['check'] == 'lint-draft':
            decisions = [e for e in events if e.get('comment_id') == c['comment_id'] and e['event'] == 'reject']
            if decisions and decisions[-1]['sha256'] == c['latest_sha256']:
                e = decisions[-1]
                kept.append({'candidate_id': row['candidate_id'], 'text': row['text'], 'rule': row['rule'],
                             'locations': row['locations'], 'reason': e['reason'], 'evidence': e.get('evidence'),
                             'comment_id': c['comment_id'], 'decision_sha256': e['sha256'], 'target': c['target']})
    return {'comments': attached, 'writing_review': status, 'kept_candidates': kept,
            'meaning_approval': 'not-established'}


def revision_counts(checks):
    from collections import Counter
    counts = []
    for check in ('lint-original', 'lint-draft'):
        result = checks[check].get('result')
        counts.append(Counter(c['rule_id'] for c in result['candidates']) if result is not None else None)
    keys = set().union(*(c for c in counts if c is not None))
    return {k: {'before': counts[0][k] if counts[0] is not None else None,
                'after': counts[1][k] if counts[1] is not None else None} for k in sorted(keys)}


def revise_check(root, request, *, body=None, replay_budget=None):
    """Read-only explicit finish detector; result includes private manuscript spans."""
    started = time.monotonic()
    root = Path(root).resolve(strict=True)
    if not isinstance(request, dict):
        raise ValueError('revision request must be an object')
    options = dict(request.get('options', {}))
    for key in ('genre', 'profile', 'field', 'lexicon'):
        if key in request:
            options[key] = request[key]
    options.setdefault('genre', 'paper')
    options.setdefault('profile', 'specialist')
    libraries = tuple((root / p).absolute() for p in request.get('libraries', []))
    if any(not p.is_dir() for p in libraries):
        raise ValueError('revision library missing: Set libraries in the revision request to existing authorized manuscript directory paths.')
    registration, registration_status = revision_registration(root, request)
    snapshot = None
    if registration:
        if registration['mode'] != 'rewrite':
            raise ValueError('two-manuscript review requires a registered rewrite: Select registration.task_id and registration.registration_id for an active rewrite registration when reviewing two manuscripts.')
        if (registration['original'] is None or registration['original'] == registration['draft']) and 'original' not in request:
            import base64
            import state as owner
            pinned = owner._revision_run(root, registration).manuscript_snapshot(registration['identity']['revision'])
            raw = base64.b64decode(pinned['value']['original_bytes'])
            old_path = registration['original'] or 'previous.md'
            snapshot = {'snapshot_sha256': pinned['sha256'], 'name': old_path,
                        'sha256': hashlib.sha256(raw).hexdigest()}
            old, old_ref = raw.decode('utf-8'), snapshot
        request = {**request, **({'original': request.get('original', registration['original'])} if not snapshot else {}),
                   'draft': request.get('draft', registration['draft']),
                   'sources': request.get('sources', {p: {'path': p, 'sha256': h}
                                                     for p, h in registration['sources'].items()})}
    if snapshot is None:
        old, old_path, old_ref = revision_read(root, request['original'], libraries=libraries)
    new, new_path, new_ref = revision_read(root, request.get('draft', {'body': body}), libraries=libraries)
    if registration and (old_ref['sha256'] != registration['original_hashes']['bytes_sha256']
                         or new_ref['sha256'] != registration_status['draft_hashes']['bytes_sha256']):
        raise ValueError("selected input differs from registered original or draft: Set original and draft paths or hashes in the revision request to the selected registration's original and current draft versions.")
    if body is not None and new.rstrip('\r\n') != body:
        raise ValueError('review draft differs from finish body: Set draft in the revision request to the manuscript body supplied to finish, matching its contents before trailing line endings.')
    timeout = request.get('timeout', 90)
    if type(timeout) not in (int, float) or not 0 < timeout < float('inf'):
        raise ValueError('positive total timeout required: Set timeout in the revision request to a positive finite number of seconds, e.g. 90.')
    deadline = request.get('deadline') or (registration['deadline'] if registration else None)
    if deadline is not None:
        from datetime import datetime, timezone
        limit = datetime.fromisoformat(deadline)
        if limit.tzinfo is None:
            raise ValueError('revision deadline requires timezone')
        if registration:
            limit = min(limit, datetime.fromisoformat(registration['deadline']))
            deadline = limit.isoformat()
        timeout = min(timeout, max(0, (limit - datetime.now(timezone.utc)).total_seconds()))
    if replay_budget is not None:
        timeout = replay_budget
    max_attempts = request.get('max_attempts', registration['max_runs'] if registration else None)
    if max_attempts is not None and (type(max_attempts) is not int or max_attempts < 1):
        raise ValueError("positive maximum revision count required: Set max_attempts in the revision request to an integer of at least 1, within the registration's run limit.")
    if registration:
        max_attempts = min(max_attempts or registration['max_runs'], registration['max_runs'])
    sources, source_bodies = {}, []
    for key, spec in request.get('sources', {}).items():
        text, _, ref = revision_read(root, spec, libraries=libraries)
        if ref['sha256'] in (old_ref['sha256'], new_ref['sha256']):
            raise ValueError('manuscript cannot be its own independent evidence: Select files or bodies in sources whose SHA-256 hashes differ from both original and draft; use independent source documents.')
        sources[key] = ref
        source_bodies.append(text)
    if registration and {str(Path(ref['path']).relative_to(root)): ref['sha256']
                         for ref in sources.values() if 'path' in ref} != registration['sources']:
        raise ValueError('selected sources differ from registration: Set sources in the revision request to the exact registered relative source paths and SHA-256 values.')
    contract = request.get('contract')
    evidence = request.get('evidence_contract')
    extra_refs = {}
    for label, value in [('contract', contract), ('evidence_contract', evidence)]:
        if isinstance(value, str):
            path = revision_path(root, value)
            raw = path.read_bytes()
            extra_refs[str(path)] = hashlib.sha256(raw).hexdigest()
            value = json.loads(raw)
            if label == 'contract':
                contract = value
            else:
                evidence = value
        if value is not None:
            if not isinstance(value, dict):
                raise ValueError('revision contract must be an object')
            revision_contract_refs(root, value, extra_refs)
    if evidence is None and sources and options.get('source_metadata') and all('path' in r for r in sources.values()) and 'path' in old_ref and 'path' in new_ref:
        evidence = {'manuscript': old_ref, 'sources': sources}
    if evidence is not None:
        if 'path' not in new_ref or 'path' not in old_ref:
            raise ValueError('registered source/result comparison requires file-backed manuscripts: When evidence_contract is supplied, set original and draft to file-backed manuscript paths in the selected project or authorized libraries.')
        if evidence.get('manuscript', {}).get('sha256') != old_ref['sha256']:
            raise ValueError("evidence contract original differs: Set evidence_contract.manuscript.sha256 to the registered original manuscript's hash; use the contract for the same original file that original selects.")
        # Evidence references are project-relative under the owner's contract.
        def relative_refs(value):
            if isinstance(value, list):
                return [relative_refs(v) for v in value]
            if isinstance(value, dict):
                return {k: str(Path(v).relative_to(root)) if k == 'path' and 'sha256' in value
                        and Path(v).is_absolute() else relative_refs(v) for k, v in value.items()}
            return value
        evidence = relative_refs(evidence)
        revision_contract_refs(root, evidence, extra_refs)
        draft_ref = {**new_ref, 'path': str(Path(new_ref['path']).relative_to(root))}
    else:
        draft_ref = None
    run = revision_run_record(root, request)
    identity, output_binding = None, None
    if run:
        if run.state.get('manuscript_versions'):
            identity = run.document_identity()
        manuscript = run.state.get('manuscript')
        projected = revision_units_from_run(run, new, new_path) if manuscript else None
        if manuscript and sha(manuscript['text']) != new_ref['sha256'] and projected is None:
            raise ValueError("draft differs from current ParagraphRun manuscript or W6 output: Set the revision request's draft path/body to the current ParagraphRun manuscript or its W6-rendered output, using the matching paragraph_state.")
        if not manuscript and not registration and (identity is None or identity['hashes']['bytes_sha256'] != new_ref['sha256']):
            raise ValueError('draft differs from registered manuscript version: Set draft to the file version registered in paragraph_state; use the saved manuscript bytes matching document identity.')
        if manuscript:
            output_binding = {'body_sha256': sha(manuscript['text']), 'output_sha256': new_ref['sha256'],
                              'unit_revision': projected['revision'] if projected else None,
                              'format': projected['format'] if projected else 'integrated'}
        if projected and 'new_units' not in options:
            options['new_units'] = projected['units']
            options.setdefault('new_annotations', projected['annotations'])
        if manuscript and 'old_units' not in options:
            historical = revision_units_from_run(run, old, old_path, revision=request.get('original_unit_revision'))
            if historical:
                options['old_units'] = historical['units']
                options.setdefault('old_annotations', historical['annotations'])
    previous = request.get('previous')
    prior = None
    if previous:
        path = revision_path(root, previous)
        raw = path.read_bytes()
        prior = json.loads(raw)
        extra_refs[str(path)] = hashlib.sha256(raw).hexdigest()
    inputs = {'original': old_ref, 'draft': new_ref, 'sources': sources, 'references': extra_refs,
              'contract_sha256': revision_hash(contract), 'evidence_contract_sha256': revision_hash(evidence),
              'options_sha256': revision_hash(options),
              'paragraph_input_sha256': run.revision_input_sha256() if run else None,
              'paragraph_output': output_binding,
              'paragraph_review_sha256': revision_hash(run.revision_status()) if run else None}
    project = revision_modules().resolve(root, options.get('lexicon'))
    required_checks = [c for c in REVISION_CHECKS if c != 'evidence' or evidence is not None or sources]
    dependencies = {c: revision_dependencies(c, root, options, project) for c in required_checks}
    if run:
        dependencies['paragraph'] = revision_dependencies('paragraph', root, options)
    version = revision_hash([{k: v for k, v in inputs.items() if k != 'paragraph_review_sha256'}, dependencies])
    preserve = (request.get('preserve', True) and ('path' in old_ref or snapshot)
                and all('path' in r for r in (new_ref, *sources.values())))
    # Persist only a reproducible request; never write inline manuscript bodies.
    replay_request = ({**request, **({'original': old_ref} if snapshot is None else {}),
                       'draft': new_ref, 'sources': sources} if preserve else None)
    if prior and (revision_validate(prior) or
                  prior['inputs']['original']['sha256'] != old_ref['sha256']):
        raise ValueError('previous review belongs to another original: Set previous to a valid saved revision-review JSON sidecar whose inputs.original.sha256 matches the selected original.')
    run_id = identity['run_id'] if identity else run.state['run_id'] if run else (
        prior['run_id'] if prior else request.get('run_id', revision_hash([str(root), old_ref])[:24]))
    if prior and prior['run_id'] != run_id:
        raise ValueError('previous review belongs to another run: Set previous to the saved revision-review JSON sidecar with the same run_id as the selected ParagraphRun or revision request.')
    attempt = prior['attempt'] + 1 if prior else 1
    iterations = (prior['iterations'] + int(prior['inputs']['draft']['sha256'] != new_ref['sha256'])
                  if prior else 0)
    report = {'format': REVISION_REVIEW_FORMAT, 'format_version': 1, 'visibility': 'private',
              'run_id': run_id, 'attempt': attempt, 'iterations': iterations, 'max_attempts': max_attempts,
              'document': identity, 'inputs': inputs, 'tool_dependencies': dependencies,
              'version_sha256': version, 'report_id': revision_hash([run_id, attempt, version, inputs['paragraph_review_sha256']]),
              'request': replay_request, 'preserved': bool(preserve), 'timeout': request.get('timeout', 90),
              'deadline': deadline, 'budget_seconds': timeout, 'registration': registration_status,
              'options': {k: options[k] for k in ('genre', 'profile')}, 'checks': {}}
    payload = {'root': str(root), 'old': old, 'new': new, 'old_path': old_path, 'new_path': new_path,
               'options': options, 'contract': contract, 'evidence_contract': evidence,
               'draft_ref': draft_ref, 'source_bodies': source_bodies}
    for check in REVISION_CHECKS:
        required = check in required_checks
        remaining = timeout - (time.monotonic() - started)
        if not required:
            state, result, reason, elapsed = 'skipped', None, 'no-source-references', 0
        elif remaining <= 0:
            state, result, reason, elapsed = 'timeout', None, 'total-deadline', 0
        elif check in ('meaning', 'evidence') and not payload.get('difference'):
            state, result, reason, elapsed = 'skipped', None, 'difference-not-executed', 0
        else:
            state, result, reason, elapsed = revision_execute(check, payload, remaining)
        report['checks'][check] = {'status': state, 'required': required, 'reason': reason, 'elapsed': elapsed}
        messages = {
            'detector-failed': f'Detector {check} returned no result. Review the corresponding original/draft/evidence '
                               'input paths in --request REQUEST.json and re-run python3 hooks/check.py revise-check '
                               '--root ROOT --request REQUEST.json.',
            'incomplete-detector-coverage': 'Detector coverage is incomplete. Read the lint detector diagnostics and '
                                            'correct their input errors; for the evidence detector supply a valid '
                                            'evidence_contract in the request JSON, then rerun revise-check.',
            'total-deadline': (f'The revision-review timeout expired before or during detector {check}. Set timeout '
                               'in the request JSON to a positive finite number of seconds within the registered '
                               'deadline and rerun revise-check.'),
            'detector-output-unavailable': f'Detector {check} produced no readable output. Verify the installed ERS '
                                           'dependencies and registered input file paths, then rerun python3 hooks/check.py '
                                           'revise-check --root ROOT --request REQUEST.json.',
            'difference-not-executed': f'Correct the earlier difference detector failure shown in checks.difference '
                                       f'before rerunning revise-check --request REQUEST.json; downstream {check} '
                                       'requires the executed difference result.',
        }
        if reason in messages:
            report['checks'][check]['message'] = messages[reason]
        if result is not None:
            report['checks'][check]['result'] = result
        if check == 'difference' and state == 'executed':
            payload['difference'] = result
    revision_worker_close()
    report['candidate_index'] = revision_index(report)
    report['candidate_counts'] = {k: sum(r['classification'] == k for r in report['candidate_index'])
                                  for k in ('candidate_info', 'review', 'block')}
    report['rule_counts'] = revision_counts(report['checks'])
    report['coverage'] = {k: v['status'] for k, v in report['checks'].items()}
    report['adjudication'] = revision_adjudication(run, report)
    diff = report['checks']['difference'].get('result', {})
    meaning = report['checks']['meaning'].get('result', {})
    ev = report['checks']['evidence'].get('result', {})
    if ev.get('source_manifest'):
        try:
            derived_refs = {}
            revision_contract_refs(root, ev['source_manifest'], derived_refs)
            report['inputs']['derived_references'] = derived_refs
        except (OSError, ValueError):
            report['checks']['evidence'].update(
                status='error', reason='source-reference-changed',
                message="A file referenced by the source manifest changed. Restore the evidence contract's referenced "
                        "file versions or regenerate the authorized source manifest, and rerun revise-check with the "
                        "matching request JSON.")
            report['coverage']['evidence'] = 'error'
    report['contradictions'] = {'meaning': meaning.get('contradictions', []), 'evidence': ev.get('gate_inputs', [])}
    registered = diff.get('artifacts', {}).get('registered')
    report['legacy_pass'] = registered['legacy_pass'] if registered else None
    report['execution_status'] = ('executed' if all(v['status'] == 'executed' or not v['required']
                                                   for v in report['checks'].values()) else 'partial')
    report['machine_pass'] = (report['execution_status'] == 'executed' and not report['candidate_counts']['block']
                              and not any(report['contradictions'].values()) and report['legacy_pass'] is not False)
    report['scientific_approval'] = False
    exhausted = (max_attempts is not None and iterations >= max_attempts
                 or registration is not None and registration['runs'] >= registration['max_runs'])
    expired = deadline is not None and time.monotonic() - started >= timeout
    report['deadline_reached'] = expired
    report['iteration_limit_reached'] = exhausted
    report['next_operation'] = ('author-review' if exhausted or expired else 'check' if report['execution_status'] != 'executed'
                                else 'revise' if not report['machine_pass'] else 'author-review'
                                if (report['candidate_index'] or meaning.get('unresolved') or
                                    any(m.get('status') != 'preserved' for pair in meaning.get('comparisons', [])
                                        for m in pair.get('meaning', {}).values())) else 'verify')
    report['high_importance_changes'] = [r for r in report['candidate_index'] if r['priority'] < 3][:10]
    report['changes'] = [{'hunk_id': h['id'], 'report_id': report['report_id'],
                          'old': h['old']['line_range'], 'new': h['new']['line_range'],
                          'excerpt': [h[s]['text'][:60] for s in ('old', 'new')],
                          'claim_ids': sorted({cid for pair in diff.get('correspondence', []) for side in ('old', 'new')
                                               for unit in pair[side] if revision_overlap(unit, h[side])
                                               for cid in unit.get('claim_ids', [])})}
                         for h in diff.get('hunks', [])]
    report['questions'] = meaning.get('unresolved', []) + ev.get('unresolved', [])
    report['report_sha256'] = revision_hash(report)
    if report['preserved']:
        stale = revision_current(root, report)
        if stale:
            del report['report_sha256']
            report.update(input_changes=stale, machine_pass=False, execution_status='partial', next_operation='check')
            report['report_sha256'] = revision_hash(report)
    return report


def revision_json_read(root, path):
    return json.loads(revision_path(root, path).read_text(encoding='utf-8'))


def revision_sidecar_path(root, path, report):
    if not report['preserved']:
        raise ValueError('nonretained or inline inputs cannot be saved as a review sidecar: To write --output or --revision-output, set preserve=true and use file-backed draft and sources plus a file-backed original or registered original snapshot, all retained in the request.')
    path = revision_path(root, path, output=True)
    inputs = report['inputs']
    used = [inputs['original'], inputs['draft'], *inputs['sources'].values()]
    state_path = (report['request'] or {}).get('paragraph_state')
    if report['request'].get('registration'):
        registration, _ = revision_registration(root, report['request'])
        state_path = registration['paragraph_state']
    if (str(path) in inputs['references'] or str(path) in inputs.get('derived_references', {})
            or any(r.get('path') == str(path) for r in used)
            or state_path and (root / state_path).resolve() == path):
        raise ValueError('review sidecar cannot replace its input: Set --output or --revision-output to a separate .json file under work/ that is not any registered manuscript, source, reference or paragraph_state input.')
    return path


def revision_save(root, path, report):
    path = revision_sidecar_path(root, path, report)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write((revision_json(report) + '\n').encode('utf-8'))
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return str(path)


def revision_json_differences(old, new, path='$'):
    if type(old) is not type(new):
        return [path]
    if isinstance(old, dict):
        return [p for k in sorted(old.keys() | new.keys()) for p in
                ([f'{path}.{k}'] if k not in old or k not in new else
                 revision_json_differences(old[k], new[k], f'{path}.{k}'))]
    if isinstance(old, list):
        return [path] if len(old) != len(new) else [p for i, (a, b) in enumerate(zip(old, new))
               for p in revision_json_differences(a, b, f'{path}[{i}]')]
    return [] if old == new else [path]


def revision_validate(report):
    """Validate the versioned result contract before reading any saved paths."""
    try:
        if (report['format'] != REVISION_REVIEW_FORMAT or type(report['format_version']) is not int
                or report['format_version'] != 1
                or report['report_sha256'] != revision_hash({k: v for k, v in report.items() if k != 'report_sha256'})):
            return ['$.report_sha256']
        if set(report['checks']) != set(REVISION_CHECKS) or type(report['preserved']) is not bool:
            return ['$.checks']
        for name, row in report['checks'].items():
            if (row['status'] not in ('executed', 'partial', 'skipped', 'timeout', 'error')
                    or type(row['required']) is not bool or row['status'] != report['coverage'][name]
                    or (row['status'] == 'executed' and not isinstance(row.get('result'), dict))):
                return ['$.checks.' + name]
        classes = ('candidate_info', 'review', 'block')
        if any(r['classification'] not in classes or r['report_id'] != report['report_id']
               or r['version_sha256'] != report['version_sha256'] or r['check'] not in REVISION_CHECKS
               for r in report['candidate_index']):
            return ['$.candidate_index']
        if report['candidate_counts'] != {k: sum(r['classification'] == k for r in report['candidate_index'])
                                           for k in classes}:
            return ['$.candidate_counts']
        executed = (not report.get('input_changes') and
                    all(row['status'] == 'executed' or not row['required'] for row in report['checks'].values()))
        passed = bool(executed and not report['candidate_counts']['block'] and
                      not any(report['contradictions'].values()) and report['legacy_pass'] is not False)
        if (report['execution_status'] != ('executed' if executed else 'partial')
                or type(report['machine_pass']) is not bool or report['machine_pass'] != passed
                or report['legacy_pass'] is not None and type(report['legacy_pass']) is not bool
                or report['scientific_approval'] is not False):
            return ['$.machine_pass']
        return []
    except (KeyError, ValueError, TypeError, AttributeError):
        return ['$.format']


def revision_current(root, report):
    """Report stale inputs and specific detector dependencies, not Git HEAD."""
    if invalid := revision_validate(report):
        return invalid
    if not report.get('preserved') or not report.get('request'):
        return ['$.request']
    request = report['request']
    options = {**request.get('options', {}), **{k: request[k] for k in ('genre', 'profile', 'field', 'lexicon') if k in request}}
    options.setdefault('genre', 'paper')
    options.setdefault('profile', 'specialist')
    refs = report['inputs']
    paths = {**refs['references'], **refs.get('derived_references', {}), **{r['path']: r['sha256'] for r in
             (refs['original'], refs['draft'], *refs['sources'].values()) if 'path' in r}}
    stale = []
    libraries = tuple((Path(root) / p).absolute() for p in request.get('libraries', []))
    for path, digest in paths.items():
        try:
            target = revision_path(Path(root), path, prose=Path(path).suffix in revision_modules().PROSE, libraries=libraries)
            if hashlib.sha256(target.read_bytes()).hexdigest() == digest:
                continue
        except (ValueError, OSError):
            pass
        stale.append('$.inputs:' + path)
    for key, saved in report['tool_dependencies'].items():
        stale.extend(revision_json_differences(saved, revision_dependencies(key, Path(root), options),
                                              '$.tool_dependencies.' + key))
    try:
        run = revision_run_record(Path(root), request)
        if refs['original'].get('snapshot_sha256'):
            registered, _ = revision_registration(Path(root), request)
            if not registered or registered['identity']['revision_sha256'] != refs['original']['snapshot_sha256']:
                stale.append('$.inputs.original.snapshot_sha256')
        if run and (run.revision_input_sha256() != refs['paragraph_input_sha256'] or
                    revision_hash(run.revision_status()) != refs['paragraph_review_sha256'] or
                    (report['document'] and run.document_identity() != report['document'])):
            stale.append('$.inputs.paragraph-version')
    except (OSError, ValueError, TypeError):
        stale.append('$.inputs.paragraph-version')
    return stale


def revision_replay(root, report):
    stale = revision_current(Path(root).resolve(), report)
    if stale:
        return {'status': 'stale', 'differences': stale, 'reason': 'input-or-dependency-version-changed',
                'message': 'The --replay sidecar is stale at the paths listed in differences. Restore the saved input/dependency '
                           'versions or create a fresh sidecar with python3 hooks/check.py revise-check --root ROOT '
                           '--request REQUEST.json --output NEW.json.'}
    try:
        replay = revise_check(root, report['request'], replay_budget=report['budget_seconds'])
    except (OSError, ValueError, TypeError, KeyError):
        return {'status': 'error', 'differences': [], 'reason': 'saved-input-unavailable',
                'message': "Restore the saved request's referenced manuscript/source files or registered state at their "
                           "recorded paths, then rerun python3 hooks/check.py revise-check --root ROOT --replay SIDECAR.json."}
    def comparable(value):
        return {**{k: value[k] for k in ('inputs', 'coverage', 'candidate_counts', 'rule_counts',
                                         'adjudication', 'contradictions', 'machine_pass', 'candidate_index',
                                         'changes', 'high_importance_changes', 'questions', 'version_sha256',
                                         'attempt', 'iterations', 'next_operation')},
                'checks': {k: {f: v for f, v in row.items() if f != 'elapsed'}
                           for k, row in value['checks'].items()}}
    differences = revision_json_differences(comparable(report), comparable(replay))
    failures = {k: {'status': row['status'], 'reason': row['reason']} for k, row in replay['checks'].items()
                if row['required'] and row['status'] != 'executed'}
    return {'status': 'different' if differences else 'matched', 'differences': differences,
            'reason': 'replay-incomplete' if failures else 'detector-result-differs' if differences else None,
            'failures': failures, 'scientific_approval': False,
            **({'message': 'Required detectors failed during --replay; inspect the failures entries, restore their input '
                           'files and available time budget from the saved request, then rerun revise-check --replay SIDECAR.json.'}
               if failures else {'message': 'The current detector results differ from the --replay sidecar at differences. '
                                            'Inspect the listed JSON paths; use the original input/dependency versions to '
                                            'reproduce the prior sidecar or rerun revise-check --request REQUEST.json '
                                            '--output NEW.json for the current version.'} if differences else {})}


def revision_receipt_provider(root, report):
    """W6's existing four-field contract, bound to the exact current run/version."""
    def provider(digest):
        current = not revision_current(Path(root).resolve(), report)
        run = revision_run_record(Path(root).resolve(), report.get('request') or {}) if current else None
        binding = report['inputs'].get('paragraph_output')
        current = bool(current and run and run.state.get('manuscript') and binding and
                       sha(run.state['manuscript']['text']) == binding['body_sha256'] and
                       report['inputs']['draft']['sha256'] == binding['output_sha256'])
        return {'kind': 'revision-review', 'format_version': 1, 'input_sha256': digest,
                'passed': bool(current and report['machine_pass'] and
                               report['inputs']['paragraph_input_sha256'] == digest)}
    return provider


def revision_render(report):
    lines = [f"Revision review {report['report_id']} / attempt {report['attempt']}",
             f"Execution: {report['execution_status']}; meaning approval: {report['adjudication']['meaning_approval']}",
             f"Coverage: {', '.join(f'{k}={v}' for k, v in report['coverage'].items())}"]
    for row in report['candidate_index']:
        location = ' / '.join(f"{side}:{','.join(str(p.get('line', '?')) for p in places)}"
                              for side, places in row['locations'].items() if places)
        lines.append(f"{row['classification']} | {row['rule']} | {location} | "
                     f"{row['candidate_id']} | {row['detail_path']}")
    lines.append(f"Changes: {len(report['changes'])} hunks; next: {report['next_operation']}")
    return '\n'.join(lines)


def revision_review_exit(report, fail_on='block'):
    if report['execution_status'] != 'executed':
        return 2
    if fail_on == 'none':
        return 0
    return int(not report['machine_pass'] or fail_on == 'review' and bool(report['candidate_counts']['review']))


def sections(text):
    found, current = {}, None
    for line in text.splitlines():
        match = re.match(r'^##\s+(\d)\.', line)
        if match:
            index = int(match.group(1)) - 1
            current = SECTIONS[index] if 0 <= index < len(SECTIONS) else None
            if current:
                found[current] = []
            continue
        if line.startswith('#'):
            current = None
        elif current:
            found[current].append(line)
    return found


def label_text(lines, label, template):
    """Text written under a label: its own line (template guidance excluded) and the lines that follow it up
    to the next label or heading."""
    out, inside = [], False
    for line in lines:
        stripped = line.strip()
        if re.match(r'^\s*' + re.escape(label) + r'\s*[:：]', line):
            inside = True
            if stripped not in template:
                out.append(re.sub(r'^[^:：]*[:：]\s*', '', stripped))
            continue
        if inside:
            if stripped.startswith('#') or re.match(r'^[A-Z][^:：]{1,60}[:：]', stripped):
                break
            out.append(stripped)
    return ' '.join(s for s in out if s).strip()


def label_value(lines, label):
    for line in lines:
        match = re.match(r'^\s*' + re.escape(label) + r'\s*[:：]\s*(.*)$', line)
        if match:
            return match.group(1).strip()
    return ''


def worksheet_header(text):
    return re.split(r'^##\s+1\.', text, maxsplit=1, flags=re.M)[0].splitlines()


def awaited_outputs(header, cwd):
    """Files on the header line `Waiting for:` that do not exist yet.

    The lead waits for a delegated result through the host's event interface (TEAM step 1).
    On Claude Code that interface ends the turn, so Stop lets an open worksheet wait while
    an output it names is missing; once every named file exists the worksheet gate applies."""
    names = [item.strip().strip('`') for item in re.split(r'[,;，、；]', label_value(header, 'Waiting for'))]
    paths = [Path(name) if Path(name).is_absolute() else Path(cwd) / name
             for name in names if name and not re.fullmatch(r'\(.*\)|none', name, re.I)]
    return [path for path in paths if not path.exists()]


def filled(lines, *labels):
    return any(value and not re.fullmatch(r'\([^()]*\)', value)
               for label in labels if (value := label_value(lines, label)))


def section_content(lines):
    return any(line.strip() and not re.fullmatch(r'[^:：]+[:：]\s*(?:\([^()]*\))?', line.strip())
               for line in lines)


EDIT_FIELDS = (
    ('Facts and magnitudes', 'Context consulted', 'Decision maker', 'G0'),
    ('Question', 'Change under study', 'G2'),
    ('Candidate models and fit to the case', 'Key condition (first-order, incentive, equilibrium)',
     'Prediction and competing prediction', 'Knowledge units', 'G7'),
)


def edit_worksheet_problems(found):
    problems = []
    for section, labels in zip(SECTIONS, EDIT_FIELDS):
        lines = found.get(section, [])
        uses_labels = any(re.match(r'^\s*' + re.escape(label) + r'\s*[:：]', line)
                          for label in labels for line in lines)
        if not (filled(lines, *labels) if uses_labels else section_content(lines)):
            problems.append(f'{section}: fill {labels[0]}')
    return problems


def finish_evidence_problems(found, text):
    notes = '\n'.join(line for section in SECTIONS[:6] for line in found.get(section, []))
    sources = re.search(r'\[(?:user|(?:context|literature|data):\s*[^\]\s][^\]]*)\]', notes)
    problems = []
    if not (sources or filled(found.get(SECTIONS[0], []), 'Context consulted', 'G1')
            or filled(found.get(SECTIONS[4], []), 'Commands run and saved result files')):
        problems.append(f'{SECTIONS[0]}: cite the sources used')
    model = found.get(SECTIONS[2], [])
    knowledge = label_value(model, 'Knowledge units')
    # The template's tag legend writes [knowledge: ID]; that placeholder cites no unit.
    cited = set(re.findall(r'\[knowledge:\s*([^\]\s]+)\s*\]', text)) - {'ID'}
    # Knowledge IDs keep their dots (models-causal.marginal-effects); a dot inside an ID joins it.
    recorded = set(re.findall(r'[A-Za-z0-9][A-Za-z0-9_-]*(?:\.[A-Za-z0-9][A-Za-z0-9_-]*)*', knowledge))
    if missing := sorted(cited - recorded):
        problems.append(f'{SECTIONS[2]}: record Knowledge units ' + ', '.join(missing)
                        + ' as [knowledge: ID] with the full ID; keep the tags where they are cited')
    if filled(model, 'Candidate models and fit to the case') and not (knowledge or filled(model, 'G7')):
        problems.append(f'{SECTIONS[2]}: record Knowledge units for the adopted model')
    expression = found.get(SECTIONS[6], [])
    exemplar_label = 'Exemplar documents read'
    if any(line.strip().startswith(exemplar_label) for line in expression) and not filled(expression, exemplar_label):
        problems.append(f'{SECTIONS[6]}: record the exemplar documents read, their pages and the imitation record')
    return problems


def interpretation_entry(lines, *labels):
    """Read populated worksheet labels, including multiline entries and excluding template prompts."""
    for label in labels:
        value = label_text(lines, label, set())
        if value and not re.fullmatch(r'\([^()]*\)', value):
            return value
    return ''


def interpretation_references(text, cwd, unresolved=None):
    """Return the source tags and existing file references recorded in a worksheet entry.
    Path-like names that resolve to no file under CWD are appended to UNRESOLVED when given."""
    tags = set(re.findall(r'\[(?:user|(?:context|literature|data):\s*[^\]\s][^\]]*)\]', text))
    files = set()
    # Path references can occur in source tags or the ordinary backticked saved-result path.
    candidates = [tag.partition(':')[2].rstrip(']').strip() for tag in tags if ':' in tag]
    candidates.extend(match['bare'] or match.group(match.lastgroup)
                      for match in ARTIFACT_PATH.finditer(text))
    for name in candidates:
        name = name.strip('`<>"').rstrip('.。．')
        if not name or ('/' not in name and not Path(name).suffix):
            continue
        try:
            path = (Path(cwd) / name).resolve()
            if path.is_file():
                files.add(path)
            elif unresolved is not None:
                unresolved.append(name)
        except (OSError, ValueError):
            if unresolved is not None:
                unresolved.append(name)
    return tags, files


KNOWLEDGE_ID = re.compile(r'[A-Z][A-Z0-9]*-\d{2,}')


def literature_source_problems(text, cwd, worksheet=None):
    """A literature source is the copy that was read: a saved file, a registered parameter or a knowledge unit.
    A path resolves from the project root, or from the worksheet folder or any folder above it."""
    folders = [Path(cwd)]
    if worksheet is not None:
        folders.extend((Path(worksheet).resolve().parent, *Path(worksheet).resolve().parent.parents))
    problems = []
    known = None
    for tag in sorted(set(re.findall(r'\[literature:\s*([^\]]+)\]', text))):
        names = [name.strip().strip('`<>"').rstrip('.。．') for name in re.split(r'[;；,，]\s*', tag)]
        if any(KNOWLEDGE_ID.fullmatch(name) for name in names):
            continue
        params = [name[6:] for name in names if name.startswith('param:')]
        if params:
            if known is None:
                registry = Path(__file__).resolve().parents[1] / 'harness'
                sys.path.insert(0, str(registry))
                import parameters
                known = {entry['id'] for entry in parameters.load()}
            if all(name in known for name in params):
                continue
        # A path can carry its locator: [literature: work/x/sources/report.pdf p. 9-10, 表2].
        if any(name and any((folder / candidate).is_file() for folder in folders for candidate in {name, name.split()[0]})
               for name in names):
            continue
        problems.append(f'[literature: {tag}]: no saved file at this path from the project root ({cwd}) or the worksheet '
                        'folder; save the source you read (PDF, HTML or text) under the project and tag its path, or cite a registered value as param:ID (harness/parameters.py find); a search snippet, '
                        'summary or recalled number is no source')
    return problems


CITATION = re.compile(
    r"(?<![\w-])(?P<name>[A-Z][a-z][A-Za-z'’-]+)(?:\s+et\s+al\.?|\s*(?:,\s*[A-Z][a-z][A-Za-z'’-]+)*,?\s*(?:and|&|と|・)\s*[A-Z][a-z][A-Za-z'’-]+)?"
    r"(?:\s*[(（]\s*(?P<year>(?:19|20)\d\d)[a-z]?(?:[,，;；][^)）]*)?[)）]|(?<=[a-z])\s+(?P<bare>(?:19|20)\d\d)(?!\d))")
NOT_AUTHORS = {'January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
               'November', 'December', 'Table', 'Figure', 'Section', 'Appendix', 'Equation', 'Japan', 'Act', 'Census'}


def worksheet_path(worksheet, value):
    """A path named in the worksheet: absolute, or relative to the worksheet folder or any folder above it."""
    if Path(value).is_absolute():
        return Path(value)
    return next((folder / value for folder in (worksheet.parent, *worksheet.parent.parents) if (folder / value).is_file()),
                worksheet.parent / value)


def referee_problems(worksheet_text, worksheet, texts):
    """A paper (a deliverable with an abstract) carries the independent referee report of paper-workflow W5 step 6."""
    slop = revision_modules()
    if not any(slop.ABSTRACT_BLOCK.search(text) for text in texts):
        return []
    value = label_value(worksheet_text.splitlines(), 'Referee report').strip('`<> ')
    if value and not re.fullmatch(r'\([^()]*\)', value):
        path = worksheet_path(worksheet, value)
        if path.is_file() and path.stat().st_size:
            return []
    return ['Referee report: the path of the saved report by a fresh agent under paper-workflow W5 step 6; '
            'run every analysis it proposes whose data exist before finishing']


def imitation_problems(worksheet_text, worksheet, texts, documents, drafts=()):
    """A delivered document (an artifact file, or a body with an abstract) names a complete imitation record:
    each section, paragraph and sentence written beside two or more exemplar units (WRITING, Imitate
    exemplar documents); each paragraph of a paper is accepted through harness/paragraph_packets.py."""
    slop = revision_modules()
    if not documents and not any(slop.ABSTRACT_BLOCK.search(text) for text in texts):
        return []
    value = label_text(worksheet_text.splitlines(), 'Exemplar documents read', set())
    paths = re.findall(r'[^\s`<>(),;]+\.tsv', value)
    if not paths:
        return ['Exemplar documents read: name the documents read through and the imitation record '
                'work/<topic>/imitation.tsv (rows added with harness/exemplar_pages.py trace)']
    revision_modules()  # puts harness/ on the import path
    import exemplar_pages
    import paragraph_packets
    found = []
    for path in paths:
        # A relative path reads from the worksheet's folder or from any folder above it (the project root).
        record = worksheet_path(worksheet, path)
        found += exemplar_pages.record_problems(record) + exemplar_pages.coverage_problems(record, list(drafts))
        found += paragraph_packets.accepted_problems(record, list(drafts))
    return found


def library_names():
    """File names of the papers the exemplar library holds; exemplar_pages.py reads each one by its ID."""
    revision_modules()  # puts harness/ on the import path
    import sqlite3
    import exemplar_pages
    library = exemplar_pages.library_file()
    if not library.is_file():
        return set()
    try:
        with exemplar_pages.library_connection(library) as db:
            rows = db.execute('select name, path from docs').fetchall()
    except sqlite3.Error:
        return set()
    return {Path(value).name.lower() for row in rows for value in row if value}


def citation_source_problems(body, folders):
    """Each cited paper (Author (Year) or Author and Author Year) has a saved copy whose file name carries the surname:
    a file in FOLDERS or a paper the exemplar library holds."""
    cited = {}
    for match in CITATION.finditer(body):
        name = match['name']
        if re.search(r'\b(?:of|for|the)\s+$', body[max(0, match.start() - 5):match.start()]):
            continue  # an institution (Ministry of Finance), cited as a document
        if name in NOT_AUTHORS or (match['bare'] and ' and ' not in match.group() and 'と' not in match.group()
                                   and '&' not in match.group() and 'et al' not in match.group()):
            continue
        cited.setdefault(name, match.group().strip())
    if not cited:
        return []
    names = set()
    for folder in folders:
        folder = Path(folder)
        if folder.is_dir():
            for index, path in enumerate(folder.rglob('*')):
                if index > 5000:
                    break
                if path.is_file() and '.git' not in path.parts:
                    names.add(path.name.lower())
    names |= library_names()
    return [f'{cite}: save the paper you read under the project with {name} in its file name '
            '(for example src/' + name.lower() + '-YEAR.pdf); a search snippet or summary is no source'
            for name, cite in sorted(cited.items()) if not any(name.lower() in file for file in names)]


def quantitative_comparison(text):
    """Recognize recorded quantities, excluding source locators and ordinary calendar dates."""
    text = re.sub(r'\[[^\]\n]+\]', ' ', text)
    text = re.sub(r'`[^`]+`|\S*[\/\\]\S*|\b\S+\.\w{1,5}\b(?<!\d)', ' ', text)
    text = re.sub(r'(?<![\w=+−-])(?:19|20)\d\d(?:-\d{1,2}(?:-\d{1,2})?)?\b(?!\s*[%％])|(?:19|20)\d\d年(?:\d{1,2}月(?:\d{1,2}日)?)?', ' ', text)
    return bool(re.search(r'(?<![\w-])[-+−]?\d+(?:\.\d+)?(?!\w)', text))


def interpretation_problems(found, cwd, state=None, worksheet=None):
    """Check explicit interpretation records, rather than judging the economics by prose patterns."""
    state = state or {}
    result = found.get(SECTIONS[5], [])
    problems = [f'section 6 has no "{label}:" entry' for label in ('Decision', 'Specification changes')
                if not interpretation_entry(result, label)]
    routes = set(state.get('entry_route', ()))
    if state.get('scope') == 'coordinator' or routes & {'econ-data:run', 'econ-review:code', 'paper_reading'}:
        return problems
    analysis = interpretation_entry(found.get(SECTIONS[3], []), 'With data')
    execution = interpretation_entry(found.get(SECTIONS[4], []), 'Commands run and saved result files')
    predictions = interpretation_entry(found.get(SECTIONS[2], []), 'Prediction and competing prediction')
    against = interpretation_entry(result, 'Result against the predictions', 'Against predictions')
    magnitude = interpretation_entry(result, 'Magnitude')
    headline = interpretation_entry(result, 'Headline estimate')
    adopted = list(conduct.records('\n'.join(result), 'Adopted result'))
    effects = list(conduct.records('\n'.join(result), 'Effect calculation'))
    try:
        adopted_results(adopted)
    except ValueError as exc:
        problems.append(str(exc))
    review = routes & {'econ-review:assess', 'econ-review:assess+repair'}
    # A calculation-only reply, theory without an executed evidence comparison,
    # or routine transcription has no new empirical interpretation to record.
    has_interpretation = bool(against or magnitude or headline or
                              (analysis and execution) or (predictions and execution) or
                              (review and (execution or adopted or any(line.strip().startswith('Result against the predictions:') for line in result))))
    problems.extend(literature_source_problems('\n'.join(line for section in SECTIONS[:6] for line in found.get(section, [])), cwd,
                                               worksheet))
    if not has_interpretation:
        return problems
    # A failed execution can establish a failure without an estimable effect.  A
    # saved estimate or calculation takes precedence over a failed attempt.
    if not (headline or adopted or effects or against) and re.search(
            r'\b(?:estimation failed|estimator failed|no estimate|exit(?: code)? [1-9]\d*)\b|推定失敗|推定値を得られなかった',
            execution, re.I):
        return problems
    if not against:
        problems.append('section 6: fill Result against the predictions with the comparison or interpretation and its saved evidence')
    else:
        earlier = '\n'.join(line for section in SECTIONS[:5] for line in found.get(section, []))
        unresolved = []
        source_tags, source_files = interpretation_references(earlier, cwd, unresolved)
        result_tags, result_files = interpretation_references(against, cwd, unresolved)
        # Literature tags resolve to the saved source (literature_source_problems). Local
        # data/context path tags must resolve, not merely repeat a typo.
        supplied = any(tag in source_tags and (tag == '[user]' or tag.startswith('[literature:'))
                       for tag in result_tags)
        result_ids = {row.get('result_id') for row in adopted if isinstance(row.get('result_id'), str)}
        execution_tags, execution_files = interpretation_references(execution, cwd)
        saved_ids = {ident for ident in result_ids
                     if re.search(r'(?<![\w-])' + re.escape(ident) + r'(?![\w-])', execution)
                     and (execution_files or any(tag == '[user]' or tag.startswith('[literature:') for tag in execution_tags))}
        registered = any(re.search(r'(?<![\w-])' + re.escape(ident) + r'(?![\w-])', against) for ident in saved_ids)
        # Existing formulation records already contain their checked evidence
        # and prediction bindings; their analytic examples need no new file.
        formulation = (filled(found.get(SECTIONS[2], []), 'G8') and filled(found.get(SECTIONS[2], []), 'G9')
                       and filled(found.get(SECTIONS[3], []), 'G10'))
        if not (result_files & source_files or supplied or registered or formulation):
            def listed(paths):
                return ', '.join(sorted(str(path) for path in paths)) or 'none'
            problems.append(
                'section 6: Result against the predictions must reference an existing saved result path, recorded result ID or cited source. '
                'Record the same [data: PATH] tag, one file per tag, in section 5 "Commands run and saved result files" and in '
                'section 6 "Result against the predictions" (or the result ID in both, or the section 1-5 source tag). '
                f'Paths resolve from {Path(cwd).resolve()}. Files found in sections 1-5: {listed(source_files)}. '
                f'Files found in section 6: {listed(result_files)}. Unresolved: {", ".join(sorted(set(unresolved))) or "none"}.')
        if formulation:
            predictions_registered = list(conduct.records('\n'.join(found.get(SECTIONS[2], [])), 'G8'))
            known = {row['id'] for record in predictions_registered
                     if isinstance(record.get('predictions'), list) for row in record['predictions']
                     if isinstance(row, dict) and isinstance(row.get('id'), str)}
            cited = set(re.findall(r'\bP\d+\b', against))
            if unknown := cited - known:
                problems.append('section 6: Result against the predictions references unknown prediction IDs: ' + ', '.join(sorted(unknown)))
    quantitative = bool(headline or effects or any(row.get('quantity') is not None for row in adopted)
                        or (analysis and quantitative_comparison(against + ' ' + execution)))
    if quantitative and not magnitude:
        problems.append('section 6: fill Magnitude with the comparison basis or applicable range; use absolute units when a relative comparison is undefined')
    return problems


def worksheet_problems(cwd, start, upto, selected=None, *, state=None):
    path = Path(selected) if selected else None
    if path is None:
        return None, ['BINDING_REQUIRED']
    if not path.is_file():
        return path, ['WORKSHEET_MISSING']
    text = path.read_text(encoding='utf-8', errors='replace')
    found, problems = sections(text), []
    if upto >= 3:
        problems.extend(conduct.load_component('formulation').validate(text, upto=upto))
        problems.extend(edit_worksheet_problems(found))
    if upto >= 7:
        problems.extend(f'{section}: complete this section'
                        for section in SECTIONS[3:] if not section_content(found.get(section, [])))
        problems.extend(finish_evidence_problems(found, text))
    if upto >= 6:
        problems.extend(interpretation_problems(found, cwd, state, path))
    if upto >= 7:
        header = worksheet_header(text)
        status = label_value(header, 'Status').lower()
        if status not in ('open', 'closed'):
            problems.append('the header has no "Status: open" or "Status: closed" line')
        elif status == 'open' and not label_value(header, 'Next action'):
            problems.append('the worksheet is open and its header has no "Next action:"')
    return path, problems


def open_worksheets(cwd):
    """Open worksheets and their next actions, consulted at session start so work resumes where it stopped."""
    work = Path(cwd) / 'work'
    out = []
    paths = (path for path in work.glob('*.md') if path.is_file())
    for path in sorted(paths, key=lambda p: (-p.stat().st_mtime_ns, p.name)):
        header = worksheet_header(path.read_text(encoding='utf-8', errors='replace'))
        if label_value(header, 'Status').lower() == 'open':
            out.append(f'{path.name}: step {label_value(header, "Current step") or "?"}; next: '
                       f'{label_value(header, "Next action") or "(not set)"}')
            if len(out) == 5:
                break
    return out


def edit_targets(payload):
    tool_input = payload.get('tool_input') or {}
    paths = [tool_input.get(key) for key in ('file_path', 'path', 'notebook_path') if tool_input.get(key)]
    patch = tool_input.get('patch') or tool_input.get('input') or tool_input.get('command') or ''
    if isinstance(patch, str):
        paths += [p.strip() for p in re.findall(r'^\*\*\* (?:Add|Update|Delete) File:\s*(.+)$', patch, re.M)]
    return [p for p in paths if isinstance(p, str)]


def gated(path, cwd):
    """Edits inside the project and outside work/ are gated; scratch and temporary files are not."""
    root = Path(cwd).resolve()
    target = (Path(path) if Path(path).is_absolute() else root / path).resolve()
    return root in target.parents and (root / 'work') not in target.parents


ARTIFACT_PATH = re.compile(
    r'(?:`(?P<code>[^`\n]+)`|<(?P<angle>[^>\n]+)>|"(?P<quoted>[^"\n]+)"|(?P<bare>[^\s`<>";,、，()\[\]]+))'
)
OUTLET_MARKER = re.compile(r'(?m)^[ \t]*(?:<!--|%)[ \t]+ers-(?:structure|reading) (\{[^\n]*\})')


def reading_artifact(path):
    claim_record = conduct.load_component('claim_record')
    body = path.read_text(encoding='utf-8')
    if hits := claim_record.delivery_mark_problems(body):
        raise ValueError(f"{path}:{hits[0]['line']}: {claim_record.DELIVERY_MARK_ADVICE}")
    if not claim_record.READING_GENRE.search(body):
        return
    try:
        record = claim_record.read(path.with_name(path.stem + '-record.json'))
        draft = path.with_name(path.stem + '-marked.md').read_text(encoding='utf-8')
        output_format = {'.md': 'markdown', '.tex': 'beamer', '.qmd': 'quarto'}[path.suffix.lower()]
        checked, trace = claim_record.check(record, draft, output_format)
        if trace['pass'] and checked.rstrip() == body.rstrip():
            return
    except (OSError, ValueError) as exc:
        raise ValueError(f'{path}: reading publication requires its claim record and passing marked draft. Supply the sibling {path.stem}-record.json and {path.stem}-marked.md; render and check them with python3 harness/claim_record.py check RECORD DRAFT --output FILE.') from exc
    raise ValueError(f'{path}: reading publication differs from its passing marked draft. Regenerate {path} from its sibling claim record and marked draft using python3 harness/claim_record.py check RECORD DRAFT --output FILE; publish the exact passing rendered text.')


READING_OUTPUTS = {}


def reading_outputs(cwd, state):
    key = (str(cwd), state.get('turn_start'), tuple(state.get('entry_route', ())))
    if key not in READING_OUTPUTS:
        READING_OUTPUTS[key] = scan_reading_outputs(cwd, state)
    return set(READING_OUTPUTS[key])


def scan_reading_outputs(cwd, state):
    repository = conduct.repository_state(cwd)
    root = repository[0] or Path(cwd).resolve()
    changed, _ = conduct.turn_changes(state, repository)
    paths = {root / name for name in changed if Path(name).suffix.lower() in {'.md', '.qmd', '.tex'}}
    if 'paper_reading' in state.get('entry_route', ()):
        # Work products can be outside Git or in the ignored work directory.
        since = state.get('turn_start', state.get('start', 0.0))
        suffixes = ('.md', '.qmd', '.tex')
        # Files written through the edit tools this turn, plus new files at the top of the root and of work/.
        candidates = [Path(name) for name in state.get('turn_writes', ())]
        for base in (root, root / 'work'):
            for folder, names, files in os.walk(base):
                candidates += [Path(folder, name) for name in files]
                break
        paths.update(path for path in candidates if path.name.endswith(suffixes)
                     and path.is_file() and path.stat().st_mtime >= since)
    return paths


def written_worksheets(cwd, state):
    """Worksheets written since the task started: this turn's edit targets and the Markdown files at the top
    of work/ and of each folder directly under it. Stop binds the only one to a session that has none."""
    since = state.get('start', 0.0)
    candidates = [Path(name) for name in state.get('turn_writes', ())]
    work = Path(cwd).resolve() / 'work'
    try:
        entries = list(os.scandir(work))
    except OSError:
        entries = []
    for entry in entries:
        if entry.is_file() and entry.name.endswith('.md'):
            candidates.append(Path(entry.path))
        elif entry.is_dir() and entry.stat().st_mtime >= since:
            try:
                candidates += [Path(child.path) for child in os.scandir(entry.path)
                               if child.is_file() and child.name.endswith('.md')]
            except OSError:
                pass
    found = []
    for path in dict.fromkeys(path.resolve() for path in candidates):
        try:
            if path.suffix == '.md' and path.stat().st_mtime >= since and not path.stem.endswith(('-draft', '-answer')):
                text = path.read_text(encoding='utf-8', errors='replace')
                if all(f'## {section}' in text for section in (SECTIONS[0], SECTIONS[-1])):
                    found.append(path)
        except OSError:
            continue
    return sorted(found)


def reading_stop(cwd, state, outlets=()):
    paths = reading_outputs(cwd, state) | {path for path in outlets if path.suffix.lower() in {'.md', '.tex', '.qmd'}}
    if not paths:
        return None
    claim_record = conduct.load_component('claim_record')
    mismatches, marks = [], []
    for path in sorted(paths):
        try:
            body = path.read_bytes()
        except (OSError, ValueError):
            continue
        if claim_record.READING_MARKER.search(body):
            marks.extend({'file': str(path), **hit}
                         for hit in claim_record.delivery_mark_problems(body.decode('utf-8', errors='replace')))
            receipt = claim_record.last_reading_receipt(path)
            if not isinstance(receipt, dict) or receipt.get('sha256') != hashlib.sha256(body).hexdigest():
                mismatches.append(str(path))
    if marks:
        return {'code': 'READING_CLAIM_MARK', 'hits': marks, 'instruction': claim_record.DELIVERY_MARK_ADVICE}
    if mismatches:
        return {'code': 'READING_RECEIPT_MISMATCH', 'paths': mismatches,
                'instruction': 'Edit the claim record and render again with claim_record.py check --output FILE.'}
    return None


def artifact_paths(text, directories, suffixes):
    links = re.findall(r'(?<!!)\[[^]\n]*\]\((?:<([^>\n]+)>|([^()\s]+))\)', text)
    values = [angle or bare for angle, bare in links]
    values.extend(match['bare'].rstrip('.,。:：') if match['bare'] else match.group(match.lastgroup)
                  for match in ARTIFACT_PATH.finditer(text))
    for value in values:
        path = Path(value)
        if path.suffix.lower() in suffixes:
            for directory in directories:
                candidate = directory / path
                if candidate.is_file():
                    yield candidate.resolve()
                    break


def worksheet_artifacts(worksheet, cwd, suffixes, *, excluded=()):
    found = sections(worksheet.read_text(encoding='utf-8'))
    entry = label_text(found.get(SECTIONS[6], []), 'Deliverable and its path', set())
    outlet = outlet_module()
    return dict.fromkeys(path for path in artifact_paths(entry, (cwd, worksheet.parent), suffixes)
                         if path not in excluded and not path.is_relative_to(cwd / '.agents/research')
                         and not (outlet and outlet.inside_outlet(path)))


def finish_artifacts(worksheet, cwd, final, edit_target=None):
    slop = revision_modules()
    excluded = {worksheet, answer_paths(worksheet)[0].resolve(), Path(final).resolve(), edit_target}
    artifacts = list(worksheet_artifacts(worksheet, cwd, slop.ARTIFACTS, excluded=excluded))
    for artifact in artifacts:
        if artifact.suffix.lower() in {'.md', '.tex', '.qmd'}:
            reading_artifact(artifact)
    return {path: path.read_bytes().decode('utf-8') for path in artifacts}


def clean_deliverables(body, final, artifacts, *, cwd, genre=None, inspect=False, previous=None,
                       review_options=None):
    """Adopt only meaning-preserving static edits; stage artifact updates for finish."""
    slop = revision_modules()
    from revision_diff import compare_revisions

    cleaned, reports = slop.fix_deliverables(body, final, tuple(artifacts), inspect=inspect,
                                             previous=previous, genre=genre, project=cwd,
                                             commit_artifacts=False, **(review_options or {}))

    def preserve(source, path, cleaned, report):
        if path.suffix.lower() not in slop.CODE and report['flagged'] and not report.get('deletion_candidates'):
            # Unregistered prose may have line-only findings. Use slop's own
            # positional scan for the proposal rather than dropping its facts.
            policy = slop.delivery_policy()
            candidates = slop.deletion_candidates(cleaned, policy, genre=genre if path == final else None)
            if candidates:
                report['deletion_candidates'] = candidates
                proposed, deleted = slop.delete_flagged(cleaned, policy, candidates=candidates)
                if deleted:
                    report['deletion'] = {'deleted': deleted,
                                          'retained': [unit for _, _, unit in slop.prose_units(proposed)],
                                          'proposed_text': proposed}
        if path.suffix.lower() not in slop.CODE and source != cleaned:
            changes = compare_revisions(source, cleaned, old_path=str(path), new_path=str(path))
            protected = [row for row in changes['candidates']
                         if row['kind'] in ('quantity', 'protected', 'registered')
                         or row['subkind'] in ('condition_changed', 'required_claim_removed')]
            if (path != final and path.suffix.lower() in {'.md', '.tex', '.qmd'}
                    and conduct.load_component('claim_record').READING_GENRE.search(source)):
                protected.append({'kind': 'registered', 'subkind': 'reading_claim_trace',
                                  'basis': 'The artifact has a passing reading claim record; revise that record first.'})
            if protected:
                # A proposal may change a quantity, source or scientific condition.
                # Retain the original and give the writer the specific comparison.
                report['preservation'] = protected
                report['proposed_body'] = cleaned
                cleaned = source
        return cleaned

    cleaned = preserve(body, final, cleaned, reports[0])
    staged = dict(artifacts)
    for report in reports[1:]:
        path = Path(report['file'])
        updated = artifacts[path]
        if update := report.get('artifact_update'):
            if update['before_sha256'] != sha(artifacts[path]):
                raise ValueError(f'Artifact changed during finish: {path}. Read its latest content, reconcile the edits and rerun the original finish command with the same worksheet, session and updated draft.')
            updated = update['after']
        staged[path] = preserve(artifacts[path], path, updated, report)
    return cleaned, reports, staged


def marked_passages(reports):
    return [{'file': report['file'], **hit} for report in reports for hit in report['flagged']]


PROSE_REPAIR_INSTRUCTION = (
    'Check what facts a deletion would remove. Where the information serves the reader, rewrite the passage for that purpose. '
    'State the answer and its determining evidence; remove repetitions and work logs. '
    'Move each flagged caveat, limitation, assumption, alternative explanation, precision comment and significance remark '
    'into the session\'s 要注意点一覧 when the hook has given one (it is deleted unread after acceptance); '
    'delete it from the deliverable in every case. '
    'Use the deletion draft as a proposal. Compare each changed claim with the adopted result and its source. '
    'Keep every number, unit, sign and fact, including the relationship each quantity measures. '
    'Resolve the marked code findings in their source files. '
    'Use lists when they make parallel facts or comparisons easier to read. Two items may serve a comparison. '
    'Keep short definitions, slide messages and linked reasoning in their appropriate form. '
    'Use a connective for the actual relation between sentences; composition rates and sentence length guide review. '
    'Consult the Japanese originals at the unit being revised.'
)


def project_root(worksheet, state=None):
    """The session's project, else the directory holding the worksheet's work/ ancestor
    (work/<topic>.md and deeper worksheets such as work/a/b/worksheet.md share one root)."""
    if (state or {}).get('project'):
        return Path(state['project'])
    worksheet = Path(worksheet).resolve()
    return next((parent.parent for parent in worksheet.parents if parent.name == 'work'), worksheet.parent.parent)


def answer_paths(worksheet):
    return (worksheet.with_name(worksheet.stem + '-answer.md'),
            worksheet.with_name(worksheet.stem + '-answer-state.json'))


def decision_body(worksheet, *, cwd=None, state=None):
    found = sections(worksheet.read_text(encoding='utf-8'))
    if problems := interpretation_problems(found, cwd or project_root(worksheet, state), state, worksheet):
        raise ValueError('; '.join(problems))
    return decision_projection(found)


def decision_projection(found):
    return '\n'.join(line for section in SECTIONS[:6] for line in found.get(section, []))


def answer_state(path):
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}


def body_text(body):
    return body.rstrip('\r\n')


def sha(body):
    return hashlib.sha256(body.encode('utf-8')).hexdigest()


def decision_hash(worksheet):
    # Hash the exact projection that was accepted at finish. Stage validation is
    # contextual and is performed by finish and the Stop worksheet check.
    found = sections(worksheet.read_text(encoding='utf-8'))
    return sha(decision_projection(found))


def registered_finish(worksheet, session):
    registered = load_state(session).get('finish_input', {})
    return registered if worksheet and registered.get('worksheet') == str(Path(worksheet).resolve()) else {}


def register_finish(args, format_name=None):
    worksheet = Path(args.worksheet).resolve()
    argv = ['python3', str(CHECK_SCRIPT), args.command, str(worksheet), '--session', args.session]
    stdin = ''
    if format_name:
        argv.insert(4, str(args.draft.resolve()))
        if getattr(args, 'max_words', None) is not None:
            argv.extend(['--max-words', str(args.max_words)])
    else:
        if args.claim_record is not None:
            argv.extend(['--claim-record', str(args.claim_record.resolve())])
        if args.format:
            argv.extend(['--format', args.format])
        stdin = Path(os.path.realpath('/proc/self/fd/0'))
        if not stdin.is_file():
            stdin = worksheet.with_name(worksheet.stem + '-draft.md')
    if getattr(args, 'revise_check', None):
        argv.extend(['--revise-check', str(args.revise_check)])
    if getattr(args, 'revision_output', None):
        argv.extend(['--revision-output', str(args.revision_output)])
    if args.inspect:
        argv.append('--inspect')
    if args.body:
        argv.append('--body')
    state = load_state(args.session)
    state['finish_input'] = {'worksheet': str(worksheet), 'command': shlex.join(argv)
                             + (' < ' + shlex.quote(str(stdin)) if stdin else ''),
                             'format': format_name}
    save_state(args.session, state)


def repair(code, worksheet=None, session='default', missing=None, passages=None, inspect=False):
    selected = str(worksheet) if worksheet else 'work/TOPIC.md'
    command = ('python3 ' + shlex.quote(str(CHECK_SCRIPT)) + ' finish ' + shlex.quote(selected) + ' --session ' +
               shlex.quote(session) + (' --inspect' if inspect else '') + ' < ' + shlex.quote(str(Path(selected).with_name(Path(selected).stem + '-draft.md'))))
    registered = registered_finish(worksheet, session)
    command = registered.get('command', command)
    if code == 'BINDING_REQUIRED':
        command = ('python3 ' + shlex.quote(str(CHECK_SCRIPT)) + ' bind-worksheet '
                   + (shlex.quote(selected) if worksheet else 'work/TOPIC.md --create') + ' --session ' + shlex.quote(session))
    if code == 'FINAL_BODY_MISMATCH' and worksheet:
        command = 'cat ' + shlex.quote(str(answer_paths(Path(worksheet))[0]))
    messages = {
        'BINDING_REQUIRED': 'No worksheet is bound to this session. Replace TOPIC with the task name and run the '
                            'repair_command: it creates work/TOPIC.md from runtime/WORKSHEET.md when the file is missing '
                            'and binds it. Fill sections 1-7, save the reply as work/TOPIC-draft.md and run finish. When '
                            'missing_fields lists several worksheets written in this task, bind the one for this request.',
        'PUBLICATION_FAILED': 'Publication failed and partial writes were restored. Verify the worksheet and all declared '
                              'output paths remain writable and current; rerun the returned repair_command.',
        'RECEIPT_MISSING': 'Finish has not produced an answer for this worksheet, or its receipt or linked files cannot be '
                           'read. Save the reply at the draft path the repair_command reads after <, run the repair_command '
                           'and return the saved body it writes.',
        'ANALYSIS_CONTRACT': 'The specs or saved results differ from the analysis contract in registry/analyses.json. '
                             'Rerun the contracted runner method on the contracted spec, or record the user\'s decision '
                             'in the contract, then run check_command and the returned repair_command.',
        'STALE_DECISION': 'The worksheet decision has changed since finish; run the returned repair_command with the current '
                          'worksheet and corresponding complete draft.',
        'STALE_ANSWER': 'The answer file or its hash, or a registered structure artifact, differs from the finish receipt. '
                        'Run the returned finish repair_command to regenerate the answer from the matching draft and current '
                        'validated manuscript and worksheet.',
        'SCALAR_PROJECTION': 'A deliverable with a table or figure takes each quantity from saved results or a source '
                             'passage through scalar projection, so its numbers and its exhibits agree. For each file '
                             'in missing_fields, define the listed quantities in an ers-scalar-projection-v1 spec (saved '
                             'result keys, or a value with its source document_id and locator), put {{stat:ID}} where '
                             'they stand, run the command given there, then run the returned repair_command.',
        'STALE_ARTIFACT': 'A deliverable named under "Deliverable and its path" was written or changed in this task after finish, so '
                          'finish has not checked it. Run the returned repair_command so finish checks and records the '
                          'deliverable as it stands, and return the saved body.',
        'STALE_REVISION_REVIEW': 'The linked revision_review sidecar is stale or failing. Run finish with --revise-check '
                                 'REQUEST.json on the current registered inputs, and regenerate the receipt through the '
                                 'returned repair_command.',
    }
    return {'status': 'blocked', 'code': code, 'worksheet': str(worksheet) if worksheet else None,
            **({'message': messages[code]} if code in messages else {}),
            'missing_fields': missing or [], 'marked_passages': passages or [],
            'expected_inputs': ['worksheet', registered['format'] + ' JSON draft' if registered.get('format')
                                else 'complete UTF-8 body', 'session'],
            'transition': 'repair', 'repair_command': command,
            # A second rejection carries the same instruction as the first, so the repair needs no earlier output.
            **({'procedure': f'runtime/WRITING.md section 2 ({DOC_SECTION} runtime/WRITING.md 2)',
                'writing_instruction': PROSE_REPAIR_INSTRUCTION}
               if code in ('PROSE_REPAIR', 'PROSE_REPAIR_INCOMPLETE') else {})}


SPILL_CHARS = 6000


def spill_passages(result, limit=SPILL_CHARS):
    """Keep a long repair list readable: hosts cut tool output, so a list past LIMIT characters goes to
    WORKSHEET-repair.jsonl (one marked passage per line) and the reply keeps the counts, the first passages,
    the file and the command that pages it. Editorial advisories past LIMIT go to WORKSHEET-advisories.json
    and the reply keeps their file and count."""
    passages = result.get('marked_passages') or []
    worksheet = result.get('worksheet')
    if not worksheet or len(json.dumps(result, ensure_ascii=False)) <= limit:
        return result
    path = Path(worksheet).with_name(Path(worksheet).stem + '-repair.jsonl')
    path.write_text(''.join(json.dumps(item, ensure_ascii=False) + '\n' for item in passages), encoding='utf-8')
    counts = Counter(str(item.get('file', '')) for item in passages if isinstance(item, dict))
    result = {**result, 'marked_passages': passages[:5], 'marked_passage_count': len(passages),
              'marked_passages_by_file': dict(counts), 'marked_passages_file': str(path),
              'read_command': f'sed -n 1,40p {shlex.quote(str(path))}'}
    result['advisories'] = spill_advisories(result.get('advisories'), worksheet, limit // 2,
                                            'editorial candidates; the block is decided by marked_passages')
    return result


def spill_advisories(advisories, worksheet, limit, note):
    """Editorial advisories past LIMIT characters go to WORKSHEET-advisories.json; the reply keeps their file and count."""
    if not advisories or not worksheet or len(json.dumps(advisories, ensure_ascii=False)) <= limit:
        return advisories
    kept = Path(worksheet).with_name(Path(worksheet).stem + '-advisories.json')
    kept.write_text(json.dumps(advisories, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return {'count': sum(len(entry.get('deletion_candidates', [])) + len(entry.get('candidates', []))
                         + len(entry.get('review', [])) for entry in advisories if isinstance(entry, dict)),
            'file': str(kept), 'note': note}


class FinishError(ValueError):
    def __init__(self, result):
        self.result = result
        super().__init__(result['code'])


# A Markdown table (a row above its rule), an image, or a TeX table, tabular, figure or included graphic.
EXHIBIT = re.compile(r'^[ \t]*\|.*\|[ \t]*\n[ \t]*\|?[ \t]*:?-{3,}|!\[[^\]]*\]\([^)]+\)'
                     r'|\\begin\{(?:table|tabular|figure)\*?\}|\\includegraphics', re.M)
# A width such as {0.91\linewidth}, a layout, float or font setting, an exponent, the level of an interval
# (95 percent confidence), the base of a rate (per 1,000, 1,000人あたり), a legal section (§1306.04) and the
# number of a label (Section 5.2, version 2.0, 表3.1) are no quantity.
NO_QUANTITY_AFTER = re.compile(
    r'\s*\\(?:line|text|column|paper)(?:width|height)\b|\s*(?:あたり|当たり)'
    r'|\s*(?:(?:simultaneous|pointwise|uniform|joint)\s+)?(?:confidence\b|credible\b|intervals?\b|bands?\b)'
    r'|\s*(?:信頼|信用)区間')
NO_QUANTITY_BEFORE = re.compile(
    r'(?:\b(?:Sections?|Tables?|Figures?|Appendix|Chapter|Equation|Eq\.|Panel|Column|Model|[Vv]ersion|[Rr]elease|per)'
    r'|第|表|図|節|§)[ \t~]*$'
    r'|\\(?:arraystretch|baselinestretch|scalebox|resizebox|raisebox|setstretch|linespread|fontsize|vspace|hspace'
    r'|addlinespace|setlength|addtolength|rule|kern|hskip|vskip|topfraction|bottomfraction|textfraction'
    r'|floatpagefraction|dbltopfraction|dblfloatpagefraction)\*?\}?(?:\{[^{}\n]*\})*\s*[{\[]\s*$'
    r'|[\^_]\{?\s*$')
TEX_INPUT = re.compile(r'\\(?:input|include|subfile)\{([^}]+)\}')
SCALAR_SUFFIXES = {'.md', '.tex', '.qmd'}


def exhibit_file(path, text):
    """A file that holds tables or figures and TeX settings around them, as paper_table.py and research_artifacts.py
    table write them from saved results; the prose that reads it carries the projected quantities."""
    body = re.sub(r'(?<!\\)%.*', '', text)
    if Path(path).suffix.lower() == '.tex':
        rest, found = re.subn(r'\\begin\{(table|figure|tabular|longtable|sidewaystable|sidewaysfigure)\*?\}.*?'
                              r'\\end\{\1\*?\}', '', body, flags=re.S)
        while found and (shorter := re.sub(r'\{[^{}]*\}|\[[^\[\]]*\]', '', rest)) != rest:
            rest = shorter
        return bool(found) and not re.search(r'[A-Za-z]{2,}|\d', re.sub(r'\\[A-Za-z@]+\*?', '', rest))
    # paper_table.py writes a bold caption, the table rows and a bold Notes line.
    rows = [line.strip() for line in body.splitlines() if line.strip()]
    return any(row.startswith('|') for row in rows) and all(
        re.match(r'\||!\[|\*\*|(?:Table|Figure|Notes?)\b|: ', row) for row in rows)


def tex_inputs(path, text, depth=3, seen=None):
    r"""The files a TeX deliverable reads with \input, \include or \subfile, from its folder or the two above."""
    found, seen = {}, set() if seen is None else seen
    if Path(path).suffix.lower() != '.tex' or depth == 0:
        return found
    for name in TEX_INPUT.findall(re.sub(r'(?<!\\)%.*', '', text)):
        for folder in [Path(path).parent, *Path(path).parent.parents][:3]:
            child = folder / name
            child = child if child.suffix else child.with_suffix('.tex')
            if child.is_file():
                break
        else:
            continue
        if (child := child.resolve()) in seen:
            continue
        seen.add(child)
        try:
            found[child] = child.read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError):
            continue
        found.update(tex_inputs(child, found[child], depth - 1, seen))
    return found


def scalar_problems(path, text, exhibit=None):
    """A deliverable with a table or figure states its quantities by scalar projection: each number with a unit
    other than a year, and each decimal or signed number, lies in a span of PATH.scalar-trace.json. EXHIBIT says
    whether the deliverable the file belongs to carries one (default: the file itself). A TeX or Markdown option
    value (width=0.8, paperwidth=960bp), the settings and labels NO_QUANTITY_* name, the dash of a range and a
    year are no quantity, and an exhibit file written by the table and figure tools is read as is."""
    if Path(path).suffix.lower() not in SCALAR_SUFFIXES or exhibit_file(path, text):
        return []
    if not (EXHIBIT.search(text) if exhibit is None else exhibit):
        return []
    revision_modules()  # puts harness/ on the import path
    import research_artifacts
    def stated_quantity(q):
        before, after = text[max(0, q['raw_start'] - 200):q['raw_start']], text[q['raw_end']:q['raw_end'] + 16]
        if (q['kind'] != 'number' or not re.search(r'\d', q['raw']) or q['raw'].startswith('=')
                or NO_QUANTITY_AFTER.match(after) or NO_QUANTITY_BEFORE.search(before)
                or re.fullmatch(r'(?:19|20)\d\d', q['raw'])):
            return False
        if q['unit_status'] == 'known':
            return q['unit'] != 'year'
        # The second end of a range (2010--19, 65-74) and a difference ((x)-1, C - 10) carry a dash, no sign.
        signed = re.match(r'[+\-−–]\d', q['raw']) and not re.search(r'[\d\-–)\]]$', before)
        return q['unit'] == 'unitless' and bool(signed or re.search(r'\.\d', q['raw']))
    stated = [q for q in research_artifacts.revision_quantities(text) if stated_quantity(q)]
    trace = Path(path).with_name(Path(path).name + '.scalar-trace.json')
    try:
        spans = [(o['target']['start'], o['target']['end']) for o in json.loads(trace.read_text(encoding='utf-8'))['occurrences']]
    except (OSError, ValueError, KeyError, TypeError):
        spans = []
    typed = [q for q in stated if not any(start <= q['raw_start'] and q['raw_end'] <= end for start, end in spans)]
    if not typed:
        return []
    shown = ', '.join('line {} {}'.format(q['line'], q['raw']) for q in typed[:5])
    return [f'{path}: {len(typed)} of {len(stated)} quantities are typed in, not projected ({shown}); write the file as '
            'a template with {{stat:ID}} tokens and run python3 harness/research_artifacts.py scalars --root ROOT '
            f'--spec SPEC --template TEMPLATE --output {path} --trace {trace} '
            '(skills/econ-writing/references/result-artifacts.md, scalar projection)']


def finish_scalars(artifacts, worksheet, session):
    """A TeX deliverable and the files it inputs form one deliverable: an exhibit in any of them puts all under the
    scalar projection."""
    files = {}
    for path, text in artifacts.items():
        if Path(path).suffix.lower() not in SCALAR_SUFFIXES:
            continue
        group = {Path(path): text, **tex_inputs(path, text)}
        exhibit = any(EXHIBIT.search(member) for member in group.values())
        for member, member_text in group.items():
            files[member] = (member_text, files.get(member, ('', False))[1] or exhibit)
    if missing := [problem for path, (text, exhibit) in files.items() for problem in scalar_problems(path, text, exhibit)]:
        raise FinishError(repair('SCALAR_PROJECTION', worksheet, session, missing))


def finish_structures(body, answer, receipt, artifacts, worksheet, session, state):
    sources = [(answer, body)]
    sources.extend((path, text) for path, text in artifacts.items()
                   if path.suffix.lower() in {'.md', '.tex', '.qmd'})
    sources = [(source, text) for source, text in sources if 'ers-structure' in text or
               source.with_name(source.name + '.scalar-trace.json').is_file() or
               source.name == 'content.md' and source.with_name('meeting.json').is_file()]
    if not sources:
        return [], []
    directory = Path(__file__).resolve().parent
    path = next(candidate for candidate in (directory.parent / 'harness/genre_structures.py',
                                            directory / 'genre_structures.py') if candidate.is_file())
    spec = importlib.util.spec_from_file_location('ers_genre_structures', path)
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    saved, returned, blocked = [], [], []
    try:
        prior = answer_state(receipt).get('structures', [])
    except (OSError, ValueError):
        prior = []
    try:
        for source, text in sources:
            trace_path = source.with_name(source.name + '.scalar-trace.json')
            bundle = source.parent if source.name == 'content.md' and source.with_name('meeting.json').is_file() else None
            trace = json.loads(trace_path.read_text(encoding='utf-8')) if trace_path.is_file() else None
            root = next((parent.parent for parent in worksheet.parents if parent.name == 'work'), worksheet.parent)
            if bundle:
                engine_path = str(path.parent)
                if engine_path not in sys.path:
                    sys.path.insert(0, engine_path)
                from research_meetings import bundle_placements, load_meeting
                meeting, bodies, revision = load_meeting(bundle)
                result = {'body_sha256': sha(text), 'pass': True, 'source_revision': revision,
                          'placement_catalog': bundle_placements(root, meeting, bodies, trace=trace, body=text)}
            else:
                result = engine.inspect_structure(text, trace=trace, root=root)
            if result is None:
                continue
            record = {key: result[key] for key in ('body_sha256', 'outline_sha256') if key in result}
            record['path'] = str(source)
            catalog = result.get('placement_catalog')
            if catalog:
                record['placement_catalog'] = {key: value for key, value in catalog.items() if key != 'unresolved'}
                record['placement_findings_sha256'] = sha(json.dumps(catalog['unresolved'], sort_keys=True))
            if result['pass']:
                saved.append(record)
                if record not in prior:
                    if catalog and any(row.get('path') == str(source) and row.get('placement_findings_sha256') ==
                                       record['placement_findings_sha256'] for row in prior):
                        result = {**result, 'placement_catalog': record['placement_catalog']}
                    returned.append({**result, 'path': str(source)})
            else:
                blocked.append({**result, 'path': str(source)})
    except (KeyError, TypeError, ValueError) as exc:
        raise FinishError(repair('STRUCTURE_INPUT', worksheet, session, [str(exc)])) from exc
    if blocked:
        key = sha(str(worksheet) + '\0' + json.dumps(blocked, ensure_ascii=False, sort_keys=True))
        failure = repair('STRUCTURE_REPAIR', worksheet, session)
        if state.get('structure_repair_sha256') != key:
            state['structure_repair_sha256'] = key
            save_state(session, state)
            failure['structures'] = blocked
        raise FinishError(failure)
    return saved, returned


def transfer_generation(path, root, store, result_id):
    ledger = conduct.load_component('state')
    store = ledger.relative(root, store)
    tasks = json.loads((root / store).read_text(encoding='utf-8'))['tasks']
    task = tasks.get(result_id, {})
    outputs = task.get('outputs', {})
    execution = outputs.get('research:execution', {}).get('value', {})
    results = outputs.get('research:outputs', {}).get('value', {})
    if task.get('status') != 'completed' or execution.get('returncode') != 0 or not results:
        raise ValueError('Select the task ID of a completed research generation with saved outputs.')
    for result in results.values():
        if not ledger.output_current(root, tasks, result_id, result):
            raise ValueError(f'The saved generation output changed: {result}. Restore the registered output version or select a completed generation (--generation TASK_ID) whose saved outputs match their recorded hashes.')
    command = shlex.join(execution.get('argv') or [])
    revision = execution.get('producer', {}).get('commit') or outputs['research:execution']['version']
    provenance = f'Generation {result_id} at {revision} ({store})'
    references = ', '.join(f'{name} `{result}`' for name, result in results.items())
    entries = ((SECTIONS[4], 'Commands run and saved result files',
                f'{provenance}; {command or "runner operation"} in {execution["cwd"]}; {references}'),
               (SECTIONS[6], 'Deliverable and its path', references))
    before = path.read_bytes().decode('utf-8')
    text = before
    for heading, label, value in entries:
        start = re.search(r'(?m)^## +' + re.escape(heading[:2]) + r'[^\n]*$', text)
        if not start:
            raise ValueError('Complete the heading ' + heading + ' before transferring the generation.')
        end = re.search(r'(?m)^#{1,2} ', text[start.end() + 1:])
        stop = len(text) if end is None else start.end() + 1 + end.start()
        entry = f'{label}: {value}'
        original = text[start.end():stop]
        if entry not in original.splitlines():
            label_line = re.compile(r'(?m)^' + re.escape(label) + r':[^\n]*$')
            updated = label_line.sub(lambda _: entry, original, count=1) if not filled(original.splitlines(), label) else original
            if updated == original:
                updated = original.rstrip('\n') + '\n' + entry + '\n\n'
            text = text[:start.end()] + updated + text[stop:]
    conduct.load_component('slop').write_change(path, before, text)


def bind_worksheet(worksheet, session, *, create=False, generation=None, store='.agents/state/team.json'):
    state = load_state(session)
    selected = worksheet or state.get('worksheet')
    if not selected:
        raise FinishError(repair('BINDING_REQUIRED', session=session))
    path = Path(selected).resolve()
    if create and not path.exists():
        hook = Path(__file__).resolve().parent
        template = next((candidate for candidate in (hook.parent / 'runtime/WORKSHEET.md',
                                                       hook.parent / 'WORKSHEET.md', hook / 'WORKSHEET.md')
                         if candidate.is_file()), None)
        if template is None:
            raise ValueError('Restore the registered worksheet template before creating a worksheet. Restore the installed runtime/WORKSHEET.md template (or the registered WORKSHEET.md fallback) and rerun bind-worksheet WORKSHEET --create --session SESSION.')
        text = template.read_text(encoding='utf-8')
        title = path.stem.replace('-', ' ').replace('_', ' ')
        text = text[text.index('# <topic>'):].replace('# <topic>', '# ' + title, 1)
        text = text.replace('Current step:\nNext action:', 'Current step: 1\nNext action: Fill section 1.', 1)
        metadata = []
        if route := state.get('entry_route'):
            metadata.append('Operation: ' + route[0])
            if {'formulation_situation', 'phenomenon_to_design'}.intersection(route):
                text = text.replace('Formulation:\n', 'Formulation: active\n', 1)
        if prompt := state.get('original_prompt'):
            metadata.append('Request: ' + ' '.join(prompt.split()))
        if metadata:
            text = text.replace('Status: open', '\n'.join([*metadata, 'Status: open']), 1)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open('x', encoding='utf-8') as stream:
                stream.write(text)
        except FileExistsError:
            pass
    if not path.is_file():
        raise FinishError(repair('WORKSHEET_MISSING', path, session))
    if generation:
        transfer_generation(path, Path(state.get('project', Path.cwd())), store, generation)
    if state.get('worksheet') != str(path):
        state['worksheet'] = str(path)
        save_state(session, state)
    return {'status': 'bound', 'worksheet': str(path)}


def draft_results(draft):
    if not isinstance(draft, dict) or not isinstance(draft.get('results'), list) or not draft['results']:
        raise ValueError('Supply a draft with a nonempty results list.')
    return draft['results']


def draft_fields(row, *keys):
    values = [row.get(key) for key in keys] if isinstance(row, dict) else []
    if len(values) != len(keys) or any(not isinstance(value, str) or not value.strip()
                                       or value.splitlines() != [value] for value in values):
        raise ValueError('Supply nonempty single-line text for ' + ', '.join(keys) + '.')
    return [value.strip() for value in values]


DRAFT_NUMBER = r'[+−-]?\s*(?:(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?|\.[0-9]+)'
DRAFT_QUANTITY = re.compile(rf'{DRAFT_NUMBER}(?:\s*(?:[–—~〜～-]|to)\s*{DRAFT_NUMBER})?')
PERCENT_UNITS = {'%', 'percent', 'パーセント'}


def comparison_value(first, second, transform):
    if transform == 'difference':
        return first - second
    if transform == 'relative_percent' and second != 0:
        return (first - second) / second * 100
    if transform == 'relative_percent':
        raise ValueError('A relative comparison requires a nonzero comparison value; give the absolute difference instead.')
    raise ValueError('Use difference or relative_percent for the comparison transform.')


def effect_calculation_record(row):
    """Use the saved comparison value as the denominator of an explicit relative effect."""
    if 'transform' not in row:
        return row
    transform = row['transform']
    if transform == 'difference':
        return row
    if transform != 'relative_percent' or row.get('unit') not in PERCENT_UNITS or 'scale' in row:
        raise ValueError('For relative_percent record the original treated and comparison values, with a percent unit.')
    try:
        first, second = (Decimal(str(row[key])) for key in ('treated', 'comparison'))
        if not first.is_finite() or not second.is_finite():
            raise ValueError('The saved comparison values must be finite. Set treated and comparison in the worksheet Effect calculation record to finite numeric values.')
        effect = comparison_value(first, second, transform)
    except (InvalidOperation, KeyError) as exc:
        raise ValueError('Record numeric treated and comparison values.') from exc
    # Reuse the established effect checker with the percentage calculated from
    # the two original levels. The worksheet retains the original denominator.
    return {**row, 'treated': str(effect), 'comparison': '0', 'unit': '%'}


def comparison_quantities(row, quantity, unit):
    if 'comparison' not in row:
        return None
    pair = row['comparison']
    draft_fields(pair, 'from', 'to')
    transform = pair.get('transform', 'difference')
    if not any(key in pair for key in ('from_quantity', 'to_quantity', 'transform')):
        return None
    first, second = draft_fields(pair, 'from_quantity', 'to_quantity')
    if not all(re.fullmatch(DRAFT_NUMBER, value) for value in (quantity, first, second)):
        raise ValueError('Give point estimates for the comparison and each group. Set results[].quantity, comparison.from_quantity and comparison.to_quantity to numeric point-estimate strings.')
    gap, left, right = (Decimal(re.sub(r'[,\s]', '', value.replace('−', '-'))) for value in (quantity, first, second))
    if transform == 'relative_percent':
        if unit not in PERCENT_UNITS:
            raise ValueError('A relative_percent comparison uses a percent unit, not percentage points. When results[].comparison.transform is relative_percent, set results[].unit to "%", "percent" or "パーセント", not percentage points.')
        level_unit, = draft_fields(pair, 'unit')
    else:
        level_unit = unit
        if 'unit' in pair and draft_fields(pair, 'unit')[0] != unit:
            raise ValueError("The levels and the absolute difference use the same unit. When comparison.transform is difference, set comparison.unit to the same value as the result's unit, or omit comparison.unit.")
    try:
        matches = comparison_value(left, right, transform).quantize(gap) == gap
    except InvalidOperation as exc:
        raise ValueError("The comparison values must be representable at the reported precision. Use numeric strings for quantity, comparison.from_quantity and comparison.to_quantity with magnitudes and decimal precision that permit the calculated comparison to be rounded to quantity's precision.") from exc
    if not matches:
        raise ValueError('The quantity disagrees with the recorded comparison values and transform. Set quantity to the value computed from comparison.from_quantity and comparison.to_quantity using comparison.transform (difference or relative_percent), rounded to the reported decimal precision.')
    return first, second, level_unit


def draft_quantity(row, *, signed=False):
    label, value, unit = draft_fields(row, 'label', 'quantity', 'unit')
    if not DRAFT_QUANTITY.fullmatch(value):
        raise ValueError(f'Give {label} a numeric quantity, such as +0, −25 or −2.4 to −3.8; a word, ± or % '
                         'goes in label or unit.')
    if (signed or 'comparison' in row or row.get('kind') in ('difference', 'change', 'effect')) and value[0] not in '+−-':
        raise ValueError(f'Give {label} an explicitly signed quantity, such as +0 for no change or −25 for a fall.')
    comparison_quantities(row, value, unit)
    return label, value, unit


def adopted_results(records):
    adopted = {}
    for row in records:
        key = row.get('result_id') or row.get('label')
        if not isinstance(key, str) or not key.strip() or key in adopted:
            raise ValueError('Give each adopted result a unique result_id or label in section 6.')
        if 'quantity' in row:
            draft_quantity({'label': key, **row})
        adopted[key] = row
    return adopted


def validate_adopted_results(worksheet, draft):
    if not worksheet.is_file() or not isinstance(draft, dict):
        return
    found = sections(worksheet.read_text(encoding='utf-8'))
    adopted = adopted_results(conduct.records('\n'.join(found.get(SECTIONS[5], [])), 'Adopted result'))
    rows = draft.get('results', [])
    if not isinstance(rows, list):
        return
    if isinstance(draft.get('policy_contrast'), dict):
        rows = [draft['policy_contrast'], *rows]
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            continue
        key = row.get('result_id') or row.get('label')
        saved = adopted.get(key) if isinstance(key, str) else None
        if saved is None:
            if adopted or 'result_id' in row:
                raise ValueError(f'Result row {index}: select a result recorded in section 6.')
        elif missing := [key for key in ('label', 'quantity', 'unit', 'sample', 'population', 'period', 'precision',
                                          'comparison', 'specification', 'estimand', 'outcome')
                         if key in saved and row.get(key) != saved[key]]:
            raise ValueError(f'Result row {index} disagrees with section 6: ' + ', '.join(missing) + '. Set these fields in the draft result row to the corresponding Adopted result record values in worksheet section 6.')


def labeled_lines(draft, *, signed=False):
    lines = []
    for row in draft_results(draft):
        label, quantity, unit = draft_quantity(row, signed=signed)
        line = f'{label} — {quantity} {unit}'
        if 'comparison' in row:
            start, end = draft_fields(row['comparison'], 'from', 'to')
            if levels := comparison_quantities(row, quantity, unit):
                first, second, level_unit = levels
                line += f' ({start}: {first} {level_unit}; {end}: {second} {level_unit})'
            else:
                line += f' ({start}–{end})'
        details = [draft_fields(row, key)[0] for key in ('sample', 'population', 'period', 'precision', 'specification', 'estimand', 'outcome') if key in row]
        if details:
            line += ' (' + '; '.join(details) + ')'
        lines.append(line)
    return lines


def claim_reason(claim, reason, *, separator=None):
    if separator is None:
        separator = '' if claim.rstrip('*_').endswith(('。', '．', '！', '？')) else ' '
    return claim + separator + reason


def result_blocks(draft, *, signed=False, bullets=False):
    """Keep a result's explanation with its validated quantity and comparison."""
    blocks = []
    for row, line in zip(draft_results(draft), labeled_lines(draft, signed=signed)):
        if 'reason' in row:
            reason, = draft_fields(row, 'reason')
            line = claim_reason(line, reason, separator='  \n  ' if bullets else '  \n')
        blocks.append(f'- {line}' if bullets else line)
    return blocks


def labeled_body(draft):
    paragraphs = result_blocks(draft)
    if 'recommendation' in draft:
        label, action = draft_fields(draft['recommendation'], 'label', 'action')
        paragraphs.append(f'{label} — {action}')
    reason = draft.get('reason', '')
    if not isinstance(reason, str):
        raise ValueError('Supply reason as text.')
    if ('recommendation' in draft and not reason.strip()
            and not all('reason' in row for row in draft_results(draft))):
        raise ValueError('Supply the reason for the recommendation.')
    if reason.strip():
        paragraphs.append(reason.strip())
    return '\n\n'.join(paragraphs)


def referee_body(draft):
    finding, evidence, decision, implication = draft_fields(draft, 'finding', 'evidence', 'decision', 'implication')
    return '\n\n'.join((claim_reason(finding, evidence), *result_blocks(draft),
                        f'Editorial decision — {decision}', implication))


BRIEF_HEADINGS = ('## Page 1 | Decision', '## Page 2 | Implementation')
BRIEF_HEADINGS_JA = ('## 1. 結論', '## 2. 対応')
BRIEF_MARK = re.compile(r'^## (?:Page [12] \||[12]\. (?:結論|対応)$)', re.M)


def brief_body(draft):
    decision, = draft_fields(draft, 'decision')
    results = '\n'.join(result_blocks(draft, signed=True, bullets=True))
    reason = draft.get('reason', '')
    if not isinstance(reason, str) or (not reason.strip()
                                       and not all('reason' in row for row in draft_results(draft))):
        raise ValueError('Supply reason as nonempty Markdown text or a reason for each result.')
    implementation = draft.get('implementation')
    if not isinstance(implementation, str) or not implementation.strip():
        raise ValueError('Supply implementation as nonempty Markdown text.')
    # A Japanese brief takes the headings of Japanese policy memos (1. 結論, 2. 対応).
    first, second = (BRIEF_HEADINGS_JA if re.search(r'[\u3040-\u30ff\u3400-\u9fff]', decision) else BRIEF_HEADINGS)
    return '\n\n'.join(part for part in (first, decision, results, reason.strip(), '---',
                                         second, implementation.strip()) if part)


def decision_reply_body(draft):
    decision, mechanism, effect, change, derivation = draft_fields(
        draft, 'decision', 'mechanism', 'effect', 'change', 'derivation')
    if not re.fullmatch(rf'{DRAFT_QUANTITY.pattern}\s*(?:[^\W\d_][^\d]*|[%‰])?', change):
        raise ValueError('Give change as a numeric quantity with its unit.')
    if effect.count('{change}') != 1:
        raise ValueError('Place {change} once in the effect sentence.')
    effect = effect.replace('{change}', change)
    return '\n\n'.join((claim_reason(decision, mechanism), claim_reason(effect, derivation)))


def table_body(draft):
    results = draft_results(draft)
    headings = draft.get('headings', {'label': 'Outcome', 'estimate': 'Estimate',
                                      'sample': 'Sample', 'period': 'Period'})
    before, after = draft.get('before', ''), draft.get('after', '')
    if not isinstance(before, str) or not isinstance(after, str):
        raise ValueError('Supply before and after as Markdown text.')

    def table_row(*cells):
        return '| ' + ' | '.join(cell.replace('|', r'\|') for cell in cells) + ' |'

    lines = [table_row(*draft_fields(headings, 'label', 'estimate', 'sample', 'period')),
             '|---|---:|---|---|']
    for row in results:
        label, quantity, unit = draft_quantity(row)
        sample, period = draft_fields(row, 'sample', 'period')
        if 'comparison' in row:
            start, end = draft_fields(row['comparison'], 'from', 'to')
            if levels := comparison_quantities(row, quantity, unit):
                first, second, level_unit = levels
                label += f' ({start}: {first} {level_unit}; {end}: {second} {level_unit})'
            else:
                label += f' ({start}–{end})'
        definitions = [draft_fields(row, key)[0] for key in ('specification', 'estimand', 'outcome') if key in row]
        if definitions:
            label += ' (' + '; '.join(definitions) + ')'
        if 'population' in row and (population := draft_fields(row, 'population')[0]) != sample:
            sample += f' ({population})'
        estimate = f'{quantity} {unit}'
        if 'precision' in row:
            estimate += f' ({draft_fields(row, "precision")[0]})'
        lines.append(table_row(label, estimate, sample, period))
    return '\n\n'.join(part for part in (before.strip(), '\n'.join(lines), after.strip()) if part)


def introduction_result(row, index=0):
    """Write one result sentence and alternate its final form (ja-ending-run)."""
    label, quantity, unit = draft_quantity(row)
    levels = comparison_quantities(row, quantity, unit)
    if re.match(r'[A-Za-z]', unit):
        unit = ' ' + unit
    finding = f'{label}は'
    group_estimates = ''
    if 'comparison' in row:
        pair = row['comparison']
        start, end = draft_fields(pair, 'from', 'to')
        transform = pair.get('transform', 'difference')
        comparison = '前者−後者' if transform == 'difference' else '(前者−後者)/後者'
        finding = f'{start}と{end}の{label}（{comparison}）は'
        if levels:
            first, second, level_unit = levels
            level_unit = (' ' + level_unit) if re.match(r'[A-Za-z]', level_unit) else level_unit
            group_estimates = f'前者の推定値は{first}{level_unit}，後者は{second}{level_unit}'
    context = [draft_fields(row, key)[0] for key in ('sample', 'population', 'period', 'precision', 'specification', 'estimand', 'outcome') if key in row]
    precision = f'（{"，".join(dict.fromkeys(context))}）' if context else ''
    ending = 'となる' if index % 2 else 'である'
    if group_estimates:
        return f'{finding}{quantity}{unit}{precision}で，{group_estimates}{ending}．'
    return f'{finding}{quantity}{unit}{precision}{ending}．'


def introduction_body(draft, *, policy_contrast=''):
    stakes, decision, design, contribution = draft_fields(draft, 'stakes', 'decision', 'design', 'contribution')
    evidence = [design, *(introduction_result(row, index) for index, row in enumerate(draft_results(draft)))]
    if 'interpretation' in draft:
        interpretation = draft['interpretation']
        if not isinstance(interpretation, str) or not interpretation.strip():
            raise ValueError('Supply interpretation as nonempty Markdown text.')
        interpretation = interpretation.strip()
        evidence.append(('\n\n' if '\n' in interpretation else '') + interpretation)
    return '\n\n'.join((stakes + policy_contrast + decision, ''.join(evidence), contribution))


def targeted_introduction_body(draft):
    contrast = draft.get('policy_contrast') if isinstance(draft, dict) else None
    if not isinstance(contrast, dict) or 'comparison' not in contrast:
        raise ValueError('Supply policy_contrast with the signed effect gap and its comparison groups.')
    return introduction_body(draft, policy_contrast=introduction_result(contrast))


def closing_problems(header):
    """A closed worksheet's header lines, each named with the exact line it takes."""
    return [f'{key}: the header line reads exactly "{key}: {value}" when the worksheet is closed (it reads '
            f'"{key}: {label_value(header, key)}")' for key, value in CLOSED_WORKSHEET.items() if label_value(header, key) != value]


def finish_calculations(decision, body, worksheet, session):
    """Verify the saved action and comparison before considering prose edits."""
    for label, check in (('Decision calculation', 'decision_record'), ('Effect calculation', 'effect_record')):
        for row in conduct.records(decision, label):
            artifacts = conduct.load_component('research_artifacts')
            calculation_body = body
            if check == 'effect_record':
                try:
                    row = effect_calculation_record(row)
                except ValueError as exc:
                    raise FinishError(repair('CALCULATION_MISMATCH', worksheet, session, [label, str(exc)])) from exc
            if check == 'effect_record' and row.get('unit') in ('分', 'min', 'minute', 'minutes'):
                # Mark minute quantities before the unitless comparison so bare numbers cannot match.
                calculation_body = re.sub(rf'({DRAFT_NUMBER})[ \t]*(?:分|min(?:ute)?s?\b)(短くなる|長くなる)?',
                                          lambda m: '〔分〕' + m[1] + {None: '', '短くなる': '減る', '長くなる': '増える'}[m[2]],
                                          body, flags=re.I)
                row = {**row, 'unit': 'unitless', 'outcome': f'(?:{row.get("outcome") or "(?!)"}).*?〔分〕'}
            if not getattr(artifacts, check)(row, calculation_body):
                raise FinishError(repair('CALCULATION_MISMATCH', worksheet, session, [label]))


def finish_revision_evidence(worksheet_text, body, worksheet, session):
    root = worksheet.parent.parent
    for row in conduct.records(worksheet_text, 'Revision evidence'):
        try:
            for key in ('original', 'contract'):
                if not (root / row[key]).resolve().is_relative_to(root):
                    raise ValueError('Revision evidence belongs to the worksheet project. Set original and contract in the worksheet Revision evidence JSON to files resolved within the worksheet project.')
            original = (root / row['original']).read_text(encoding='utf-8')
            contract = json.loads((root / row['contract']).read_text(encoding='utf-8'))
            if not conduct.load_component('research_artifacts').revision_matches(original, body, contract):
                raise ValueError('The revision changed a saved result, quotation or equation. Correct the finish draft to preserve the saved results, quotations and equations specified by the worksheet Revision evidence contract; re-run finish with the same record.')
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise FinishError(repair('REVISION_MISMATCH', worksheet, session, [str(exc)])) from exc


def finish_analysis_contract(root, worksheet, session):
    """A project with an analysis contract or saved runner results finishes when specs and results match the contract."""
    registry = conduct.load_component('project_registry')
    folder = Path(worksheet).resolve().parent
    inside = folder.parts[len(Path(root).resolve().parts):]
    # a worksheet in a topic folder (work/<topic>/) keeps its own contract in <topic>/registry/analyses.json
    project = folder if 'work' in inside[:-1] else Path(root)
    try:
        problems = registry.contract_problems(project)
    except registry.RegistryError as exc:
        problems = [str(exc)]
    if problems:
        raise FinishError({**repair('ANALYSIS_CONTRACT', worksheet, session, problems),
                           'check_command': f'python3 {ERS_ROOT / "harness/project_registry.py"} --root {shlex.quote(str(project))} check'})


def finish(worksheet, body, session, inspect=False, *, include_body=False, max_words=None, claim_path=None, claim_format=None,
           revision_request=None, revision_output=None):
    if revision_output is not None and revision_request is None:
        raise ValueError('revision output requires an explicit revision review: Use --revision-output together with --revise-check REQUEST.json.')
    if max_words is not None and max_words < 1:
        raise ValueError('Give --max-words a positive limit.')
    worksheet = Path(worksheet).resolve()
    state = load_state(session)
    root = project_root(worksheet, state)
    _, problems = worksheet_problems(root, 0, 7, worksheet, state=state)
    if problems:
        raise FinishError(repair('WORKSHEET_MISSING' if not worksheet.is_file() else 'REQUIRED_FIELDS', worksheet, session, problems))
    worksheet_text = worksheet.read_text(encoding='utf-8')
    header = worksheet_header(worksheet_text)
    if label_value(header, 'Status').lower() == 'closed' and (missing := closing_problems(header)):
        raise FinishError(repair('REQUIRED_FIELDS', worksheet, session, missing))
    try:
        decision = decision_body(worksheet, cwd=root, state=state)
    except ValueError as exc:
        raise FinishError(repair('REQUIRED_FIELDS', worksheet, session, [str(exc)])) from exc
    body = body_text(body)
    if not body.strip():
        raise FinishError(repair('EMPTY_BODY', worksheet, session))
    answer, receipt = answer_paths(worksheet)
    edit_target = None
    if target := label_value(header, 'Edit target'):
        root = Path(state.get('project', worksheet.parent.parent))
        edit_target = (root / target).resolve()
        candidates = label_text(sections(worksheet_text).get(SECTIONS[6], []), 'Deliverable and its path', set())
        declared = {(root / (match['bare'] or match.group(match.lastgroup))).resolve()
                    for match in ARTIFACT_PATH.finditer(candidates)}
        if (state.get('worksheet') != str(worksheet) or not gated(edit_target, root)
                or not edit_target.is_file() or edit_target not in declared):
            raise FinishError(repair('REQUIRED_FIELDS', worksheet, session, ['Edit target / Deliverable and its path']))
    claim_record = conduct.load_component('claim_record')
    reading = (claim_record.READING_GENRE.search(body) or
               reading_requested(state.get('original_prompt', '')))
    if reading and claim_path is None:
        raise ValueError('Finish a paper reading with --claim-record and the marked writer draft')
    if claim_path is not None:
        body, trace = claim_record.check(claim_record.read(claim_path), body, claim_format)
        if not trace['pass']:
            raise FinishError({**repair('CLAIM_TRACE_REPAIR', worksheet, session), **trace})
        body = body_text(body)
    # A reading traces its paper through the claim record; other answers save every paper they cite.
    if not reading and (missing := citation_source_problems(body, (worksheet.parent, Path(root) / 'data/literatures'))):
        raise FinishError(repair('REQUIRED_FIELDS', worksheet, session, missing))
    # Registered numerical, claim and structure checks precede expression changes.
    finish_calculations(decision, body, worksheet, session)
    finish_revision_evidence(worksheet_text, body, worksheet, session)
    finish_analysis_contract(root, worksheet, session)
    original_body = body
    originals = finish_artifacts(worksheet, root, answer, edit_target)
    artifact_root = root  # the folder the deliverable paths resolved from; a revision review reassigns root below
    if missing := referee_problems(worksheet_text, worksheet, [body, *originals.values()]):
        raise FinishError(repair('REQUIRED_FIELDS', worksheet, session, missing))
    structures, structure_details = finish_structures(body, answer, receipt, originals, worksheet, session, state)
    genre = outlet_genre(state, 'research')
    explicit = genre if genre != 'freeform' and 'ers-structure' not in body else None
    review_options = {}
    if isinstance(revision_request, dict):
        options = {**revision_request.get('options', {}), **revision_request}
        explicit = options.get('genre', explicit)
        review_options = {key: options[key] for key in ('profile', 'field', 'required_headings', 'selection') if key in options}
    if not explicit and genre == 'freeform':
        recipe = registered_finish(worksheet, session).get('format')
        explicit = {'introduction': 'paper', 'targeted introduction': 'paper',
                    'referee': 'referee_report', 'brief': 'memo'}.get(recipe)
    body, reports, staged_artifacts = clean_deliverables(body, answer, originals, cwd=root, genre=explicit, inspect=inspect,
                                                        previous=state.get('prose_deletions'), review_options=review_options)
    if claim_path is not None and body != original_body:
        raise ValueError('Publish the passing reading body verbatim')
    conduct.remember_prose_deletions(state, reports)
    if any(report.get('deletion') for report in reports):
        save_state(session, state)
    if max_words is not None:
        # Japanese runs no spaces between words: each kana or kanji counts as one, as a Japanese length limit does.
        cjk = re.compile(r'[\u3040-\u30ff\u3400-\u9fff]')
        words = sum(any(char.isalnum() for char in cjk.sub('', token)) for token in body.split()) + len(cjk.findall(body))
        if words > max_words:
            raise ValueError(f'The brief has {words} words (a Japanese character counts as one). '
                             f'Shorten it to {max_words} words or fewer.')
    if claim_path is None and state.get('prompt') and genre == 'freeform' and not explicit and not ('ers-structure' in body or BRIEF_MARK.search(body)):
        slop = conduct.load_component('slop')
        reports[0]['flagged'].extend(slop.reply_structure(body, state['prompt']))
    passages = marked_passages(reports)
    inspection = {'review': [{'file': report['file'], **hit}
                             for report in reports for hit in report.get('review', [])]} if inspect else {}
    advisories = []
    for report in reports:
        entry = {key: report[key] for key in ('deletion_candidates', 'preservation', 'proposed_body') if report.get(key)}
        if editorial := report.get('editorial_review'):
            candidates = [hit for hit in editorial['candidates'] if hit['basis'] in ('academic-structure', 'academic-japanese')]
            entry.update(genre=editorial['genre'], structural_genre=editorial['structural_genre'],
                         candidates=candidates, excluded={key: editorial['excluded'][key] for key in ('structural', 'japanese')})
        review = [hit for hit in report.get('review', []) if hit.get('basis') not in ('academic-structure', 'academic-japanese')]
        if review and not inspect:
            entry['review'] = review
        if entry:
            advisories.append({'file': report['file'], **entry})
    if advisories:
        inspection['advisories'] = advisories
    identified = reports[0].get('editorial_review', {}).get('structural_genre', {}).get('genre')
    guidance = revision_modules().structure_genres().review_guidance(identified or explicit)
    if not guidance and filled(sections(worksheet_text).get(SECTIONS[5], []), 'Result against the predictions', 'Magnitude'):
        guidance = ('State the answer, decisive comparison and economic meaning as the exemplar documents do; '
                    'what the text mentions, where and at what length follows them.')
    if guidance:
        inspection['argument_review'] = {'guidance': guidance, 'status': 'author-review',
                                         'scope': 'Machine checks cover applicable registered fields, quantities, structure and saved-body hashes.'}
    # Repairs propose changes to the recorded artifacts; failed attempts leave their bytes intact.
    suggestions = [{'file': str(path), 'proposed_body': after}
                   for path, after in staged_artifacts.items() if originals[path] != after]
    if passages:
        proposal = reports[0].get('deletion', {}).get('proposed_text', body)
        repeated = state.get('slop_repair_worksheet') == str(worksheet)
        state['slop_repair_worksheet'] = str(worksheet)
        save_state(session, state)
        if repeated:
            raise FinishError({**repair('PROSE_REPAIR_INCOMPLETE', worksheet, session, passages=passages),
                               'draft_after_deletion': proposal, 'artifact_repairs': suggestions, **inspection})
        raise FinishError({**repair('PROSE_REPAIR', worksheet, session, passages=passages, inspect=inspect),
                           'draft_after_deletion': proposal, 'artifact_repairs': suggestions, **inspection})
    if not body.strip():
        raise FinishError(repair('EMPTY_BODY', worksheet, session))
    # Quantities are projected into the settled wording, and the imitation record then traces the projected text.
    finish_scalars(staged_artifacts, worksheet, session)
    # The imitation record traces the text that will be published, after expression repairs.
    documents = [path for path in originals if path.suffix.lower() in {'.md', '.tex', '.qmd'}]
    drafts = [(str(path), staged_artifacts.get(path, originals[path])) for path in documents]
    if not drafts and revision_modules().ABSTRACT_BLOCK.search(body):
        drafts = [('body.md', body)]
    if missing := imitation_problems(worksheet_text, worksheet, [body, *originals.values()], documents, drafts):
        raise FinishError(repair('REQUIRED_FIELDS', worksheet, session, missing))
    if body != original_body:
        finish_calculations(decision, body, worksheet, session)
        finish_revision_evidence(worksheet_text, body, worksheet, session)
    if body != original_body or staged_artifacts != originals:
        structures, structure_details = finish_structures(body, answer, receipt, staged_artifacts, worksheet, session, state)
    revision_report, revision_sidecar = None, None
    if revision_request is not None:
        root = worksheet.parent.parent
        revision_report = revise_check(root, revision_request, body=body)
        if revision_output is None and revision_report['preserved']:
            revision_output = answer.with_name(answer.name + '.revision-review.json')
        if revision_output is not None:
            revision_sidecar = str(revision_sidecar_path(root, revision_output, revision_report))
        if not revision_report['machine_pass']:
            # The failed report is returned without replacing a previously
            # verified finish sidecar or the published answer.
            raise FinishError({**repair('REVISION_MISMATCH' if revision_report['legacy_pass'] is False
                                        else 'REVISION_REVIEW_INCOMPLETE', worksheet, session),
                               'revision_review': revision_report, 'revision_sidecar': revision_sidecar})
    record = {'stage': 'finished', 'decision_sha256': sha(decision), 'answer_sha256': sha(body)}
    if revision_report is not None and revision_sidecar:
        record['revision_review'] = {'path': revision_sidecar, 'sha256': revision_report['report_sha256'],
                                     'version_sha256': revision_report['version_sha256']}
    if claim_path is not None:
        record['claim_trace'] = trace['trace']
    if structures:
        record['structures'] = structures
    # The deliverables finish checked; one written or changed after finish has not passed its checks.
    record['artifacts'] = {str(path): sha(text) for path, text in staged_artifacts.items()}
    record['artifact_root'] = str(artifact_root)
    if edit_target:
        record.setdefault('structures', []).append({'path': str(edit_target), 'body_sha256': sha(body)})
    closing = worksheet_text
    if label_value(header, 'Status').lower() == 'open':
        before = '\n'.join(header)
        for key, value in CLOSED_WORKSHEET.items():
            label = re.compile(r'^[ \t]*' + re.escape(key) + r'[ \t]*[:：][^\n]*$', re.M)
            line = f'{key}: {value}'
            before = label.sub(lambda _: line, before, count=1) if label.search(before) else before + '\n' + line
        closing = before + '\n' + worksheet_text[len('\n'.join(header)) + 1:]
    updates = {answer: body.encode(), receipt: (json.dumps(record) + '\n').encode(),
               worksheet: closing.encode()}
    updates.update({path: text.encode() for path, text in staged_artifacts.items()})
    if edit_target:
        updates[edit_target] = body.encode()
    if revision_sidecar:
        sidecar = Path(revision_sidecar)
        if sidecar in updates:
            raise ValueError('review sidecar overlaps finish output: Set --revision-output to a distinct .json file under work/ that is not the worksheet, answer, answer-state or any finish artifact path.')
        updates[sidecar] = (revision_json(revision_report) + '\n').encode('utf-8')
    previous = {path: path.read_bytes() if path.exists() else None for path in updates}
    staged, written = {}, []
    try:
        if previous[worksheet] != worksheet_text.encode():
            raise OSError('Worksheet changed during publication: Read the current worksheet, reconcile the update and rerun the original finish command on that worksheet.')
        if any(previous[path] != text.encode() for path, text in originals.items()):
            raise OSError('Artifact changed during publication: Re-read the worksheet artifact inputs and reconcile concurrent edits before rerunning the original finish command.')
        for path, data in updates.items():
            if data == previous[path]:
                continue
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                staged[path] = Path(stream.name)
                if previous[path] is not None:
                    os.fchmod(stream.fileno(), path.stat().st_mode & 0o777)
                stream.write(data)
        for path, source in staged.items():
            os.replace(source, path)
            written.append(path)
    except OSError as exc:
        for path in reversed(written):
            data = previous[path]
            if data is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(data)
        raise FinishError(repair('PUBLICATION_FAILED', worksheet, session)) from exc
    finally:
        for path in staged.values():
            path.unlink(missing_ok=True)
    if claim_path is not None:
        claim_record.record_reading(answer, body)
        if edit_target:
            claim_record.record_reading(edit_target, body)
    bind_worksheet(worksheet, session)
    state = load_state(session)
    revision = revision_hook('Finish', Path(state.get('project', worksheet.parent.parent)), state, {})
    return {'status': 'finished', 'worksheet': str(worksheet), 'answer_path': str(answer),
            'receipt_path': str(receipt), **record, **inspection,
            **({'revision': revision} if revision else {}),
            **({'revision_review': revision_report, 'revision_sidecar': revision_sidecar} if revision_report else {}),
            **({'body': body} if include_body else {}),
            **({'structure_details': structure_details} if structure_details else {}),
            'action': 'Return the complete saved body.'}


def answer_problem(worksheet):
    answer, receipt = answer_paths(worksheet)
    try:
        state = answer_state(receipt)
        if state.get('stage') not in ('finished', 'drafted'):
            return 'RECEIPT_MISSING'
        if state.get('decision_sha256') != decision_hash(worksheet):
            return 'STALE_DECISION'
        if not answer.is_file() or state.get('answer_sha256') != sha(body_text(answer.read_bytes().decode('utf-8'))):
            return 'STALE_ANSWER'
        if linked := state.get('revision_review'):
            root = worksheet.parent.parent.resolve()
            review = revision_json_read(root, linked['path'])
            if (review['report_sha256'] != linked['sha256'] or not review['machine_pass']
                    or revision_current(root, review)):
                return 'STALE_REVISION_REVIEW'
        for structure in state.get('structures', []):
            path = Path(structure['path'])
            if not path.is_file() or structure['body_sha256'] != sha(body_text(path.read_bytes().decode('utf-8'))):
                return 'STALE_ANSWER'
    except (OSError, KeyError, ValueError, TypeError):
        return 'RECEIPT_MISSING'
    return None


def artifact_problem(worksheet, state):
    """A deliverable named in the worksheet that this task wrote or changed after finish checked it.
    Files changed before the task started (a user's own edits) are left to the next finish."""
    answer, receipt = answer_paths(worksheet)
    try:
        record = answer_state(receipt)
        if 'artifacts' not in record:
            return None
        recorded = record['artifacts']
        known = set(recorded) | {structure['path'] for structure in record.get('structures', [])}
        root = Path(record.get('artifact_root') or project_root(worksheet, state))
        since = state.get('start', 0.0)
        for path in worksheet_artifacts(Path(worksheet), root, revision_modules().ARTIFACTS,
                                        excluded={Path(worksheet).resolve(), answer.resolve()}):
            if path.stat().st_mtime < since:
                continue
            if str(path) not in known or (str(path) in recorded
                                          and recorded[str(path)] != sha(path.read_bytes().decode('utf-8'))):
                return 'STALE_ARTIFACT'
    except (OSError, KeyError, ValueError, TypeError):
        return None
    return None


def stop_failure(state, session, result):
    state['blocks'] = state.get('blocks', 0) + 1
    counts = state.setdefault('reason_counts', {})
    counts[result['code']] = counts.get(result['code'], 0) + 1
    if state['blocks'] > MAX_STOP_BLOCKS:
        blocked = result.get('code')
        result.update(status='incomplete', code='RETRY_LIMIT', transition='incomplete', blocked_by=blocked,
                      message=f'The Stop retry limit was reached while {blocked} blocked the reply. Run hooks/check.py '
                              'finish on the worksheet and draft: its repair lists the open fields and passages. Complete '
                              'them and return the body finish writes before reporting completion.')
        state['completion'] = 'incomplete'
        save_state(session, state)
        return {'systemMessage': json.dumps(result), **result}
    save_state(session, state)
    return {'decision': 'block', 'reason': json.dumps(result), **result}


def promotion_stop(cwd, session, state, rejected=None):
    module_dir = Path(__file__).resolve().parent.parent / 'harness'
    if not (module_dir / 'promotion.py').is_file():
        return
    sys.path.insert(0, str(module_dir))
    try:
        conduct.load_component('promotion').stop(cwd, conduct, session, state.get('turn_start'), rejected or {})
    except (OSError, ValueError) as error:
        print(f'Promotion: {error}. Promotion failed. Inspect the current session\'s promotion outputs and fix the referenced file or state error before retrying Stop.', file=sys.stderr)
    finally:
        sys.path.remove(str(module_dir))


def outlet_artifact_kind(path, default, names, outlet):
    if path.suffix.lower() not in outlet.slop.PROSE:
        return default
    with path.open(encoding='utf-8', errors='replace') as stream:
        header = stream.read(16384)
    if match := OUTLET_MARKER.search(header):
        kind = json.loads(match[1]).get('genre')
        if kind in names:
            return kind
    if default == 'work_report' and any(
            all(f'## {heading}\n' in header for heading in headings[:3]) for headings in conduct.REPORT.values()):
        return default
    return None


def outlet_delivery(cwd, session, state, message, role, transcript_path):
    """Bind the turn's reply and artifact sources to their required lists."""
    outlet = outlet_module()
    if not outlet or state.get('pause') or 'outlet_accepted' in state:
        return None
    configuration = outlet.settings()
    names = outlet.enabled_names(configuration, outlet.client(transcript_path))
    if not names:
        return None
    kind = state.get('outlet_genre', 'freeform')
    if kind not in names:
        return None
    cwd = Path(cwd).resolve()
    root = outlet.project(cwd)
    report = conduct.report_shaped(message)
    if kind == 'freeform' and report:
        kind = 'work_report'
    # Context may have registered a formal genre before Stop. Unregistered
    # freeform answers do not acquire a sheet merely by mentioning a file.
    primary = (outlet.list_path(root, session, kind)
               if 'outlet_genre' in state or report else None)
    if primary and report and not primary.exists() and 'outlet_genre' not in state:
        outlet.create(root, session, kind, names[kind])
    lists = {primary: (names[kind], set())} if primary else {}
    paths = set()
    for sheet in outlet.session_lists(root, session):
        if target := outlet.bound_file(sheet):
            source = (root / target).resolve()
            if not source.is_file() or outlet.inside_outlet(source):
                raise ValueError(f'{sheet}: 成果物のパスを指定してください。 {target}. In this outlet list, set the bound deliverable path to an existing file outside the outlet list directory within the project, replacing {target}.')
            paths.add(source)
            found = outlet_artifact_kind(source, kind, configuration, outlet) or kind
            if found in names:
                lists[sheet] = (names[found], {source})
    worksheet = Path(state['worksheet']).resolve() if state.get('worksheet') else None
    if worksheet and worksheet.is_file():
        paths.update(worksheet_artifacts(worksheet, cwd, outlet.SUFFIXES,
                                        excluded={worksheet, *(p.resolve() for p in answer_paths(worksheet))}))
    for path in artifact_paths(message, (cwd, root), outlet.SUFFIXES):
        if not outlet.inside_outlet(path) and (
                kind not in {'freeform', 'work_report'} or outlet_artifact_kind(path, kind, configuration, outlet)):
            paths.add(path)
    declared = [row.get('path') for row in state.get('delivery_authorities', [])]
    declared.extend(path for row in state.get('completion_conditions', []) for path in row.get('paths', []))
    if saved := conduct.requested_report_path(state, cwd):
        declared.append(str(saved))
    for name in filter(None, declared):
        path = (root / name).resolve()
        if path.suffix.lower() in outlet.SUFFIXES and path.is_file() and not outlet.inside_outlet(path):
            paths.add(path)
    for path in reading_outputs(cwd, state):
        if not path.is_file() or outlet.inside_outlet(path):
            continue
        if outlet_artifact_kind(path, kind, configuration, outlet):
            paths.add(path.resolve())
    bound = set().union(*(files for _, files in lists.values()))
    grouped = {}
    for path in sorted(paths - bound):
        found = outlet_artifact_kind(path, kind, configuration, outlet) or kind
        if found in names:
            grouped.setdefault(found, []).append(path)
    for found, files in grouped.items():
        if primary and found == kind and len(files) == 1:
            lists[primary][1].update(files)
            continue
        for path in files:
            target = os.path.relpath(path, root)
            sheet = outlet.create(root, session, target, names[found])
            lists[sheet] = (names[found], {path})
    reply = primary
    if report and role == 'coordinator' and kind != 'work_report' and 'work_report' in names:
        reply = outlet.create(root, session, 'work_report', names['work_report'])
        lists[reply] = (names['work_report'], set())
    return (root, lists, reply) if lists else None


def outlet_rejection(problem):
    return {'decision': 'block', 'reason': json.dumps(problem, ensure_ascii=False), **problem}


def outlet_accept(delivery, session, state, message):
    if not delivery:
        return None
    outlet = outlet_module()
    root, lists, reply = delivery
    try:
        if strays := outlet.stray_lists(set().union(*(paths for _, paths in lists.values()))):
            return outlet_rejection({'code': 'OUTLET_MISPLACED', 'files': [str(path) for path in strays],
                                     'instruction': 'Write the 要注意点一覧 only at the outlet path the hook gave, '
                                                    'and delete these copies next to the deliverable.'})
        for sheet, (name, paths) in lists.items():
            # A completed empty list avoids opening binary exports for comparison.
            _, rows = outlet.entries(sheet)
            if not any(text for items in rows.values() for _, text in items):
                continue
            bodies = [(str(path), outlet.document_text(path)) for path in sorted(paths)]
            if sheet == reply:
                bodies.insert(0, ('chat', message))
            references = [body for _, body in bodies]
            for target, body in bodies:
                if hits := outlet.cross_check(sheet, body, doc_name=name, reference_bodies=references):
                    return outlet_rejection({'code': hits[0]['code'], 'list': str(sheet),
                                             'deliverable': target, 'hits': hits})
        outlet.dispose(root, session, turn=state['turn_start'])
    except (OSError, ValueError, LookupError) as error:
        return outlet_rejection({'code': 'OUTLET_ERROR',
                                 'message': f"Outlet check failed for the session's registered list or deliverable: {error}. "
                                            "Correct the failing path or UTF-8 document according to the error and retry the original Stop for the same session."})
    state['outlet_accepted'] = True
    save_state(session, state)
    return None


def main(event):
    conduct.REUSE = {}
    try:
        raw = getattr(sys.stdin, 'buffer', sys.stdin).read()
        payload = json.loads(raw.decode('utf-8-sig') if isinstance(raw, bytes) else raw)
        if not isinstance(payload, dict):
            payload = {}
    except (OSError, ValueError, UnicodeError):
        payload = {}
    revision = {}
    result = handle_event(event, payload, revision)
    main.transcript_path = payload.get('transcript_path')
    return revision_response(event, result, revision)


def handle_event(event, payload, revision):
    session = payload.get('session_id') or 'default'
    cwd = payload.get('cwd') or os.getcwd()
    state = load_state(session)
    if event == 'SessionStart' and payload.get('source') in {'compact', 'clear', 'fork'}:
        state.pop('reader_seen', None)
        for task in (state, *state.get('tasks', {}).values()):
            task.pop('reader_pages', None)
    role = os.environ.get('ERS_HARNESS_ROLE')
    if not role:
        try:
            role = (Path(cwd) / '.codex/harness-role').read_text(encoding='utf-8').strip()
        except OSError:
            pass
    if event == 'UserPromptSubmit' and re.match(r'\s*(?:\[SYSTEM NOTIFICATION[^\]]*\][^<]*)?<(?:task-notification>|agent-message from=)',
                                                str(payload.get('prompt') or '')):
        # A background-task event or a subagent's hand-back carries no user request: the active task and its
        # bound worksheet go on.
        return {}
    if event == 'UserPromptSubmit':
        payload = revision_previous_body(state, cwd, revision_prompt_payload(payload))
        prompt = str(payload.get('prompt') or '')
        depth = depth_requested(prompt)
        if not role and depth:
            role = 'research'
        requested = payload.get('continues_task')
        original = state.get('tasks', {}).get(requested, {}) if isinstance(requested, str) else {}
        if requested == state.get('active_task') or re.match(
                r'^\s*(?:(?:continue|resume)\b|続けて|続行|再開|引き続き)', prompt, re.I):
            original = state
        continued = original.get('entry_route', ()) if original.get('project') == str(Path(cwd).resolve()) else ()
        problem_setting = problem_setting_requested(prompt) or bool(continued and original.get('problem_setting'))
        route = [PROBLEM_SETTING_ROUTE] if problem_setting else entry_route(prompt, continued)
        if not role:
            coordinator_routes = {'project-work:skill', 'project-work:init', 'project-exploration.all',
                                  'tool-export-project-py.all', 'team.resumption'}
            editing = editing_requested(prompt)
            if problem_setting:
                role = 'research'
            elif route and route[0] in coordinator_routes:
                role = 'coordinator'
            elif route and route[0] in {'econ-writing:profile', 'econ-review:code'}:
                role = 'research'
            elif editing:
                role = 'coordinator'
            else:
                research = route or re.search(request_signal('research'), prompt, re.I)
                role = 'research' if research else state.get('scope', 'research')
        # A turn that starts inside the active task's project folder (after a cd into a subfolder)
        # belongs to that project, so its bound worksheet and task state carry over.
        here = str(Path(cwd).resolve())
        if state.get('project') and Path(here).is_relative_to(state['project']):
            here = state['project']
        key = hashlib.sha256((here + '\0' + prompt).encode()).hexdigest()
        tasks = state.get('tasks', {})
        last = state.get('active_task')
        requested = payload.get('continues_task')
        continuation = bool(re.match(r'^(?:(?:continue|resume|pause|as agreed|same branch)\b|'
                                     r'続けて|続行|再開|中断|ここで止めて|引き続き|同じ枝)', prompt.strip(), re.I))
        revision_request = payload.get('revision')
        revise_match = REVISION_REQUEST.match(prompt)
        revision_continuation = (
            state.get('revision_task_id') and state.get('project') == here and
            (isinstance(revision_request, dict) and revision_request.get('action') in {'end', 'status'}
             and revision_request.get('task_id', state['revision_task_id']) == state['revision_task_id']
             or revise_match and prompt[revise_match.end():].strip() == 'end'))
        if isinstance(requested, str) and (requested in tasks or requested == last):
            key = requested
        elif last and revision_continuation:
            key = last
        elif last and state.get('scope') == role and (continuation or
                state.get('waiting_for_target') and state.get('project') == here):
            key = last
        seen = state.get('context_seen', [])
        reader_seen = state.get('reader_seen', [])
        if state.get('active_task'):
            tasks[state['active_task']] = {k: v for k, v in state.items() if k not in ('tasks', 'active_task', 'context_seen', 'reader_seen')}
        state = dict(tasks.get(key, {'start': time.time(), 'blocks': 0}))
        state.pop('slop_repair_worksheet', None)
        state.pop('waiting_for_target', None)
        state.pop('outlet_genre', None)
        state.pop('outlet_accepted', None)
        if key != last:
            state.pop('prose_deletions', None)
        if state.get('project') != here:
            state = {'start': time.time(), 'blocks': 0}
        state.setdefault('original_prompt', prompt)
        state['project'] = here
        state['resuming'] = prompt != state['original_prompt'] or bool(continuation and key == last)
        if prompt != state['original_prompt']:
            state.setdefault('amendments', []).append(prompt)
            depth = depth_requested(state['original_prompt'])
        state.update(tasks=tasks, active_task=key, scope=role, depth=depth, problem_setting=problem_setting,
                     snapshot=conduct.snapshot(cwd),
                     context_seen=seen, reader_seen=reader_seen)
        for field, label in (('delivery_authorities', 'delivery-authority'),
                             ('completion_conditions', 'completion-condition')):
            bound = [row for row in conduct.records(prompt, label) if row]
            if bound:
                state[field] = bound
        state['dependencies'] = [row['command'] for row in conduct.records(prompt, 'dependency')
                                 if isinstance(row.get('command'), str)] or state.get('dependencies', [])
        state['pause'] = bool(re.fullmatch(r'(?:stop(?: here)?|pause(?: here)?|中断(?:して)?|ここで止めて)[。.!！]?',
                                          prompt.strip(), re.I))
        if route:
            state['entry_route'] = route
        state['entry_candidates'] = [] if route else entry_candidates(prompt)
        state['prompt'] = prompt
        stripped = prompt.strip()
        state['question_prompt'] = bool(
            not re.search(r'して|ください|直して|書いて|作って', stripped)
            and (stripped.endswith(('？', '?')) or
                 re.match(r'なぜ|どれ|どの|何|どう|(?:why|which|what)\b', stripped, re.I)))
        if state['question_prompt'] and conduct.formal_report_requested(stripped, cwd, question=True):
            # A polite request to deliver a report still authorizes its creation.
            state['question_prompt'] = False
        state['progress_files'] = conduct.progress_snapshot(prompt, cwd)
        conduct.open_scope(state['project'], prompt, pause=state['pause'], question=state['question_prompt'])
        state['turn_start'] = time.time()
        state['turn_writes'] = []
        revision.update(revision_hook(event, cwd, state, payload))
        save_state(session, state)
    elif event == 'PreToolUse' or event == 'Stop' and not state.get('pause'):
        if event == 'PreToolUse' and (targets := edit_targets(payload)):
            # Stop reads this turn's written files from here; walking work/ took 143 s on a 9p mount.
            root = Path(cwd).resolve()
            written = state.setdefault('turn_writes', [])
            written += [str(path) for path in ((Path(t) if Path(t).is_absolute() else root / t).resolve()
                                               for t in targets) if str(path) not in written]
            save_state(session, state)
        # Stop returns the observation alongside the existing finish/report decision.
        revision.update(revision_hook(event, cwd, state, payload))
    role = role or state.get('scope', 'research')
    if event in ('SessionStart', 'UserPromptSubmit'):
        context = context_fragments(role, cwd, session, state, event, payload)
        save_state(session, state)
        return {'hookSpecificOutput': {'hookEventName': event, 'additionalContext': context}}
    if event == 'PreToolUse' and delegation_tool(payload.get('tool_name')) and sequential_requested(state.get('original_prompt', '')):
        return {'hookSpecificOutput': {'hookEventName': event, 'permissionDecision': 'deny',
                                      'permissionDecisionReason': 'The original request assigns this work to one agent.'}}
    if event == 'Stop':
        message = str(payload.get('last_assistant_message') or '')
        try:
            delivery = outlet_delivery(cwd, session, state, message, role, payload.get('transcript_path'))
            if delivery:
                outlet = outlet_module()
                incomplete = [dict(problem, instruction=outlet.instruction(sheet, name))
                              for sheet, (name, _) in delivery[1].items() if (problem := outlet.check(sheet))]
                if incomplete:
                    return outlet_rejection({'code': 'OUTLET_INCOMPLETE', 'lists': incomplete})
        except (OSError, ValueError) as error:
            return outlet_rejection({'code': 'OUTLET_ERROR',
                                     'message': f"Could not read or validate the session's outlet list: {error}. "
                                                "Restore the registered worksheet/list and deliverable paths indicated by the failure, then retry Stop."})
        if problem := curation_hook(cwd, event):
            return problem
        artifacts = set().union(*(files for _, files in delivery[1].values())) if delivery else ()
        if problem := reading_stop(cwd, state, artifacts):
            return {'decision': 'block', 'reason': json.dumps(problem, ensure_ascii=False), **problem}
        if problem := conduct.turn_rule(cwd, state):
            return {'decision': 'block', 'reason': json.dumps(problem, ensure_ascii=False), **problem}
        # A formal return is an output requirement, independent of the role.
        # Research still has to pass its worksheet and saved-body checks below.
        if role != 'coordinator' and not state.get('pause') and formal_report_request(state, cwd):
            report_result = conduct.stop(message, cwd, state)
            save_state(session, state)
            if report_result.get('decision') == 'block':
                return report_result
        if state.get('problem_setting') and not state.get('pause'):
            try:
                conduct.load_component('research_task').validate_problem_setting_answer(
                    str(payload.get('last_assistant_message') or ''))
            except ValueError as exc:
                result = repair('PROBLEM_SETTING_ANSWER', Path(state['worksheet']) if state.get('worksheet') else None,
                                session, [str(exc)])
                result['procedure'] = PROBLEM_SETTING_CONTEXT
                return stop_failure(state, session, result)
    if event == 'Stop' and role != 'coordinator' and (
            blocked := conduct.scope_stop(message, Path(state.get('project') or cwd).resolve(), state)):
        save_state(session, state)
        return blocked
    if role == 'coordinator':
        if event != 'Stop':
            return {}
        previous = dict(state.get('conduct', {}))
        result = conduct.stop(message, cwd, state)
        save_state(session, state)
        rejected = {key: count for key, count in state.get('conduct', {}).items() if count > previous.get(key, 0)}
        if result.get('decision') != 'block' and (problem := outlet_accept(delivery, session, state, message)):
            return problem
        promotion_stop(cwd, payload.get('session_id'), state, rejected)
        return result
    if 'paper_reading' in state.get('entry_route', ()):
        if event == 'Stop':
            if problem := outlet_accept(delivery, session, state, message):
                return problem
            promotion_stop(cwd, payload.get('session_id'), state)
        return {}
    if event == 'PreToolUse' and role == 'research':
        if str(payload.get('tool_name', '')).rsplit('__', 1)[-1] not in EDIT_TOOLS:
            return {}
        targets = [p for p in edit_targets(payload) if gated(p, cwd)]
        if not targets:
            return {}
        path, problems = worksheet_problems(cwd, state.get('start', 0.0), 3, state.get('worksheet'))
        if not problems:
            return {}
        return {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                       'permissionDecisionReason': json.dumps(repair(
                                           problems[0] if problems[0] in ('BINDING_REQUIRED', 'WORKSHEET_MISSING')
                                           else 'REQUIRED_FIELDS', path, session, problems))}}
    if event == 'Stop' and role == 'research':
        message = body_text(str(payload.get('last_assistant_message') or ''))
        unbound = [] if state.get('worksheet') else written_worksheets(cwd, state)
        if len(unbound) == 1:
            state['worksheet'] = str(unbound[0])
            save_state(session, state)
        path, problems = worksheet_problems(cwd, 0, 7, state.get('worksheet'), state=state)
        if problems == ['BINDING_REQUIRED'] and len(unbound) > 1:
            problems = ['BINDING_REQUIRED'] + [f'worksheet written in this task: {item}' for item in unbound]
        if state.get('pause'):
            return {}
        if path and path.is_file():
            header = worksheet_header(path.read_text(encoding='utf-8'))
            if label_value(header, 'Status').lower() == 'open':
                pending = label_value(header, 'Pending question')
                count = label_value(header, 'Candidate count')
                if (pending.endswith(('?', '？')) and message == pending
                        and re.fullmatch(r'[1-7]', label_value(header, 'Current step'))
                        and count.isascii() and count.isdecimal() and count.lstrip('0') != '1'):
                    if problem := outlet_accept(delivery, session, state, message):
                        return problem
                    state['waiting_for_target'] = True
                    save_state(session, state)
                    return {}
                runs = conduct.receipts(conduct.repo_root(cwd) or cwd)
                if conduct.failed_dependency(state, runs):
                    return outlet_accept(delivery, session, state, message) or {}
                if awaited_outputs(header, state.get('project') or cwd):
                    return {}
                return stop_failure(state, session, repair('WORKSHEET_OPEN', path, session))
            problems.extend(closing_problems(header))
        if problems:
            return stop_failure(state, session, repair(problems[0] if problems[0] in ('BINDING_REQUIRED', 'WORKSHEET_MISSING') else 'REQUIRED_FIELDS', path, session, problems))
        code = answer_problem(path) or artifact_problem(path, state)
        if code:
            return stop_failure(state, session, repair(code, path, session))
        if not message or sha(message) != answer_state(answer_paths(path)[1])['answer_sha256']:
            return stop_failure(state, session, repair('FINAL_BODY_MISMATCH', path, session))
        if problem := outlet_accept(delivery, session, state, message):
            return problem
        state['completion'] = 'completed'
        save_state(session, state)
        promotion_stop(cwd, payload.get('session_id'), state)
        return {}
    return {}


if __name__ == '__main__':
    if len(sys.argv) == 2 and sys.argv[1] == '_revision-worker':
        revision_worker_serve()
        sys.exit(0)
    if len(sys.argv) == 3 and sys.argv[1] == '_revision-detector':
        try:
            value = revision_detector(sys.argv[2], json.loads(sys.stdin.buffer.read().decode('utf-8')))
            sys.stdout.buffer.write(revision_json(value).encode('utf-8'))
        except Exception:
            # No private text from a failing detector on stderr.
            sys.exit(2)
        sys.exit(0)
    class Parser(argparse.ArgumentParser):
        def error(self, message):
            print(json.dumps(repair('INPUT_ERROR', missing=[message])))
            self.exit(2)
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    render_draft = {
        'publish-labeled': (labeled_body, 'labeled'),
        'finish-table': (table_body, 'table'),
        'publish-intro': (introduction_body, 'introduction'),
        'publish-targeted-intro': (targeted_introduction_body, 'targeted introduction'),
        'publish-referee': (referee_body, 'referee'),
        'publish-brief': (brief_body, 'brief'),
        'publish-decision': (decision_reply_body, 'decision'),
    }
    for name in ('finish', 'publish-reading', *render_draft, 'bind-worksheet'):
        child = sub.add_parser(name)
        if name == 'bind-worksheet':
            child.add_argument('worksheet', nargs='?')
            child.add_argument('--create', action='store_true')
            child.add_argument('--generation', help='Transfer a completed research generation by task ID')
            child.add_argument('--store', default='.agents/state/team.json')
        else:
            child.add_argument('worksheet')
        if name in ('finish', 'publish-reading'):
            child.add_argument('--claim-record', type=Path, required=name == 'publish-reading')
            child.add_argument('--format', choices=('markdown', 'beamer', 'quarto'))
            child.add_argument('--revise-check', type=Path, help='Explicit revision request JSON')
            child.add_argument('--revision-output', type=Path, help='Private review JSON sidecar in work/')
        if name in render_draft:
            child.add_argument('draft', type=Path)
        if name == 'publish-brief':
            child.add_argument('--max-words', type=int, help='length limit in words; a Japanese character counts as one')
        child.add_argument('--session', required=True)
        if name != 'bind-worksheet':
            child.add_argument('--inspect', action='store_true')
            child.add_argument('--body', action='store_true', help='Include the saved body in the finish response')
    revision = sub.add_parser('revision', help='Operate on an explicitly registered revision in the existing task store (UTF-8 JSON stdin)')
    revision.add_argument('--session', required=True)
    revision.add_argument('--root', type=Path, default=Path.cwd())
    revision.add_argument('--store', help='Existing root-relative task state store')
    review = sub.add_parser('revise-check', help='Review two manuscripts without editing them')
    review.add_argument('--root', type=Path, default=Path.cwd())
    review.add_argument('--request', type=Path, help='Request JSON file; omit to read UTF-8 JSON stdin')
    review.add_argument('--output', type=Path, help='Private JSON sidecar (file-backed inputs only)')
    review.add_argument('--replay', type=Path, help='Replay saved review sidecar')
    review.add_argument('--format', choices=('json', 'text'), default='json')
    review.add_argument('--fail-on', choices=('block', 'review', 'none'), default='block')
    for name in ('SessionStart', 'UserPromptSubmit', 'PreToolUse', 'Stop'):
        sub.add_parser(name)
    args = parser.parse_args()
    publish = args.command.startswith('publish-')
    try:
        if args.command in ('finish', 'publish-reading', *render_draft):
            register_finish(args, render_draft[args.command][1] if args.command in render_draft else None)
        if args.command in ('finish', 'publish-reading'):
            result = finish(args.worksheet, sys.stdin.buffer.read().decode('utf-8'), args.session, args.inspect,
                            include_body=publish or args.body, claim_path=args.claim_record, claim_format=args.format,
                            revision_request=revision_json_read(Path(args.worksheet).resolve().parent.parent,
                                                               args.revise_check) if args.revise_check else None,
                            revision_output=args.revision_output)
        elif args.command in render_draft:
            draft = json.loads(args.draft.read_text(encoding='utf-8'))
            body = render_draft[args.command][0](draft)
            validate_adopted_results(Path(args.worksheet), draft)
            result = finish(args.worksheet, body, args.session, args.inspect,
                            include_body=publish or args.body, max_words=getattr(args, 'max_words', None))
        elif args.command == 'bind-worksheet':
            result = bind_worksheet(args.worksheet, args.session, create=args.create,
                                    generation=args.generation, store=args.store)
        elif args.command == 'revise-check':
            try:
                root = args.root.resolve(strict=True)
                if args.replay:
                    if args.request or args.output:
                        raise ValueError('replay takes only a saved review: For revise-check --replay SIDECAR.json, omit --request and --output; use only a retained saved review with --replay.')
                    result = revision_replay(root, revision_json_read(root, args.replay))
                    code = 0 if result['status'] == 'matched' else 2
                else:
                    request = (revision_json_read(root, args.request) if args.request
                               else json.loads(sys.stdin.buffer.read().decode('utf-8')))
                    result = revise_check(root, request)
                    if args.output:
                        revision_save(root, args.output, result)
                    code = revision_review_exit(result, args.fail_on)
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                result, code = {'format': REVISION_REVIEW_FORMAT, 'status': 'error',
                                'reason': 'invalid-or-unavailable-revision-input',
                                'message': 'Provide revise-check --root ROOT --request REQUEST.json with a valid JSON object '
                                           'naming existing authorized original, draft and sources (or registered file versions); '
                                           'for replay, select a saved review JSON with --replay SIDECAR.json.'}, 2
            display = (revision_render(result) if args.format == 'text' and 'candidate_index' in result
                       else revision_json(result))
            sys.stdout.buffer.write((display + '\n').encode('utf-8'))
            sys.exit(code)
        elif args.command == 'revision':
            try:
                request = json.loads(sys.stdin.buffer.read().decode('utf-8'))
                if not isinstance(request, dict):
                    raise ValueError('expected an object: Pass a single UTF-8 JSON object on stdin to python3 hooks/check.py revision --session SESSION.')
            except (OSError, ValueError, UnicodeError):
                result = {'status': 'error', 'reason': 'revision-input-invalid',
                          'message': 'Pass a single UTF-8 revision JSON object on stdin to python3 hooks/check.py '
                                     'revision --session SESSION --root ROOT.'}
            else:
                state = load_state(args.session)
                before = dict(state)
                result = revision_hook('Revision', args.root, state, {'revision': request}, store=args.store)
                if state != before:
                    save_state(args.session, state)
                result = result or {'status': 'no-op'}
        else:
            result = main(args.command)
            if (isinstance(result, dict)
                    and conduct.load_component('client').client(getattr(main, 'transcript_path', None)) == 'codex'):
                # Codex marks a hook as failed when its JSON carries keys outside its hook schema;
                # the block reason already holds the full problem as JSON.
                result = {key: value for key, value in result.items() if key in CODEX_HOOK_KEYS}
        if publish:
            sys.stdout.buffer.write(result.pop('body').encode('utf-8') + b'\n')
            if args.inspect:
                print(json.dumps(result, ensure_ascii=False), file=sys.stderr)
            else:
                # Keep the published body verbatim on stdout and return
                # editorial candidates to the writer on a separate stream.
                advisory = {key: result[key] for key in ('advisories', 'argument_review') if result.get(key)}
                if 'advisories' in advisory:
                    advisory['advisories'] = spill_advisories(
                        advisory['advisories'], getattr(args, 'worksheet', None), SPILL_CHARS // 2,
                        'editorial candidates for the published body; the body above is accepted')
                if advisory:
                    print(json.dumps(advisory, ensure_ascii=False), file=sys.stderr)
        else:
            sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + '\n').encode('utf-8'))
    except (OSError, ValueError, TypeError, InvalidOperation) as exc:
        result = exc.result if isinstance(exc, FinishError) else repair(
            'INPUT_ERROR', getattr(args, 'worksheet', None), getattr(args, 'session', 'default'), [str(exc)])
        result = spill_passages(result)
        sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + '\n').encode('utf-8'))
        sys.exit(1)
