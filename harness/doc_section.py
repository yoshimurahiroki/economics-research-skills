#!/usr/bin/env python3
"""Read one section of an ERS Markdown document in place of the whole file.

  doc_section.py FILE              outline: each heading with its line and the characters of its section
  doc_section.py FILE SECTION ...  print each named section with its subsections
  doc_section.py FILE#ANCHOR       the same for a link anchor (runtime/REPORT.md#表記)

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
