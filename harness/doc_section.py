#!/usr/bin/env python3
"""Read one section of an ERS Markdown document in place of the whole file.

  doc_section.py FILE              outline: each heading with its line and the characters of its section
  doc_section.py FILE SECTION ...  print each named section with its subsections
  doc_section.py FILE#ANCHOR       the same for a link anchor (runtime/REPORT.md#表記)
  doc_section.py --contents [--check] [FILE...]
                                   write (or check) the contents list at the top of each long document;
                                   without FILE, every document CONTENTS_GLOBS selects over CONTENTS_MIN characters

SECTION matches a heading by its number ("4" for "## 4. Form"), its full text, or a case-insensitive
prefix of the text; an ambiguous or unknown name prints the outline and exits 2. Paths resolve against
the current directory, then the ERS root.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADING = re.compile(r'^(#{1,6})\s+(.+?)\s*#*\s*$')
FENCE = re.compile(r'^\s*(```|~~~)')


def headings(lines):
    found, fenced = [], False
    for index, line in enumerate(lines):
        if FENCE.match(line):
            fenced = not fenced
        elif not fenced and (match := HEADING.match(line)):
            found.append((index, len(match.group(1)), match.group(2)))
    return found


def span(lines, found, position):
    start, level, _ = found[position]
    end = next((i for i, lv, _ in found[position + 1:] if lv <= level), len(lines))
    return start, end


def slug(text):
    return re.sub(r'[^\w\- ]', '', text.casefold()).strip().replace(' ', '-')


def select(found, name):
    key = name.strip().casefold()
    number = re.fullmatch(r'\d+(?:\.\d+)*', key)
    exact = [i for i, (_, _, text) in enumerate(found)
             if text.casefold() == key or slug(text) == slug(name)
             or number and re.match(re.escape(key) + r'[.\s]', text.casefold() + ' ')]
    if exact:
        return exact
    return [i for i, (_, _, text) in enumerate(found) if text.casefold().startswith(key)]


def outline(path, lines, found):
    total = sum(len(line) for line in lines)
    rows = [f'{path} ({total} chars)']
    for position, (start, level, text) in enumerate(found):
        a, b = span(lines, found, position)
        rows.append(f'{"  " * (level - 1)}{text}  [line {start + 1}, {sum(len(x) for x in lines[a:b])} chars]')
    return '\n'.join(rows)


# A partial read (head, a host that saves long output and shows its first 2 KB) still shows the list of
# sections and the command that prints one. Lists sit at the top of documents past CONTENTS_MIN characters.
CONTENTS_MIN = 12000
CONTENTS_GLOBS = ('runtime/*.md', 'skills/*/references/**/*.md', 'docs/ai/*.md', 'harness/*.md', 'quality/*.md')
CONTENTS_SKIP = ('skills/econ-knowledge/',)  # knowledge chapters have their own search and generated units
BEGIN, END = '<!-- BEGIN GENERATED CONTENTS -->', '<!-- END GENERATED CONTENTS -->'
CONTENTS_BLOCK = re.compile(re.escape(BEGIN) + r'.*?' + re.escape(END) + r'\n*', re.S)


def contents_block(relative, text):
    """The contents list for a document: its second-level headings, with third-level ones under them
    when the document has fewer than eight second-level headings."""
    lines = CONTENTS_BLOCK.sub('', text).splitlines(keepends=True)
    found = headings(lines)
    seconds = [item for item in found if item[1] == 2]
    shallow = len(seconds) < 8
    rows = [f'{"  " if level == 3 else ""}- {title}' for _, level, title in found
            if level == 2 or level == 3 and shallow]
    if len(seconds) < 2 and not shallow or len(rows) < 3:
        return ''
    return (f'{BEGIN}\nContents. Print one section with `python3 harness/doc_section.py {relative} SECTION` '
            '(its number or title).\n\n' + '\n'.join(rows) + f'\n{END}\n\n')


def with_contents(relative, text):
    """TEXT with its contents list placed after the title (or at the top when it has no title)."""
    bare = CONTENTS_BLOCK.sub('', text)
    block = contents_block(relative, bare) if len(bare) > CONTENTS_MIN else ''
    if not block:
        return bare
    first = bare.split('\n', 1)
    if first[0].startswith('# '):
        rest = first[1].lstrip('\n') if len(first) > 1 else ''
        return first[0] + '\n\n' + block + rest
    return block + bare


def contents_targets(names):
    if names:
        return [resolve(name) for name in names]
    paths = sorted({path for pattern in CONTENTS_GLOBS for path in ROOT.glob(pattern)})
    return [path for path in paths if not str(path.relative_to(ROOT)).startswith(CONTENTS_SKIP)]


def contents(names, check):
    stale = []
    for path in contents_targets(names):
        relative = str(path.resolve().relative_to(ROOT)) if path.resolve().is_relative_to(ROOT) else str(path)
        text = path.read_text(encoding='utf-8')
        updated = with_contents(relative, text)
        if updated != text:
            stale.append(relative)
            if not check:
                path.write_text(updated, encoding='utf-8')
    if check and stale:
        print('Contents lists are stale in: ' + ', '.join(stale) +
              '. Run python3 harness/doc_section.py --contents to rewrite them.', file=sys.stderr)
        return 1
    if not check:
        print(f'{len(stale)} contents lists written')
    return 0


def resolve(name):
    for base in (Path.cwd(), ROOT):
        if (base / name).is_file():
            return base / name
    raise FileNotFoundError(f'{name}: no such file here or under {ROOT}')


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0 if argv else 2
    if argv[0] == '--contents':
        check = '--check' in argv[1:]
        return contents([name for name in argv[1:] if name != '--check'], check)
    target, names = argv[0], argv[1:]
    if '#' in target:
        target, anchor = target.split('#', 1)
        names = [anchor, *names]
    try:
        path = resolve(target)
    except FileNotFoundError as error:
        print(f'error: {error}', file=sys.stderr)
        return 2
    lines = path.read_text(encoding='utf-8').splitlines(keepends=True)
    found = headings(lines)
    if not names:
        print(outline(target, lines, found))
        return 0
    out = []
    for name in names:
        chosen = select(found, name)
        if len(chosen) != 1:
            problem = 'matches several headings' if chosen else 'matches no heading'
            print(f'error: section "{name}" {problem}\n{outline(target, lines, found)}', file=sys.stderr)
            return 2
        start, end = span(lines, found, chosen[0])
        out.append(''.join(lines[start:end]).rstrip() + '\n')
    sys.stdout.write('\n'.join(out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
