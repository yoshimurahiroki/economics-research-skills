#!/usr/bin/env python3
"""Check requirement coverage and inventory paths outside the static entry graph."""
import argparse
import ast
from fnmatch import fnmatchcase
import json
import os
from pathlib import Path
import posixpath
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
HOOK_DIRS = {'.codex', '.claude', '.codex-plugin'}
PATH_TOKEN = re.compile(r'(?<![\w./:@~-])(?:\.{1,2}/)*[\w.-]+(?:/[\w.-]+)*(?![\w./-])')
ROOT_VARIABLES = re.compile(r'(?:\$\(CURDIR\)|\$\{?(?:CLAUDE_PROJECT_DIR|PLUGIN_ROOT|ROOT)\}?)/')


def tracked():
    raw = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT)
    return set(os.fsdecode(raw).split('\0')) - {''}


def check(files):
    requirements = json.loads((ROOT / 'quality/requirements.json').read_text(encoding='utf-8'))
    trace = json.loads((ROOT / 'quality/trace.json').read_text(encoding='utf-8'))
    patterns = trace['patterns']
    required = {row['id'] for row in requirements if row.get('files', True)}
    known = {row['id'] for row in requirements}
    mentioned = {rid for pattern in patterns for rid in pattern['ids']}
    mapped = {path for path in files if any(fnmatchcase(path, row['glob']) for row in patterns)}
    unmapped = set(trace['unmapped'])
    problems = [
        ('Pattern has no requirement IDs', {row['glob'] for row in patterns if not row['ids']}),
        ('Tracked path has no classification', files - mapped - unmapped),
        ('Unmapped path is untracked', unmapped - files),
        ('Unmapped path matches a pattern', unmapped & mapped),
        ('Unknown requirement', mentioned - known),
        ('Requirement has no pattern', required - mentioned),
    ]
    for message, values in problems:
        for value in sorted(values):
            print(f'{message}: {value}', file=sys.stderr)
    if any(values for _, values in problems):
        return 1
    print(f'Requirements trace: {len(files)} tracked files, {len(mapped)} mapped, '
          f'{len(unmapped)} unmapped, {len(known)} requirements')
    return 0


def import_paths(tree, parent, files):
    for node in ast.walk(tree):
        bases = (parent, Path(), Path('harness'), Path('scripts'), Path('hooks'))
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ''
            names = [module, *[f'{module}.{alias.name}'.lstrip('.') for alias in node.names]]
            if node.level:
                if node.level > len(parent.parts) + 1:
                    continue
                bases = (parent.parents[node.level - 2],) if node.level > 1 else (parent,)
        else:
            continue
        for name in names:
            parts = name.split('.') if name else []
            for base in bases:
                module = base.joinpath(*parts)
                candidates = [(module / '__init__.py').as_posix()]
                if parts:
                    candidates.append(module.as_posix() + '.py')
                for path in files.intersection(candidates):
                    yield path
                    for package in module.parents:
                        init = (package / '__init__.py').as_posix()
                        if init in files:
                            yield init


def references(path, files, directories, rewrite_markdown, inline_code_mask):
    source = (ROOT / path).read_text(encoding='utf-8')
    parent = Path(path).parent
    bases = [parent.as_posix(), '.']
    suffix = Path(path).suffix

    def resolve(token, locations):
        for base in locations:
            target = posixpath.normpath(posixpath.join(base, token))
            if target in files:
                yield target

    if suffix in {'.md', '.qmd', '.mdc'}:
        links = []
        rewrite_markdown(source, lambda link: links.append(link) or link)
        for link in links:
            url = urlsplit(link)
            if url.path and not (url.scheme or url.netloc):
                token = unquote(url.path)
                if token.startswith(str(ROOT) + '/'):
                    token = token.removeprefix(str(ROOT) + '/')
                    locations = ['.']
                else:
                    locations = [parent.as_posix()]
                yield from resolve(token, locations)
                yield from resolve(posixpath.join(token, 'README.md'), locations)
        mask = inline_code_mask(source)
        source = ''.join(char if marked else ' ' for char, marked in zip(source, mask))
    elif suffix == '.py':
        tree = ast.parse(source, filename=path)
        yield from import_paths(tree, parent, files)
        # Static literals also cover local files opened by path and dynamic Python loaders.
        source = '\n'.join(node.value for node in ast.walk(tree)
                           if isinstance(node, ast.Constant) and isinstance(node.value, str))
        bases += [directory.as_posix() for directory in parent.parents]
    tokens = PATH_TOKEN.findall(ROOT_VARIABLES.sub('', source))
    # Resolve split literals such as a template directory and its filenames.
    for token in tokens:
        for base in tuple(bases[:2]):
            candidate = posixpath.normpath(posixpath.join(base, token))
            if candidate in directories and candidate not in bases:
                bases.append(candidate)
    for token in tokens:
        yield from resolve(token, bases)


def reach(files):
    sys.path.insert(0, str(ROOT / 'scripts'))
    from export_project import rewrite_markdown
    from route_registry import inline_code_mask, load_routes

    routes = load_routes(ROOT)
    pending = {'Makefile', 'AGENTS.md', 'CLAUDE.md', 'CODEX.md', 'hooks/hooks.json',
               *routes['registry_source_paths']}
    pending.update(path for path in files if path.partition('/')[0] in HOOK_DIRS)
    pending.update(resource['source_path'] for resource in routes['resources'].values())
    directories = {parent.as_posix() for path in files for parent in Path(path).parents}
    seen = set()
    while pending:
        path = pending.pop()
        if path in seen or path not in files:
            continue
        seen.add(path)
        suffix = Path(path).suffix
        # Read executable paths and Markdown links, plus the configuration and
        # knowledge catalog that declare resources for their respective loaders.
        if (suffix in {'.py', '.md', '.qmd', '.mdc', '.sh', '.mk'} or path == 'Makefile'
                or path.partition('/')[0] in HOOK_DIRS or path == 'hooks/hooks.json'
                or path.startswith('skills/econ-knowledge/') and suffix == '.json'):
            pending.update(references(path, files, directories, rewrite_markdown, inline_code_mask))
    for path in sorted(files - seen):
        print(path)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('check', 'reach'))
    args = parser.parse_args()
    return {'check': check, 'reach': reach}[args.command](tracked())


if __name__ == '__main__':
    sys.exit(main())
