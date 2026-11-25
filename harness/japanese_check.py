#!/usr/bin/env python3
"""Flag Japanese text in tracked files outside the documented exceptions."""

from fnmatch import fnmatchcase
from hashlib import sha256
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tokenize


ROOT = Path(__file__).resolve().parents[1]
ALLOWLIST = ROOT / 'quality/japanese_paths.txt'
JAPANESE = re.compile(
    r'[\u3040-\u30ff\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff'
    r'\uf900-\ufaff\uff66-\uff9f\U0001aff0-\U0001b16f'
    r'\U00020000-\U0002fa1f\U00030000-\U000323af]'
)
QUOTED = re.compile(r'''"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`[^`\n]*`''')
INLINE_CODE = re.compile(r'`[^`\n]+`')
PYTHON_LITERALS = {tokenize.STRING, getattr(tokenize, 'FSTRING_MIDDLE', None)}


def literal_ranges(name, source):
    if not name.endswith('.py'):
        pattern = INLINE_CODE if name.endswith(('.md', '.txt')) else QUOTED
        return [match.span() for match in pattern.finditer(source)]

    offsets = [0, *(match.end() for match in re.finditer('\n', source))]
    spans = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type in PYTHON_LITERALS:
                start_line, start_column = token.start
                end_line, end_column = token.end
                spans.append((offsets[start_line - 1] + start_column,
                              offsets[end_line - 1] + end_column))
    except (tokenize.TokenError, IndentationError):
        return []
    return spans


def literal_review(name, source):
    spans = literal_ranges(name, source)
    matches = [match for start, end in spans
               for match in JAPANESE.finditer(source, start, end)]
    digest = sha256(''.join(match[0] for match in matches).encode()).hexdigest()
    return digest, spans


def first_unapproved(name, source, expected):
    if expected:
        digest, spans = literal_review(name, source)
        if digest == expected:
            offset = 0
            for start, end in spans:
                if match := JAPANESE.search(source, offset, start):
                    return match
                offset = end
            return JAPANESE.search(source, offset)
    return JAPANESE.search(source)


def refresh(names):
    """Record the current literal digest of each named file that already has a reviewed entry."""
    lines = ALLOWLIST.read_text(encoding='utf-8').splitlines()
    updated = []
    for index, raw in enumerate(lines):
        name, separator, _ = raw.strip().partition('\t')
        if separator and name in names:
            digest, _ = literal_review(name, (ROOT / name).read_text(encoding='utf-8'))
            lines[index] = f'{name}\t{digest}'
            updated.append(name)
    ALLOWLIST.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'Japanese literal digests refreshed: {len(updated)} of {len(names)} files')
    return int(len(updated) != len(names))


def main():
    if len(sys.argv) > 2 and sys.argv[1] == '--refresh':
        return refresh(set(sys.argv[2:]))
    patterns, reviewed = [], {}
    for raw in ALLOWLIST.read_text(encoding='utf-8').splitlines():
        if (line := raw.strip()) and not line.startswith('#'):
            name, separator, digest = line.partition('\t')
            if separator:
                reviewed[name] = digest
            else:
                patterns.append(name)
    tracked = subprocess.check_output(
        ['git', 'ls-files', '-z', '--deduplicate'], cwd=ROOT
    ).split(b'\0')
    flagged = 0
    for entry in filter(None, tracked):
        name = os.fsdecode(entry)
        path = ROOT / name
        if any(fnmatchcase(name, pattern) for pattern in patterns) or not path.is_file():
            continue
        try:
            source = path.read_text(encoding='utf-8')
        except (FileNotFoundError, UnicodeDecodeError):
            continue
        if '\0' not in source and (match := first_unapproved(name, source, reviewed.get(name))):
            line = source.count('\n', 0, match.start()) + 1
            print(f'{name}:{line}')
            flagged += 1
    print(f'Japanese text: {flagged} files flagged')
    return int(flagged > 0)


if __name__ == '__main__':
    raise SystemExit(main())
