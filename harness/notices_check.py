#!/usr/bin/env python3
"""Check the component headings in THIRD_PARTY_NOTICES.md against the source tree."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tomllib


ROOT = Path(__file__).resolve().parents[1]
NOTICE_FILE = 'THIRD_PARTY_NOTICES.md'
NAME = re.compile(r'[A-Za-z0-9_.-]+')
PNPM_PACKAGE = re.compile(r"^  ['\"]?((?:@[^/\s]+/)?[^@'\":\s]+)@[^\s]+:", re.MULTILINE)
FONT_FILES = {'.otf', '.ttc', '.ttf', '.pfb', '.woff', '.woff2'}
TEX_COPIES = {'tex/paper/econsocart.cls', 'tex/paper/econsocart.cfg', 'tex/paper/ecta-fullname.bst'}
VENDOR_DIRS = {'vendor', 'vendored', 'third_party'}


def names_in(requirements):
    if isinstance(requirements, dict):
        return set(requirements)
    return {NAME.match(requirement.lstrip()).group() for requirement in requirements}


def pixi_names(config):
    features = [config, *config.get('feature', {}).values()]
    for feature in features:
        for section in [feature, *feature.get('target', {}).values()]:
            yield from section.get('dependencies', {})
            yield from section.get('pypi-dependencies', {})


def dependencies(root, files):
    names = set()
    for path in ('pyproject.toml', 'pixi.toml', 'rproject.toml', 'rv.lock'):
        source = root / path
        if not source.is_file():
            continue
        config = tomllib.loads(source.read_text(encoding='utf-8'))
        project = config.get('project', {})
        names.update(names_in(project.get('dependencies', [])))
        for requirements in project.get('optional-dependencies', {}).values():
            names.update(names_in(requirements))
        names.update(pixi_names(config if path == 'pixi.toml' else config.get('tool', {}).get('pixi', {})))
        names.update(package['name'] for package in config.get('packages', []))
    pixi_lock = root / 'pixi.lock'
    if pixi_lock.is_file():
        lock = pixi_lock.read_text(encoding='utf-8')
        for artifact in re.findall(r'^- conda: (\S+)', lock, re.MULTILINE):
            package = artifact.rsplit('/', 1)[-1]
            names.add(package.rsplit('-', 2)[0])
        names.update(re.findall(r'^  name: ([\w.-]+)$', lock, re.MULTILINE))
    for path in files:
        if path.parts[0] != 'services':
            continue
        if path.name == 'package.json':
            package = json.loads((root / path).read_text(encoding='utf-8'))
            for field in ('dependencies', 'devDependencies', 'optionalDependencies', 'peerDependencies'):
                names.update(package.get(field, {}))
        if path.name == 'pnpm-lock.yaml':
            lock = (root / path).read_text(encoding='utf-8')
            packages = lock.partition('\npackages:\n')[2].partition('\nsnapshots:\n')[0]
            names.update(PNPM_PACKAGE.findall(packages))
    return {re.sub(r'[-_.]+', '-', name).lower() for name in names}


def source_files(root):
    data = subprocess.check_output(
        ['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], cwd=root,
    )
    return {Path(os.fsdecode(path)) for path in data.split(b'\0') if path and (root / os.fsdecode(path)).is_file()}


def vendored_components(files):
    components = set()
    for path in files:
        if (
            path.as_posix() in TEX_COPIES
            or path.suffix.lower() in FONT_FILES
            or path.match('skills/econ-writing/references/models/*.pdf')
            or VENDOR_DIRS.intersection(path.parts[:-1])
            or (path.suffix != '.LICENSE' and path.with_suffix('.LICENSE') in files)
        ):
            components.add(path.as_posix())
    return components


def check(root):
    files = source_files(root)
    vendored = vendored_components(files)
    installed = dependencies(root, files)
    notices = set()
    problems = []
    for number, line in enumerate((root / NOTICE_FILE).read_text(encoding='utf-8').splitlines(), 1):
        if not line.startswith('## '):
            continue
        heading = re.fullmatch(r'## `([^`]+)`', line)
        if heading is None:
            problems.append(f'{NOTICE_FILE}:{number}: expected one component in backticks')
            continue
        component = heading[1]
        if component in notices:
            problems.append(f'{NOTICE_FILE}:{number}: duplicate notice for {component}')
        notices.add(component)
        if component not in vendored and re.sub(r'[-_.]+', '-', component).lower() not in installed:
            problems.append(f'{NOTICE_FILE}:{number}: component is absent: {component}')
    problems.extend(f'{NOTICE_FILE}: missing notice for {component}' for component in sorted(vendored - notices))
    if problems:
        print('\n'.join(problems), file=sys.stderr)
        return 1
    print(f'Third-party notices: {len(notices)} components, {len(vendored)} vendored')
    return 0


if __name__ == '__main__':
    sys.exit(check(ROOT))
