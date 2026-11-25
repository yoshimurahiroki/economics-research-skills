#!/usr/bin/env python3
"""Inventory regulated prose and tighten the per-file baseline."""
import argparse
import ast
import csv
from collections import Counter
from contextlib import nullcontext
from functools import lru_cache
import io
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import re
import subprocess
import tokenize

import yaml

import slop
import state


ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'quality/regulated_prose_baseline.json'
TEXT = {'.md', '.qmd', '.tex', '.txt'}
VENDORED_DIRS = {'third_party', 'vendor', 'vendored'}
REGISTRY_FIELDS = {'description', 'guidance'}
CODE_AREAS = (
    '.devcontainer', 'harness', 'hooks', 'scripts', 'services', 'skills',
)
CODE_SUFFIXES = {'.py', '.r', '.sh', '.ts', '.tsx', '.js', '.mjs', '.html'}
CODE_STRING = re.compile(r"""'([^'\\]*(?:\\.[^'\\]*)*)'|"([^"\\]*(?:\\.[^"\\]*)*)"|`([^`\\]*(?:\\.[^`\\]*)*)`""")
PYTHON_STRING = re.compile("([rubf]*)(\"\"\"|'''|\"|')(.*)\\2", re.I | re.S)
YAML_FIELDS = {
    'abstract', 'caption', 'default_prompt', 'description', 'fig-cap',
    'short_description', 'subtitle', 'tbl-cap', 'title',
}
FRONTMATTER = re.compile(r'\A\ufeff?---[ \t]*\n(.*?)^(?:---|\.\.\.)[ \t]*$', re.M | re.S)
TEX_PROSE = re.compile(
    r'\\(?:caption|chapter|footnote|frametitle|framesubtitle|paragraph|section|'
    r'subsection|subsubsection|subtitle|title|emph|textbf|textit)\*?[ \t]*(?=\{)'
)


def tracked_paths(*areas):
    files = subprocess.check_output(
        ['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard',
         '--', *areas],
        cwd=ROOT,
    ).decode().split('\0')
    for path in sorted({Path(name) for name in files if name}):
        if not VENDORED_DIRS.intersection(path.parts[:-1]) and (ROOT / path).is_file():
            yield path


def inventory_paths():
    for path in tracked_paths('AGENTS.md', 'runtime', 'skills', 'harness', 'docs', 'registry'):
        if path.parts[0] == 'skills' and path.parts[1] in {'econ-knowledge', 'econ-design', 'econ-data', 'econ-review', 'project-work'}:
            continue
        if path.parts[0] == 'docs':
            continue
        area = path.parts[0]
        direct = len(path.parts) == 2
        suffix = path.suffix.lower()
        template = area == 'skills' and 'templates' in path.parts[2:-1]
        writer = area == 'skills' and path.parts[1] == 'econ-writing'
        if (
            path.as_posix() in {'AGENTS.md', 'docs/ai/project_instructions.txt'}
            or area in {'runtime', 'harness'} and direct and suffix == '.md'
            or area == 'docs' and suffix == '.md'
            or area == 'registry' and direct and suffix == '.json'
            or area == 'skills' and suffix in TEXT
            or template and suffix == '.csv'
            or (template or writer) and suffix in {'.py', '.json', '.yaml', '.yml'}
        ):
            yield path


def json_prose(value, fields=None, location=''):
    if isinstance(value, str) and fields is None:
        yield location, value
    if isinstance(value, dict):
        for key, child in value.items():
            label = key.replace('~', '~0').replace('/', '~1')
            yield from json_prose(child, None if fields and key in fields else fields, f'{location}/{label}')
    if isinstance(value, list):
        for index, child in enumerate(value):
            yield from json_prose(child, fields, f'{location}/{index}')


def yaml_prose(node, active=False, offset=0):
    if isinstance(node, yaml.ScalarNode) and active and node.tag == 'tag:yaml.org,2002:str':
        yield node.start_mark.line + offset + 1, node.value
    if isinstance(node, yaml.MappingNode):
        for key, value in node.value:
            prose_key = isinstance(key, yaml.ScalarNode) and key.value in YAML_FIELDS
            yield from yaml_prose(value, active or prose_key, offset)
    if isinstance(node, yaml.SequenceNode):
        for value in node.value:
            yield from yaml_prose(value, active, offset)


def tex_prose(source):
    # Expose prose arguments while keeping the original offsets and math protections.
    chars = list(source)
    for command in TEX_PROSE.finditer(source):
        end = slop.group_end(source, command.end())
        if end > command.end():
            chars[command.start():command.end() + 1] = ' ' * (command.end() + 1 - command.start())
            chars[end - 1] = ' '
    return ''.join(chars)


def prose_sources(path, source):
    suffix = path.suffix.lower()
    if suffix == '.json':
        fields = REGISTRY_FIELDS if path.parts[0] == 'registry' else None
        yield from json_prose(json.loads(source), fields)
    elif suffix == '.csv':
        reader = csv.reader(io.StringIO(source))
        for row in reader:
            for cell in row:
                yield reader.line_num, cell
    elif suffix in {'.yaml', '.yml'}:
        yield from yaml_prose(yaml.compose(source))
    elif suffix == '.py':
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT:
                yield token.start[0], token.string[1:]
        owners = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, owners) and (doc := ast.get_docstring(node, clean=False)):
                yield node.body[0].lineno, doc
    else:
        if suffix in {'.md', '.qmd'} and (header := FRONTMATTER.match(source)):
            yield from yaml_prose(yaml.compose(header[1]), offset=1)
        yield 1, tex_prose(source) if suffix == '.tex' else source


@lru_cache(maxsize=1)
def lexicon_policy():
    return json.loads((ROOT / 'quality/slop_rules.json').read_text(encoding='utf-8'))


def scan_file(path):
    policy = lexicon_policy()
    cache = {}
    findings = []
    source = (ROOT / path).read_text(encoding='utf-8')
    for location, prose in prose_sources(path, source):
        if prose not in cache:
            matches = []
            for rule, match in slop.prose_matches(prose, policy, 'flag'):
                start, end = slop.match_span(rule, match)
                start_line = prose.rfind('\n', 0, start) + 1
                end_line = prose.find('\n', end)
                context = prose[start_line:end_line if end_line >= 0 else len(prose)]
                matches.append((slop.line_number(prose, start), rule['id'], prose[start:end], context))
            cache[prose] = matches
        for line, rule, match, context in cache[prose]:
            where = location + line - 1 if isinstance(location, int) else location
            findings.append({'at': where, 'rule': rule, 'text': match, 'context': context})
    findings.sort(key=lambda hit: (hit['at'], hit['rule'], hit['text'], hit['context']))
    return path.as_posix(), findings


def inventory():
    paths = list(inventory_paths())
    with ProcessPoolExecutor(max_workers=min(len(paths), os.cpu_count() or 4)) as pool:
        yield from pool.map(scan_file, paths, chunksize=8)


def code_text(path, source):
    if path.suffix == '.py':
        fixtures = {
            line
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.FunctionDef) and node.name in {'check_example', 'self_test'}
            for line in range(node.lineno, node.end_lineno + 1)
        }
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.start[0] in fixtures:
                continue
            kind = tokenize.tok_name[token.type]
            if kind == 'FSTRING_MIDDLE':
                yield token.start[0], token.string
            if kind == 'STRING':
                literal = PYTHON_STRING.fullmatch(token.string)
                if literal:
                    yield token.start[0], literal[3]
        return
    for number, line in enumerate(source.splitlines(), 1):
        if path.suffix == '.html':
            for text in re.findall(r'>([^<>]+)<', line):
                yield number, text
        for match in CODE_STRING.finditer(line):
            yield number, next(part for part in match.groups() if part is not None)


def calque_inventory():
    prose_paths = (
        path for path in inventory_paths()
        if path.suffix in {'.md', '.yaml', '.yml'} or path.parts[0] == 'registry'
        or path.as_posix() == 'docs/ai/project_instructions.txt'
    )
    code_paths = (
        path for path in tracked_paths('Makefile', *CODE_AREAS)
        if (path.suffix.lower() in CODE_SUFFIXES or path.name == 'Makefile')
        and not {'tests', 'node_modules'}.intersection(path.parts[:-1])
        and not path.name.startswith(('test_', 'check_'))
    )
    for extract, paths in ((prose_sources, prose_paths), (code_text, code_paths)):
        for path in paths:
            source = (ROOT / path).read_text(encoding='utf-8')
            if not slop.JA_CHAR.search(source):
                continue
            findings = []
            for where, prose in extract(path, source):
                if slop.JA_CHAR.search(prose):
                    for hit in slop.read_calques(prose, include_lists=True):
                        location = where + hit['line'] - 1 if isinstance(where, int) else where
                        findings.append(f"{path}:{location}: {hit['text']}")
            yield path.as_posix(), findings


def exceeds_ceilings(counts, ceilings):
    return [f'{path}: {count} > {ceilings.get(path, 0)}'
            for path, count in counts.items() if count > ceilings.get(path, 0)]


def compare_deliverables(old, new):
    policy = slop.delivery_policy()
    forms = [rule['id'] for rule in policy['rules']
             if rule['language'] == 'ja' and rule.get('delivery_action') == 'flag']
    comparison = {}
    for label, path in (('old', old), ('new', new)):
        source = Path(path).read_text(encoding='utf-8')
        counts = Counter()
        prerequisites = dict.fromkeys(('必要', '要る', 'その他'), 0)
        for rule, match in slop.prose_matches(source, policy, 'flag'):
            counts[rule['id']] += 1
            if rule['id'] == 'ja-prerequisite-deferral':
                start, end = slop.match_span(rule, match)
                text = source[start:end]
                key = next((form for form in ('必要', '要る') if text.startswith(form)), 'その他')
                prerequisites[key] += 1
        comparison[label] = {'block': sum(counts.values()), 'forms': {rule: counts[rule] for rule in forms},
                             'prerequisites': prerequisites}
    return comparison


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--hits', action='store_true', help='List the rule, expression and location for each flag')
    mode.add_argument('--check', action='store_true', help='Check the saved per-file ceilings')
    mode.add_argument('--check-calques', action='store_true', help='Enforce a ceiling of zero Japanese calques per file')
    mode.add_argument('--update', action='store_true', help='Record current counts, subject to saved ceilings')
    mode.add_argument('--compare-deliverables', nargs=2, type=Path, metavar=('OLD', 'NEW'))
    args = parser.parse_args()

    if args.compare_deliverables:
        print(json.dumps(compare_deliverables(*args.compare_deliverables), ensure_ascii=False))
        return 0

    if args.check_calques:
        calques = dict(calque_inventory())
        increases = exceeds_ceilings({path: len(hits) for path, hits in calques.items()}, {})
        if increases:
            matches = [hit for hits in calques.values() for hit in hits]
            parser.exit(1, 'Japanese calques increased:\n' + '\n'.join(increases + matches) + '\n')
        print(f'Japanese calques: 0 flags across {len(calques)} files with Japanese text (ceiling: 0)')
        return 0

    findings = dict(inventory())
    counts = {path: len(hits) for path, hits in findings.items()}
    if not (args.check or args.update):
        print(json.dumps(findings if args.hits else counts, ensure_ascii=False, indent=2))
        return 0

    lock = state.locked(ROOT / '.cache/regulated-prose/baseline.json') if args.update else nullcontext()
    with lock:
        if args.check or BASELINE.exists():
            saved = json.loads(BASELINE.read_text(encoding='utf-8'))
            increases = exceeds_ceilings(counts, saved['counts'])
            if increases:
                parser.exit(1, 'Regulated prose increased:\n' + '\n'.join(increases) + '\n')
        if args.update:
            baseline = {'counts': {path: count for path, count in counts.items() if count}}
            state.save(BASELINE, baseline)
    print(f'Regulated prose: {sum(counts.values())} flags across {len(counts)} files')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
