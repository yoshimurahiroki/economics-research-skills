#!/usr/bin/env python3
"""Check a Markdown manuscript's citations and exhibit references before conversion.

Usage: manuscript_check.py DRAFT.md|DIR [...] --bib FILE [--exhibits DIR ...]

Reports, as JSON on standard output:
  missing_keys           author-year citations (Name (2020), Name et al. (2020), Name and Name (2020),
                         (Name 2020), (Name, 2020; Name 2021a)) and Pandoc keys ([@key]) with no matching BibTeX entry
  unresolved_citations   author-year citations that fit several BibTeX entries (same author and year,
                         no matching a/b suffix)
  unused_keys            BibTeX entries the manuscript never cites
  referenced_exhibits    Table/Figure/表/図 labels the text refers to
  missing_exhibits       referenced labels with no file in --exhibits (stem table-4, fig_A1, figure3, T4, F1 ...)
  unreferenced_exhibits  exhibit files the text never refers to
The exit code is 1 when any missing, unresolved or unreferenced item is found, else 0; 2 when the BibTeX file
has an entry that cannot be parsed (the message names its line).
The same checks closed the Ruan paper build (work/ruan/paper/latex-v20/build.py, 2026-12-04)."""
import argparse
import json
import re
import sys
from pathlib import Path

PANDOC_KEY = re.compile(r'(?<![\w.])@([A-Za-z][\w:.#$%&+?<>~/-]*)')
YEAR = r'((?:19|20)\d{2})([a-r])?(?!\w)'
EXHIBIT = re.compile(r'\b(Table|Figure|Fig\.)\s+([A-Z]?\d+[a-z]?)|([表図])\s*([A-Z]?\d+)')
NAME = r"[A-Z][\w’'-]+(?: et al\.| (?:and|&) [A-Z][\w’'-]+)?"
Y1 = r'(?:19|20)\d{2}[a-r]?(?!\w)'
YEARS = rf'{Y1}(?:\s*,\s*(?:{Y1}|[a-r](?=\s*[,;)]|\s*$)))*'
NARRATIVE = re.compile(rf'(?<![\w’\'])(?P<name>{NAME}) \((?P<years>{YEARS})(?=[,)])')
SEGMENT = re.compile(rf'(?:(?:see(?: also)?|e\.g\.|cf\.|also),?\s+)?(?P<name>{NAME}),?\s+(?P<years>{YEARS})')
PARENS = re.compile(r'\(([^()]*)\)')
ADVERBS = {'However', 'Moreover', 'Thus', 'Indeed', 'Similarly', 'Also', 'Instead', 'Finally', 'First', 'Second', 'Third',
           'Overall', 'Notably', 'Importantly', 'Recently', 'Specifically', 'Therefore', 'Hence', 'Furthermore', 'Likewise',
           'Conversely', 'Meanwhile', 'Still', 'Yet', 'Here', 'Then', 'Next', 'Later', 'Earlier', 'Relatedly', 'Separately'}
STEM = re.compile(r'^(?:t(?:ab(?:le)?)?|f(?:ig(?:ure)?)?)[-_ ]?([A-Z]?\d+[a-z]?)$', re.I)


ACCENT = re.compile(r"\{?\\([`'^\"~=.uvHc])\s*\{?([A-Za-z])\}?\}?")
MARKS = {"`": '\u0300', "'": '\u0301', '^': '\u0302', '"': '\u0308', '~': '\u0303', '=': '\u0304', '.': '\u0307',
         'u': '\u0306', 'v': '\u030c', 'H': '\u030b', 'c': '\u0327'}


def plain(text):
    """Unicode surname from BibTeX: LaTeX accents resolved, braces dropped, one apostrophe form."""
    import unicodedata
    text = ACCENT.sub(lambda m: unicodedata.normalize('NFC', m[2] + MARKS[m[1]]), text)
    return unicodedata.normalize('NFC', text.replace('{', '').replace('}', '').replace('’', "'"))


class BibError(ValueError):
    pass


def bib_value(text, i, macros, line):
    """One field value at text[i]: braced, quoted, bare (number or macro), joined by '#'. Returns (value, next index)."""
    parts = []
    while True:
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text):
            raise BibError(f'line {line(i)}: value runs to end of file')
        c = text[i]
        if c in '{"':
            depth, j, end = 0, i, None
            while j < len(text):
                ch = text[j]
                if ch == '\\':
                    j += 2
                    continue
                if ch == '{':
                    depth += 1
                elif ch == '}':
                    depth -= 1
                    if c == '{' and depth == 0:
                        end = j
                        break
                    if depth < 0:
                        break
                elif ch == '"' and c == '"' and depth == 0 and j > i:
                    end = j
                    break
                j += 1
            if end is None:
                raise BibError(f'line {line(i)}: unterminated {c} value')
            j = end
            parts.append(text[i + 1:j])
            i = j + 1
        else:
            m = re.compile(r'[^\s,#{}()"=]+').match(text, i)
            if not m:
                raise BibError(f'line {line(i)}: cannot read a field value')
            parts.append(macros.get(m[0].lower(), m[0]))
            i = m.end()
        while i < len(text) and text[i].isspace():
            i += 1
        if i < len(text) and text[i] == '#':
            i += 1
            continue
        return ''.join(parts), i


def parse_bib(text):
    """Entries as {key: {'author': str, 'year': str, ...}} from BibTeX text; raises BibError with the line number."""
    starts = [0] + [m.end() for m in re.finditer('\n', text)]

    def line(pos):
        return sum(1 for s in starts if s <= pos)

    entries, macros, i = {}, {}, 0
    while True:
        i = text.find('@', i)
        if i < 0:
            return entries
        head = re.compile(r'@\s*([A-Za-z]+)\s*([{(])').match(text, i)
        if not head:
            raise BibError(f'line {line(i)}: "@" without an entry type and opening brace')
        kind, close = head[1].lower(), '}' if head[2] == '{' else ')'
        i = head.end()
        if kind == 'comment':
            depth = 1
            while i < len(text) and depth:
                depth += (text[i] == head[2]) - (text[i] == close)
                i += 1
            continue
        if kind == 'preamble':
            _, i = bib_value(text, i, macros, line)
            while i < len(text) and text[i].isspace():
                i += 1
            if text[i:i + 1] != close:
                raise BibError(f'line {line(i)}: @preamble is not closed')
            i += 1
            continue
        if kind == 'string':
            m = re.compile(r'\s*([^\s=]+)\s*=').match(text, i)
            if not m:
                raise BibError(f'line {line(i)}: @string without name = value')
            value, i = bib_value(text, m.end(), macros, line)
            macros[m[1].lower()] = value
            while i < len(text) and text[i].isspace():
                i += 1
            if text[i:i + 1] != close:
                raise BibError(f'line {line(i)}: @string is not closed')
            i += 1
            continue
        first = line(head.start())
        m = re.compile(r'\s*([^\s,{}()="]+)\s*,').match(text, i)
        if not m:
            raise BibError(f'line {first}: @{kind} entry has no citation key followed by a comma')
        key, i, fields = m[1], m.end(), {}
        while True:
            while i < len(text) and (text[i].isspace() or text[i] == ','):
                i += 1
            if i >= len(text):
                raise BibError(f'line {first}: entry {key} is not closed')
            if text[i] == close:
                i += 1
                break
            m = re.compile(r'([\w:.+-]+)\s*=').match(text, i)
            if not m:
                raise BibError(f'line {line(i)}: entry {key} has a field without name = value')
            value, i = bib_value(text, m.end(), macros, line)
            fields.setdefault(m[1].lower(), value)
        if key in entries:
            raise BibError(f'line {first}: duplicate key {key}')
        entries[key] = fields


def split_depth0(text, sep):
    """Split text at the regex sep outside braces."""
    parts, depth, last = [], 0, 0
    for m in re.finditer(r'[{}]|' + sep, text):
        if m[0] == '{':
            depth += 1
        elif m[0] == '}':
            depth -= 1
        elif depth == 0:
            parts.append(text[last:m.start()])
            last = m.end()
    return parts + [text[last:]]


def surname(author):
    if ',' in author:
        return plain(split_depth0(author, ',')[0].strip())
    words = [w for w in split_depth0(author.strip(), r'\s+') if w]
    return plain(words[-1]) if words else ''


def read_bib(path):
    """{key: {'authors': [surnames], 'year': 'YYYY', 'suffix': 'a'|''}}; an unparseable entry raises BibError."""
    try:
        parsed = parse_bib(Path(path).read_text(encoding='utf-8'))
    except BibError as error:
        raise BibError(f'{path}: {error}') from None
    entries = {}
    for key, fields in parsed.items():
        authors = [surname(a) for a in split_depth0(re.sub(r'\s+', ' ', fields.get('author', '')), r'\s+and\s+') if a.strip()]
        year = plain(fields.get('year', '')).strip()
        tail = re.search(r'(?:19|20)\d{2}([a-r])$', year) or re.search(r'(?:19|20)\d{2}([a-r])$', key)
        entries[key] = {'authors': authors, 'year': re.sub(r'\D', '', year)[:4], 'suffix': tail[1] if tail else ''}
    return entries


def surfaces(authors):
    if not authors:
        return set()
    forms = {authors[0] + ' et al.'} if len(authors) >= 3 else set()
    if len(authors) == 1:
        forms.add(authors[0])
    elif len(authors) == 2:
        forms |= {f'{authors[0]} and {authors[1]}', f'{authors[0]} & {authors[1]}'}
    else:
        forms.add(', '.join(authors[:-1]) + ' and ' + authors[-1])
    return forms


def documents(paths):
    for item in paths:
        item = Path(item)
        for path in (sorted(item.rglob('*.md')) if item.is_dir() else [item]):
            yield path, path.read_text(encoding='utf-8')


def norm(name):
    return re.sub(r'\s+', ' ', plain(name).replace(' & ', ' and ').replace(', and ', ' and ')).strip()


def year_list(text):
    """[(YYYY, suffix)] from '2020a, b, 2021'; a lone letter takes the preceding year."""
    out = []
    for token in re.findall(r'(?:19|20)\d{2}[a-r]?|\b[a-r]\b', text):
        if token[0].isdigit():
            out.append((token[:4], token[4:]))
        elif out:
            out.append((out[-1][0], token))
    return out


def cited(body):
    """(start, name, [(year, suffix)]) for each author-year citation in the standard forms."""
    for match in NARRATIVE.finditer(body):
        yield match.start(), match['name'], year_list(match['years'])
    for group in PARENS.finditer(body):
        offset = group.start(1)
        for part in re.finditer(r'[^;]+', group[1]):
            match = SEGMENT.match(part[0].lstrip())
            if match:
                yield offset + part.start(), match['name'], year_list(match['years'])


def check(paths, bib, exhibits=None):
    entries = read_bib(bib)
    by_surface = {}
    for key, entry in entries.items():
        for form in surfaces(entry['authors']):
            by_surface.setdefault((norm(form), entry['year']), set()).add(key)
    names = sorted({form for form, _ in by_surface}, key=len, reverse=True)
    author_year = (re.compile(r'(?<![\w’\'])(' + '|'.join(map(re.escape, names)) + r'),?\s+\(?' + YEAR)
                   if names else None)

    def resolve(name, year, suffix):
        """('ok', keys) | ('missing', label) | ('ambiguous', keys) for one cited author-year."""
        keys = by_surface.get((norm(name), year), set())
        if not keys:
            return 'missing', f'{name} {year}{suffix}'
        fit = {key for key in keys if entries[key]['suffix'] == suffix} if suffix else keys
        if not fit and len(keys) == 1 and not entries[next(iter(keys))]['suffix']:
            fit = keys
        if not fit:
            return 'missing', f'{name} {year}{suffix}'
        return ('ok' if len(fit) == 1 else 'ambiguous'), fit

    used, missing, unresolved, labels = set(), set(), set(), {}
    for path, text in documents(paths):
        body = plain(re.sub(r'```.*?```|`[^`\n]*`', ' ', text, flags=re.S))
        for key in PANDOC_KEY.findall(body):
            key = key.rstrip('.,;:')
            (used.add(key) if key in entries else missing.add('@' + key))

        def record(name, year, suffix):
            status, found = resolve(name, year, suffix)
            if status == 'ok':
                used.update(found)
            elif status == 'ambiguous':
                used.update(found)
                unresolved.add(f'{name} {year}{suffix} fits {", ".join(sorted(found))}')
            return status, found

        # Name (2020), Name et al. (2020), Name and Name (2020), (Name 2020; Name, 2021a), (see Name 2020)
        for start, name, years in cited(body):
            # last names of a longer author list ("A, B and C (2020)"), not of a sentence opener ("However, C (2020)")
            before = re.search(r'([A-Z][\w’\'-]*), $', body[:start])
            tail = body[max(0, start - 2):start] == '、' or bool(before and before[1] not in ADVERBS)
            for year, suffix in years:
                status, found = resolve(name, year, suffix)
                if status == 'missing' and tail:
                    continue
                record(name, year, suffix)
                if status == 'missing':
                    missing.add(found)
        # Registered author names with a bare year ("Smith 2020"): a use, never a missing citation
        if author_year:
            for match in author_year.finditer(body):
                year, suffix = match[2], match[3] or ''
                if (norm(match[1]), year) in by_surface and resolve(match[1], year, suffix)[0] != 'missing':
                    record(match[1], year, suffix)
        for match in EXHIBIT.finditer(body):
            kind = {'Table': 'table', 'Figure': 'figure', 'Fig.': 'figure', '表': 'table', '図': 'figure'}[match[1] or match[3]]
            labels.setdefault(f'{kind}-{match[2] or match[4]}', str(path))
    report = {'missing_keys': sorted(missing), 'unresolved_citations': sorted(unresolved),
              'unused_keys': sorted(set(entries) - used), 'referenced_exhibits': sorted(labels)}
    if exhibits:
        files = {}
        for item in (entry for directory in exhibits for entry in Path(directory).iterdir()):
            if not item.is_file():
                continue
            stem = STEM.match(item.stem)
            if stem:
                kind = 'table' if item.stem.lower().startswith('t') else 'figure'
                files.setdefault(f'{kind}-{stem[1]}', item.name)
        report['missing_exhibits'] = {label: labels[label] for label in sorted(labels) if label not in files}
        report['unreferenced_exhibits'] = sorted(name for label, name in files.items() if label not in labels)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('drafts', nargs='+')
    parser.add_argument('--bib', required=True)
    parser.add_argument('--exhibits', action='append', help='Exhibit directory; repeat for several')
    args = parser.parse_args(argv)
    try:
        report = check(args.drafts, args.bib, args.exhibits)
    except BibError as error:
        print(f'BibTeX parse error: {error}', file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return int(bool(report['missing_keys'] or report['unresolved_citations'] or report.get('missing_exhibits')
                    or report.get('unreferenced_exhibits')))


if __name__ == '__main__':
    sys.exit(main())
