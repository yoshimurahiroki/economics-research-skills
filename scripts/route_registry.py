"""Retrieve stable operation/rule IDs from the three authoritative registries."""
import hashlib
import json
import re
import ast
import html
import os
import unicodedata
import posixpath
import shlex
from collections import deque
from pathlib import Path
from urllib.parse import urlsplit

PUBLIC_CODEX_ROLES = ('lead', 'implementer', 'retriever', 'specialist', 'reviewer')
READING_STAGES = ('entry', 'contract', 'compose', 'review', 'finalize')


# Claude Code saves a tool output past 30,000 characters to a file and shows its first 2 KB; a page of
# 24,000 body characters plus the reader's headers and next command stays under that limit.
PAGE_LIMIT = 24000

def page_header(result, limit):
    """Open the first of several pages with the page count and the resources and sections the stage delivers."""
    reused, named = set(result.get('reused', ())), {}
    for key in result['bodies']:
        if key not in reused:
            rid, _, section = key.partition('#')
            named.setdefault(rid, []).append(section)
    listed = '; '.join(rid + (' (' + ', '.join(filter(None, sections)) + ')' if any(sections) else '')
                       for rid, sections in named.items())
    pages = -(-result['total_characters'] // limit)
    return (f'Page 1 of {pages}. This stage delivers {listed}. '
            'Read every page: the Next page command at the end of each page opens the next.\n')


def outlet_resource(path):
    return '/.agents/outlet/' in Path(path).as_posix()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate route key: {key}'
                             f'. In the registry JSON file being loaded, define the key {key} exactly once per object; consolidate repeated entries.')
        result[key] = value
    return result


def relative(value):
    if not isinstance(value, str) or not value or any(ord(c) < 32 for c in value) or '\\' in value or Path(value).is_absolute() or any(p in ('', '.', '..') for p in value.split('/')):
        raise ValueError(f'Unsafe route path: {value}'
                         '. Set the resource path to a nonempty relative path using / separators and no empty, dot, parent, backslash or control-character components.')
    return value


def command_in(root, command):
    return '(cd -- ' + shlex.quote(str(Path(root).resolve())) + ' && ' + shlex.join(command) + ')'


def reader_environment(current):
    if current != 'codex':
        return []
    environment = ['env', 'ERS_CLIENT=codex']
    if data := os.environ.get('PLUGIN_DATA'):
        environment.append('PLUGIN_DATA=' + data)
    return environment


def load_routes(root, layout='source'):
    routes = load_registry(root, layout)
    resources = routes['resources']
    aliases, deployments = set(), set()
    for rid, resource in resources.items():
        relative(resource['source_path'])
        deployed = relative(resource['deployment_path'])
        if deployed.casefold() in deployments:
            raise ValueError(f'Duplicate deployment path: {deployed}'
                             '. Set registry/placements.json resources.*.deployment_path to a case-insensitively unique deployed path.')
        deployments.add(deployed.casefold())
        name = relative(resource['export_alias'])
        if '/' in name or name.casefold() in aliases:
            raise ValueError(f'Duplicate or non-flat export alias: {name}'
                             '. Set registry/placements.json resources.*.export_alias to a case-insensitively unique single filename without /.')
        aliases.add(name.casefold())
    for operation in routes['operations']:
        conditional = [r['resource_id'] for r in operation.get('conditional_resources', [])]
        if set(conditional) - resources.keys():
            raise ValueError('Operation refers to an unknown resource'
                             '. Set registry/operations.json operations[].conditional_resources[].resource_id to an ID declared in registry/resources.json resources.')
    registry = routes['condition_definitions']
    for obj in [*routes['operations'], routes.get('placements', {})]:
        if set(obj.get('conditions', [])) - registry.keys():
            raise ValueError('Unknown condition ID in operation'
                             '. Set registry/operations.json operations[].conditions or registry/placements.json conditions to IDs declared in registry/operations.json conditions.')
    if set(routes['placements'].get('resource_sections', {})) - resources.keys():
        raise ValueError('Unknown selected resource'
                         '. In registry/placements.json resource_sections, use only keys declared in registry/resources.json resources.')
    return routes


def resource_path(root, resource, layout='source'):
    key = {'source': 'source_path', 'installed': 'deployment_path'}[layout]
    root = Path(root).resolve()
    path = root / relative(resource[key])
    if path.is_symlink() or any(p.is_symlink() for p in path.parents if p != root and p.is_relative_to(root)) or not path.resolve().is_relative_to(root):
        raise ValueError(f'Refuse symlink or escaping resource: {resource[key]}'
                         f'. Set {key} to a real resource path inside the selected --root; the path and its components must be free of symbolic links.')
    return path


def merge_selection(target, additions):
    """Union declarative selections; an empty section list adds no body."""
    for rid, selection in additions.items():
        if not isinstance(selection, dict) or set(selection) - {'sections', 'whole_resource'}:
            raise ValueError(f'Invalid resource selection: {rid}'
                             f'. For resource {rid}, use a JSON selection object containing only sections and/or whole_resource.')
        sections = selection.get('sections', [])
        if not isinstance(sections, list) or any(not isinstance(s, str) or not s for s in sections):
            raise ValueError(f'Invalid sections: {rid}'
                             f'. Set the resource selection for {rid}.sections to a JSON array of nonempty heading strings.')
        if selection.get('whole_resource'):
            target[rid] = {'whole_resource': True}
        elif sections and not target.get(rid, {}).get('whole_resource'):
            target[rid] = {'sections': list(dict.fromkeys(target.get(rid, {}).get('sections', []) + sections))}
    return target


def select_request_route(root, prompt, *, continued=()):
    data = _read_registry(root, 'registry/operations.json')
    prompt = re.sub(r'^\s*\{#econ\}', '', prompt).strip()
    if not prompt:
        return list(continued)
    operations = {row['id'].casefold(): row['id'] for row in data['operations']}
    aliases = {key.casefold(): key for key in data.get('aliases', {})}
    explicit = {**operations, **aliases}
    first, *rest = prompt.split(maxsplit=1)
    boundary = first.strip('`').casefold() == 'econ-workflow'
    if boundary:
        if not rest:
            return ['econ-workflow']
        prompt = rest[0]
        first = prompt.split(maxsplit=1)[0]
    if selector := explicit.get(first.strip('`').casefold()):
        conditions = re.findall(r'(?:^|\s)--condition\s+(\w+)(?=\s|$)', prompt)
        return [selector, *dict.fromkeys(conditions)]
    if continued:
        return list(continued)
    prompt = without_denied_statements(data, prompt)
    matches = [row for pattern, row in data.get('request_routes', ())
               if re.search(pattern, prompt, re.I | re.S)]
    owners = {row[0] for row in matches}
    if len(owners) == 1:
        # Rows of one operation can each name a condition the request needs; keep them all. An output
        # outlet (publish-*, finish-*) names one deliverable, so the first matching row's outlet stands.
        def outlet(cid):
            return cid.startswith(('publish-', 'finish-'))
        first = matches[0][1:]
        return [matches[0][0], *dict.fromkeys([*first, *(cid for row in matches[1:] for cid in row[1:]
                                                         if not (outlet(cid) and any(map(outlet, first))))])]
    return ['econ-workflow'] if boundary or owners else []


def without_denied_statements(data, prompt):
    """Drop a sentence that only denies a kind of request ("これは査読報告ではありません。"); a request sentence stays."""
    signals = data['request_signals']
    denied = re.compile(signals['denied_statement'], re.I | re.A)
    marker = re.compile(signals['request_marker'], re.I | re.A)
    kept = [sentence for sentence in re.split(r'(?<=[。.!?\n])', prompt)
            if not (denied.search(sentence) and not marker.search(sentence))]
    return ''.join(kept).strip() or prompt


def purpose_candidates(root, prompt, *, limit=3):
    """Operations whose economic purpose the request states, one route per operation, in registry priority order."""
    data = _read_registry(root, 'registry/operations.json')
    text = without_denied_statements(data, re.sub(r'^\s*\{#econ\}', '', prompt).strip())
    routes = []
    for row in data.get('purpose_routes', ()):
        flags = re.I | re.S | re.A
        if (all(re.search(pattern, text, flags) for pattern in row['all'])
                and not any(re.search(pattern, text, flags) for pattern in row['none'])
                and row['route'][0] not in {r[0] for r in routes}):
            routes.append(row['route'])
    return routes[:limit]


def default_candidates(root):
    return [[selector] for selector in _read_registry(root, 'registry/operations.json').get('default_candidates', ())]


def resolve_operation(routes, selector, mode=None, *, user_profile=None, project_profile=None, conditions=(),
                      default_profile='default-micro'):
    requested = selector
    alias = routes.get('aliases', {}).get(selector)
    metadata = alias if isinstance(alias, dict) else {}
    if metadata.get('runtime_action'):
        action = metadata['runtime_action']
        result = {'skill_id': 'runtime', 'operation': action, 'mode': action, **metadata}
    else:
        if isinstance(alias, str):
            selector = alias
        elif metadata.get('operation_id'):
            selector = metadata['operation_id']
        elif metadata:
            selector = metadata.get('skill_id', metadata.get('operation', selector))
            if mode and metadata.get('mode') and mode != metadata['mode']:
                raise ValueError('Alias mode conflicts with explicit mode'
                                 f". For the operation alias {requested}, omit --mode or set it to {metadata['mode']}.")
            mode = mode or metadata.get('mode')
        candidates = [r for r in routes['operations'] if selector in (r['skill_id'], r['operation'], r.get('id')) and (mode is None or r['mode'] == mode)]
        if not candidates:
            raise ValueError(f'Unknown operation or mode: {selector}:{mode}'
                             '. Run python3 scripts/route_registry.py index to list registered operations; pass a listed operation ID and its matching --mode.')
        if len(candidates) > 1:
            candidates = [r for r in candidates if r.get('default', False)]
            if len(candidates) != 1:
                raise ValueError(f'Specify --mode for {selector}'
                                 f'. Run python3 scripts/route_registry.py index to list the modes registered for {selector}; rerun the operation with --mode MODE using one listed mode.')
        result = dict(candidates[0])
    pending = list(result.get('required_rules', []))
    for cid in conditions:
        if cid not in routes['condition_definitions']:
            raise ValueError('Unknown condition: ' + cid +
                             f'. Set --condition to an ID listed by python3 scripts/route_registry.py index --operation {requested}.')
        allowed = routes['condition_definitions'][cid].get('applies_to', '*')
        if allowed != '*' and result.get('id') not in allowed:
            raise ValueError('Condition ' + cid + ' applies to: ' + ', '.join(allowed))
        pending.extend(routes['condition_definitions'][cid].get('required_rules', []))
    active_rules, selection = required_closure(routes, pending, conditions, result.get('id', requested))
    origins = {rule_id: result.get('id', requested) for rule_id in active_rules}
    for cid in conditions:
        for eid in routes['condition_definitions'][cid].get('optional_examples', []):
            example = routes['examples'][eid]
            locator = routes['sections'][example['resource_id']][example['section_id']]
            merge_selection(selection, {example['resource_id']: {'whole_resource': True}
                if locator.get('whole_resource') else {'sections': [locator['heading']]}})
    profile = user_profile or project_profile or default_profile
    uses_profile = result.get('uses_writing_profile', result['skill_id'] == 'econ-writing')
    uses_profile = uses_profile or (bool(user_profile) and result.get('explicit_profile_allowed', False))
    uses_profile = uses_profile or any(
        routes['condition_definitions'][cid].get('uses_profile', False) for cid in conditions
    )
    if uses_profile and profile == 'default-micro' and profile in routes['resources']:
        added, profile_selection = required_closure(routes, [profile + '.principles'], conditions, requested)
        merge_selection(selection, profile_selection)
        active_rules = list(dict.fromkeys([*active_rules, *added]))
        origins.update({rule_id: requested for rule_id in added})
    elif uses_profile and profile in routes['resources']:
        resource = routes['resources'][profile]
        source = Path(resource['source_path'])
        if resource.get('resource_kind') != 'profile' and not (source.parts[0] == 'profiles' and source.name == 'PROFILE.md'):
            raise ValueError('Selected resource is not a writing profile: ' + profile +
                             '. Set --user-profile or --project-profile to a registered profile resource (resource_kind=profile or profiles/.../PROFILE.md) or a local profile file.')
        profile_rules = [rule_id for rule_id, rule in routes['rules'].items()
                         if rule['resource_id'] == profile
                         and routes['sections'][profile][rule['section_id']].get('whole_resource')]
        added, profile_selection = required_closure(routes, profile_rules, conditions, requested)
        merge_selection(selection, profile_selection)
        merge_selection(selection, {profile: {'whole_resource': True}})
        active_rules = list(dict.fromkeys([*active_rules, *added]))
        origins.update({rule_id: requested for rule_id in added})
    result.update(requested_selector=requested,
                  canonical_operation=result.get('id', result['skill_id'] + ':' + result['mode']),
                  owner_skill=result['skill_id'], default_input=metadata.get('default_input', result.get('default_input')),
                  requested_section=metadata.get('requested_section', metadata.get('section', result.get('section'))),
                  selected_profile=profile if uses_profile else None,
                  resource_sections=selection, active_rules=active_rules, required_rule_origins=origins)
    return result






def select_reading_sections(routes, manifest, stage, role=None, reader_id=None, unresolved=()):
    """Select current retrieval within the unchanged adopted closure.

    This is navigation, not a new adoption or evidence of actual reading.
    Section IDs come from the same registry used to bind the run.
    """
    stages = routes.get('reading_stages', {})
    if stage not in stages:
        raise ValueError('Unknown reading stage: ' + str(stage) +
                         '. Set --stage to entry, contract, compose, review or finalize as registered in registry/resources.json reading_stages.')
    adopted = manifest.get('resource_sections', {})
    selected = {}
    for rid, ids in stages[stage].items():
        if rid in adopted:
            selected[rid] = list(ids)
    # The registry owns the phase boundary. Never fill it with all adopted
    # Markdown: applicability over the whole task is not current-stage need.
    for item in unresolved:
        if isinstance(item, dict):
            for rule_id in item.get('rule_ids', []):
                rule = routes['rules'].get(rule_id)
                declared = selected.get(rule['resource_id'], []) if rule else []
                if (rule and rule['resource_id'] in adopted and
                        (item.get('reading_stage') == stage or 'all' in declared or rule['section_id'] in declared)):
                    selected.setdefault(rule['resource_id'], []).append(rule['section_id'])
    result = []
    for rid, ids in selected.items():
        scope = adopted[rid]
        if 'all' in ids and not scope.get('whole_resource'):
            ids = [sid for sid, loc in routes['sections'][rid].items()
                   if loc.get('heading') in scope.get('sections', [])]
        for sid in dict.fromkeys(ids):
            locator = routes['sections'][rid].get(sid)
            if locator is None:
                raise ValueError('Unknown reading section: ' + rid + '/' + sid +
                                 f'. In registry/resources.json reading_stages.{stage}.{rid}, use a section ID declared in sections.{rid}.')
            if not scope.get('whole_resource') and locator.get('heading') not in scope.get('sections', []):
                continue
            result.append({'resource_id': rid, 'section_id': sid,
                'rule_ids': [key for key, row in routes['rules'].items()
                             if row['resource_id'] == rid and row['section_id'] == sid]})
    # A current-stage body needs its prerequisites now, including prerequisites
    # assigned to another stage. Future unrelated bodies remain deferred.
    seeds = [key for row in result for key in row['rule_ids']]
    # Selection always includes the kernel; the reader omits it after entry
    # unless restore is requested.
    if 'core' in adopted and 'kernel.all' in routes['rules']:
        seeds.append('kernel.all')
    conditions = manifest.get('selection', {}).get('conditions', [])
    active, _ = required_closure(routes, seeds, conditions, 'reading stage ' + stage)
    seen = {(row['resource_id'], row['section_id']) for row in result}
    for rule_id in active:
        rule = routes['rules'][rule_id]
        rid, sid = rule['resource_id'], rule['section_id']
        if not routes['resources'][rid]['source_path'].endswith('.md'):
            continue
        key = (rid, sid)
        if key in seen:
            continue
        result.append({'resource_id': rid, 'section_id': sid, 'rule_ids': [rule_id]})
        seen.add(key)
    whole = {row['resource_id'] for row in result
             if routes['sections'][row['resource_id']][row['section_id']].get('whole_resource')}
    # Several established rule IDs may refer to a single actual heading (or
    # whole body). Deliver that range once, retaining every named rule.
    ranges = {}
    for row in result:
        rid = row['resource_id']
        locator = routes['sections'][rid][row['section_id']]
        if rid in whole and not locator.get('whole_resource'):
            continue
        key = (rid, None if locator.get('whole_resource') else locator['heading'])
        if key in ranges:
            ranges[key]['rule_ids'] = list(dict.fromkeys(ranges[key]['rule_ids'] + row['rule_ids']))
        else:
            ranges[key] = row
    return list(ranges.values())



def stage_core_headings(delivery, stage, owner):
    """ECONOMIST headings a reading stage delivers to this owner; None keeps the registry's whole-resource selection."""
    table = delivery.get('core', {}).get(stage)
    if table is None:
        return None
    group = delivery.get('owner_groups', {}).get(owner, '*')
    return table.get(group, table.get('*', []))


def text_deliverable(delivery, owner, genre, conditions):
    """A text is the deliverable when the owner is the writing skill or the request names a document genre."""
    group = delivery.get('owner_groups', {}).get(owner)
    return group == 'text' or genre not in (None, 'freeform') or 'paper_reading' in conditions


def stage_selection(routes, adopted, conditions, stage, *, owner, genre, kernel_delivered=False, restore=False, gated=None):
    """Bodies one reading stage delivers within the adopted closure.

    The registry's stage map names whole resources. This narrows ECONOMIST to the headings the stage and owner
    need and WRITING to its common core unless a text is the deliverable; the full text stays one read away.
    Returns (selection, active rules, kernel omitted).
    """
    delivery = routes.get('stage_delivery', {})
    gated = [] if gated is None else gated
    refs = select_reading_sections(routes, {'resource_sections': adopted,
        'selection': {'conditions': list(conditions)}}, stage)
    kernel_omitted = False
    if kernel_delivered and not restore:
        packet = {('core', 'all'), ('prose', 'common-output'), ('prose', 'common-core'),
                  ('research', 'turn-the-question-into-an-operation')}
        kept = [row for row in refs if (row['resource_id'], row['section_id']) not in packet]
        kernel_omitted = len(kept) != len(refs)
        refs = kept
    kernel_first = {'core': 0, 'prose': 1}
    refs = sorted(refs, key=lambda row: kernel_first.get(row['resource_id'], 2))
    prose_delivery = delivery.get('prose', {})
    if not text_deliverable(delivery, owner, genre, conditions):
        prose_core = prose_delivery.get('non_text')
    else:
        prose_core = prose_delivery.get('text_entry') if stage == 'entry' else None
    core_headings = stage_core_headings(delivery, stage, owner)
    selection, active = {}, []
    for row in refs:
        rid = row['resource_id']
        locator = routes['sections'][rid][row['section_id']]
        if rid == 'core' and core_headings is not None and locator.get('whole_resource'):
            narrowed = core_headings
        elif rid == 'prose' and prose_core is not None:
            narrowed = prose_core
        else:
            narrowed = None
        if narrowed is not None:
            if narrowed:
                known = routes['sections'][rid]
                narrowed = [known[name].get('heading', name) if name in known else name for name in narrowed]
                merge_selection(selection, {rid: {'sections': narrowed}})
        else:
            merge_selection(selection, {rid: {'whole_resource': True}
                if locator.get('whole_resource') else {'sections': [locator['heading']]}})
        active.extend(row['rule_ids'])
    for rid, gate in delivery.get('conditional', {}).items():
        if rid in selection and stage in gate['stages'] and not set(gate['conditions']) & set(conditions):
            known = routes['sections'][rid]
            kept = [known[name]['heading'] for name in gate['keep'] if 'heading' in known[name]]
            if kept:
                selection[rid] = {'sections': kept}
            else:
                del selection[rid]
            if gate.get('notice') == stage:
                gated.append(rid)
    active = [rule for rule in dict.fromkeys(active) if routes['rules'][rule]['resource_id'] in selection]
    return selection, active, kernel_omitted


def covered_later(selection, later):
    """Whether a later stage delivers everything this selection names for the resource."""
    if later.get('whole_resource'):
        return True
    return not selection.get('whole_resource') and set(selection.get('sections', [])) <= set(later.get('sections', []))


def defer_entry(routes, adopted, conditions, selection, *, owner, genre):
    """Entry keeps the common core and the owner skill; a body a later stage delivers in full waits for that stage."""
    names = set(routes.get('stage_delivery', {}).get('defer_entry', ()))
    deferred = []
    for rid in list(selection):
        if rid not in names or rid == owner:
            continue
        for stage in ('contract', 'compose', 'review'):
            later, _, _ = stage_selection(routes, adopted, conditions, stage, owner=owner, genre=genre)
            if rid in later and covered_later(selection[rid], later[rid]):
                deferred.append(rid)
                del selection[rid]
                break
    return deferred


def native_index(routes, *, links=False, operation=None, family=None, query=None, all_conditions=False):
    if operation is not None:
        selected = resolve_operation(routes, operation)
        lines = ['# ' + selected['canonical_operation'], '', selected['description'], '',
                 'Select the conditions actually present in the request. `read ' + selected['canonical_operation']
                 + ' --stage STAGE --condition CONDITION` delivers the current stage\'s complete bodies and prerequisites.', '',
                 '| Condition | Direct required bodies | Optional examples |', '| --- | --- | --- |']
        candidates = [cid for cid, definition in routes['condition_definitions'].items()
                      if definition.get('applies_to', '*') == '*'
                      or selected['canonical_operation'] in definition['applies_to']]
        if not (family or query or all_conditions):
            lines = ['# ' + selected['canonical_operation'], '', selected['description'], '',
                     'Choose the requested purpose, then use `index --operation ' + selected['canonical_operation']
                     + ' --family FAMILY` or `--query TEXT` for exact conditions. Filters include registered common conditions.', '']
            purposes = selected.get('purpose_conditions', [])
            if purposes:
                lines += ['| Purpose condition | Required sections |', '| --- | --- |']
                for cid in purposes:
                    labels = [routes['sections'][routes['rules'][key]['resource_id']][routes['rules'][key]['section_id']].get('heading', 'complete body')
                              for key in routes['condition_definitions'][cid].get('required_rules', [])]
                    lines.append('| `' + cid + '` | ' + '; '.join(labels) + ' |')
            lines += ['', 'Search by the requested method, task or tool. Use `--all-conditions` only for a complete catalog.']
            return '\n'.join(lines) + '\n'
        for cid in candidates:
            if family:
                parts = cid.split('_')
                category = '-'.join(parts[:2]) if parts[0] in {'method', 'section', 'example'} else parts[0]
                if category != family:
                    continue
            condition = routes['condition_definitions'][cid]
            bodies = []
            for rule_id in condition.get('required_rules', []):
                rule = routes['rules'][rule_id]
                locator = routes['sections'][rule['resource_id']][rule['section_id']]
                bodies.append(rule['resource_id'] + ': ' + locator.get('heading', 'complete body'))
            examples = ', '.join(condition.get('optional_examples', []))
            searchable = ' '.join([cid, condition.get('description', ''), *bodies, examples]).casefold()
            if query and not all(term.casefold() in searchable for term in query.split()):
                continue
            lines.append('| `' + cid + '` | ' + '; '.join(bodies) + ' | ' + examples + ' |')
        return '\n'.join(lines) + '\n'
    lines = ['# Economics operation index', '',
             'Generated from registry/operations.json. Support continues the adopted task.', '',
             '## Read the pending operation', '',
             'Use `python scripts/route_registry.py index` to select an operation and `read OPERATION --stage STAGE` to retrieve its rules. The CLI supplies condition, pagination, restoration and installed-layout options.', '']
    for op in routes['operations']:
        label = op['skill_id'] + ' / ' + op['mode']
        if links:
            path = posixpath.relpath(routes['resources'][op['owner_skill']]['source_path'], 'docs/ai')
            label = f'[{label}]({path})'
        lines.append(f"- {label}: {op.get('trigger', op['operation'])}")
    lines += ['', 'Compatibility names:', '', '| Name | Destination | Selection |', '| --- | --- | --- |']
    for alias, target in routes.get('aliases', {}).items():
        if isinstance(target, str):
            destination, selection = target, ''
        else:
            destination = target.get('operation_id', target.get('runtime_action', ''))
            selection = '; '.join(str(key) + '=' + ', '.join(value) if isinstance(value, list)
                                  else str(key) + '=' + str(value)
                                  for key, value in sorted(target.items())
                                  if key not in {'operation_id', 'runtime_action'})
        cells = [alias, destination, selection]
        lines.append('| ' + ' | '.join(str(cell).replace('|', '&#124;').replace('\n', ' ') for cell in cells) + ' |')
    if links:
        lines += ['', '## Select the next reference', '',
                  'Choose the operation above, then the applicable field or method below. Consult the full text of the selected body and its prerequisite rules. An index supplies locations; the linked body supplies the method.', '']
        for rid in ('design-methods', 'data-implementation', 'models-causal', 'models-markets',
                    'models-dynamic', 'models-macro-extended', 'models-dsge', 'models-numerics',
                    'econ-knowledge', 'research-execution', 'result-artifacts'):
            if rid in routes['resources']:
                path = posixpath.relpath(routes['resources'][rid]['source_path'], 'docs/ai')
                lines.append(f'- [{rid}]({path})')
        lines += ['', 'For local or extracted runtimes, go directly to a known `read OPERATION --condition CONDITION`. `index --operation OPERATION` lists its conditions and bodies; `index --resource RESOURCE_ID` lists a method hierarchy and prerequisites. `read RULE_ID` displays that rule with its prerequisites.', '']
    return '\n'.join(lines) + '\n'


def resource_index(routes, resource_id):
    """Locate independently selectable bodies from their canonical rule edges."""
    resource = routes['resources'].get(resource_id)
    if resource is None:
        raise ValueError('Unknown resource: ' + resource_id +
                         '. Run python3 scripts/route_registry.py index; set --resource to a registered resource ID from registry/resources.json resources.')
    rules = resource.get('reading_index') or [key for key, value in routes['rules'].items()
                                             if value['resource_id'] == resource_id]
    parent = posixpath.dirname(resource['source_path'])
    lines = ['| Complete body | Rule | Activation | Prerequisites |',
             '| --- | --- | --- | --- |']
    for key in rules:
        rule = routes['rules'][key]
        rid, sid = rule['resource_id'], rule['section_id']
        locator = routes['sections'][rid][sid]
        title = locator.get('heading', rid)
        path = posixpath.relpath(routes['resources'][rid]['source_path'], parent)
        if not locator.get('whole_resource'):
            path += '#' + heading_id(title)
        conditions = [cid for cid, value in routes['condition_definitions'].items()
                      if key in value.get('required_rules', [])]
        active = ', '.join('`' + cid + '`' for cid in conditions)
        dependencies = []
        for dep in rule.get('requires', []):
            edge = routes['rules'][dep]
            source = routes['resources'][edge['resource_id']]['source_path']
            target = posixpath.relpath(source, parent)
            part = routes['sections'][edge['resource_id']][edge['section_id']]
            if not part.get('whole_resource'):
                target += '#' + heading_id(part['heading'])
            dependencies.append(f'[{dep}]({target})')
        required = ', '.join(dependencies)
        lines.append(f'| [{title}]({path}) | `{key}` | {active} | {required} |')
    return '\n'.join(lines) + '\n'


SKILL_FRONTMATTER = re.compile(r'\A---\n(?:name|description):.*?\n---\n+', re.S)
GENERATED_CONTENTS = re.compile(r'<!-- BEGIN GENERATED CONTENTS -->.*?<!-- END GENERATED CONTENTS -->\n*', re.S)


def extract_sections(text, selection, resource):
    if selection.get('whole_resource'):
        return text
    lines, headings = markdown_sections(text)
    included = set()
    if selection.get('sections') and lines and lines[0].strip() == '---':
        closing = next((i for i in range(1, len(lines)) if lines[i].strip() in ('---', '...')), None)
        if closing is not None:
            included.update(range(closing + 1))
    for section in selection.get('sections', []):
        matches = [h for h in headings if section in (h['title'], h['id'], '#' + h['id'])]
        if len(matches) != 1:
            raise ValueError(f'Missing or ambiguous section: {resource} / {section}'
                             f'. In the selection for {resource}, set sections to exact Markdown headings or heading IDs that occur once in the source; correct {section}.')
        included.update(range(matches[0]['start'], matches[0]['end']))
    return ''.join(line for i, line in enumerate(lines) if i in included)


def read_selected(routes, root, selector, *, layout='source', mode=None, conditions=(),
                  user_profile=None, project_profile=None, offset=0, limit=PAGE_LIMIT, stage=None,
                  seen=(), compact=False, restore=False, kernel_delivered=False, expected_hash=None,
                  language=None, genre=None, outlet_line=None):
    """Deliver exact selected bodies; pagination never marks them as loaded.

    A body is reused when its complete hash is present in seen. A hook
    packet can also attest delivery of the common entry rules.
    """
    import hashlib
    if offset < 0 or limit < 1:
        raise ValueError('Retrieval offset must be nonnegative and limit positive')
    if any(not isinstance(value, str) or not re.fullmatch(r'[0-9a-f]{64}', value) for value in seen):
        raise ValueError('Seen bodies require complete lowercase SHA-256 identities')
    unknown = set(conditions) - routes['condition_definitions'].keys()
    if unknown:
        raise ValueError('Unknown condition: ' + ', '.join(sorted(unknown)) +
                         f'. Run python3 scripts/route_registry.py index --operation {selector} and use its registered IDs for --condition.')
    custom_profile = None
    kernel_omitted = False
    if selector in routes['rules']:
        active, selection = required_closure(routes, [selector], conditions, selector)
    else:
        conditions = tuple(dict.fromkeys([*conditions, *routes.get('genre_conditions', {}).get(genre, ())]))
        default_profile = 'default-micro'
        if language:
            language_profile = {'ja': 'academic-ja', 'en': 'top-five-en'}[language]
            default_profile = language_profile if genre != 'freeform' else None
            user_profile = matching_profile(routes, root, layout, user_profile, language, language_profile)
            project_profile = (None if user_profile else
                               matching_profile(routes, root, layout, project_profile, language, language_profile))
        operation = resolve_operation(routes, selector, mode, conditions=conditions,
                                      user_profile=user_profile, project_profile=project_profile,
                                      default_profile=default_profile)
        stage = stage or 'entry'
        active, selection = operation['active_rules'], operation['resource_sections']
        profile = operation.get('selected_profile')
        if profile and profile not in routes['resources']:
            custom_profile = Path(profile)
            if not custom_profile.is_absolute():
                custom_profile = Path(root) / custom_profile
    adopted_rules = list(active)
    deferred, gated = [], []
    if stage is not None:
        owner = operation['owner_skill'] if selector not in routes['rules'] else None
        adopted = selection
        gated = []
        selection, active, kernel_omitted = stage_selection(
            routes, adopted, conditions, stage, owner=owner, genre=genre,
            kernel_delivered=kernel_delivered, restore=restore, gated=gated)
        if stage == 'entry':
            deferred = defer_entry(routes, adopted, conditions, selection, owner=owner, genre=genre)
            active = [rule for rule in active if routes['rules'][rule]['resource_id'] not in deferred]
        if stage not in ('contract', 'compose', 'review'):
            custom_profile = None
    bodies, sources = {}, []
    for rid, scope in selection.items():
        path = resource_path(root, routes['resources'][rid], layout)
        if outlet_resource(path.resolve()):
            raise ValueError('An outlet list cannot be a stage resource'
                             f'. In registry/operations.json, registry/resources.json and registry/placements.json, select a stage resource whose source_path/deployment_path is outside .agents/outlet/; invalid resource: {rid} ({path}).')
        raw = path.read_bytes()
        bodies[rid] = raw.decode('utf-8')
        sources.append({'resource_id': rid, 'path': str(path),
                        'sha256': hashlib.sha256(raw).hexdigest(), 'selection': scope})
    validate_rule_bodies(routes, active, bodies.__getitem__, origin=selector)
    if custom_profile is not None and not outlet_resource(custom_profile.resolve()):
        raw = custom_profile.read_bytes()
        bodies['selected-profile'] = raw.decode('utf-8')
        if not bodies['selected-profile'].strip():
            raise ValueError('Selected profile is empty: ' + str(custom_profile) +
                             f'. Populate the profile file {custom_profile} with non-whitespace text, or set --user-profile/--project-profile to a nonempty existing profile.')
        sources.append({'resource_id': 'selected-profile', 'path': str(custom_profile),
                        'sha256': hashlib.sha256(raw).hexdigest(),
                        'selection': {'whole_resource': True}})
    body_hashes, delivered, reused = {}, [], []
    for row in sources:
        rid = row['resource_id']
        scope = row['selection']
        # The contents list serves an agent that opens the file itself; a stage delivers the sections.
        body = GENERATED_CONTENTS.sub('', bodies[rid])
        if rid in ('report-form', 'handoff-form'):
            body = re.sub(r'(?m)^``要注意点一覧 `OUTLET_PATH`[^\n]*``(?:\n\n|$)', '', body)
        fragments = []
        if not scope.get('whole_resource') and not body.startswith('---\n'):
            lines, headings = markdown_sections(body)
            selected_heads = sorted((h for h in headings if any(
                name in (h['title'], h['id'], '#' + h['id']) for name in scope.get('sections', []))),
                key=lambda h: (h['start'], -h['end']))
            end = -1
            for heading in selected_heads:
                if heading['end'] <= end:
                    continue
                fragments.append((rid + '#' + heading['id'], ''.join(lines[heading['start']:heading['end']])))
                end = heading['end']
        else:
            fragments = [(rid, extract_sections(body, scope, rid))]
        if language:
            fragments = [(key, drop_other_language(text, language)) for key, text in fragments]
        if row['path'].endswith('SKILL.md'):
            # name and description select the skill for the host; the agent reading a stage is already in it.
            fragments = [(key, SKILL_FRONTMATTER.sub('', text, count=1)) for key, text in fragments]
        unread = []
        for key, body in fragments:
            digest = hashlib.sha256(('# Resource: ' + rid + '\n\n' + body.rstrip() + '\n').encode('utf-8')).hexdigest()
            body_hashes[key] = digest
            if digest in seen:
                reused.append(key)
            else:
                unread.append(body)
        if unread:
            delivered.append('# Resource: ' + rid + '\n\n' + ''.join(unread).rstrip())
    if reused:
        names = list(dict.fromkeys(key.partition('#')[0] for key in reused))
        shown = ', '.join(names[:6]) + (f' and {len(names) - 6} more' if len(names) > 6 else '')
        delivered.append('Already delivered in this session (bodies omitted): ' + shown + '.')
    if gated:
        delivered.append('Delivered with a matching condition: ' + ', '.join(
            rid + ' (' + routes['resources'][rid]['source_path'] + ')' for rid in gated) + '.')
    if deferred:
        delivered.append('Delivered with a later stage: ' + ', '.join(
            rid + ' (' + routes['resources'][rid]['source_path'] + ')' for rid in deferred) + '.')
    if stage == 'contract':
        knowledge = list(dict.fromkeys(kid for cid in conditions
                         for kid in routes['condition_definitions'][cid].get('knowledge', [])))
        if knowledge:
            helper = resource_path(root, routes['resources']['knowledge-retrieval'], layout)
            commands = [command_in(root, ['python3', str(helper), 'plan', kid, '--read']) for kid in knowledge]
            delivered.append('# Selected method knowledge\n\nConsult the complete bodies and prerequisites before adoption:\n'
                             + '\n'.join(commands))
    if kernel_omitted:
        delivered.insert(0, 'ECONOMIST and WRITING were delivered earlier; rerun with `--restore` if they are absent from context.')
    if outlet_line:
        delivered.insert(0, outlet_line)
    text = '\n\n'.join(delivered) + ('\n' if delivered or not body_hashes else '')
    content_hash = hashlib.sha256(text.encode('utf-8')).hexdigest()
    if expected_hash is not None and content_hash != expected_hash:
        raise ValueError('The selected body has changed. Start again at offset 0.')
    if offset > len(text):
        raise ValueError('Retrieval offset exceeds the selected body'
                         ". Set --offset to the previous page's next_offset or restart with --offset 0 and omit --content-sha256.")
    end = min(offset + limit, len(text))
    if compact:
        return {'content_sha256': content_hash,
                'offset': offset, 'total_characters': len(text), 'next_offset': end if end < len(text) else None,
                'bodies': body_hashes, 'reused': reused, 'deferred': deferred,
                'omitted': ['core', 'prose#common-output'] if kernel_omitted else [], 'text': text[offset:end]}
    result = {'selector': selector, 'stage': stage, 'required_rules': active,
            'adopted_required_rules': adopted_rules, 'sources': sources,
            'content_sha256': content_hash,
            'offset': offset, 'total_characters': len(text),
            'next_offset': end if end < len(text) else None,
            'text': text[offset:end]}
    result['bodies'] = body_hashes
    result['deferred'] = deferred
    if seen:
        result['reused'] = reused
    return result


LANGUAGE_MARK = re.compile(r'^<!-- language: (ja|en) -->\s*$')


def drop_other_language(text, language):
    """Remove each section marked for the other output language, with its subsections.

    A section is marked by a `<!-- language: ja -->` line directly under its heading.
    """
    lines, headings = markdown_sections(text)
    drop = []
    for heading in headings:
        following = [line for line in lines[heading['start'] + 1:heading['end']] if line.strip()][:1]
        mark = LANGUAGE_MARK.match(following[0]) if following else None
        if mark and mark.group(1) != language:
            drop.append((heading['start'], heading['end']))
    keep = [line for index, line in enumerate(lines)
            if not LANGUAGE_MARK.match(line) and not any(start <= index < end for start, end in drop)]
    return ''.join(keep)


def matching_profile(routes, root, layout, profile, language, default):
    if profile in ('academic-ja', 'top-five-en', 'default-micro'):
        return profile if profile == default else None
    if profile:
        path = (resource_path(root, routes['resources'][profile], layout)
                if profile in routes['resources'] else Path(root) / profile)
        if outlet_resource(path.resolve()):
            return None
        declaration = re.search(r'\bLanguages?:\s*([^\n.]+)', path.read_text(encoding='utf-8'), re.I)
        names = {'ja': r'\b(?:ja|Japanese)\b|日本語', 'en': r'\b(?:en|English)\b|英語'}
        if not declaration or re.search(names[language], declaration[1], re.I):
            return profile
    return None


def output_language(explicit, manuscript, prompt):
    if explicit:
        return explicit
    if requested := re.search(r'--language\s+(ja|en)\b', prompt, re.I):
        return requested[1].casefold()
    if requested := re.search(r'英訳|英語(?:に|で(?!書いた))|英文で|\bin English\b'
                             r'|和訳|日本語(?:に|で(?!書いた))|和文三段落|\bin Japanese\b', prompt, re.I):
        return 'en' if re.search(r'英|English', requested[0], re.I) else 'ja'
    return manuscript or ('ja' if re.search(r'[ぁ-んァ-ヶ一-龯]', prompt) else 'en')


def _read_registry_json(root, path):
    source = resource_path(root, {'source_path': path}, 'source')
    return json.loads(source.read_text(encoding='utf-8'), object_pairs_hook=unique_object)


def _read_registry(root, path):
    obj = _read_registry_json(root, path)
    if type(obj.get('schema_version')) is not int or obj['schema_version'] not in (2, 3):
        raise ValueError(f'Unsupported registry schema_version: {path}'
                         f'. Use an integer schema_version of 2 or 3 in {path}.')
    return obj


def _read_genre_registry(root, layout):
    prefix = '' if layout == 'source' else '.agents/'
    path = prefix + 'registry/genre_structures.json'
    obj = _read_registry_json(root, path)
    if obj.get('schema') != 'ers-genre-structures-v1':
        raise ValueError(f'Unsupported genre registry schema: {path}'
                         f'. Set schema in {path} to "ers-genre-structures-v1".')
    return obj


def rule_selection(routes, rule_id, origin='registry'):
    """Translate a permanent ID through a separately editable source locator."""
    rule = routes['rules'].get(rule_id)
    if rule is None:
        raise ValueError(f'Missing required rule {rule_id}; operation {origin}'
                         f'. Declare required rule ID {rule_id} in registry/resources.json rules with its resource_id and section_id; referenced by {origin}.')
    rid, sid = rule['resource_id'], rule['section_id']
    locator = routes['sections'].get(rid, {}).get(sid)
    if rid not in routes['resources'] or locator is None:
        raise ValueError(f'Missing required rule {rule_id} source section {rid}/{sid}; operation {origin}'
                         f'. In registry/resources.json, register resource {rid} and section {sid} for rules.{rule_id}.resource_id/section_id; referenced by {origin}.')
    return {rid: {'whole_resource': True} if locator.get('whole_resource') else {'sections': [locator['heading']]}}


def heading_id(text):
    text = re.sub(r'\s+#+\s*$', '', text).strip()
    return re.sub(r'[^\w\- ]', '', text.lower()).replace(' ', '-')


def inline_code_mask(text):
    """Mark matched backtick spans without changing their bytes or offsets."""
    mask = bytearray(len(text))
    position = 0
    while position < len(text):
        if text[position] != "`" or (position and text[position - 1] == "\\"):
            position += 1
            continue
        end = position
        while end < len(text) and text[end] == "`":
            end += 1
        length = end - position
        closing = end
        while closing < len(text):
            candidate = text.find("`", closing)
            if candidate < 0:
                break
            stop = candidate
            while stop < len(text) and text[stop] == "`":
                stop += 1
            if stop - candidate == length:
                mask[position:stop] = b"\x01" * (stop - position)
                position = stop
                break
            closing = stop
        else:
            candidate = -1
        if candidate < 0 or closing >= len(text):
            position = end
    return mask


def markdown_container_text(line, frame=None, with_frame=False):
    """Remove block container markers while retaining their textual contents."""
    if frame is not None:
        for kind, width in frame:
            if kind == 'quote':
                line = re.sub(r'^ {0,3}>[ \t]?', '', line, count=1)
            elif len(line) - len(line.lstrip(' \t')) >= width:
                line = line[width:]
        return line
    containers = []
    while True:
        quote = re.match(r'^ {0,3}>[ \t]?', line)
        listing = re.match(r'^ {0,3}(?:[-+*]|[0-9]{1,9}[.)])(?:[ \t]+|$)', line)
        marker = quote or listing
        if not marker:
            break
        containers.append(('quote' if quote else 'list', marker.end()))
        line = line[marker.end():]
    return (line, containers) if with_frame else line


def reference_definition_spans(text):
    """Locate block reference metadata, including continued destinations/titles.

    Return original character envelopes and raw labels; never enter fenced code.
    The display scanner receives this same implementation during generation.
    """
    lines = text.splitlines(keepends=True)
    offsets, total = [], 0
    for line in lines:
        offsets.append(total)
        total += len(line)
    def view(line):
        return markdown_container_text(line).rstrip('\r\n')
    def title(index, rest):
        if not rest or rest[0] not in '\"\'(':
            return None
        closer = ')' if rest[0] == '(' else rest[0]
        position = 1
        while index < len(lines):
            while position < len(rest):
                if rest[position] == '\\':
                    position += 2
                    continue
                if rest[position] == closer:
                    return index if not rest[position + 1:].strip() else None
                position += 1
            index += 1
            if index >= len(lines) or not view(lines[index]).strip():
                return None
            rest, position = view(lines[index]), 0
        return None
    found, index, fence, fence_frame = [], 0, None, []
    while index < len(lines):
        line, containers = markdown_container_text(lines[index], with_frame=True)
        if fence:
            line = markdown_container_text(lines[index], fence_frame)
        line = line.rstrip('\r\n')
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})', line)
        if fence:
            if re.fullmatch(r' {0,3}' + re.escape(fence[0]) + '{' + str(len(fence)) + r',}\s*', line):
                fence = None
            index += 1
            continue
        if marker:
            fence = marker.group(1)
            fence_frame = containers
            index += 1
            continue
        match = re.match(r'^ {0,3}\[((?:\\.|[^\]\\\r\n])+)\]:[ \t]*(.*)$', line)
        if not match:
            index += 1
            continue
        start, last, rest = index, index, match.group(2)
        if not rest and last + 1 < len(lines):
            last += 1
            rest = view(lines[last]).lstrip(' \t')
        destination = re.match(r'(?:<(?:\\.|[^<>])*?>|(?:\\.|[^\s<>\"\'])+)(.*)$', rest)
        if not destination:
            index += 1
            continue
        tail = destination.group(1).strip()
        if tail:
            end = title(last, tail)
            if end is None:
                index += 1
                continue
            last = end
        elif last + 1 < len(lines):
            continued = title(last + 1, view(lines[last + 1]).lstrip(' \t'))
            if continued is not None:
                last = continued
        found.append({'start': offsets[start], 'end': offsets[last] + len(lines[last]), 'label': match.group(1)})
        index = last + 1
    return found


def markdown_labels(text, mapping):
    """Keep link labels and their original coordinates, not link metadata.

    This bounded syntax recognizer never crosses a blank line. Undefined
    references remain literal text. Hidden definition lines retain their line
    endings so removing them cannot join separate paragraphs.
    """
    hidden, definitions = set(), set()
    paragraph_break = re.compile(r'\r?\n[ \t]*\r?\n')

    def reference(value):
        return ' '.join(html.unescape(re.sub(r'\\([!"#$%&\'()*+,\-./:;<=>?@\[\\\]\^_`{|}~])',
                                             r'\1', value)).split()).casefold()

    def closing(start, opener, closer):
        depth, index = 1, start + 1
        while index < len(text):
            if paragraph_break.match(text, index):
                return None
            char = text[index]
            if char == '\\':
                index += 2
                continue
            if char == opener:
                depth += 1
            elif char == closer:
                depth -= 1
                if not depth:
                    return index
            index += 1
        return None

    for definition in reference_definition_spans(text):
        definitions.add(reference(definition['label']))
        hidden.update(i for i in range(definition['start'], definition['end']) if text[i] not in '\r\n')

    index = 0
    while index < len(text):
        if index in hidden:
            index += 1
            continue
        if text[index] == '\\':
            index += 2
            continue
        if text[index] != '[':
            index += 1
            continue
        end = closing(index, '[', ']')
        if end is None:
            index += 1
            continue
        after, finish = end + 1, None
        if after < len(text) and text[after] == '(':
            # Parentheses in destinations may nest; quoted titles and angle
            # destinations may contain parentheses that are not delimiters.
            cursor, depth, quote, angle = after + 1, 1, None, False
            while cursor < len(text):
                char = text[cursor]
                if paragraph_break.match(text, cursor):
                    break
                if char == '\\':
                    cursor += 2
                    continue
                if quote:
                    if char == quote:
                        quote = None
                elif angle:
                    if char == '>':
                        angle = False
                elif char == '<':
                    angle = True
                elif char in '"\'' and text[cursor - 1].isspace():
                    quote = char
                elif char == '(':
                    depth += 1
                elif char == ')':
                    depth -= 1
                    if not depth:
                        finish = cursor + 1
                        break
                cursor += 1
        elif after < len(text) and text[after] == '[':
            reference_end = closing(after, '[', ']')
            if reference_end is not None:
                key = text[after + 1:reference_end] or text[index + 1:end]
                if reference(key) in definitions:
                    finish = reference_end + 1
        elif reference(text[index + 1:end]) in definitions:
            finish = after
        if finish is not None:
            hidden.add(index)
            hidden.update(range(end, finish))
        # Continue inside the label to recognize nested inline decoration.
        index += 1
    keep = [i for i in range(len(text)) if i not in hidden]
    return ''.join(text[i] for i in keep), [mapping[i] for i in keep]


def markdown_sections(text):
    """ATX and setext headings outside fences, with stable GitHub-style IDs."""
    lines = text.splitlines(keepends=True)
    headings, counts, fence, fence_frame = [], {}, None, []
    for index, line in enumerate(lines):
        fence_line, containers = markdown_container_text(line, with_frame=True)
        if fence:
            fence_line = markdown_container_text(line, fence_frame)
            if re.match(r'^ {0,3}' + re.escape(fence[0]) + '{' + str(len(fence)) + r',}\s*$', fence_line):
                fence = None
            continue
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})', fence_line)
        if marker:
            fence = marker.group(1)
            fence_frame = containers
            continue
        match = re.match(r'^ {0,3}(#{1,6})\s+(.+?)\s*$', line)
        if match:
            level, title, start = len(match.group(1)), re.sub(r'\s+#+$', '', match.group(2)), index
        elif index and re.match(r'^ {0,3}(=+|-+)\s*$', line) and lines[index - 1].strip() and not (index == 1 and lines[0].strip() == '---'):
            level, title, start = (1 if line.lstrip().startswith('=') else 2), lines[index - 1].strip(), index - 1
        else:
            continue
        slug = heading_id(title)
        count = counts.get(slug, 0); counts[slug] = count + 1
        headings.append({'title': title, 'id': slug + (f'-{count}' if count else ''), 'level': level, 'start': start})
    for i, heading in enumerate(headings):
        heading['end'] = next((h['start'] for h in headings[i + 1:] if h['level'] <= heading['level']), len(lines))
    return lines, headings


# A body that passed for these exact bytes and locator passes again; the key holds the body's hash.
VALIDATED_BODIES = set()


def validate_rule_bodies(routes, rule_ids, read_resource, origin='registry'):
    """Validate every required locator against the actual resource bytes.

    Whole-resource selects a range, not a waiver of dependent section bodies.
    Non-Markdown resources are checked in their own syntax, never as headings.
    """
    cache, verified, raws = {}, set(), {}
    for rule_id in rule_ids:
        rule_selection(routes, rule_id, origin)
        rule = routes['rules'][rule_id]
        rid, sid = rule['resource_id'], rule['section_id']
        path = routes['resources'][rid]['source_path']
        locator = routes['sections'][rid][sid]
        needed = locator.get('heading', sid)
        try:
            if (rid, sid) in verified:
                continue
            if rid not in raws:
                raw = read_resource(rid)
                text = raw.decode('utf-8') if isinstance(raw, bytes) else raw
                raws[rid] = text, (hashlib.sha256(text.encode('utf-8')).hexdigest() if isinstance(text, str) else None)
            text, digest = raws[rid]
            memo_key = (digest, Path(path).suffix.lower(), json.dumps(locator, sort_keys=True, default=str),
                        json.dumps(routes['sections'][rid], sort_keys=True, default=str) if locator.get('whole_resource') else '')
            if digest is not None and memo_key in VALIDATED_BODIES:
                verified.add((rid, sid))
                continue
            if rid not in cache:
                if not isinstance(text, str) or not text.strip():
                    raise ValueError('empty resource body'
                                     f'. Populate source resource {path} with a nonempty text body.')
                if any(ord(char) < 32 and char not in '\t\n\r\f' or ord(char) == 127 for char in text):
                    raise ValueError('unsupported control character in text resource'
                                     f'. Remove control characters from resource file {path}; tabs, LF, CR and form feed are accepted.')
                suffix = Path(path).suffix.lower()
                if suffix == '.py' and not ast.parse(text).body:
                    raise ValueError('empty Python body'
                                     f'. Populate Python resource {path} with at least one syntactically valid Python statement.')
                if suffix == '.json' and not json.loads(text, object_pairs_hook=unique_object):
                    raise ValueError('empty JSON body'
                                     f'. Populate JSON resource {path} with a valid nonempty JSON value.')
                if suffix == '.md':
                    text = re.sub(r'<!-- BEGIN GENERATED[^>]*-->.*?<!-- END GENERATED[^>]*-->', '', text, flags=re.S)
                    lines, headings = markdown_sections(text)
                else:
                    lines, headings = [], []
                cache[rid] = text, suffix, lines, headings
            text, suffix, lines, headings = cache[rid]
            if suffix != '.md':
                verified.add((rid, sid))
                VALIDATED_BODIES.add(memo_key)
                continue
            if locator.get('whole_resource'):
                missing = [section['heading'] for section in routes['sections'][rid].values()
                           if not section.get('whole_resource') and
                           sum(section['heading'] in (h['title'], h['id'], '#' + h['id'])
                               for h in headings) != 1]
                if missing:
                    raise ValueError('whole resource lacks registered sections: ' + ', '.join(missing) +
                                     f'. In Markdown source {path}, restore exactly one heading matching each registered section listed above, using its heading or heading ID from registry/resources.json.')
            if not locator.get('whole_resource'):
                matches = [h for h in headings if needed in (h['title'], h['id'], '#' + h['id'])]
                if len(matches) != 1:
                    raise ValueError('missing or ambiguous section'
                                     f'. In Markdown source {path}, include exactly one heading matching section {needed} registered for resource {rid}.')
                heading = matches[0]
                text = ''.join(lines[heading['start']:heading['end']])
            # Ignore headings, front matter, and comments as proof of a body.
            if text.startswith('---\n'):
                text = re.sub(r'\A---\n.*?\n(?:---|\.\.\.)\s*\n', '', text, count=1, flags=re.S)
            lines, headings = markdown_sections(text)
            skip = {h['start'] for h in headings}
            for h in headings:
                if h['start'] + 1 < len(lines) and re.match(r'^ {0,3}(=+|-+)\s*$', lines[h['start'] + 1]):
                    skip.add(h['start'] + 1)
            body = ''.join(line for i, line in enumerate(lines) if i not in skip)
            body = re.sub(r'<!--.*?-->', '', body, flags=re.S)
            _, mapping = markdown_labels(body, [(i, i + 1) for i in range(len(body))])
            kept = {start for start, _ in mapping}
            shown = ''.join(char if index in kept or char in '\r\n' else ' '
                            for index, char in enumerate(body))
            structural = ''.join(markdown_container_text(line) for line in body.splitlines(keepends=True))
            structure_lines, structure_heads = markdown_sections(structural)
            heading_lines = {heading['start'] for heading in structure_heads}
            heading_lines.update(heading['start'] + 1 for heading in structure_heads
                if heading['start'] + 1 < len(structure_lines)
                and re.match(r'^ {0,3}(=+|-+)\s*$', structure_lines[heading['start'] + 1]))
            content, fence, fence_frame = [], None, []
            for index, (raw_line, shown_line) in enumerate(zip(body.splitlines(), shown.splitlines())):
                line, containers = markdown_container_text(raw_line, with_frame=True)
                if fence:
                    line = markdown_container_text(raw_line, fence_frame)
                marker = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', line)
                if fence:
                    if re.fullmatch(r' {0,3}' + re.escape(fence[0]) + '{' + str(len(fence)) + r',}\s*', line):
                        fence = None
                    else:
                        content.append(line)  # Nonempty code remains a real body.
                elif marker:
                    fence = marker.group(1)
                    fence_frame = containers
                elif index in heading_lines:
                    continue
                elif re.fullmatch(r' {0,3}(?:(?:\*[ \t]*){3,}|(?:_[ \t]*){3,}|(?:-[ \t]*){3,})', line):
                    continue
                else:
                    mask = inline_code_mask(raw_line)
                    for code in re.finditer(b'\x01+', mask):
                        segment = raw_line[code.start():code.end()]
                        width = len(segment) - len(segment.lstrip('`'))
                        content.append(segment[width:-width])
                    prose = html.unescape(re.sub(r'<[^>]*>', '', markdown_container_text(shown_line)))
                    prose = re.sub(r'[*_`~]', '', prose)
                    prose = re.sub(r'^\s*(?:[-+]|\d+[.)])(?:\s+\[[ xX]\])?\s*$', '', prose)
                    content.append(prose)
            if not any(not char.isspace() and unicodedata.category(char) not in {'Cc', 'Cf', 'Cs', 'Mn', 'Me'}
                       for char in ''.join(content)):
                raise ValueError('section has no non-generated body'
                                 f'. Populate section {needed} in source {path} with nonempty substantive text or code outside headings, comments and generated blocks.')
            verified.add((rid, sid))
            VALIDATED_BODIES.add(memo_key)
        except (OSError, ValueError, SyntaxError, UnicodeError, KeyError) as error:
            raise ValueError(f'Missing required rule {rule_id}; required section {needed}; operation {origin}; source {path}: {error}'
                             f'. Restore the required rule {rule_id} in source {path}, section {needed}, for operation {origin}; correct the reported source error.') from error


def required_closure(routes, rule_ids, conditions=(), origin='registry'):
    """Close required edges and activated conditional edges, de-duplicating cycles."""
    active, selection, pending, seen = [], {}, deque(rule_ids), set()
    conditions = set(conditions)
    while pending:
        rule_id = pending.popleft()
        if rule_id in seen:
            continue
        merge_selection(selection, rule_selection(routes, rule_id, origin))
        seen.add(rule_id)
        active.append(rule_id)
        rule = routes['rules'][rule_id]
        pending.extend(rule.get('requires', []))
        locator = routes['sections'][rule['resource_id']][rule['section_id']]
        if locator.get('whole_resource') and not locator.get('index_only'):
            # Whole bodies include their registered sections. Keep each section's
            # prerequisite edges operative without duplicating them on *.all.
            for child_id, child in routes['rules'].items():
                if child['resource_id'] == rule['resource_id'] and child_id != rule_id:
                    pending.extend(child.get('requires', []))
                    for edge in child.get('conditional_requires', []):
                        if edge['when'] in conditions:
                            pending.extend(edge['required_rules'])
        for edge in rule.get('conditional_requires', []):
            if edge['when'] in conditions:
                pending.extend(edge['required_rules'])
    return active, selection


def load_registry(root, layout='source'):
    prefix = '' if layout == 'source' else '.agents/'
    names = ['registry/operations.json', 'registry/resources.json', 'registry/placements.json']
    op_data, resource_data, placement_data = [_read_registry(root, prefix + n) for n in names]
    resources = {}
    if set(resource_data['resources']) != set(placement_data['resources']):
        raise ValueError('Resource and placement IDs differ'
                         '. In registry/resources.json resources and registry/placements.json resources, use identical sets of resource IDs; add the missing matching records.')
    for rid, resource in resource_data['resources'].items():
        resources[rid] = {**resource, **placement_data['resources'][rid]}
    routes = {'schema_version': op_data['schema_version'], 'resources': resources,
              'rules': resource_data['rules'], 'sections': resource_data['sections'],
              'examples': resource_data.get('examples', {}),
              'aliases': op_data.get('aliases', {}), 'operations': [],
              'condition_definitions': op_data.get('conditions', {}),
              'genre_conditions': op_data.get('genre_conditions', {}),
              'reading_stages': resource_data.get('reading_stages', {}),
              'stage_delivery': op_data.get('stage_delivery', {}),
              'registry_source_paths': names,
              'placements': {k: v for k, v in placement_data.items() if k not in ('schema_version', 'resources')}}
    # Runtime consumers get joined pointer records.
    routes['placements']['policy_pointers'] = [
        resources[p['resource_id']] for p in placement_data.get('policy_pointers', [])]
    for key, rule in routes['rules'].items():
        if not isinstance(rule.get('requires', []), list):
            raise ValueError('Invalid required rule: ' + key +
                             f'. Set registry/resources.json rules.{key}.requires to a JSON array of registered rule IDs.')
        rule_selection(routes, key)
    for stage, reading in routes['reading_stages'].items():
        if stage not in READING_STAGES or not isinstance(reading, dict):
            raise ValueError('Invalid reading stage: ' + str(stage) +
                             '. In registry/resources.json reading_stages, use keys entry, contract, compose, review or finalize, each with a JSON object mapping resource IDs to section IDs.')
        for rid, ids in reading.items():
            if (rid not in resources or not isinstance(ids, list) or not ids
                    or any(not isinstance(sid, str) for sid in ids)
                    or len(ids) != len(set(ids)) or any(sid not in routes['sections'][rid] for sid in ids)):
                raise ValueError('Invalid reading sections: ' + str(rid) +
                                 f'. Set registry/resources.json reading_stages.{stage}.{rid} to a nonempty array of unique registered section ID strings for resource {rid}.')
    for rule_id, rule in routes['rules'].items():
        rid, sid = rule['resource_id'], rule['section_id']
        if not resources[rid]['source_path'].endswith('.md'):
            continue
        assigned = [mapping[rid] for mapping in routes['reading_stages'].values() if rid in mapping]
        if not assigned or sid != 'all' and not any(sid in ids or 'all' in ids for ids in assigned):
            raise ValueError('Required rule has no declared reading stage: ' + rule_id +
                             f'. In registry/resources.json reading_stages, assign {rid}/{sid} (rule {rule_id}) to at least one declared reading stage.')
    for cid, definition in routes['condition_definitions'].items():
        knowledge = definition.get('knowledge', [])
        if (not isinstance(knowledge, list) or any(not isinstance(kid, str)
                or not re.fullmatch(r'(?:MC-[A-Za-z0-9][A-Za-z0-9_-]*|[A-Z]+-[0-9]{2})', kid)
                for kid in knowledge) or len(knowledge) != len(set(knowledge))):
            raise ValueError('Invalid condition knowledge IDs: ' + cid +
                             f'. Set registry/operations.json conditions.{cid}.knowledge to a JSON array of unique IDs in MC-name or UPPERCASE-00 format.')
        if routes['schema_version'] >= 3:
            allowed = definition.get('applies_to')
            operation_ids = {op['id'] for op in op_data['operations']}
            if allowed != '*' and (not isinstance(allowed, list) or not allowed
                    or any(not isinstance(op, str) for op in allowed)
                    or len(allowed) != len(set(allowed)) or set(allowed) - operation_ids):
                raise ValueError('Invalid condition applies_to: ' + cid +
                                 f'. Set registry/operations.json conditions.{cid}.applies_to to "*" or a nonempty JSON array of unique operation IDs declared in operations.')
        ids = definition.get('required_rules', [])
        example_ids = definition.get('optional_examples', [])
        if not ids and not example_ids:
            raise ValueError('Condition adds no body: ' + cid +
                             f'. For registry/operations.json conditions.{cid}, specify at least one registered ID in required_rules or optional_examples.')
        for rule_id in ids:
            rule_selection(routes, rule_id, 'condition ' + cid)
        if 'uses_profile' in definition and type(definition['uses_profile']) is not bool:
            raise ValueError('Invalid condition profile flag: ' + cid +
                             f'. Set registry/operations.json conditions.{cid}.uses_profile to JSON true or false.')
        for eid in example_ids:
            example = routes['examples'].get(eid)
            if not example:
                raise ValueError('Unknown optional example: ' + eid +
                                 f'. In registry/operations.json conditions.{cid}.optional_examples, use IDs declared in registry/resources.json examples.')
    seen = set()
    for op in op_data['operations']:
        required_fields = {'id', 'owner_skill', 'mode', 'trigger', 'required_rules'}
        if required_fields - op.keys() or op['id'] in seen:
            raise ValueError('Invalid or duplicate operation: ' + str(op.get('id')) +
                             '. In registry/operations.json operations[], give each operation a unique id and supply owner_skill, mode, trigger and required_rules.')
        if any(type(op[key]) is not bool for key in ('uses_profile', 'explicit_profile_allowed') if key in op):
            raise ValueError('Invalid operation profile flag: ' + op['id'] +
                             f". Set registry/operations.json operation {op['id']} fields uses_profile and explicit_profile_allowed, when present, to JSON true or false.")
        purposes = op.get('purpose_conditions', [])
        if (not isinstance(purposes, list) or any(not isinstance(cid, str) for cid in purposes)
                or len(purposes) != len(set(purposes))
                or set(purposes) - routes['condition_definitions'].keys()):
            raise ValueError('Invalid purpose conditions: ' + op['id'] +
                             f". Set registry/operations.json operation {op['id']}.purpose_conditions to a JSON array of unique registered condition ID strings.")
        for cid in purposes:
            allowed = routes['condition_definitions'][cid].get('applies_to', '*')
            if allowed != '*' and op['id'] not in allowed:
                raise ValueError('Purpose condition excludes its operation: ' + cid +
                                 f". For operation {op['id']} in registry/operations.json, use purpose_conditions whose applies_to includes this operation or is \"*\"; incompatible condition: {cid}.")
        seen.add(op['id'])
        active_rules, selection = required_closure(routes, op['required_rules'], origin=op['id'])
        routes['operations'].append({**op, 'skill_id': op['owner_skill'], 'operation': op['mode'],
            'description': op['trigger'], 'uses_writing_profile': op.get('uses_profile', False),
            'required_resources': list(selection), 'resource_sections': selection})
    for alias, definition in routes['aliases'].items():
        if definition.get('operation_id') and definition['operation_id'] not in seen:
            raise ValueError('Unknown alias target: ' + alias +
                             f'. Set registry/operations.json aliases.{alias}.operation_id to a declared operations[].id.')
    # Validate unused dependency definitions too, after operation errors can name their owner.
    for key, rule in routes['rules'].items():
        for dep in rule.get('requires', []):
            rule_selection(routes, dep, key)
        for edge in rule.get('conditional_requires', []):
            if edge['when'] not in routes['condition_definitions']:
                raise ValueError('Unknown required-rule condition: ' + edge['when'] +
                                 f'. Set registry/resources.json rules.{key}.conditional_requires[].when to a condition ID declared in registry/operations.json conditions.')
            for dep in edge['required_rules']:
                rule_selection(routes, dep, key)
    return routes




def generated_mode_block(routes, owner):
    lines = ['<!-- BEGIN GENERATED MODES -->', '## Registered operations', '']
    for op in routes['operations']:
        if op['owner_skill'] == owner:
            label = f"`{op['mode']}`"
            rule = routes['rules'].get(owner + '.' + op['mode'])
            if rule:
                locator = routes['sections'][rule['resource_id']][rule['section_id']]
                if locator.get('heading'):
                    entry = routes['resources'][owner]['source_path']
                    source = routes['resources'][rule['resource_id']]['source_path']
                    path = '' if source == entry else posixpath.relpath(source, posixpath.dirname(entry))
                    label = f"[{op['mode']}]({path}#{heading_id(locator['heading'])})"
            lines.append(f"- {label}: {op['trigger']}")
    return '\n'.join(lines + ['<!-- END GENERATED MODES -->'])


def entry_contract(body, source, destination):
    """Relocate links in the canonical entry body to a generated entry."""
    from export_project import rewrite_markdown

    def relocate(link):
        parts = urlsplit(link)
        if not parts.path or parts.scheme or parts.netloc:
            return link
        target = posixpath.normpath(posixpath.join(posixpath.dirname(source), parts.path))
        path = posixpath.relpath(target, posixpath.dirname(destination))
        return parts._replace(path=path).geturl()

    return rewrite_markdown(body, relocate)


def policy_pointer(destination, instructions):
    path = posixpath.relpath(instructions, posixpath.dirname(destination))
    return f'# Economics task entry\nFollow the [common instructions]({path}).\n'


def replace_generated_section(text, title, block, marker):
    """Replace the one owned section, including an older unmarked version."""
    generated = r'<!-- BEGIN GENERATED ' + marker + r' -->.*?<!-- END GENERATED ' + marker + r' -->'
    if re.search(generated, text, re.S):
        return re.sub(generated, lambda _: block, text, flags=re.S)
    section = r'^## ' + re.escape(title) + r'\n.*?(?=^#{1,2} |\Z)'
    if re.search(section, text, re.M | re.S):
        return re.sub(section, lambda _: block + '\n\n', text, flags=re.M | re.S)
    return text.rstrip() + '\n\n' + block + '\n'


def optional_reference(resources, title):
    """Recover a registered resource and section from an optional-input heading."""
    matches = []
    for rid in resources:
        if title in (rid, heading_id(rid)):
            matches.append((rid, None))
        else:
            for prefix in dict.fromkeys((rid + '--', heading_id(rid) + '--')):
                if isinstance(title, str) and title.startswith(prefix) and title[len(prefix):]:
                    matches.append((rid, title[len(prefix):]))
                    break
    if len(matches) != 1:
        raise ValueError('Unregistered or ambiguous optional reference: ' + str(title) +
                         f'. Set the optional-input heading {title} to one unique registered resource ID, its heading ID, or resource-ID--section form.')
    return matches[0]


def transform_entry_references(routes, resource_id, text):
    """Resolve canonical entry links through their registered resources."""
    from urllib.parse import urlsplit, unquote, urlunsplit
    from export_project import rewrite_markdown
    resources = routes['resources']
    entry = resources[resource_id]['source_path']
    parent = posixpath.dirname(entry)
    aliases = {resource['source_path']: rid for rid, resource in resources.items()}
    def destination(link):
        parts = urlsplit(link)
        if parts.scheme or parts.netloc or not parts.path:
            return link
        target = posixpath.normpath(posixpath.join(parent, unquote(parts.path)))
        if target not in aliases:
            raise ValueError('Unregistered entry reference: ' + resource_id + ': ' + link +
                             f'. In entry resource {resource_id}, change the relative Markdown link {link} to a source_path declared in registry/resources.json resources and preserve its fragment.')
        return urlunsplit(('', '', posixpath.relpath(target, parent), parts.query, parts.fragment))
    return rewrite_markdown(text, destination)


def role_entry_paths(routes):
    return [routes['resources']['policy-codex-agent-' + role]['source_path']
            for role in PUBLIC_CODEX_ROLES]


def public_codex_role(text):
    """Leave model selection to the receiving Codex client; each role keeps its reasoning effort."""
    import tomllib
    header = re.search(r'(?m)^[ \t]*\[', text)
    boundary = header.start() if header else len(text)
    preamble, tables = text[:boundary], text[boundary:]
    current = tomllib.loads(text)
    preamble = re.sub(r'(?m)^[ \t]*model[ \t]*=[^\n]*(?:\n|$)', '', preamble)
    current.pop('model', None)
    updated = preamble + tables
    if tomllib.loads(updated) != current:
        raise ValueError('Codex model removal changed unrelated settings'
                         '. Correct the source Codex role TOML file so model is a top-level key before any table; the exported TOML must preserve all other parsed settings.')
    return updated


def generate_entries(root, routes=None, *, outputs=None):
    """Regenerate human entries; never infer operation modes from handwritten prose."""
    root = Path(root)
    routes = load_routes(root) if routes is None else routes
    def write_changed(path, text, previous=None):
        raw = text.encode('utf-8')
        if outputs is not None:
            outputs[path.relative_to(root).as_posix()] = raw
            return
        previous = path.read_bytes() if previous is None and path.is_file() else previous
        if raw != previous:
            path.write_bytes(raw)
    write_changed(root / 'docs/ai/compiled_ai_skills.md', native_index(routes, links=True))
    for rid, resource in routes['resources'].items():
        if resource.get('reading_index'):
            path = root / resource['source_path']
            body = path.read_text(encoding='utf-8')
            block = ('<!-- BEGIN GENERATED METHOD INDEX -->\n## Select a method\n\n'
                     + resource_index(routes, rid) + '<!-- END GENERATED METHOD INDEX -->')
            write_changed(path, replace_generated_section(body, 'Select a method', block, 'METHOD INDEX'))
    instructions = routes['resources']['project-instructions']['source_path']
    _, canonical_entry = (root / 'AGENTS.md').read_text(encoding='utf-8').split('\n\n', 1)
    write_changed(root / instructions, entry_contract(canonical_entry, 'AGENTS.md', instructions))
    for source in role_entry_paths(routes):
        source_path = root / source
        role_body = public_codex_role(source_path.read_text(encoding='utf-8'))
        write_changed(source_path, role_body)
    for pointer in routes['placements']['policy_pointers']:
        source = pointer['source_path']
        write_changed(root / source, policy_pointer(source, instructions))
    for owner in sorted({o['owner_skill'] for o in routes['operations']}):
        path = root / routes['resources'][owner]['source_path']
        previous = path.read_bytes()
        body = previous.decode('utf-8')
        body = re.sub(r'\n*<!-- BEGIN GENERATED REVIEW PLANS -->.*?<!-- END GENERATED REVIEW PLANS -->', '', body, flags=re.S)
        entry_pattern = r'<!-- BEGIN GENERATED ENTRY -->.*?<!-- END GENERATED ENTRY -->'
        if re.search(entry_pattern, body, re.S):
            entry = ('<!-- BEGIN GENERATED ENTRY -->\n## Native entry contract\n\n' +
                entry_contract(canonical_entry, 'AGENTS.md', path.relative_to(root).as_posix()).rstrip() +
                '\n<!-- END GENERATED ENTRY -->')
            body = re.sub(entry_pattern, lambda _: entry, body, flags=re.S)
        block = generated_mode_block(routes, owner)
        body = replace_generated_section(body, 'Registered operations', block, 'MODES')
        body = transform_entry_references(routes, owner, body)
        write_changed(path, body, previous)
    modes = [op['mode'] for op in routes['operations'] if op['owner_skill'] == 'econ-writing']
    ui = 'interface:\n  display_name: "Economics Writing"\n  short_description: "Find economics sources first; borrow and imitate prose and visuals"\n  default_prompt: "Select a $econ-writing operation (' + ', '.join(modes) + ') and follow its instructions in SKILL.md."\npolicy:\n  allow_implicit_invocation: true\n'
    write_changed(root / 'skills/econ-writing/agents/openai.yaml', ui)
    return routes


def parse_cli_args(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description='Select and retrieve registered economics operations')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--layout', choices=('source', 'installed'), default='source')
    commands = parser.add_subparsers(dest='command', required=True)
    index = commands.add_parser('index', help='show operations, operation conditions or a resource hierarchy')
    selection = index.add_mutually_exclusive_group()
    selection.add_argument('--resource')
    selection.add_argument('--operation')
    index.add_argument('--family', help='Filter condition family for an operation')
    index.add_argument('--query', help='Match every word against condition names and section titles')
    index.add_argument('--all-conditions', action='store_true', help='List every registered condition in one table')
    for command, help_text in [('resolve', 'show the selected contract and rule closure'),
                               ('read', 'read exact selected rule bodies and prerequisites')]:
        selected = commands.add_parser(command, help=help_text)
        selected.add_argument('operation')
        selected.add_argument('--mode')
        selected.add_argument('--condition', action='append', default=[])
        selected.add_argument('--user-profile')
        selected.add_argument('--project-profile')
        if command == 'read':
            selected.add_argument('--stage', choices=READING_STAGES,
                                  help='Retrieve the current stage body; operations default to entry, and an explicit rule ID selects that rule directly')
            selected.add_argument('--offset', type=int, default=0, help='Character offset returned by the preceding page')
            selected.add_argument('--content-sha256', help='Content hash returned by the preceding page')
            selected.add_argument('--genre', help='Requested genre ID from registry/genre_structures.json')
            selected.add_argument('--language', choices=('ja', 'en'), help='Requested output language')
            selected.add_argument('--manuscript-language', choices=('ja', 'en'), help='Language of the supplied manuscript')
            selected.add_argument('--limit', type=int, default=PAGE_LIMIT, help=f'Maximum body characters per page (default {PAGE_LIMIT})')
            selected.add_argument('--format', choices=('text', 'compact', 'json'), default='text', help='text prints the bodies; compact and json print the delivery record')
            selected.add_argument('--seen', action='append', default=[], help='Hash of a complete body still present in this intact context')
            selected.add_argument('--session', help='Reuse and record full deliveries in the current hook session')
            selected.add_argument('--kernel-delivered', action='store_true', help='Omit ECONOMIST and WRITING that a hook packet already delivered')
            selected.add_argument('--restore', action='store_true', help='Deliver ECONOMIST and WRITING at a stage after entry (context loss, handoff, model change)')
    args = parser.parse_args(argv)
    if args.command == 'index' and (args.family or args.query or args.all_conditions) and not args.operation:
        parser.error('condition filters require --operation')
    return args


def output_genre(root, layout, *, genre=None, prompt='', writing_genres=True):
    data = _read_genre_registry(root, layout)
    outputs = data['route_outputs']
    requested = re.search(r'(?:^|\s)--genre\s+([a-z_]+)\b', prompt)
    if not genre:
        genre = requested[1] if requested else next(
            (key for key, (pattern, _) in outputs['requested'].items() if re.search(pattern, prompt, re.I)), 'freeform')
        if not requested and genre == 'freeform' and writing_genres:
            # The writing stage classifies with writing_genres; one unambiguous match selects the same genre at entry.
            named = [name for name, policy in data.get('writing_genres', {}).items()
                     if any(re.search(pattern, prompt, re.I | re.M) for pattern in policy.get('request_patterns', []))]
            genre = named[0] if len(named) == 1 else genre
        if not requested and genre == 'freeform' and re.search(
                r'スライド(?:を作|にして)|\binto a slide deck\b', prompt, re.I):
            genre = 'seminar'
    if genre != 'freeform' and genre not in data['genres'] and genre not in data.get('outlets', {}):
        raise ValueError('Unknown genre: ' + genre +
                         '. Set --genre to freeform or an ID in registry/genre_structures.json genres or outlets.')
    return dict(genre=genre, reference=outputs.get(genre) or outputs['requested'].get(genre, ('', outputs['document']))[1])


def reading_command(root, args, *, stage=None, restore=False, include_seen=True):
    command = [*reader_environment(os.environ.get('ERS_CLIENT')), 'python3', str(Path(__file__).resolve()), '--root', str(root.resolve()),
               '--layout', args.layout, 'read', args.operation]
    for option in ('mode', 'user_profile', 'project_profile', 'session', 'format', 'limit',
                   'genre', 'language', 'manuscript_language'):
        if (value := getattr(args, option)) is not None:
            command.extend(['--' + option.replace('_', '-'), str(value)])
    if stage:
        command.extend(['--stage', stage])
    for condition in args.condition:
        command.extend(['--condition', condition])
    for digest in args.seen if include_seen else ():
        command.extend(['--seen', digest])
    if args.kernel_delivered:
        command.append('--kernel-delivered')
    if restore:
        command.append('--restore')
    return command


def argparse_copy(args, **changes):
    """A shallow copy of parsed arguments; a sessionless next command carries the hashes it can reuse."""
    import copy
    clone = copy.copy(args)
    for key, value in changes.items():
        setattr(clone, key, value)
    return clone


def next_reading_stage(routes, root, args, stage, options, delivered):
    if stage is None:
        return None, []
    options = {**options, 'seen': delivered, 'restore': False}
    for candidate in READING_STAGES[READING_STAGES.index(stage) + 1:]:
        result = read_selected(routes, root, args.operation, stage=candidate, limit=1, **options)
        knowledge = candidate == 'contract' and any(
            routes['condition_definitions'][condition].get('knowledge') for condition in args.condition)
        if knowledge or set(result['bodies'].values()) - set(delivered):
            return candidate, sorted(set(result['bodies'].values()) & set(delivered))
    return None, []


def main(argv=None, *, routes=None):
    args = parse_cli_args(argv)
    script_root = Path(__file__).resolve().parent.parent
    root = args.root or (script_root if args.layout == 'source' else script_root.parent)
    if routes is None:
        routes = load_routes(root, args.layout)
    if args.command == 'index':
        print(resource_index(routes, args.resource) if args.resource else
              native_index(routes, operation=args.operation, family=args.family, query=args.query,
                           all_conditions=args.all_conditions), end='')
    elif args.command == 'read':
        hook = None
        stage = args.stage or (None if args.operation in routes['rules'] else 'entry')
        outlet_context_needed = stage is not None or args.operation in ('report-form.all', 'handoff-form.all', 'team.resumption')
        command = reading_command(root, args, stage=stage, restore=args.restore)
        seen = args.seen
        if args.session or outlet_context_needed and 'outlet-tool' in routes['resources']:
            import hashlib
            import importlib.util
            hook_path = resource_path(root, routes['resources']['hook-wrapper'], args.layout)
            spec = importlib.util.spec_from_file_location('ers_reader_hook', hook_path)
            hook = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(hook)
        if args.session:
            reader = hook.load_state(args.session)
            pages = reader.setdefault('reader_pages', {})
            page_key = hashlib.sha256(shlex.join(command).encode()).hexdigest()
            if args.offset:
                page = pages.get(page_key)
                if page is None or page['offset'] != args.offset:
                    raise SystemExit('Continue with the command from the preceding page, or start again at offset 0.')
                seen = page['seen']
            elif not args.restore:
                seen = sorted(set(seen) | set(reader.get('reader_seen', ())))
        options = dict(layout=args.layout, mode=args.mode, conditions=args.condition,
                       user_profile=args.user_profile, project_profile=args.project_profile,
                       seen=seen, compact=args.format != 'json', restore=args.restore,
                       kernel_delivered=args.kernel_delivered)
        if stage is not None:
            prompt = reader.get('original_prompt', '') if args.session else ''
            output = output_genre(root, args.layout, genre=args.genre, prompt=prompt)
            output['language'] = output_language(args.language, args.manuscript_language, prompt)
            options.update(language=output['language'], genre=output['genre'])
            if args.operation == 'econ-writing:convert' and re.search(r'研究サイトを作|\bresearch site\b', prompt, re.I):
                options['conditions'] = list(dict.fromkeys([*args.condition, 'research_site_requested',
                                                            'artifact_rendering_requested']))
        if outlet_context_needed and hook:
            context = reader if args.session else {}
            role = context.get('scope', 'research')
            location = context.get('project') or root
            options['outlet_line'] = hook.outlet_context(location, args.session, context, role, genre=args.genre,
                                                        selector=args.operation, conditions=args.condition)
        expected = args.content_sha256
        if args.session and args.offset:
            expected = page['sha256']
            if args.content_sha256 and args.content_sha256 != expected:
                raise SystemExit('The continuation hash does not match the preceding page.'
                                 " Rerun the exact Next page command from the preceding output; set --content-sha256 to that page's content_sha256, or restart with --offset 0 and no hash.")
        result = read_selected(routes, root, args.operation, stage=stage, offset=args.offset,
                               limit=args.limit, expected_hash=expected, **options)
        result['working_directory'] = str(root.resolve())
        delivered = sorted(set(seen) | set(result['bodies'].values())
                           | (set(reader.get('reader_seen', ())) if args.session else set()))
        if result['next_offset'] is not None:
            result['next_command'] = command_in(root, [*command, '--offset', str(result['next_offset']),
                                                        '--content-sha256', result['content_sha256']])
        else:
            if stage is not None:
                if args.layout == 'installed':
                    output['reference'] = '.agents/' + output['reference']
                result['output'] = output
            following, reusable = next_reading_stage(routes, root, args, stage, options, delivered)
            if following:
                result['next_stage'] = following
                carried = argparse_copy(args, seen=list(args.seen) if args.session else sorted(set(args.seen) | set(reusable)))
                result['next_command'] = command_in(root, reading_command(root, carried, stage=following))
        if args.format == 'text':
            if result['offset'] == 0 and result['next_offset'] is not None:
                print(page_header(result, args.limit))
            print(result['text'], end='')
            print('\nWorking directory: ' + result['working_directory'])
            if result['next_offset'] is not None:
                print('\nnext_offset: ' + str(result['next_offset']))
            if 'next_command' in result:
                print('\n' + ('Next page: ' if result['next_offset'] is not None else 'Next reading: ')
                      + result['next_command'])
            if output := result.get('output'):
                print('\nOutput: ' + output['language'] + ' | ' + output['genre'] + ' | ' + output['reference'])
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.session:
            import sys
            sys.stdout.flush()
            if result['next_offset'] is not None:
                pages[page_key] = {'offset': result['next_offset'], 'seen': seen, 'sha256': result['content_sha256']}
            else:
                pages.pop(page_key, None)
                reader['reader_seen'] = delivered
                reader['reader_restore'] = command_in(
                    root, reading_command(root, args, stage=stage, restore=True, include_seen=False))
            hook.save_state(args.session, reader)
    else:
        result = resolve_operation(routes, args.operation, args.mode,
                                   user_profile=args.user_profile, project_profile=args.project_profile,
                                   conditions=args.condition)
        command = ['python3', str(Path(__file__).resolve()), '--root', str(root.resolve()),
                   '--layout', args.layout, 'read', args.operation, '--stage', 'entry']
        for option in ('mode', 'user_profile', 'project_profile'):
            if value := getattr(args, option):
                command.extend(['--' + option.replace('_', '-'), value])
        for condition in args.condition:
            command.extend(['--condition', condition])
        result['working_directory'] = str(root.resolve())
        result['entry_command'] = command_in(root, command)
        result['sources'] = {rid: str(resource_path(root, routes['resources'][rid], args.layout))
                             for rid in result['resource_sections']}
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
