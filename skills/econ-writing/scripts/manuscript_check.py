#!/usr/bin/env python3
"""Check a Markdown manuscript's citations and exhibit references before conversion.

Usage: manuscript_check.py DRAFT.md|DIR [...] --bib FILE [--exhibits DIR ...]
       manuscript_check.py submission MANIFEST.json

The submission manifest names journal, version, authors (name, affiliation),
acknowledgments (identity-bearing phrases), files (role, path, optional label
and sha256), and limits (max_words, max_figures, max_tables, formats by role).
Paths are relative to the manifest directory. The submission check prints
the file hashes, manuscript word count and findings; exit 1 means repair and
rerun. Use one .tex source for manuscript and anonymous, a BibTeX file for
bib, a JSON object for metadata and a text file for cover_letter. The latter
two carry title, authors, word_count and version (cover letter lines:
Title:, Authors: separated by semicolons, Word count:, Version:).
Give each figure, table and appendix its LaTeX label and file; use literal
paths from the manifest directory in LaTeX, with optional omitted extensions.
The remaining roles are result (saved result file) and replication (code or
data). The readme file lists SHA-256 checksums for each figure, table and
result, one sha256sum-style line per manifest-relative path.
Word count covers the main source body including headings, abstract and
captions, excluding title, author fields, acknowledgment environments,
inline/display math, citation/reference keys and external inputs.
Limits are nonnegative integers and formats lists lowercase extensions
without dots for each role present.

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
has an entry that cannot be parsed (the message names its line)."""
import argparse
import hashlib
import shlex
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
            if depth:
                raise BibError(f'line {line(head.start())}: @comment is not closed')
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


# Submission manifests bind source labels and saved exhibits to the same files.
SUBMISSION_SINGLE = {'manuscript', 'anonymous', 'bib', 'metadata', 'cover_letter', 'readme'}
SUBMISSION_ROLES = SUBMISSION_SINGLE | {'figure', 'table', 'appendix', 'result', 'replication'}
EXHIBIT_ROLES = {'figure', 'table', 'appendix'}
SHA256 = re.compile(r'[a-f0-9]{64}')
TEX_COMMAND = re.compile(r'\\([a-zA-Z]+)\*?')
CITE_COMMAND = re.compile(r'(?:cite[a-zA-Z]*|[a-zA-Z]*cites?)$', re.I)
REF_COMMAND = re.compile(r'(?:ref|pageref|eqref|autoref|Autoref|nameref|[cC]ref|[cC]pageref|subref|hyperref|[cC]refrange|[cC]pagerefrange)$')


def tex_source(text):
    return re.sub(r'(?<!\\)%[^\n]*', '', text)


def tex_calls(text):
    """Yield literal command, optional arguments and one balanced mandatory argument."""
    for match in TEX_COMMAND.finditer(text):
        pos, opts = match.end(), []
        while pos < len(text) and text[pos].isspace():
            pos += 1
        while text[pos:pos+1] == '[':
            end = text.find(']', pos + 1)
            if end < 0:
                raise ValueError(f'unclosed option for {match[0]}')
            opts.append(text[pos + 1:end])
            pos = end + 1
            while pos < len(text) and text[pos].isspace():
                pos += 1
        if text[pos:pos+1] != '{':
            yield match[1], opts, None, match.start(), pos
            continue
        depth, end = 1, pos + 1
        while end < len(text) and depth:
            if text[end] == '\\' and text[end+1:end+2] in ('{', '}'):
                end += 2
                continue
            depth += (text[end] == '{') - (text[end] == '}')
            end += 1
        if depth:
            raise ValueError(f'unclosed argument for {match[0]}')
        arg = text[pos+1:end-1]
        if CITE_COMMAND.fullmatch(match[1]) and match[1].lower().endswith('cites'):
            while extra := re.match(r'\s*(?:\[[^\]]*\]\s*)*\{([^{}]*)\}', text[end:]):
                arg += ',' + extra[1]
                end += extra.end()
        yield match[1], opts, arg, match.start(), end


def submission_words(text):
    """Count source words in the document body, including abstract and captions."""
    text = re.split(r'\\begin\s*\{document\}', text, maxsplit=1)[-1]
    text = re.split(r'\\end\s*\{document\}', text, maxsplit=1)[0]
    text = re.sub(r'\\begin\{(?:acknowledgments?|acknowledgements?)\}.*?'
                  r'\\end\{(?:acknowledgments?|acknowledgements?)\}', '', text, flags=re.S | re.I)
    text = re.sub(r'\$\$.*?\$\$|(?<!\\)\$[^$]*?(?<!\\)\$|\\\[.*?\\\]|\\\(.*?\\\)', ' ', text, flags=re.S)
    text = re.sub(r'\\begin\{(equation|align|gather|multline|eqnarray|displaymath|math)\*?\}.*?'
                  r'\\end\{\1\*?\}', ' ', text, flags=re.S)
    text = re.sub(r'(\\begin\{[^{}]+\})\s*\[[^\]]*\]', r'\1', text)
    skip = {'title', 'author', 'affiliation', 'thanks', 'label', 'includegraphics', 'input', 'include',
            'bibliography', 'bibliographystyle', 'addbibresource', 'begin', 'end', 'url'}
    spans = [(start, end) for cmd, _, arg, start, end in tex_calls(text)
             if arg is not None and (cmd in skip or CITE_COMMAND.fullmatch(cmd) or REF_COMMAND.fullmatch(cmd))]
    for start, end in reversed(spans):
        text = text[:start] + ' ' * (end-start) + text[end:]
    text = re.sub(r'\\[A-Za-z]+\*?', ' ', text)
    return len(re.findall(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*|\d+(?:[.,]\d+)*", plain(text), re.UNICODE))


def submission_check(manifest_path):
    manifest_path = Path(manifest_path)
    findings, inventory = [], []
    command = 'python3 skills/econ-writing/scripts/manuscript_check.py submission ' + shlex.quote(str(manifest_path))

    def fail(check_id, path, field, message):
        findings.append({'check': check_id, 'file': str(path), 'field': field,
                         'message': message, 'next_command': command})

    def need(condition, field, message):
        if not condition:
            raise ValueError(f'{field}: {message}')

    def strings(value):
        return isinstance(value, list) and all(isinstance(x, str) and x.strip() for x in value)

    report = {'manifest': str(manifest_path), 'files': inventory, 'findings': findings}
    try:
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        need(isinstance(manifest, dict), 'manifest', 'supply a JSON object')
        for key in ('journal', 'version'):
            need(isinstance(manifest.get(key), str) and manifest[key].strip(), key, 'supply a nonempty string')
            report[key] = manifest[key]
        authors = manifest.get('authors')
        need(isinstance(authors, list) and authors and all(
            isinstance(a, dict) and all(isinstance(a.get(k), str) and a[k].strip()
                                        for k in ('name', 'affiliation')) for a in authors),
             'authors', 'supply author names and affiliations')
        names = [a['name'] for a in authors]
        acknowledgments = manifest.get('acknowledgments')
        need(strings(acknowledgments), 'acknowledgments', 'supply identity-bearing phrases (an empty array is allowed)')
        limits = manifest.get('limits')
        need(isinstance(limits, dict), 'limits', 'supply journal limits')
        for key in ('max_words', 'max_figures', 'max_tables'):
            need(type(limits.get(key)) is int and limits[key] >= 0, 'limits.' + key, 'supply a nonnegative integer')
        formats = limits.get('formats')
        need(isinstance(formats, dict) and all(role in SUBMISSION_ROLES and strings(exts) and exts
             for role, exts in formats.items()), 'limits.formats', 'supply allowed extensions by role')
        rows = manifest.get('files')
        need(isinstance(rows, list) and rows, 'files', 'supply the file inventory')
        paths, roles, labels = {}, {}, {}
        for i, row in enumerate(rows):
            field = f'files[{i}]'
            need(isinstance(row, dict) and isinstance(row.get('role'), str) and row['role'] in SUBMISSION_ROLES,
                 field + '.role', 'supply a registered file role')
            role, name = row['role'], row.get('path')
            need(isinstance(name, str) and name and not Path(name).is_absolute()
                 and '..' not in Path(name).parts and name == Path(name).as_posix() and name != '.',
                 field + '.path', 'supply a relative file path')
            need(name not in paths, field + '.path', 'give each file a unique path')
            if 'sha256' in row:
                need(isinstance(row['sha256'], str) and bool(SHA256.fullmatch(row['sha256'])),
                     field + '.sha256', 'supply a SHA-256 digest')
            if role in EXHIBIT_ROLES:
                label = row.get('label')
                need(isinstance(label, str) and label.strip() and label not in labels, field + '.label',
                     'supply a unique LaTeX exhibit label')
                labels[label] = name
            paths[name] = row
            roles.setdefault(role, []).append(name)
        for role in sorted(SUBMISSION_SINGLE):
            need(len(roles.get(role, [])) == 1, 'files.' + role, 'supply exactly one file')
        for role in roles:
            need(role in formats, 'limits.formats.' + role, 'supply the permitted extensions')
    except (ValueError, TypeError, OSError) as error:
        field, _, message = str(error).partition(': ')
        fail('a', manifest_path, field if message else 'manifest', message or field)
        return report

    root = manifest_path.resolve().parent
    hashes, texts = {}, {}
    for name, row in paths.items():
        role = row['role']
        path = root / name
        if path.suffix.lower().lstrip('.') not in formats[role]:
            fail('g', name, 'format', f'Use one of {formats[role]} or correct limits.formats.{role} in {manifest_path}.')
        try:
            need(path.resolve().is_relative_to(root) and path.is_file(), 'path', 'supply a regular file inside the submission directory')
            data = path.read_bytes()
            need(data, 'path', 'supply a nonempty file')
            digest = hashlib.sha256(data).hexdigest()
            hashes[name] = digest
            inventory.append({'role': role, 'path': name, 'sha256': digest})
            if row.get('sha256', digest) != digest:
                fail('a', name, 'sha256', f'Restore the declared file or update files[].sha256 in {manifest_path}.')
            if role in SUBMISSION_SINGLE or path.suffix.lower() == '.tex':
                texts[name] = data.decode('utf-8-sig')
        except (OSError, ValueError) as error:
            fail('a', name, 'path', str(error))

    def one(role):
        return roles[role][0]

    bib_keys = set()
    bib = one('bib')
    if bib in texts:
        try:
            bib_keys = set(parse_bib(texts[bib]))
        except BibError as error:
            fail('c', bib, 'citation keys', str(error))

    def file_ref(value, role_set):
        value = Path(value.strip()).as_posix()
        candidates = [name for name, row in paths.items() if row['role'] in role_set
                      and (name == value or (not Path(value).suffix and str(Path(name).with_suffix('')) == value))]
        return candidates[0] if len(candidates) == 1 else None

    versions = {}
    for role in ('manuscript', 'anonymous'):
        name = one(role)
        if name not in texts:
            continue
        if Path(name).suffix.lower() != '.tex':
            fail('g', name, 'source', 'Supply a LaTeX source file for the manuscript check.')
            continue
        try:
            source = tex_source(texts[name])
            calls = list(tex_calls(source))
            sources = {name: (source, calls)}
            links = set()
            pending = [name]
            while pending:
                current = pending.pop()
                body, body_calls = sources[current]
                for cmd, _, arg, _, _ in body_calls:
                    if cmd not in ('input', 'include', 'includegraphics'):
                        continue
                    target = file_ref(arg or '', {'figure'} if cmd == 'includegraphics' else {'table', 'appendix', 'result'})
                    if target is None:
                        fail('b', current, cmd, f'Resolve {arg!r} to one exhibit or source path in {manifest_path}.')
                        continue
                    links.add(target)
                    if target in texts and Path(target).suffix.lower() == '.tex' and target not in sources:
                        child = tex_source(texts[target])
                        sources[target] = (child, list(tex_calls(child)))
                        pending.append(target)
            defined = {}
            for current, (_, body_calls) in sources.items():
                for cmd, _, arg, _, _ in body_calls:
                    if cmd == 'label' and arg:
                        if arg in defined:
                            fail('b', current, 'label', f'Give {arg} a unique definition.')
                        defined[arg] = current
            for current, (body, body_calls) in sources.items():
                for float_match in re.finditer(r'\\begin\{(figure|table)\*?\}.*?\\end\{\1\*?\}', body, re.S):
                    float_role = float_match[1]
                    float_calls = list(tex_calls(float_match[0]))
                    float_labels = [arg for cmd, _, arg, _, _ in float_calls if cmd == 'label']
                    included = {file_ref(arg or '', {float_role}) for cmd, _, arg, _, _ in float_calls
                                if cmd in ('input', 'include', 'includegraphics')}
                    if not any(paths[target]['role'] == float_role and
                               (label in float_labels or target in included and defined.get(label) == target)
                               for label, target in labels.items()):
                        fail('b', current, 'label', f'Bind each {float_role} to a manifest exhibit label.')
                for cmd, opts, arg, _, end in body_calls:
                    if REF_COMMAND.fullmatch(cmd):
                        refs = opts[0] if cmd == 'hyperref' and opts else arg or ''
                        if cmd.endswith('range'):
                            tail = re.match(r'\s*\{([^{}]+)\}', sources[current][0][end:])
                            refs += ',' + (tail[1] if tail else '')
                        for label in refs.split(','):
                            label = label.strip()
                            target = labels.get(label)
                            if target is None and paths.get(defined.get(label), {}).get('role') == 'appendix':
                                target = defined[label]
                            if label not in defined or (target is not None and target not in links) or (
                                target is None and re.match(r'^(?:fig(?:ure)?|tab(?:le)?|app(?:endix)?)[-:_]', label, re.I)):
                                fail('b', current, cmd, f'Bind {label!r} to its label and exhibit file in {manifest_path}.')
                    if CITE_COMMAND.fullmatch(cmd):
                        keys = (arg or '').split(',')
                        for key in keys:
                            key = key.strip()
                            if key not in bib_keys and not (cmd.lower() == 'nocite' and key == '*'):
                                fail('c', current, cmd, f'Add or correct citation key {key!r} in {bib}.')
                    if cmd in ('bibliography', 'addbibresource'):
                        for value in (arg or '').split(','):
                            if file_ref(value.strip(), {'bib'}) != bib:
                                fail('c', current, cmd, f'Use the manifest bibliography {bib}.')
            # Bind each declared exhibit to its actual label and inclusion in each version.
            for label, target in labels.items():
                if target not in links or label not in defined:
                    fail('b', name, 'exhibit', f'Include {target} and define {label} as recorded in {manifest_path}.')
                elif defined[label] != target and paths[target]['role'] == 'appendix':
                    fail('b', defined[label], 'label', f'Place {label} in appendix {target}.')
                elif defined[label] != target:
                    # A figure/table label in the enclosing source must share its float with the file inclusion.
                    enclosing = sources[defined[label]][0]
                    floats = re.findall(r'\\begin\{(?:figure|table)\*?\}.*?\\end\{(?:figure|table)\*?\}', enclosing, re.S)
                    if not any(any(c == 'label' and a == label for c, _, a, _, _ in tex_calls(block))
                               and any(c in ('input', 'include', 'includegraphics') and
                                       file_ref(a or '', {paths[target]['role']}) == target
                                       for c, _, a, _, _ in tex_calls(block)) for block in floats):
                        fail('b', defined[label], 'label', f'Bind {label} to {target} in the same figure or table.')
            title = [norm(arg) for cmd, _, arg, _, _ in calls if cmd == 'title' and arg]
            source_authors = [norm(n) for cmd, _, arg, _, _ in calls if cmd == 'author' and arg
                              for n in re.split(r'\\and\b', re.sub(r'\\thanks\{[^{}]*\}', '', arg))]
            count = submission_words(source)
            if len(title) != 1:
                fail('f', name, 'title', 'Supply one literal title command.')
            if role == 'manuscript' and source_authors != list(map(norm, names)):
                fail('f', name, 'author', f'Match authors in {manifest_path}.')
            versions[role] = (title[0] if len(title) == 1 else '', count)
            if role == 'anonymous':
                terms = names + [a['affiliation'] for a in authors] + acknowledgments
                for current, (body, _) in sources.items():
                    # Include comments in the scan: source files can be submitted.
                    searchable = norm(re.sub(r'\\[A-Za-z]+', ' ', texts[current])).casefold()
                    for term in terms:
                        if norm(term).casefold() in searchable:
                            fail('d', current, 'anonymity', f'Remove identifying text {term!r} from the anonymous submission.')
            if count > limits['max_words']:
                fail('g', name, 'word count', f'{count} words; reduce to {limits["max_words"]}.')
        except ValueError as error:
            fail('b', name, 'LaTeX source', str(error))

    if 'manuscript' in versions:
        title, count = versions['manuscript']
        report['word_count'] = count
        if 'anonymous' in versions and versions['anonymous'] != (title, count):
            fail('f', one('anonymous'), 'title/word_count', f'Match title and word count in {one("manuscript")}.')
        expected = {'title': title, 'authors': names, 'word_count': count, 'version': manifest['version']}
        for role in ('metadata', 'cover_letter'):
            name = one(role)
            if name not in texts:
                continue
            try:
                if role == 'metadata':
                    actual = json.loads(texts[name])
                    if not isinstance(actual, dict):
                        raise ValueError('Supply a JSON object.')
                else:
                    actual = {}
                    for line in texts[name].splitlines():
                        key, sep, value = line.partition(':')
                        key = key.strip().lower().replace(' ', '_')
                        if sep and key in expected:
                            if key in actual:
                                raise ValueError(f'Duplicate {key} field.')
                            actual[key] = (int(value.strip()) if key == 'word_count' else
                                           [n.strip() for n in value.split(';')] if key == 'authors' else value.strip())
                for key, value in expected.items():
                    if actual.get(key) != value or (key == 'word_count' and type(actual.get(key)) is not int):
                        fail('f', name, key, f'Match {key} to {one("manuscript")} and {manifest_path}: {value!r}.')
            except (ValueError, TypeError) as error:
                fail('f', name, 'metadata fields', str(error))

    readme = one('readme')
    if not Path(readme).name.lower().startswith('readme'):
        fail('e', readme, 'path', f'Name the replication README and update {manifest_path}.')
    if readme not in texts:
        fail('e', readme, 'README', 'Supply a readable replication README with result checksums.')
    else:
        recorded = {}
        for digest, name in re.findall(r'^([a-f0-9]{64})[ \t]+\*?([^\n]+)$', texts[readme], re.M):
            if name in recorded:
                fail('e', readme, 'result checksums', f'Keep one SHA-256 entry for {name}.')
            recorded[name] = digest
        for name, row in paths.items():
            if row['role'] in {'figure', 'table', 'result'} and (name not in hashes or recorded.get(name) != hashes[name]):
                fail('e', readme, 'result checksums', f'Record the current SHA-256 of {name}: {hashes.get(name, "restore file first")}.')
        for name in recorded:
            if name not in hashes or hashes[name] != recorded[name]:
                fail('e', readme, 'result checksums', f'Reconcile the saved checksum for {name} with {manifest_path}.')
    for role in ('figure', 'table'):
        count = len(roles.get(role, []))
        key = 'max_' + role + 's'
        if count > limits[key]:
            fail('g', manifest_path, 'limits.' + key, f'{count} {role} files; reduce to {limits[key]}.')
    return report


def submission_main(argv):
    parser = argparse.ArgumentParser(prog='manuscript_check.py submission', description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('manifest', type=Path)
    args = parser.parse_args(argv)
    report = submission_check(args.manifest)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(report['findings']))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['submission']:
        return submission_main(argv[1:])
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
