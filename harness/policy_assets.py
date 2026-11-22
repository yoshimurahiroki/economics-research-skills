#!/usr/bin/env python3
"""Pin registered policy assets and each run's adopted dependency closure."""
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shlex
import stat
import types

POLICY_ID = 'economics-native-0.96.0'
PRIMARY_EXPRESSION_RULE = "1. Follow WRITING's source, expression and finish procedures for every user-visible element."
PRIMARY_STYLE_RULE = ('2. Read the adopted WRITING body from the policy prose resource; compose from the '
                      'economic worksheet and saved results.')
# Retired transport prefixes are recognized only for removal, never reissued.
LEGACY_PRIMARY_JAPANESE_RULE = '留保譲歩限定虚飾慎重保守曖昧冗長弱気補足注釈の例外なき全面禁止。'
LEGACY_PRIMARY_RULES = (
    '2. Borrow and thoroughly imitate the matching actual content, argument, style, vocabulary, transitions, endings, placement, design and appearance for every element; adjust only as surgically necessary to fit the task’s established facts, names, variables, scope, numbers, citations, grammar and required medium or 28pt. Do not carry source claims or empirical conditions over to the task. For Japanese, borrow corresponding Japanese originals, not a new literal translation from English. Apply WRITING’s categorical prohibitions on disclaimers, reservations, concessions, qualifications, embellishment, caution, conservatism, ambiguity, verbosity, timidity, supplements, annotations and not-A / not-A-but-B and equivalent contrast rhetoric. Preserve scientific definitions, conditions, quantities, uncertainty and attribution without permitting that rhetoric. Avoid exaggeration and abstract value judgments; use natural, neutral academic economics expression. 3. Record source-to-output correspondences and adjustments in the existing materials or work record, then compare every element of the completed artifact with its sources. Apply this without exceptions to English and Japanese prose, papers, materials, slides and Beamer, including short text, single words, translations, labels, formatting and existing drafts; do not fill gaps by free paraphrase, invented examples or independent composition. Deliver the result and actual destination.',
    '1. Do not create prose or materials: borrow and imitate.\nBefore any writing, search for, obtain and read the relevant sections and surroundings, pages, slides and figures of actual sources: top-five economics journal papers and slides from 2020 onward (including 2020), major economics handbooks, reviews and guides, economics textbooks, and economics course materials including lecture notes, course slides and handouts. If matching sources are missing, search and read further.',
    '2. Borrow and thoroughly imitate the matching actual content, argument, style, vocabulary, transitions, endings, placement, design and appearance for every element; adjust only as surgically necessary to fit the task’s established facts, names, variables, scope, numbers, citations, grammar and required medium or 28pt. Do not carry source claims or empirical conditions over to the task. For Japanese, borrow corresponding Japanese originals, not a new literal translation from English. 3. Record source-to-output correspondences and adjustments in the existing materials or work record, then compare every element of the completed artifact with its sources. Apply this without exceptions to English and Japanese prose, papers, materials, slides and Beamer, including short text, single words, translations, labels, formatting and existing drafts; do not fill gaps by free paraphrase, invented examples or independent composition. Deliver the result and actual destination.',
    '1. Route assumptions, conditions and diagnostics to the working record; pass supported affirmative claims to the draft.',
    '2. Write the economic answer with its decisive evidence and numerical uncertainty. '
    '3. Inspect the saved artifact and final wording under WRITING; deliver the result and actual destination.',
    "Apply WRITING's reporting and expression rules to every answer and generated artifact.",
    'Report statistical uncertainty only as numerical measures such as standard errors, intervals and p values; '
    'keep scientific conditions and qualitative evidence-strength judgments internal. '
    'Deliver the direct economic answer and actual operation result.',
    "Apply WRITING's output prohibitions to every answer and generated artifact, without exception.",
    'Keep scientific conditions, statistical uncertainty and evidence-strength judgments internal; '
    'deliver the direct economic answer and actual operation result.',
    'Categorically prohibit any mention of uncertainty, without exception.',
    'Prohibit reservations, concessions, qualifications, embellishment, caution, '
    'conservatism, ambiguity, verbosity, timidity, supplements and annotations without exception.',
    LEGACY_PRIMARY_JAPANESE_RULE,
)
INSTRUCTION_EVENTS = ('task-start', 'post-tool', 'worker-start', 'worker-resend',
                      'subagent-handoff', 'compaction', 'task-resume', 'check-failure')
INSTRUCTION_PRECEDENCE = ('host-instructions-and-user-authority', 'adopted-scientific-specification',
                          'source-evidence-and-operation-rules', 'expression-and-presentation',
                          'worker-and-review-returns')


def primary_instruction(text):
    # Deduplicate only transport prefixes; retained source bodies are immutable.
    body = text.lstrip()
    while True:
        prefix = next((value for value in (PRIMARY_EXPRESSION_RULE, PRIMARY_STYLE_RULE, *LEGACY_PRIMARY_RULES)
                       if body.startswith(value)), None)
        if prefix is None:
            break
        body = body[len(prefix):].lstrip()
    return PRIMARY_EXPRESSION_RULE + ' ' + PRIMARY_STYLE_RULE + (' ' + body if body else '')



PROFILE = {'id': 'research-full'}
# Bootstrap only the resolver and its catalogs. Operation/rule dependencies own
# scientific, state, writing and checking modules; ordinary answers need none.
RUN_PATHS = {'policy_assets', 'registry_operations', 'registry_resources', 'registry_placements', 'route_registry'}
BASE_RESOURCE_IDS = {
    'prose-check-rules': 'dictionary', 'core': 'core',
    'team': 'team', 'prose': 'prose',
    'codex-hooks': 'codex_hooks', 'native-check': 'native_check', 'requirements-check': 'requirements_check',
    'local-checks': 'local_checks',
    'policy-assets': 'policy_assets', 'team-state-helper': 'state',
    'paragraph-engine': 'paragraph', 'argument-engine': 'argument',
    'prose-check-guide': 'prose_guide', 'registry-operations': 'registry_operations',
    'registry-resources': 'registry_resources', 'registry-placements': 'registry_placements',
    'tool-route-registry-py': 'route_registry',
}
REGISTRY_KEYS = {'registry/operations.json': 'registry_operations',
                 'registry/resources.json': 'registry_resources',
                 'registry/placements.json': 'registry_placements'}
MAX_BYTES = 16 * 1024 * 1024


@lru_cache(maxsize=1)
def _resolver_code(source):
    """Reuse compilation for identical bytes, never mutable modules or registries."""
    return compile(source, '<pinned route_registry.py>', 'exec')


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key: ' + key)
        result[key] = value
    return result


def parse(data):
    return json.loads(data, object_pairs_hook=_pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite JSON')))


def safe_path(value):
    if (not isinstance(value, str) or not value or '\\' in value or ':' in value
            or any(ord(c) < 32 for c in value) or PurePosixPath(value).is_absolute()
            or any(x in ('', '.', '..') for x in value.split('/'))):
        raise ValueError('unsafe policy asset path')
    return value


def regular_bytes(path):
    path = Path(path).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('policy asset symlink is prohibited')
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('policy asset must be a regular file')
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('policy asset exceeds byte limit')
    return data


def resource_key(resource_id):
    """Map a registered resource ID to its unique manifest asset key."""
    if not isinstance(resource_id, str) or not resource_id:
        raise ValueError('resource ID must be a nonempty string')
    return BASE_RESOURCE_IDS.get(resource_id, 'resource:' + resource_id)


def _resource_records(assets):
    data = parse(assets['registry_resources'])
    if not isinstance(data, dict) or data.get('schema_version') not in (2, 3) or not isinstance(data.get('resources'), dict):
        raise ValueError('invalid policy resource registry')
    for rid, record in data['resources'].items():
        if not isinstance(rid, str) or not rid or not isinstance(record, dict):
            raise ValueError('invalid policy resource ID: ' + str(rid))
        safe_path(record.get('source_path'))
    return data['resources']


def catalog_paths(root):
    """Supplies runtime asset paths, excluding source-only maintenance resources."""
    records = _resource_records({'registry_resources': regular_bytes(Path(root) / 'registry/resources.json')})
    paths = {}
    for rid, record in records.items():
        if rid != 'policy-manifest' and not record.get('source_distribution_only'):
            paths[resource_key(rid)] = safe_path(record['source_path'])
    return paths


def _runtime_keys(records):
    return {resource_key(rid) for rid, record in records.items()
            if rid != 'policy-manifest' and not record.get('source_distribution_only')}


def _catalog_keys(assets):
    if not isinstance(assets, dict) or set(RUN_PATHS) - assets.keys():
        raise ValueError('policy manifest must include every bundled policy asset')
    if any(not isinstance(data, bytes) for data in assets.values()):
        raise ValueError('policy assets must be bytes')
    records = _resource_records(assets)
    if set(BASE_RESOURCE_IDS) - records.keys():
        raise ValueError('policy registry is missing a mandatory resource')
    allowed = _runtime_keys(records)
    if set(assets) - allowed:
        raise ValueError('policy asset is not a registered resource')
    return records


def build_manifest(assets, policy_id=POLICY_ID, paths=None):
    """Build a registered catalog from exact bytes after layout/path rewriting.

    A source catalog contains runtime resources once, excluding source-only
    maintenance tools. An operation export contains its required closure.
    The operation selection fixes that closure for a run.
    """
    records = _catalog_keys(assets)
    if paths is None:
        paths = {resource_key(rid): record['source_path'] for rid, record in records.items()
                 if resource_key(rid) in assets}
    if policy_id != POLICY_ID or not isinstance(paths, dict) or set(paths) != set(assets):
        raise ValueError('unsupported policy_id or incomplete policy paths')
    normalized = {key: safe_path(path) for key, path in paths.items()}
    if len({path.casefold() for path in normalized.values()}) != len(normalized):
        raise ValueError('policy asset paths must be distinct')
    provenance = parse(assets['dictionary']).get('provenance') if 'dictionary' in assets else None
    return {'schema_version': 2, 'policy_id': policy_id, 'profile': dict(PROFILE),
            **({'provenance': provenance} if provenance else {}),
            'assets': {key: {'path': normalized[key], 'sha256': digest(assets[key])}
                       for key in sorted(assets)}}


def _routes(assets):
    """Use the pinned resolver with the exact pinned registry bytes in any layout."""
    records = {}
    for path, key in REGISTRY_KEYS.items():
        obj = parse(assets[key])
        if not isinstance(obj, dict) or type(obj.get('schema_version')) is not int or obj['schema_version'] not in (2, 3):
            raise ValueError('unsupported policy registry: ' + key)
        records[path] = obj
    resolver = types.ModuleType('adopted_route_registry')
    exec(_resolver_code(assets['route_registry']), resolver.__dict__)
    resolver._read_registry = lambda root, path: records[safe_path(path)]
    return resolver, resolver.load_registry('.', 'source')




def _string_ids(values, field):
    if not isinstance(values, (list, tuple)) or any(not isinstance(x, str) or not x or x.strip() != x for x in values):
        raise ValueError(field + ' must contain registered IDs')
    return sorted(set(values))


def _resolve_selection(assets, operation, conditions=(), profile=None, templates=()):
    """Identify the active policy from the pinned registry and resolver before loading rule bodies."""
    records = _catalog_keys(assets)
    if not isinstance(operation, str) or not operation or operation.strip() != operation:
        raise ValueError('an adopted operation is required')
    conditions = _string_ids(conditions, 'conditions')
    templates = _string_ids(templates, 'templates')
    if profile is not None and (not isinstance(profile, str) or profile not in records):
        raise ValueError('selected profile is not a registered resource')
    if set(templates) - records.keys():
        raise ValueError('selected template is not a registered resource')
    resolver, routes = _routes(assets)
    resolved = resolver.resolve_operation(routes, operation, conditions=conditions, user_profile=profile)
    if resolved.get('runtime_action') or resolved['owner_skill'] not in records:
        raise ValueError('adopt a final operation with a registered owner skill')
    if profile is not None and resolved['selected_profile'] is None:
        raise ValueError('adopted operation does not use a writing profile')
    selected_profile = resolved['selected_profile']
    if selected_profile is not None:
        record = records.get(selected_profile)
        if record is None:
            raise ValueError('selected profile is not a registered resource')
        source = PurePosixPath(record['source_path'])
        if record.get('resource_kind') != 'profile' and not (source.parts[0] == 'profiles' and source.name == 'PROFILE.md'):
            raise ValueError('selected resource is not a writing profile')
    adopted_inputs = [*templates, *([selected_profile] if selected_profile else [])]
    input_rules = []
    for rid in adopted_inputs:
        declared = records[rid].get('required_rules', [])
        input_rules.extend(_string_ids(declared, 'adopted input required_rules'))
        input_rules.extend(rule_id for rule_id, rule in routes['rules'].items()
                           if rule['resource_id'] == rid
                           and (rid in templates or rid not in resolved['resource_sections'])
                           and routes['sections'][rid][rule['section_id']].get('whole_resource'))
    input_active, input_sections = resolver.required_closure(
        routes, input_rules, conditions, resolved['canonical_operation'])
    selection = resolver.merge_selection({}, resolved['resource_sections'])
    resolver.merge_selection(selection, input_sections)
    selection = {rid: ({'whole_resource': True} if value.get('whole_resource') else
                       {'sections': sorted(set(value.get('sections', [])))})
                 for rid, value in selection.items()}
    for rid in [resolved['owner_skill'], *templates]:
        selection[rid] = {'whole_resource': True}
    if selected_profile and selected_profile not in selection:
        selection[selected_profile] = {'whole_resource': True}
    required = set(RUN_PATHS)
    for rid in selection:
        if rid not in records:
            raise ValueError('required policy resource is not registered: ' + rid)
        if records[rid].get('source_distribution_only'):
            raise ValueError('source-only resource cannot be adopted at runtime: ' + rid)
        if rid != 'policy-manifest':
            required.add(resource_key(rid))
    selection = {
        'selection': {'operation': resolved['canonical_operation'], 'conditions': conditions,
                      'profile': selected_profile, 'templates': templates},
        'active_rules': sorted(set(resolved['active_rules'] + input_active)),
        'resource_sections': {key: selection[key] for key in sorted(selection)},
    }
    return required, selection, resolver, routes


def select_manifest(manifest, assets, operation, conditions=(), profile=None, templates=()):
    """Register the selected dependency closure."""
    paths = {key: row['path'] for key, row in manifest['assets'].items()}
    catalog = build_manifest(assets, manifest.get('policy_id'), paths)
    if any(manifest.get(key) != value for key, value in catalog.items()):
        raise ValueError('policy catalog bytes and manifest differ')
    required, selection, resolver, routes = _resolve_selection(assets, operation, conditions, profile, templates)
    missing = required - assets.keys()
    if missing:
        raise ValueError('required policy resources missing: ' + ', '.join(sorted(missing)))
    resolver.validate_rule_bodies(routes, selection['active_rules'],
                                  lambda rid: canonical(manifest) if rid == 'policy-manifest' else assets[resource_key(rid)], operation)
    result = {key: value for key, value in catalog.items() if key != 'assets'}
    result.update(selection, assets={key: catalog['assets'][key] for key in sorted(required)})
    return result


def _manifest_paths(manifest):
    fields = {'schema_version', 'policy_id', 'profile', 'assets'}
    if (not isinstance(manifest, dict) or set(manifest) - {'provenance'} != fields
            or type(manifest['schema_version']) is not int or manifest['schema_version'] != 2
            or manifest['policy_id'] != POLICY_ID or not isinstance(manifest['profile'], dict)
            or set(manifest['profile']) != set(PROFILE)
            or any(manifest['profile'].get(k) != v for k, v in PROFILE.items())
            or not isinstance(manifest['assets'], dict) or set(RUN_PATHS) - manifest['assets'].keys()):
        raise ValueError('invalid or unsupported bundled policy manifest')
    paths = {}
    for key, record in manifest['assets'].items():
        if (not isinstance(record, dict) or set(record) != {'path', 'sha256'}
                or not isinstance(record['sha256'], str) or len(record['sha256']) != 64
                or any(char not in '0123456789abcdef' for char in record['sha256'])):
            raise ValueError('invalid policy asset record: ' + key)
        paths[key] = safe_path(record['path'])
    if len({path.casefold() for path in paths.values()}) != len(paths):
        raise ValueError('policy asset paths must be distinct')
    return paths


def manifest_path(root, relative=None):
    """Retrieve the registered manifest in source, project or flat layouts."""
    root = Path(root)
    if relative is not None:
        return root / safe_path(relative)
    # The two registry bootstrap names are themselves the registered source and
    # flat entry points; all manifest names below come from those catalogs.
    names = set()
    for name in ('registry/resources.json', 'RESOURCES.json', '.agents/registry/resources.json'):
        candidate = root / name
        if candidate.is_file():
            record = parse(regular_bytes(candidate))['resources']['policy-manifest']
            names.add(safe_path(record['source_path']))
    for name in ('registry/placements.json', 'PLACEMENTS.json', '.agents/registry/placements.json'):
        candidate = root / name
        if candidate.is_file():
            record = parse(regular_bytes(candidate))['resources']['policy-manifest']
            names.update(safe_path(record[key]) for key in ('deployment_path', 'export_alias'))
    candidates = [(root / name, regular_bytes(root / name))
                  for name in sorted(names) if (root / name).is_file()]
    if not candidates:
        raise ValueError('registered policy_manifest.json not found')
    if len({digest(raw) for _, raw in candidates}) != 1:
        raise ValueError('ambiguous policy manifests; select the adopted --manifest')
    return candidates[0][0]


def _asset_state(path):
    path = Path(path).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('policy asset symlink is prohibited')
    observed = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(observed.st_mode):
        raise ValueError('policy asset must be a regular file')
    return [observed.st_dev, observed.st_ino, observed.st_size, observed.st_mtime_ns,
            observed.st_ctime_ns, observed.st_mode]


def verify_manifest(root, manifest=None, *, operation=None, conditions=(), profile=None, templates=(),
                    verification=None, load_assets=True):
    """Load the common rules or one explicitly selected operation closure.

    Registry and resolver bytes establish the required resource IDs. Reuse
    matching file identities; load the full text of the adopted rules.
    """
    if manifest is None:
        manifest = parse(regular_bytes(manifest_path(root)))
    paths = _manifest_paths(manifest)
    identity = digest(canonical({'manifest': manifest, 'operation': operation,
                                 'conditions': list(conditions), 'profile': profile,
                                 'templates': list(templates), 'scope': 'common' if operation is None else 'operation'}))
    retained = verification if isinstance(verification, dict) else {}
    previous = retained.get('files', {})
    current = {}
    assets = {}
    def read(keys):
        for key in sorted(keys):
            before = _asset_state(Path(root) / paths[key])
            data = regular_bytes(Path(root) / paths[key])
            expected = {**manifest['assets'][key], 'stat': before}
            if previous.get(key) != expected and digest(data) != manifest['assets'][key]['sha256']:
                raise ValueError('policy asset changed: ' + key)
            if _asset_state(Path(root) / paths[key]) != before:
                raise ValueError('policy asset changed while reading: ' + key)
            assets[key] = data
            current[key] = expected
    keys = retained.get('keys')
    selected_keys = retained.get('selected_keys', keys)
    if (retained.get('identity') == identity and isinstance(keys, list) and keys
            and isinstance(retained.get('selection'), dict)
            and isinstance(selected_keys, list) and set(selected_keys) <= set(keys)
            and set(keys) <= paths.keys()):
        checked = {**manifest, 'assets': {key: manifest['assets'][key] for key in selected_keys}}
        for key in keys:
            observed = {**manifest['assets'][key], 'stat': _asset_state(Path(root) / paths[key])}
            if load_assets or previous.get(key) != observed:
                read([key])
            else:
                current[key] = observed
        if verification is not None:
            verification['files'] = current
        return {**checked, **retained['selection']}, assets
    read(RUN_PATHS)
    records = _catalog_keys(assets)
    if set(paths) - _runtime_keys(records):
        raise ValueError('policy asset is not a registered resource')
    if operation is None:
        if profile is not None or templates:
            raise ValueError('policy selection requires an explicit operation')
        resolver, routes = _routes(assets)
        pending = ['core.all']
        for condition in _string_ids(conditions, 'conditions'):
            if condition not in routes['condition_definitions']:
                raise ValueError('Unknown condition: ' + condition)
            pending.extend(routes['condition_definitions'][condition].get('required_rules', []))
        active_rules, sections = resolver.required_closure(routes, pending, conditions)
        required = set(RUN_PATHS) | {resource_key(rid) for rid in sections if rid != 'policy-manifest'}
        selection = {'active_rules': active_rules, 'resource_sections': sections,
                     'selection': {'operation': None, 'conditions': _string_ids(conditions, 'conditions'),
                                   'profile': None, 'templates': []}}
    else:
        required, selection, resolver, routes = _resolve_selection(assets, operation, conditions, profile, templates)
    missing = required - paths.keys()
    if missing:
        raise ValueError('required policy resources missing: ' + ', '.join(sorted(missing)))
    read(required - assets.keys())
    paths = {key: paths[key] for key in sorted(required)}
    checked = {**manifest, 'assets': {key: manifest['assets'][key] for key in sorted(required)}}
    resolver.validate_rule_bodies(routes, selection['active_rules'],
        lambda rid: canonical(checked) if rid == 'policy-manifest' else assets[resource_key(rid)], operation or 'common rules')
    if verification is not None:
        bootstrap = {resource_key(rid) for rid in ('hook-wrapper', 'hook-registration')}
        read(bootstrap & paths.keys() - assets.keys())
        verification.update(identity=identity, selection=selection, keys=sorted(current),
                            selected_keys=sorted(checked['assets']), files=current)
    return {**checked, **selection}, assets if load_assets else {}


def discover_policy(start=None, *, verification=None, load_assets=True, **selection):
    def obtain(root, path):
        raw = regular_bytes(path)
        manifest, assets = verify_manifest(root, parse(raw), verification=verification,
                                          load_assets=load_assets, **selection)
        if (root / manifest['assets']['policy_assets']['path']).absolute() != Path(__file__).absolute():
            raise ValueError('policy module does not belong to the discovered manifest')
        if verification is not None:
            verification.update(module=str(Path(__file__).absolute()), root=str(root),
                                manifest_path=path.relative_to(root).as_posix())
        return root, raw, manifest, assets
    if isinstance(verification, dict) and verification.get('module') == str(Path(__file__).absolute()):
        root = Path(verification['root'])
        return obtain(root, root / safe_path(verification['manifest_path']))
    directory = Path(start or __file__).absolute()
    if directory.is_file():
        directory = directory.parent
    roots = (directory, directory.parent, directory.parent.parent)
    # An installed registry retains source-shaped paths inside .agents. Resolve
    # its actual deployment owner before treating that nested tree as a source.
    for root in roots:
        catalog = root / '.agents/registry/placements.json'
        if not catalog.is_file():
            continue
        placements = parse(regular_bytes(catalog))['resources']
        runtime = root / safe_path(placements['policy-assets']['deployment_path'])
        if runtime.absolute() == Path(__file__).absolute():
            path = manifest_path(root, placements['policy-manifest']['deployment_path'])
            return obtain(root, path)
    for root in roots:
        # Source and deployed runtimes may coexist in one repository. Select the
        # catalog owning this actual module, rather than choosing by filename.
        owned = None
        for name in ('registry/resources.json', 'RESOURCES.json'):
            registry = root / name
            if not registry.is_file():
                continue
            records = parse(regular_bytes(registry))['resources']
            runtime = root / safe_path(records['policy-assets']['source_path'])
            if runtime.absolute() == Path(__file__).absolute():
                owned = safe_path(records['policy-manifest']['source_path'])
                break
        try:
            path = manifest_path(root, owned)
        except ValueError as error:
            if str(error) == 'registered policy_manifest.json not found':
                continue
            raise
        return obtain(root, path)
    raise ValueError('bundled policy_manifest.json not found')


def section_ranges(routes, resource_id, text, resolver, section_ids=None, cache=None):
    """Registered section IDs to exact Unicode-character ranges, including all."""
    result = {}
    parsed = None
    for sid, locator in routes['sections'].get(resource_id, {}).items():
        if section_ids is not None and sid not in section_ids:
            continue
        if locator.get('whole_resource'):
            result[sid] = (0, len(text))
        else:
            if parsed is None:
                key = (resolver, resource_id, text)
                parsed = cache.get(key) if cache is not None else None
                if parsed is None:
                    lines, headings = resolver.markdown_sections(text)
                    offsets = [0]
                    for line in lines:
                        offsets.append(offsets[-1] + len(line))
                    parsed = headings, offsets
                    if cache is not None:
                        cache[key] = parsed
            headings, offsets = parsed
            matches = [h for h in headings if locator.get('heading') in (h['title'], h['id'], '#' + h['id'])]
            if len(matches) != 1:
                raise ValueError('missing or ambiguous reading section: ' + resource_id + '/' + sid)
            result[sid] = (offsets[matches[0]['start']], offsets[matches[0]['end']])
    return result


def kernel_context(root, manifest):
    """Supplies the exact common bodies and their identities for native delivery."""
    root = Path(root)
    assets = {key: regular_bytes(root / manifest['assets'][key]['path'])
              for key in (*REGISTRY_KEYS.values(), 'route_registry')}
    resolver, routes = _routes(assets)
    bodies, hashes = {}, {}
    for resource, section in (('core', 'all'), ('prose', 'common-output')):
        record = manifest['assets'][resource_key(resource)]
        raw = regular_bytes(root / record['path'])
        if digest(raw) != record['sha256']:
            raise ValueError('kernel source changed: ' + resource)
        source = raw.decode('utf-8')
        start, end = section_ranges(routes, resource, source, resolver, {section})[section]
        bodies[resource] = source[start:end]
        hashes[resource] = digest(bodies[resource].encode('utf-8'))
    text = ('[Kernel core=' + hashes['core'] + ' prose-common=' + hashes['prose'] + ']\n' +
            bodies['core'] + '\n' + bodies['prose'])
    return text, digest(text.encode('utf-8'))


def final_form_card(root, manifest):
    record = manifest['assets']['prose']
    raw = regular_bytes(Path(root) / record['path'])
    if digest(raw) != record['sha256']:
        raise ValueError('final-form card source changed')
    source = raw.decode('utf-8')
    start, end = '<!-- final-form-card:start -->\n', '\n<!-- final-form-card:end -->'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError('invalid final-form card markers')
    card = source.split(start, 1)[1].split(end, 1)[0]
    if not card or len(card.encode('utf-8')) > 700:
        raise ValueError('invalid final-form card size')
    return card


def instruction_context(root=None, *, manifest=None, status=None, stage=None, role=None, reader_id=None,
                        request_text=None, restore=False, instruction_event=None, retained_bodies=()):
    """One short current instruction packet for local hooks and MCP/UI.

    Source inspection records identify the bytes in each claimed range; they do not prove model
    consumption, semantic adherence or independent approval.
    """
    if root is None:
        if manifest is None:
            root, _, manifest, _ = discover_policy(__file__)
        else:
            module = Path(__file__).absolute()
            relative = safe_path(manifest['assets']['policy_assets']['path'])
            root = next((candidate for candidate in (module.parent.parent, module.parent)
                         if (candidate / relative).absolute() == module), None)
            if root is None:
                raise ValueError('instruction context root does not match the selected policy layout')
    root = Path(root)
    status = status or {}
    instruction_event = instruction_event or ('task-start' if not status.get('run_id') else 'task-resume' if restore else 'post-tool')
    if instruction_event not in INSTRUCTION_EVENTS:
        raise ValueError('unknown instruction event')
    reader_id = reader_id or status.get('author_id')
    if manifest is None:
        manifest = parse(regular_bytes(manifest_path(root)))
    assets = {key: regular_bytes(root / manifest['assets'][key]['path'])
              for key in (*REGISTRY_KEYS.values(), 'route_registry')}
    resolver, routes = _routes(assets)
    scope = dict(manifest)
    if 'resource_sections' not in scope:
        _, common_selection = resolver.required_closure(routes, ['core.all'])
        scope['resource_sections'] = common_selection
    terminal = status.get('lifecycle')
    if terminal not in {'paused', 'stopped', 'cancelled', 'completed', 'interrupted'}:
        terminal = 'completed' if str(status.get('status', '')).startswith('finalized-') else 'active'
    stage = stage or ('finalize' if terminal == 'completed' or status.get('status') in {'ready', 'provisional-ready'} else
                      'review' if status.get('submission_sha256') else
                      'compose' if status.get('status') == 'requirements-fixed' else
                      'contract' if status.get('run_id') else 'entry')
    actions = status.get('needed_actions', [])
    reading_actions = list(actions)
    if restore and instruction_event in ('task-resume','compaction','worker-start','worker-resend','subagent-handoff'):
        reading_actions.append({'reading_stage': stage, 'rule_ids': ['team.resumption','team.native-model-roles','team.shared-work',
                                             'team.return-and-integration','state-contract.resumption-and-migration']})
    refs = resolver.select_reading_sections(routes, scope, stage, role, reader_id, reading_actions)
    # Keep the repeated command and its actual adopted rule bodies together.
    # These are navigation references within the existing closure, not adoption
    # changes or evidence of reading.
    direct_refs = [row for row in refs if row['resource_id'] in ('core', 'prose')]
    direct_sections = {(row['resource_id'], row['section_id']) for row in direct_refs}
    refs = direct_refs + [row for row in refs
                         if (row['resource_id'], row['section_id']) not in direct_sections]
    reads = status.get('resource_reads', [])
    verified = {}
    section_cache = {}
    def present_in_context(row):
        return any(isinstance(old, dict) and old.get('path') == row['path']
                   and old.get('sha256') == row['sha256']
                   and type(old.get('start')) is int and type(old.get('end')) is int
                   and old['start'] <= row['start'] and old['end'] >= row['end']
                   for old in retained_bodies)
    def resource_bytes(record, rid, error):
        # One verified snapshot per path in this packet; still check each
        # consumer's pinned digest, including conflicting manifest entries.
        path = record['path']
        if path not in verified:
            raw = regular_bytes(root / path)
            verified[path] = raw, digest(raw)
        raw, actual = verified[path]
        if actual != record['sha256']:
            raise ValueError(error + rid)
        return raw
    for row in refs:
        rid, sid = row['resource_id'], row['section_id']
        record = scope['assets'][resource_key(rid)]
        raw = resource_bytes(record, rid, 'reading resource changed: ')
        requested = {sid}
        for read in reads:
            if read.get('resource_id') == rid:
                requested.update(read.get('sections', []))
        spans = section_ranges(routes, rid, raw.decode('utf-8'), resolver, requested, section_cache)
        start, end = spans[sid]
        covered = []
        for read in reads:
            if read.get('reader_id') != reader_id or read.get('resource_id') != rid or read.get('sha256') != record['sha256']:
                continue
            for old in read.get('sections', []):
                if old in spans:
                    covered.append(spans[old])
            covered.extend((part['start'], part['end']) for part in read.get('partial_sections', []))
        remaining, position = [], start
        for left, right in sorted(covered):
            left, right = max(start, left), min(end, right)
            if right <= position:
                continue
            if left > position:
                remaining.append([position, left])
            position = max(position, right)
        if position < end:
            remaining.append([position, end])
        row.update(path=record['path'], sha256=record['sha256'], start=start, end=end, remaining_ranges=remaining)
    requirement_ids = sorted(set(status.get('unmet_requirement_ids', [])) |
                             {row['requirement_id'] for row in actions if isinstance(row, dict) and isinstance(row.get('requirement_id'), str)})
    unmet_ids = set(requirement_ids) | set(status.get('unmet_ids', []))
    def collect_unmet(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key in {'requirement_id', 'check_id', 'check'} and isinstance(item, str):
                    unmet_ids.add(item)
                elif isinstance(item, (dict, list)):
                    collect_unmet(item)
        elif isinstance(value, list):
            for item in value:
                collect_unmet(item)
    collect_unmet(actions)
    for key in ('failed_checks', 'missing_checks', 'unresolved'):
        collect_unmet(status.get('checks', {}).get(key, []))
    unmet_ids = sorted(unmet_ids)
    text = 'Stage: ' + stage + '.'
    if status.get('run_id'):
        text += ' Current run: ' + str(status['run_id']) + '.'
    if status.get('submission_sha256'):
        text += ' Candidate submission: ' + str(status['submission_sha256']) + '.'
    next_names = list(dict.fromkeys(str(row.get('action')) for row in actions if row.get('action')))
    pending_refs = [row['path'] + '#' + row['section_id'] for row in refs
                    if row['remaining_ranges'] and not present_in_context(row)]
    if pending_refs:
        text += ' Read next: ' + ', '.join(pending_refs[:3]) + '.'
    short = ('Preserve the original request, authority and holds. Read complete current-stage rule bodies before dependent work; '
             'reuse only matching complete text in the intact context. Open and finish the saved full packet when shown a preview; '
             'a preview or receipt is not a rule-body read.')
    pending_direct = [row for row in direct_refs if row['remaining_ranges'] and not present_in_context(row)]
    pending_direct.sort(key=lambda row: 0 if row['resource_id'] == 'prose' and row['section_id'] == 'common-output' else 1)
    if pending_direct:
        row = pending_direct[0]
        source = resource_bytes(row, row['resource_id'], 'reading resource changed: ').decode('utf-8')
        first = source.count('\n', 0, row['start']) + 1
        last = source.count('\n', 0, max(row['start'], row['end'] - 1)) + 1
        name = row['resource_id'] + '.' + row['section_id']
        command = f"sed -n '{first},{last}p' {shlex.quote(str(root / row['path']))}"
        short += '\nUnread or changed rules (' + manifest['policy_id'] + '): ' + name + '; ' + command + '\n'
    if unmet_ids:
        short += ' Unmet IDs: ' + ', '.join(unmet_ids) + '.'
    if next_names:
        short += ' Next actions: ' + ', '.join(next_names) + '.'
    if terminal != 'active':
        short += ' Lifecycle: ' + terminal + '; do not restart this run.'
    # Entry/compaction detail restoration retains the same repeated command.
    short = primary_instruction(short)
    if stage in {'entry', 'contract'}:
        short += (' Task adoption: economic frame -> compare the important upstream problem -> '
                  'pass the selected task to its specialist; reuse matching adopted formulations.')
    rule = {'entry': 'research.turn-the-question-into-an-operation',
            'contract': 'research.turn-the-question-into-an-operation',
            'compose': 'prose.common-output', 'finalize': 'prose.finish-the-passage'}.get(stage)
    if rule:
        reader = root / manifest['assets']['route_registry']['path']
        layout = ' --layout installed' if (root / '.agents/registry/resources.json').is_file() else ''
        short += (' Read for this stage: `python ' + shlex.quote(str(reader)) +
                  ' --root ' + shlex.quote(str(root)) + layout + ' read ' + rule + '`.')
    text = short + '\n\n' + text
    restoration = {'included': bool(restore)}
    if restore:
        if request_text is not None:
            if not isinstance(request_text, str) or not request_text.strip():
                raise ValueError('restoration requires the exact nonempty saved request')
            request_hash = digest(request_text.encode('utf-8'))
            if status.get('request_sha256') and request_hash != status['request_sha256']:
                raise ValueError('restored request differs from the fixed run request')
            restoration['request_encoding'] = 'utf8'
            text += '\n\n[Adopted original request text]\n' + request_text
            restoration['request_sha256'] = request_hash
        else:
            restoration['request_sha256'] = None
        restoration['rules'] = []
        restoration['reused_rules'] = []
        restored = set()
        restore_refs = list(refs)
        for row in restore_refs:
            identity = (row['resource_id'], row['start'], row['end'])
            if identity in restored:
                continue
            restored.add(identity)
            raw = resource_bytes(row, row['resource_id'], 'restoration rule body changed: ')
            locator = {key: row[key] for key in ('resource_id', 'section_id', 'path', 'sha256', 'start', 'end')}
            if present_in_context(row):
                restoration['reused_rules'].append(locator)
                continue
            body = raw.decode('utf-8')[row['start']:row['end']]
            text += '\n\n[Adopted applicable rule text: ' + row['path'] + '#' + row['section_id'] + ']\n' + body
            restoration['rules'].append(locator)
        if restoration['reused_rules']:
            text += ('\n\nReuse the ' + str(len(restoration['reused_rules'])) +
                     ' complete matching rule bodies already exposed in this intact context; finish any unread body before dependent work.')
        text += '\n\n[Current stage, settled decisions, unmet items, and next actions]\n' + canonical({
            'stage': stage, 'adopted_selection': manifest.get('selection'),
            'settled_decisions': status.get('settled_decisions', []),
            'unmet_ids': unmet_ids, 'next_actions': actions, 'lifecycle': terminal}).decode('utf-8')
    operation = (manifest.get('selection') or {}).get('operation') or ''
    if stage == 'compose' and operation.startswith(('econ-writing:', 'econ-data:')):
        text += '\n\n[Final-form card]\n' + final_form_card(root, manifest)
    text = primary_instruction(text)
    return {'schema_version': 1, 'policy_id': manifest['policy_id'],
            'primary_expression_rule': PRIMARY_EXPRESSION_RULE,
            'primary_style_rule': PRIMARY_STYLE_RULE,
            'instruction_precedence': list(INSTRUCTION_PRECEDENCE),
            'instruction_event': instruction_event,
            'delivery_contract': {'events': list(INSTRUCTION_EVENTS), 'repeat_full_rule_per_event': False,
                                  'repeat_on_boundary_change_or_failure': True,
                                  'stop_lifecycles': ['stopped', 'cancelled', 'completed', 'interrupted']},
            'instruction_version': digest(canonical({'route_registry': digest(assets['route_registry']),
                'policy_assets': manifest['assets']['policy_assets']['sha256']})), 'run_id': status.get('run_id'),
            'submission_sha256': status.get('submission_sha256'), 'requirement_ids': requirement_ids, 'unmet_ids': unmet_ids,
            'stage': stage, 'role': role, 'text': text, 'reading_selection': refs,
            'short_text': short, 'request_sha256': status.get('request_sha256'),
            'policy_manifest_sha256': status.get('policy_manifest_sha256') or digest(canonical(manifest)),
            'next_actions': actions, 'lifecycle': terminal, 'reading_receipt': False,
            'restoration': restoration}
