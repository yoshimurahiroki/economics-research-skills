#!/usr/bin/env python3
"""Preview or apply resource registrations and generated entries."""
import argparse
import ast
import difflib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import export_project
from scripts.route_registry import markdown_sections

RESOURCES = 'registry/resources.json'
PLACEMENTS = 'registry/placements.json'
OPERATIONS = 'registry/operations.json'
MANIFEST = 'quality/policy_manifest.json'


def git(root, *args, required=True):
    result = subprocess.run(['git', '-C', str(root), *args], capture_output=True)
    if result.returncode and required:
        raise ValueError(result.stderr.decode(errors='replace').strip())
    return result.stdout if result.returncode == 0 else None


def changed_paths(root, base):
    """Compare the working tree (including the index and untracked files) to base."""
    tracked = git(root, 'diff', '--name-only', '--no-renames', '-z', base, '--')
    untracked = git(root, 'ls-files', '--others', '--exclude-standard', '-z')
    return sorted({os.fsdecode(path) for path in (tracked + untracked).split(b'\0') if path})


def previous(root, base, name):
    return git(root, 'show', f'{base}:{name}', required=False)


def current(root, name):
    path = root / name
    if (path.is_symlink() or any(parent.is_symlink() for parent in path.parents
                                if parent != root and parent.is_relative_to(root))
            or not path.resolve().is_relative_to(root.resolve())):
        raise ValueError(f'Refuse symlink or escaping path: {name}')
    return path.read_bytes() if path.is_file() else None


def source(raw):
    try:
        value = raw.decode('utf-8') if raw is not None else None
    except UnicodeDecodeError:
        return None
    return value if value is not None and '\0' not in value else None


def unified(before, after, name):
    return ''.join(difflib.unified_diff(
        before.splitlines(keepends=True), after.splitlines(keepends=True),
        fromfile='a/' + name, tofile='b/' + name))


def source_only_dependency(body, resources):
    """A tool that imports source-only modules cannot run in the installed layout."""
    modules = {Path(row['source_path']).with_suffix('').as_posix().replace('/', '.')
               for row in resources.values() if row.get('source_distribution_only')
               and row['source_path'].endswith('.py')}
    try:
        tree = ast.parse(body)
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(alias.name in modules for alias in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and node.module and not node.level:
            if node.module in modules or any(node.module + '.' + alias.name in modules for alias in node.names):
                return True
    return False


def resource_candidate(name, body='', resources=None):
    """New runtime-facing files are candidates; tests and corpus data are not."""
    path = Path(name)
    if ('tests' in path.parts or 'fixtures' in path.parts or path.name.startswith('test_')
            or name.startswith(('skills/econ-knowledge/references/units/',
                                'skills/econ-knowledge/references/domains/'))):
        return None
    if not (name.startswith(('harness/', 'runtime/', 'scripts/', 'docs/ai/',
                              'quality/', 'profiles/', 'tex/', 'hooks/'))
            or re.match(r'^skills/[^/]+/(scripts|templates|references)/', name)):
        return None
    if path.suffix not in ('.md', '.py', '.json', '.sh', '.txt', '.yaml', '.qmd', '.R', '.r'):
        return None
    rid = re.sub(r'[^a-z0-9]+', '-', path.with_suffix('').as_posix().lower()).strip('-')
    record = {'source_path': name, 'resource_kind': 'rule' if path.suffix == '.md'
              and '/templates/' not in name else 'support'}
    # Repository maintenance scripts are not required in an installed research runtime.
    if name.startswith('scripts/') or (path.suffix == '.py' and
            source_only_dependency(body, resources or {})):
        record['source_distribution_only'] = True
    placement = {'deployment_path': name if record.get('source_distribution_only')
                 or name.startswith('docs/ai/') else '.agents/' + name,
                 'export_alias': path.name}
    return rid, record, placement


def heading_pairs(before, after):
    """Propose only a one-for-one replacement at the same heading level."""
    _, old = markdown_sections(before)
    _, new = markdown_sections(after)
    matcher = difflib.SequenceMatcher(a=[h['id'] for h in old],
                                     b=[h['id'] for h in new], autojunk=False)
    replacements = {}
    for tag, i, j, k, l in matcher.get_opcodes():
        if tag == 'equal':
            for previous_heading, current_heading in zip(old[i:j], new[k:l]):
                if previous_heading['level'] == current_heading['level']:
                    replacements[previous_heading['id']] = current_heading
        if tag == 'replace' and j - i == l - k == 1 and old[i]['level'] == new[k]['level']:
            replacements[old[i]['id']] = new[k]
    return old, new, replacements


def heading_matches(heading, locator):
    return locator in (heading['title'], heading['id'], '#' + heading['id'])


def dependencies(resources, operations, rid, sid):
    rules = sorted(key for key, row in resources.get('rules', {}).items()
                   if row.get('resource_id') == rid and row.get('section_id') == sid)
    operations_using = sorted(op['id'] for op in operations.get('operations', [])
                              if set(rules) & set(op.get('required_rules', [])))
    rule_refs = sorted(key for key, row in resources.get('rules', {}).items()
                       if set(rules) & (set(row.get('requires', [])) |
                           {rule for edge in row.get('conditional_requires', [])
                            for rule in edge.get('required_rules', [])}))
    conditions = sorted(key for key, row in operations.get('conditions', {}).items()
                        if set(rules) & set(row.get('required_rules', [])))
    stages = sorted(key for key, row in resources.get('reading_stages', {}).items()
                    if sid in row.get(rid, []))
    return {'rules': rules, 'operations': operations_using, 'rule_refs': rule_refs,
            'conditions': conditions, 'reading_stages': stages}


def heading_links(root, resources, name, old_id):
    links = []
    for rid, row in sorted(resources['resources'].items()):
        other = row['source_path']
        if not other.endswith('.md'):
            continue
        body = source(current(root, other))
        if body is None:
            continue

        def visit(link):
            parts = urlsplit(link)
            if not parts.scheme and not parts.netloc and unquote(parts.fragment) == old_id:
                target = (Path(other).parent / unquote(parts.path)).as_posix() if parts.path else other
                if os.path.normpath(target) == name:
                    links.append({'resource_id': rid, 'path': other, 'link': link})
            return link

        export_project.rewrite_markdown(body, visit)
    return links


def registry_plan(root, base, paths):
    resources = json.loads(current(root, RESOURCES))
    placements = json.loads(current(root, PLACEMENTS))
    operations = json.loads(current(root, OPERATIONS))
    before_resources = json.loads(previous(root, base, RESOURCES) or b'{"resources":{}}')
    before_placements = json.loads(previous(root, base, PLACEMENTS) or b'{"resources":{}}')
    by_path = {v['source_path']: k for k, v in resources['resources'].items()}
    notes, blocked = [], []
    for name in paths:
        body = source(current(root, name))
        old_raw = previous(root, base, name)
        rid = by_path.get(name)
        if rid is None and old_raw is None and body is not None:
            candidate = resource_candidate(name, body, resources['resources'])
            if candidate:
                rid, record, placement = candidate
                existing = placements['resources'].values()
                if (rid in resources['resources'] or any(
                        value['deployment_path'].casefold() == placement['deployment_path'].casefold()
                        or value['export_alias'].casefold() == placement['export_alias'].casefold()
                        for value in existing)):
                    blocked.append(f'{name}: resource ID, deployment path or alias collision; choose a registration')
                    continue
                resources['resources'][rid] = record
                placements['resources'][rid] = placement
                by_path[name] = rid
                notes.append({'kind': 'new-resource', 'path': name, 'resource_id': rid})
        elif rid is not None:
            notes.append({'kind': 'registered-resource', 'path': name, 'resource_id': rid})
            if body is None:
                blocked.append(f'{name}: registered resource {rid} has no readable body; review removal or relocation')
                continue
            if not name.endswith('.md'):
                continue
            old, new, replacements = heading_pairs(source(old_raw) or '', body)
            for sid, locator in resources.get('sections', {}).get(rid, {}).items():
                wanted = locator.get('heading')
                if not wanted or sum(heading_matches(h, wanted) for h in new) == 1:
                    continue
                matches = [h for h in old if heading_matches(h, wanted)]
                match = matches[0] if len(matches) == 1 else None
                replacement = replacements.get(match['id']) if match else None
                info = {'kind': 'heading-change', 'resource_id': rid, 'section_id': sid,
                        'path': name, 'old_heading': wanted,
                        **dependencies(resources, operations, rid, sid),
                        'links': heading_links(root, resources, name, match['id']) if match else []}
                if replacement and sum(heading_matches(h, replacement['title']) for h in new) == 1:
                    locator['heading'] = replacement['title']
                    info['new_heading'] = replacement['title']
                else:
                    blocked.append(f'{name}: choose new heading for {rid}/{sid} ({wanted})')
                notes.append(info)
    # Include registrations already edited since base, not just our candidates.
    for key, before, after in ((RESOURCES, before_resources, resources),
                               (PLACEMENTS, before_placements, placements)):
        old = before['resources']
        new = after['resources']
        for rid in sorted(old.keys() | new.keys()):
            if old.get(rid) != new.get(rid):
                notes.append({'kind': 'registry-delta', 'registry': key, 'resource_id': rid,
                              'before': old.get(rid), 'after': new.get(rid)})
    for rid in sorted(before_resources.get('sections', {}).keys() | resources.get('sections', {}).keys()):
        old = before_resources.get('sections', {}).get(rid, {})
        new = resources.get('sections', {}).get(rid, {})
        for sid in sorted(old.keys() | new.keys()):
            if old.get(sid) != new.get(sid):
                notes.append({'kind': 'section-delta', 'resource_id': rid, 'section_id': sid,
                              'before': old.get(sid), 'after': new.get(sid)})
    return {'resources': resources, 'placements': placements, 'notes': notes, 'blocked': blocked}


def encoded(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def generate_preview(root, inputs, proposed, resources):
    """Run the canonical generator on isolated inputs and return its actual outputs."""
    names = {row['source_path'] for row in resources['resources'].values()}
    names.update(('AGENTS.md', '.claude/settings.json', 'plugin.json', '.codex-plugin/plugin.json',
                  'hooks/hooks.json', 'registry/plugin_identity.json', RESOURCES, PLACEMENTS, OPERATIONS, MANIFEST,
                  'docs/ai/compiled_ai_skills.md', 'docs/ai/project_instructions.txt',
                  'skills/econ-writing/agents/openai.yaml',
                  'skills/econ-knowledge/references/model-contracts.json',
                  'skills/econ-knowledge/references/manifest.json'))
    with tempfile.TemporaryDirectory(prefix='ers-register-') as temporary:
        stage = Path(temporary) / 'source'
        stage.mkdir()
        for name in sorted(names):
            before = current(root, name)
            if name in inputs and before != inputs[name]:
                raise ValueError(f'Input changed during registration: {name}')
            inputs.setdefault(name, before)
            raw = proposed.get(name, before)
            if raw is not None:
                target = stage / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
        details = {}
        export_project.generate_distribution(stage, details=details)
        return {Path(path).relative_to(stage).as_posix(): Path(path).read_bytes()
                for path in details['paths']}


def plan(root, base, *, paths=None):
    root = Path(root).resolve()
    paths = changed_paths(root, base) if paths is None else sorted(set(paths))
    inputs = {name: current(root, name) for name in set(paths) | {RESOURCES, PLACEMENTS, OPERATIONS}}
    registry = registry_plan(root, base, paths)
    proposed = {}
    for name, value in ((RESOURCES, encoded(registry['resources'])),
                        (PLACEMENTS, encoded(registry['placements']))):
        # Avoid unrelated reformatting when registry contents have not changed.
        if json.loads(value) != json.loads(inputs[name]) and value != inputs[name]:
            proposed[name] = value
    blocked = list(registry['blocked'])
    if not registry['blocked']:
        try:
            proposed.update(generate_preview(root, inputs, proposed, registry['resources']))
        except (OSError, ValueError, KeyError, TypeError, SyntaxError) as error:
            blocked.append(f'Distribution generation: {error}')
    proposed = {name: data for name, data in proposed.items() if data != inputs.get(name)}
    return {'paths': paths, 'registry': registry, 'blocked': blocked,
            'inputs': inputs, 'changes': proposed}


def replace_bytes(path, data):
    if data is None:
        path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.register-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
        os.chmod(temp, path.stat().st_mode & 0o777 if path.exists() else 0o644)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def apply(root, result):
    """Publish exactly the preview, retaining others' edits if publication fails."""
    if result['blocked']:
        raise ValueError('Resolve the listed registration issues before writing')
    inputs, changes = result['inputs'], result['changes']

    def verify(expected):
        for name, before in sorted(expected.items()):
            if current(root, name) != before:
                raise ValueError(f'Input changed during registration: {name}')

    verify(inputs)
    written = []
    try:
        # Publish the manifest last: its hashes refer to the entries and registries.
        for name in sorted(changes, key=lambda name: (name == MANIFEST, name)):
            if current(root, name) != inputs.get(name):
                raise ValueError(f'Registration target changed: {name}')
            replace_bytes(root / name, changes[name])
            written.append(name)
        verify({**inputs, **changes})
    except (OSError, ValueError) as error:
        conflicts = []
        for name in reversed(written):
            try:
                if current(root, name) != changes[name]:
                    conflicts.append(name)
                else:
                    replace_bytes(root / name, inputs.get(name))
            except (OSError, ValueError):
                conflicts.append(name)
        if conflicts:
            raise ValueError('Registration stopped; concurrent or unrestored targets: '
                             + ', '.join(conflicts)) from error
        raise


def show(result):
    print(f"Changed files: {len(result['paths'])}")
    for note in result['registry']['notes']:
        print('Registry:', json.dumps(note, ensure_ascii=False, sort_keys=True))
    for name, data in sorted(result['changes'].items()):
        print(unified(source(result['inputs'].get(name)) or '', source(data) or '', name), end='')
    for problem in result['blocked']:
        print('BLOCKED:', problem)
    print(f"Proposed updates: {len(result['changes'])} files; blocked: {len(result['blocked'])}")


def main(argv=None, *, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default='HEAD', help='Compare against this commit (default HEAD)')
    parser.add_argument('--write', action='store_true', help='Plan once and write the proposals without a separate preview')
    args = parser.parse_args(argv)
    root = Path(root).resolve()
    try:
        base = git(root, 'rev-parse', '--verify', '--end-of-options', args.base + '^{commit}').decode().strip()
        result = plan(root, base)
        if args.write and not result['blocked']:
            apply(root, result)
            print(f"Written: {len(result['changes'])} files")
            for name in sorted(result['changes']):
                print(f'  {name}')
        else:
            show(result)
        return int(bool(result['blocked']))
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(f'Registration: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
