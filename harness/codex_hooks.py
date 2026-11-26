#!/usr/bin/env python3
"""Bind task context and retrieve saved instructions and research logs."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import stat
import sys
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache

if __name__ == '__main__':
    sys.dont_write_bytecode = True


@lru_cache(maxsize=None)
def sibling(path):
    """Load each sibling once per process."""
    spec = importlib.util.spec_from_file_location('hook_' + path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base = Path(__file__).resolve().parent
gate = sibling(next(path for path in
               (base / 'local_checks.py', base / 'LOCAL_CHECKS.py') if path.is_file()))


def absolute(value):
    gate.require(isinstance(value, str) and value.strip() and Path(value).is_absolute(),
                 'an absolute path is required')
    path = Path(value)
    gate.require(not any(p.is_symlink() for p in (path, *path.parents)), 'symlink path prohibited')
    return path


def _session_record(path, session_id):
    record = _read(path)
    gate.require(isinstance(record, dict) and record.get('schema_version') == 1
                 and record.get('session_id') == session_id
                 and isinstance(record.get('kernel_contexts'), dict)
                 and isinstance(record.get('reviewed_turns'), list)
                 and isinstance(record.get('children'), dict)
                 and isinstance(record.get('notices'), dict), 'invalid session record')
    return record


def save_record(path, value, replace=True):
    """Atomic private operational record."""
    path = absolute(str(path))
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    raw = gate.canonical(value)
    gate.require(len(raw) <= gate.MAX_BYTES, 'operational record exceeds its readable size; retain large bodies in referenced outputs')
    if path.exists():
        info = path.stat()
        gate.require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, 'invalid operational record')
        if info.st_size == len(raw) <= gate.MAX_BYTES and gate.regular_bytes(path) == raw:
            return
        gate.require(replace, 'existing hook context differs')
    temporary = path.parent / ('.hook-' + str(uuid.uuid4()))
    try:
        with open(temporary, 'xb') as out:
            os.chmod(temporary, 0o600)
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
        if replace:
            if path.exists():
                info = path.stat()
                gate.require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, 'invalid operational record')
            gate.replace_path(temporary, path)
        else:
            try:
                gate.publish_file(temporary, path)
            except FileExistsError:
                gate.require(gate.regular_bytes(path) == raw, 'existing hook context differs')
        gate.sync_directory(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def turn_lock(directory):
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    path = absolute(str(directory / 'event.lock'))
    fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    try:
        gate.require(stat.S_ISREG(os.fstat(fd).st_mode) and os.fstat(fd).st_nlink == 1,
                     'invalid hook lock')
        try:
            gate.lock_fd(fd)
        except BlockingIOError as exc:
            raise ValueError('another callback is checking this turn') from exc
        yield
    finally:
        os.close(fd)


def load_context(path, request):
    path = absolute(str(path))
    raw = gate.regular_bytes(path)
    context = gate.parse_json(raw)
    fields = {'schema_version', 'session_id', 'turn_id', 'nonce', 'cwd', 'plugin_root',
              'plugin_data', 'prompt_sha256'}
    if isinstance(context, dict) and 'run_dir' in context:
        fields.add('run_dir')  # Existing host contexts may retain the former run locator.
    version = context.get('schema_version') if isinstance(context, dict) else None
    if version == 2:
        fields.add('task_id')
        fields.update(key for key in ('formal_selected', 'state_binding', 'operation_binding', 'unbound_operations', 'completion_contract', 'reading_stage') if key in context)
    gate.require(isinstance(context, dict) and set(context) == fields
                 and type(version) is int and version in (1, 2),
                 'invalid host hook context')
    gate.require(all(isinstance(context[k], str) and context[k].strip()
                     for k in fields - {'schema_version', 'formal_selected', 'state_binding', 'operation_binding', 'unbound_operations', 'completion_contract'})
                 and gate.hexhash(context['prompt_sha256']), 'invalid hook identity or prompt hash')
    gate.require('formal_selected' not in context or type(context['formal_selected']) is bool,
                 'invalid formal-selection state')
    gate.require('state_binding' not in context or isinstance(context['state_binding'], dict),
                 'invalid task state binding')
    gate.require('operation_binding' not in context or isinstance(context['operation_binding'], dict),
                 'invalid operation binding')
    gate.require('unbound_operations' not in context or isinstance(context['unbound_operations'], list),
                 'invalid unbound operation observations')
    root, data = absolute(context['plugin_root']), absolute(context['plugin_data'])
    session = data / 'economics' / gate.sha(context['session_id'].encode())
    expected = (session / 'tasks' / gate.sha(context['task_id'].encode()) if version == 2 else
                session / gate.sha(context['turn_id'].encode()))
    effective = _effective_request(expected) if version == 2 else request
    gate.require(path == expected / 'context.json', 'hook context path mismatch')
    if version == 2:
        gate.require(_read(expected / 'original-prompt.json', {}).get('sha256') == context['prompt_sha256'],
                     'original request differs from the host context')
    gate.require(request == effective and (version == 2 or gate.sha(request) == context['prompt_sha256']),
                 'request differs from the actual task prompt and preserved amendments')
    return {'context_path': str(path), 'context_sha256': gate.sha(raw),
            'session_id': context['session_id'], 'turn_id': context['turn_id'], 'nonce': context['nonce'],
            **({'task_id': context['task_id'], 'effective_request_sha256': gate.sha(effective)} if version == 2 else {})}


CONTEXT_EVENTS = {'UserPromptSubmit', 'PostToolUse', 'SubagentStart', 'SessionStart'}
TERMINAL = {'completed', 'interrupted', 'cancelled'}


def _read(path, default=None):
    return gate.parse_json(gate.regular_bytes(path)) if path.exists() else default


def _read_state_store(path, *, with_digest=False):
    """Load the existing state store with the same safe file boundary as snapshots."""
    with gate._open_regular(path) as stream:
        before = os.fstat(stream.fileno())
        raw = stream.read()
        try:
            value = json.loads(raw, object_pairs_hook=gate._pairs,
                               parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite JSON')))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError('invalid state store JSON') from exc
        after = os.fstat(stream.fileno())
        current = os.stat(absolute(str(path)), follow_symlinks=False)
    gate.require((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_mode)
                 == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_mode)
                 == (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns, current.st_mode),
                 'state store changed while loading')
    return (value, gate.sha(raw)) if with_digest else value


def _lifecycle(directory):
    if (directory / 'interrupted.json').exists():
        return 'interrupted'
    value = _read(directory / 'lifecycle.json', {})
    gate.require(isinstance(value, dict), 'invalid hook lifecycle')
    return value.get('status', 'active')


def _effective_request(directory):
    original = _read(directory / 'original-prompt.json')
    gate.require(isinstance(original, dict) and isinstance(original.get('text'), str)
                 and original.get('sha256') == gate.sha(original['text'].encode('utf-8')),
                 'fixed original task request is missing or changed')
    text = original['text']
    for row in _read(directory / 'task-messages.json', []):
        if row['kind'] == 'amendment':
            text += '\n\n[User amendment ' + row['turn_id'] + ']\n' + row['text']
    return text.encode('utf-8')


def bind_operation(context_path, state_root, operation, conditions=(), profile=None, *,
                   required_outputs=(), required_actions=(), operation_kind=None, authority='', user_change=None, external_targets=(), stage=None):
    """Adopt the explicitly selected operation and its exact source-bound closure."""
    path = absolute(str(context_path))
    with turn_lock(path.parent):
        promoting = path.name == 'session.json'
        session_record = _read(path) if promoting else None
        if promoting:
            gate.require(isinstance(session_record, dict), 'session record is missing')
            session_record = _session_record(path, session_record.get('session_id'))
            session = path.parent
            gate.require(session == absolute(session_record['plugin_data']) / 'economics' /
                         gate.sha(session_record['session_id'].encode()), 'session record path mismatch')
            gate.require(_read(session / 'active-task.json') is None, 'bind the existing active task context')
            gate.require(operation_kind is not None, 'ordinary rule selection uses the registry reader; declare a durable contract to bind')
            prompt = session_record.get('original_prompt')
            gate.require(isinstance(prompt, str) and prompt.strip() and session_record.get('turn_id'),
                         'a host prompt is required before durable adoption')
            task_id = session_record['original_turn']
            path = session / 'tasks' / gate.sha(task_id.encode()) / 'context.json'
            gate.require(not path.exists(), 'task context already exists; reconcile its retained contract')
            context = {'schema_version': 2, 'session_id': session_record['session_id'],
                       'turn_id': task_id, 'task_id': task_id, 'nonce': str(uuid.uuid4()),
                       'cwd': session_record['cwd'], 'plugin_root': session_record['plugin_root'],
                       'plugin_data': str(absolute(session_record['plugin_data'])),
                       'prompt_sha256': gate.sha(prompt.encode('utf-8'))}
            effective = prompt
            for message in session_record.get('messages', []):
                if message['kind'] == 'amendment':
                    effective += '\n\n[User amendment ' + message['turn_id'] + ']\n' + message['text']
            effective_request = effective.encode('utf-8')
        else:
            context = _read(path)
            gate.require(isinstance(context, dict) and context.get('schema_version') == 2,
                         'operation binding requires a current task context')
            session = absolute(context['plugin_data']) / 'economics' / gate.sha(context['session_id'].encode())
            gate.require(path == session / 'tasks' / gate.sha(context['task_id'].encode()) / 'context.json'
                         and _read(session / 'active-task.json') == {'task_id': context['task_id']},
                         'operation binding is not the active host task context')
            gate.require(_lifecycle(path.parent) == 'active', 'operation binding requires an active task')
            effective_request = _effective_request(path.parent)
        gate.require(absolute(str(state_root)) == absolute(context['cwd']), 'operation root differs from the original task root')
        # An explicit rebind adopts the runtime executing this command, including
        # after a release moves its canonical files. Task authority stays intact.
        policy = sibling(base / 'policy_assets.py')
        previous = context.get('operation_binding') or {}
        if stage is not None and operation == previous.get('operation'):
            conditions = conditions or previous['conditions']
            profile = previous['profile'] if profile is None else profile
        root, _, selected, _ = policy.discover_policy(policy.__file__, operation=operation,
            conditions=conditions, profile=profile, load_assets=False)
        if stage is not None:
            routes = sibling(root / 'scripts/route_registry.py').load_routes(root)
            gate.require(stage in routes.get('reading_stages', {}), 'unknown retrieval stage')
        binding = {'operation': selected['selection']['operation'],
                   'conditions': selected['selection']['conditions'], 'profile': selected['selection']['profile'],
                   'selection_sha256': gate.sha(gate.canonical(selected))}
        updated = {**context, 'plugin_root': str(root), 'operation_binding': binding}
        if stage is not None:
            updated['reading_stage'] = stage
        elif binding != context.get('operation_binding'):
            updated.pop('reading_stage', None)
        if context.get('state_binding') is None and (context.get('completion_contract') or required_outputs
                or required_actions or operation_kind or authority or external_targets):
            module = sibling(root / 'harness/state.py')
            retained = context.get('completion_contract', {})
            output_args = list(required_outputs) if required_outputs else [json.dumps(row) for row in retained.get('required_outputs', [])]
            action_args = list(required_actions) if required_actions else [json.dumps(row) for row in retained.get('required_actions', [])]
            outputs, actions = module.contract(state_root, output_args, action_args)
            operation_kind = operation_kind or retained.get('operation_kind')
            authority = authority or retained.get('authority', '')
            if not any(row['kind'] == 'message' for row in outputs):
                outputs.append({'role': 'response', 'kind': 'message', 'target': 'response'})
            gate.require(operation_kind in {'answer', 'create', 'modify', 'external'}, 'declare the operation kind')
            gate.require(operation_kind != 'answer' or not actions and all(row['kind'] == 'message' for row in outputs),
                         'answer-only contracts cannot authorize modifications, artifacts or external actions')
            gate.require(operation_kind == 'answer' or actions,
                         'verifiable deliverables require their complete producing actions and exact targets')
            gate.require(not actions or isinstance(authority, str) and authority.strip(),
                         'requested actions need their actual task authority')
            gate.require(not any(row['kind'] == 'file' for row in outputs) or actions,
                         'file outputs need their producing operation')
            gate.require(all(isinstance(target, str) and target.strip() for target in external_targets),
                         'external target authority must use exact nonempty identifiers')
            targets = sorted({row['target_id'] for row in actions if row['target_kind'] == 'object'} |
                             set(retained.get('external_targets', [])) | set(external_targets))
            record = context.get('completion_contract')
            if record is None:
                record = {'required_outputs': outputs, 'required_actions': actions, 'external_targets': targets}
                module.record_contract(record, {'kind': 'hook-request', 'request_sha256': gate.sha(effective_request)})
            else:
                record = gate.parse_json(gate.canonical(record))
                module.contract_change(state_root, record, outputs, actions, targets, user_change)
            record.update(operation_kind=operation_kind, authority=authority,
                          request_sha256=gate.sha(effective_request))
            updated['completion_contract'] = record
        elif context.get('state_binding') is not None:
            gate.require(not (required_outputs or required_actions or external_targets or operation_kind or authority or user_change),
                         'the bound state owner already owns the completion contract')
            bound = _bound_state(path.parent, root)
            gate.require(bound is not None and bound[2].get('completion_contract') == 1,
                         'bound state needs the original complete output/action contract')
        if promoting:
            # Publish the pointer last; failed validation creates no task directory.
            save_record(path.parent / 'original-prompt.json',
                        {'text': prompt, 'sha256': context['prompt_sha256']}, replace=False)
            save_record(path.parent / 'task-messages.json', session_record.get('messages', []), replace=False)
            save_record(path.parent / 'task-holds.json', session_record.get('holds', []), replace=False)
            for identity, child in session_record['children'].items():
                save_record(path.parent / 'children' / (gate.sha(identity.encode()) + '.json'), child, replace=False)
                if child.get('pending'):
                    _queue_parent_return(path.parent, {'agent_id': identity, 'agent_type': child['agent_type'],
                        'return_sha256': child['return_sha256'], 'payload_sha256': child['return_observation']['payload_sha256'],
                        'status': child['status'], 'scope': 'child-assignment-only'})
            pending = {key: {'pending_restoration': True} for key, value in
                       session_record.get('pending_restoration', {}).items() if value}
            if pending:
                save_record(path.parent / 'reinjection.json', {'compactions': pending}, replace=False)
            save_record(path, updated, replace=False)
            turns = [context['turn_id'], *[row['turn_id'] for row in session_record.get('messages', [])]]
            for turn in turns:
                membership = {'task_id': context['task_id']}
                if turn in session_record['reviewed_turns']:
                    membership['prose_review_requested'] = True
                save_record(path.parent / 'turns' / (gate.sha(turn.encode()) + '.json'), membership, replace=False)
                save_record(session / 'turns' / (gate.sha(turn.encode()) + '.json'),
                            {'task_id': context['task_id'], 'directory': path.parent.relative_to(session).as_posix()}, replace=False)
            save_record(session / 'active-task.json', {'task_id': context['task_id']}, replace=False)
        elif context != updated:
            save_record(path, updated)
        return {**binding, 'context_path': str(path)}


def bind_state(context_path, state_file, state_root, task_id, *, proposed_state=None):
    """Validate a proposed store before publication; register only its committed form."""
    path = absolute(str(context_path))
    context = _read(path)
    gate.require(isinstance(context, dict) and context.get('schema_version') == 2,
                 'state binding requires a current task context')
    directory = path.parent
    session = absolute(context['plugin_data']) / 'economics' / gate.sha(context['session_id'].encode())
    gate.require(path == session / 'tasks' / gate.sha(context['task_id'].encode()) / 'context.json',
                 'state binding is not the active host task context')
    gate.require(_read(session / 'active-task.json') == {'task_id': context['task_id']}
                 and _lifecycle(directory) == 'active', 'state binding requires the active original task')
    root = absolute(str(state_root))
    gate.require(root == absolute(context['cwd']), 'state root differs from the original task root')
    store = absolute(str(state_file))
    gate.require(store.is_relative_to(root / '.agents/state'), 'task state is outside its existing store')
    state_module = sibling(Path(context['plugin_root']) / 'harness/state.py')
    data = _read_state_store(store) if proposed_state is None else proposed_state
    task = data['tasks'][task_id]
    gate.require(task.get('completion_contract') == 1, 'state binding requires the complete original output/action contract')
    task_context = task.get('task_context') or {}
    request_sha = gate.sha(_effective_request(directory))
    refs = task_context.get('request_refs', [])
    gate.require(any(row.get('content_sha256') == request_sha and row.get('path')
                     and state_module.digest(root / state_module.relative(root, row['path'])) == request_sha
                     for row in refs), 'state lacks the exact effective request source')
    gate.require(task_context.get('active_instruction_refs') and task.get('authority')
                 and not state_module.context_changes(root, task)
                 and not state_module.effective_constraints(data['tasks'], task, root)['scope_errors'],
                 'state authority, instructions or scope require reconciliation')
    gate.require(all(row.get('path') and state_module.digest(root / state_module.relative(root, row['path']))
                     == row.get('content_sha256') for row in task_context['active_instruction_refs']),
                 'state must retain every applicable instruction source and version')
    binding = {'state_file': str(store), 'state_root': str(root), 'task_id': task_id,
               'effective_request_sha256': request_sha}
    completion = context.get('completion_contract')
    if completion is not None:
        gate.require(all(row in task['required_outputs'] for row in completion['required_outputs'])
                     and all(row in task['required_actions'] for row in completion['required_actions'])
                     and set(completion['external_targets']) <= set(task.get('external_targets', [])),
                     'durable task must retain the original completion requirements and authority')
    previous = context.get('state_binding')
    gate.require(previous is None or all(previous.get(key) == binding[key]
                 for key in ('state_file', 'state_root', 'task_id')),
                 'bound task identity cannot be replaced by another state record')
    if proposed_state is not None:
        return binding
    if previous != binding:
        save_record(path, {**context, 'state_binding': binding})
        retained = _read(directory / 'reinjection.json', {})
        save_record(directory / 'reinjection.json', {**retained, 'instruction_policy_sha256': None})
    return binding


def _bound_state(directory, root, *, check_sources=True):
    context = _read(directory / 'context.json', {})
    binding = context.get('state_binding')
    if binding is None:
        return None
    gate.require(isinstance(binding, dict) and set(binding) ==
                 {'state_file', 'state_root', 'task_id', 'effective_request_sha256'}, 'invalid task state binding')
    gate.require(binding['effective_request_sha256'] == gate.sha(_effective_request(directory)),
                 'task state must be rebound to the amended request')
    state_root, store = absolute(binding['state_root']), absolute(binding['state_file'])
    gate.require(state_root == absolute(context['cwd']), 'state root differs from the original task root')
    gate.require(store.is_relative_to(state_root / '.agents/state'), 'task state is outside its existing store')
    module = sibling(root / 'harness/state.py')
    data = _read_state_store(store)
    task = data['tasks'][binding['task_id']]
    messages = _read(directory / 'task-messages.json', [])
    original = _read(directory / 'original-prompt.json', {})
    # Retired 0.89.2 confirmation messages remain inert historical context.
    actual = {(row.get('turn_id'), row.get('text')) for row in messages if row.get('kind') != 'contract-acceptance'}
    actual.add((context.get('turn_id'), original.get('text')))
    for owner in [task, *module.task_ancestors(data['tasks'], task)]:
        for release in owner.get('hold_releases', []):
            message = release.get('message', {})
            gate.require(message.get('source') == 'user' and message.get('source_task_id') == owner['task_id']
                         and message.get('hold_id') == release.get('hold_id')
                         and (message.get('message_id'), message.get('text')) in actual
                         and isinstance(release.get('evidence'), dict) and release['evidence']
                         and (not check_sources or not module.changed(state_root, release['evidence'])),
                         'hold release does not match a saved actual user message and evidence')
    request_sha = binding['effective_request_sha256']
    gate.require(any(row.get('content_sha256') == request_sha and row.get('path')
                     and (not check_sources or module.digest(state_root / module.relative(state_root, row['path'])) == request_sha)
                     for row in (task.get('task_context') or {}).get('request_refs', [])),
                 'state no longer binds the effective request source')
    gate.require(task.get('authority') and (not check_sources or not module.context_changes(state_root, task))
                 and not module.effective_constraints(data['tasks'], task, state_root if check_sources else None)['scope_errors'],
                 'state authority, instructions or scope require reconciliation')
    refs = (task.get('task_context') or {}).get('active_instruction_refs', [])
    gate.require(refs and (not check_sources or all(row.get('path') and module.digest(state_root / module.relative(state_root, row['path']))
                              == row.get('content_sha256') for row in refs)),
                 'bound instruction sources or versions require reconciliation')
    return module, data, task, state_root


# Only an explicitly selected operation can initiate revision registration.
_REVISION_REQUEST = re.compile(
    r'^\s*(?:\{#econ\}\s*)?(?:[/$])?econ-writing(?:[: ]+)revise(?=\s|$)', re.I)
_REVISION_FIELDS = {
    'start': {'original', 'previous_body', 'sources', 'draft', 'document_id', 'preserve',
              'max_runs', 'max_stops', 'ttl_seconds', 'submission_target', 'submission_kind',
              'draft_body', 'source_bodies'},
    'status': {'registration_id', 'document_id', 'run_id', 'original', 'since', 'draft_sha256'},
    'end': {'registration_id'},
    'check': {'registration_id', 'receipt_keys'},
    'freeze': {'registration_id', 'submission_kind', 'destination', 'output_report'},
    'submit': {'registration_id', 'submission_target', 'payload'},
}


def _revision_request(event, task, payload):
    """Select an explicit request, not a path mentioned incidentally in prose."""
    options = payload.get('revision')
    if event in {'Stop', 'Finish'}:
        return {'action': 'status'}
    if event == 'PreToolUse':
        if not isinstance(options, dict) or options.get('action') != 'submit':
            return None
    elif event == 'UserPromptSubmit':
        prompt = payload.get('prompt', '')
        match = _REVISION_REQUEST.match(prompt) if isinstance(prompt, str) else None
        if options is None:
            if not match:
                return None
            # Keep quoted/space-containing paths intact. Do not discover a path
            # anywhere in the surrounding request or infer a source from prose.
            rest = prompt[match.end():].splitlines()[0].strip() if prompt[match.end():].strip() else ''
            if rest == 'end':
                return {'action': 'end'}
            options = {'action': 'start'}
            if rest:
                if rest[0] in ('"', "'", '`'):
                    end = rest.find(rest[0], 1)
                    if end < 0 or rest[end + 1:].strip():
                        raise ValueError('invalid target')
                    rest = rest[1:end]
                options['original'] = rest
            elif task.get('edit_target'):
                options['original'] = task['edit_target']
            elif isinstance(payload.get('previous_body'), str):
                options['previous_body'] = payload['previous_body']
        elif not isinstance(options, dict) or options.get('action') not in {'start', 'end', 'status'}:
            raise ValueError('invalid registration request')
    elif event != 'Revision':
        return None
    if not isinstance(options, dict) or options.get('action') not in _REVISION_FIELDS:
        raise ValueError('invalid revision action')
    action = options['action']
    if set(options) - _REVISION_FIELDS[action] - {'action', 'task_id'}:
        raise ValueError('invalid revision fields')
    result = dict(options)
    if action == 'start' and not any(result.get(key) is not None for key in
                                     ('original', 'previous_body', 'sources', 'source_bodies', 'document_id')):
        if task.get('edit_target'):
            result['original'] = task['edit_target']
        elif isinstance(payload.get('previous_body'), str):
            result['previous_body'] = payload['previous_body']
    return result


def _revision_task(task):
    return (isinstance(task, dict) and isinstance(task.get('task_id'), str)
            and isinstance(task.get('scope'), (list, tuple))
            and isinstance(task.get('check_receipts'), dict))


def _submission_bytes(root, module, payload):
    """Use actual tool input, never an independently asserted submission body.

    Structured tool bodies and literal gh body flags are supported. Shell
    substitutions, compound commands and unknown payload forms are unverified.
    """
    actual = payload.get('tool_input')
    if not isinstance(actual, dict):
        return None
    fields = [key for key in ('body', 'text', 'content', 'body_file') if key in actual]
    if len(fields) == 1 and isinstance(actual[fields[0]], str):
        key, value = fields[0], actual[fields[0]]
    elif not fields:
        command = actual.get('command', actual.get('cmd'))
        if not isinstance(command, str) or any(token in command for token in ('$', '`', '\n', '\r', '*', '?', '~')):
            return None
        try:
            lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
            lexer.whitespace_split = True
            lexer.commenters = '#'
            argv = list(lexer)
        except ValueError:
            return None
        if (argv[:3] not in (['gh', 'pr', 'create'], ['gh', 'pr', 'comment'],
                             ['gh', 'issue', 'create'], ['gh', 'issue', 'comment'],
                             ['gh', 'pr', 'edit'], ['gh', 'issue', 'edit'])
                or any(arg and all(c in '();<>|&' for c in arg) for arg in argv)):
            return None
        flags = {'--body': 'body', '-b': 'body', '--body-file': 'body_file', '-F': 'body_file'}
        bodies = []
        for i, arg in enumerate(argv):
            flag, eq, value = arg.partition('=')
            if flag in flags:
                if not eq and i + 1 == len(argv):
                    return None
                bodies.append((flags[flag], value if eq else argv[i + 1]))
        if len(bodies) != 1:
            return None
        key, value = bodies[0]
    else:
        return None
    if key != 'body_file':
        return value.encode('utf-8')
    try:
        workdir = Path(actual.get('workdir', actual.get('cwd', root)))
        workdir = (root / workdir).resolve() if not workdir.is_absolute() else workdir.resolve()
        if not workdir.is_relative_to(root):
            return None
        path = Path(value)
        path = path if path.is_absolute() else workdir / path
        return gate.regular_bytes(root / module.relative(root, str(path.relative_to(root))))
    except (OSError, ValueError, TypeError):
        return None


def _revision_dispatch(module, root, task, event, options, payload, at):
    action = options['action']
    args = {key: value for key, value in options.items() if key in _REVISION_FIELDS[action]}
    if action == 'start':
        result = module.register_revision(root, task, now=at, **args)
    elif action == 'status':
        result = module.revision_status(root, task, stop=event == 'Stop', now=at, **args)
    elif action == 'end':
        result = module.end_revision(task, **args)
    elif action == 'check':
        result = module.record_revision_check(root, task, now=at, **args)
    elif action == 'freeze':
        result = module.freeze_revision(root, task, now=at, **args)
    else:
        if event == 'PreToolUse':
            args['payload'] = _submission_bytes(root, module, payload)
        result = module.compare_revision_payload(root, task, now=at, **args)
    return {} if result.get('status') == 'no-op' else result


def revision_event(event, root, task, payload, *, store=None, now=None):
    result = _revision_event(event, root, task, payload, store=store, now=now)
    if result.get('status') in {'error', 'skip', 'not_writable'}:
        result.setdefault('at', now.isoformat() if isinstance(now, datetime) else
                          now if isinstance(now, str) else datetime.now(timezone.utc).isoformat())
    return result


def _revision_event(event, root, task, payload, *, store=None, now=None):
    """Route revision-only events through the existing task/state owner.

    When given a host session rather than the durable task itself, bind only an
    explicitly selected existing task in its current state store. Non-revision
    callbacks must not create stores, copies, registrations, or permissions.
    """
    try:
        options = _revision_request(event, task, payload)
        if options is None:
            return {}
        action = options['action']
        if action != 'start' and _revision_task(task) and store is None and not task.get('revision_registrations'):
            return {}
        if (action != 'start' and not _revision_task(task) and not any(
                (options.get('task_id'), task.get('revision_task_id'), task.get('state_binding'),
                 task.get('task_id'), task.get('active_task')))):
            return {}
        root = Path(root).resolve(strict=True)
        module = sibling(base / 'state.py')
        if _revision_task(task):
            if options.get('task_id', task['task_id']) != task['task_id']:
                return {'status': 'error', 'reason': 'task-mismatch'}
            if store is None:
                if action != 'start' and not task.get('revision_registrations'):
                    return {}
                return _revision_dispatch(module, root, task, event, options, payload, now)
        # The legacy host has a session task ID, not a durable task contract.
        # An explicitly bound task ID is retained in that same session record.
        # Never infer a different research task or locate a store via search.
        bound = task.get('state_binding') or {}
        previous_root = task.get('revision_root') or task.get('project')
        same_root = previous_root is None or Path(previous_root).resolve() == root
        if not same_root and not (action == 'start' and options.get('task_id')):
            return {}
        task_id = (options.get('task_id') or task.get('revision_task_id') or
                   bound.get('task_id') or task.get('task_id') or task.get('active_task'))
        if not isinstance(task_id, str) or not task_id:
            return {}
        if task.get('revision_task_id') not in (None, task_id) and action != 'start':
            return {}
        if bound and (bound.get('task_id') != task_id or
                      Path(bound.get('state_root', root)).resolve() != root):
            return {'status': 'error', 'reason': 'task-mismatch'}
        location = Path(store or (task.get('revision_store') if same_root else None)
                        or bound.get('state_file') or '.agents/state/team.json')
        location = location.relative_to(root) if location.is_absolute() else location
        if location.parts[:2] != ('.agents', 'state'):
            return {'status': 'error', 'reason': 'state-location'}
        path = root / module.relative(root, str(location), exists=False)
        if not path.is_file():
            return {} if action != 'start' else {'status': 'skip', 'reason': 'task-not-bound'}
        try:
            data = _read_state_store(path)
        except (OSError, ValueError, TypeError):
            if action != 'start' and not (task.get('revision_task_id') or task.get('state_binding')
                                          or options.get('task_id')):
                return {}
            raise
        current = data.get('tasks', {}).get(task_id)
        if not _revision_task(current):
            return {} if action != 'start' else {'status': 'skip', 'reason': 'task-not-bound'}
        if action != 'start' and not current.get('revision_registrations'):
            return {}
        if action == 'start' and options.get('preserve') is False:
            return _revision_dispatch(module, root, current, event, options, payload, now)
        mutates = action in {'start', 'end', 'check', 'freeze'} or event == 'Stop'
        if mutates:
            try:
                with module.locked(path):
                    data = _read_state_store(path)
                    current = data['tasks'][task_id]
                    gate.require(_revision_task(current), 'task contract changed')
                    before = module.content_hash(current)
                    result = _revision_dispatch(module, root, current, event, options, payload, now)
                    if before != module.content_hash(current):
                        module.save(path, data)
            except OSError:
                if action == 'start':
                    result = _revision_dispatch(module, root, current, event,
                                                {**options, 'preserve': False}, payload, now)
                    return {**result, 'status': 'not_writable', 'verifiable': False}
                return {'status': 'error', 'reason': 'state-not-writable'}
        else:
            result = _revision_dispatch(module, root, current, event, options, payload, now)
        if result.get('status') == 'registered' and not _revision_task(task):
            task.update(revision_task_id=task_id, revision_store=location.as_posix(), revision_root=str(root))
        return result
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError, RuntimeError):
        # A hook notice is an operational result, not a report of manuscript
        # content or exception details. A failed comparison is never verified.
        return {'status': 'error', 'reason': 'revision-check-unavailable'}


def focus_saved_research(module, task, *, view='selected', offset=0, limit=100):
    """Project the existing combined research log without modifying its saved output."""
    gate.require(view in {'selected', 'log'} and type(offset) is int and offset >= 0
                 and type(limit) is int and 1 <= limit <= 500, 'invalid log view')
    record = task.get('outputs', {}).get('research:execution') or {}
    gate.require(record.get('kind') == 'object' and module.content_version(record) == record.get('version'),
                 'saved research execution is unavailable or changed')
    value = record.get('value') or {}
    gate.require(isinstance(value.get('log'), str), 'saved research log is unavailable')
    lines = []
    for number, line in enumerate(value['log'].splitlines(), 1):
        if view == 'selected' and not re.search(r'(?i)\d|error|fail|exception|traceback|passed|warning', line):
            continue
        safe = ('[redacted credential-bearing line]' if
                re.search(r'(?i)\b(password|secret|api[_-]?key|access[_-]?token|authorization)\s*[:=]', line)
                else line)
        lines.append({'line': number, 'text': safe})
    if view == 'selected':
        lines.sort(key=lambda item: (0 if re.search(r'(?i)\berror\b|exception|failed|failure|\b\w+Error\b', item['text'])
                                    else 1 if re.search(r'(?i)traceback|\bfile\b.*\bline\b', item['text']) else 2,
                                    item['line']))
    chosen = lines[offset:offset + limit]
    return {'task_id': task['task_id'], 'source': 'task.outputs.research:execution',
            'content_version': record['version'], 'returncode': value.get('returncode'),
            'view': view, 'offset': offset, 'total_lines': len(lines),
            'next_offset': offset + len(chosen) if offset + len(chosen) < len(lines) else None, 'lines': chosen}


def _pending_parent_returns(directory):
    record = _read(directory / 'pending-parent-returns.json', {'returns': []})
    gate.require(isinstance(record, dict) and set(record) == {'returns'}
                 and isinstance(record['returns'], list), 'invalid pending child responses')
    for row in record['returns']:
        gate.require(isinstance(row, dict) and isinstance(row.get('agent_id'), str)
                     and isinstance(row.get('agent_type'), str)
                     and gate.hexhash(row.get('return_sha256'))
                     and gate.hexhash(row.get('payload_sha256')),
                     'invalid pending child response')
    return record['returns']


def _queue_parent_return(directory, row):
    """Retain each observed response until a parent context callback presents it."""
    pending = _pending_parent_returns(directory)
    pending = [old for old in pending if old['payload_sha256'] != row['payload_sha256']]
    save_record(directory / 'pending-parent-returns.json', {'returns': pending + [row]})


def bind_child_assignment(context_path, state_root, agent_id, source_id, source_sha256):
    """Bind an existing named task-context source to an observed child identity."""
    path = absolute(str(context_path))
    with turn_lock(path.parent):
        context = _read(path)
        gate.require(isinstance(context, dict) and context.get('schema_version') == 2,
                     'child assignment binding requires a current task context')
        session = absolute(context['plugin_data']) / 'economics' / gate.sha(context['session_id'].encode())
        gate.require(path == session / 'tasks' / gate.sha(context['task_id'].encode()) / 'context.json'
                     and _read(session / 'active-task.json') == {'task_id': context['task_id']}
                     and _lifecycle(path.parent) == 'active', 'child assignment requires the active task')
        gate.require(absolute(str(state_root)) == absolute(context['cwd']), 'child assignment root differs from the task root')
        gate.require(isinstance(agent_id, str) and agent_id.strip() == agent_id and agent_id
                     and source_id == 'child-assignment:' + agent_id and gate.hexhash(source_sha256),
                     'child assignment requires its exact agent-specific source ID and hash')
        root = absolute(context['plugin_root'])
        bound = _bound_state(path.parent, root)
        gate.require(bound is not None, 'bind existing authorized task state before the child assignment')
        module, _, task, work = bound
        refs = (task.get('task_context') or {}).get('request_refs', [])
        matches = [row for row in refs if row.get('source_id') == source_id
                   and row.get('content_sha256') == source_sha256 and row.get('path')]
        gate.require(len(matches) == 1, 'exact child assignment source is absent from bound task context')
        relative = module.relative(work, matches[0]['path'])
        raw = gate.regular_bytes(work / relative)
        gate.require(gate.sha(raw) == source_sha256 and raw.decode('utf-8').strip(),
                     'child assignment source changed or is empty')
        child_path = path.parent / 'children' / (gate.sha(agent_id.encode()) + '.json')
        child = _read(child_path)
        gate.require(isinstance(child, dict) and child.get('agent_id') == agent_id,
                     'child identity has not been observed')
        reference = {'source_id': source_id, 'path': relative, 'sha256': source_sha256}
        if child.get('assignment_reference') != reference:
            save_record(child_path, {**child, 'assignment_reference': reference})
        return reference


def parse_control_args(argv=None):
    parser = argparse.ArgumentParser(description='Register task instructions or retrieve an existing research execution log')
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--store', default='.agents/state/team.json')
    sub = parser.add_subparsers(dest='command', required=True)
    packet = sub.add_parser('read-packet')
    packet.add_argument('--path', required=True, type=Path)
    packet.add_argument('--sha256', required=True)
    packet.add_argument('--offset', type=int, default=0)
    packet.add_argument('--limit', type=int, default=16000)
    research = sub.add_parser('focus-research')
    research.add_argument('task_id')
    research.add_argument('--view', choices=['selected', 'log'], default='selected')
    research.add_argument('--offset', type=int, default=0)
    research.add_argument('--limit', type=int, default=100)
    operation = sub.add_parser('bind-operation')
    operation.add_argument('--hook-context', required=True, type=Path)
    operation.add_argument('--operation', required=True)
    operation.add_argument('--condition', action='append', default=[])
    operation.add_argument('--profile')
    operation.add_argument('--stage', help='Registered retrieval stage within the adopted operation closure')
    operation.add_argument('--required-output', action='append', default=[])
    operation.add_argument('--required-action', action='append', default=[])
    operation.add_argument('--operation-kind', choices=('answer', 'create', 'modify', 'external'))
    operation.add_argument('--authority', default='')
    operation.add_argument('--user-change')
    operation.add_argument('--external-target', action='append', default=[])
    child = sub.add_parser('bind-child-assignment')
    child.add_argument('--hook-context', required=True, type=Path)
    child.add_argument('--agent-id', required=True)
    child.add_argument('--source-id', required=True)
    child.add_argument('--source-sha256', required=True)
    return parser.parse_args(argv)


def inspect_saved_state(argv=None):
    """Retrieve an existing research log or register the current operation and instructions."""
    args = parse_control_args(argv)
    root = absolute(str(args.root))
    if args.command == 'read-packet':
        with gate._open_regular(absolute(str(args.path))) as stream:
            raw = stream.read(4 * gate.MAX_BYTES + 1)
        gate.require(len(raw) <= 4 * gate.MAX_BYTES, 'instruction packet exceeds the hook input budget')
        gate.require(gate.hexhash(args.sha256) and gate.sha(raw) == args.sha256, 'instruction packet changed')
        body = raw.decode('utf-8')
        gate.require(0 <= args.offset <= len(body) and 1 <= args.limit <= 16000, 'invalid packet slice range')
        end = min(args.offset + args.limit, len(body))
        print(json.dumps({'content_sha256': args.sha256, 'offset': args.offset,
                          'next_offset': end if end < len(body) else None, 'text': body[args.offset:end]}, ensure_ascii=False))
        return 0
    if args.command == 'bind-operation':
        print(json.dumps(bind_operation(args.hook_context, root, args.operation,
                                        conditions=args.condition, profile=args.profile, required_outputs=args.required_output,
                                        required_actions=args.required_action, operation_kind=args.operation_kind,
                                        authority=args.authority, user_change=args.user_change,
                                        external_targets=args.external_target, stage=args.stage), ensure_ascii=False, indent=2))
        return 0
    if args.command == 'bind-child-assignment':
        print(json.dumps(bind_child_assignment(args.hook_context, root, args.agent_id,
                                               args.source_id, args.source_sha256), ensure_ascii=False, indent=2))
        return 0
    module = sibling(base / 'state.py')
    store = root / module.relative(root, args.store)
    gate.require(Path(args.store).parts[:2] == ('.agents', 'state'), 'state store is outside its existing area')
    data, source_sha256 = _read_state_store(store, with_digest=True)
    task = data['tasks'][args.task_id]
    result = focus_saved_research(module, task, view=args.view, offset=args.offset, limit=args.limit)
    result['state_file'] = str(store)
    result['state_sha256'] = source_sha256
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(inspect_saved_state())
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError, RecursionError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)


