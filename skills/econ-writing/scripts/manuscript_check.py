#!/usr/bin/env python3
"""Check a Markdown manuscript's citations and exhibit references before conversion.

Usage: manuscript_check.py DRAFT.md|DIR [...] --bib FILE [--exhibits DIR ...]

Reports, as JSON on standard output:
  missing_keys           author-year citations (Name 2020, Name and Name (2020), Name et al. 2020)
                         and Pandoc keys ([@key]) with no matching BibTeX entry
  unused_keys            BibTeX entries the manuscript never cites
  referenced_exhibits    Table/Figure/表/図 labels the text refers to
  missing_exhibits       referenced labels with no file in --exhibits (stem table-4, fig_A1, figure3, T4, F1 ...)
  unreferenced_exhibits  exhibit files the text never refers to
The exit code is 1 when any missing or unreferenced item is found, else 0.
The same checks closed the Ruan paper build (work/ruan/paper/latex-v20/build.py, 2026-12-04)."""
import argparse
import json
import re
import sys
from pathlib import Path

ENTRY = re.compile(r'^@(\w+)\s*\{\s*([^,\s]+)\s*,(.*?)^\}', re.M | re.S)
FIELD = re.compile(r'^\s*(\w+)\s*=\s*[{"](.*)[}"]\s*,?\s*$', re.M)
PANDOC_KEY = re.compile(r'(?<![\w.])@([A-Za-z][\w:.#$%&+?<>~/-]*)')
YEAR = r'((?:19|20)\d{2})[a-z]?'
EXHIBIT = re.compile(r'\b(Table|Figure|Fig\.)\s+([A-Z]?\d+[a-z]?)|([表図])\s*([A-Z]?\d+)')
NAME = r"[A-Z][\w’'-]+(?: et al\.| (?:and|&) [A-Z][\w’'-]+)?"
CITATION = re.compile(rf'(?<![\w’\'])(?P<name1>{NAME}) \((?P<year1>(?:19|20)\d{{2}})[a-z]?[,)]'
                      rf'|(?:\(|; )(?P<name2>{NAME}),? (?P<year2>(?:19|20)\d{{2}})[a-z]?(?=[,;)])')
STEM = re.compile(r'^(?:t(?:ab(?:le)?)?|f(?:ig(?:ure)?)?)[-_ ]?([A-Z]?\d+[a-z]?)$', re.I)


ACCENT = re.compile(r"\{?\\([`'^\"~=.uvHc])\s*\{?([A-Za-z])\}?\}?")
MARKS = {"`": '\u0300', "'": '\u0301', '^': '\u0302', '"': '\u0308', '~': '\u0303', '=': '\u0304', '.': '\u0307',
         'u': '\u0306', 'v': '\u030c', 'H': '\u030b', 'c': '\u0327'}


def plain(text):
    """Unicode surname from BibTeX: LaTeX accents resolved, braces dropped, one apostrophe form."""
    import unicodedata
    text = ACCENT.sub(lambda m: unicodedata.normalize('NFC', m[2] + MARKS[m[1]]), text)
    return unicodedata.normalize('NFC', text.replace('{', '').replace('}', '').replace('’', "'"))


def read_bib(path):
    entries = {}
    for kind, key, body in ENTRY.findall(Path(path).read_text(encoding='utf-8')):
        fields = {name.lower(): value for name, value in FIELD.findall(body)}
        authors = [plain(a.split(',')[0].strip() if ',' in a else a.split()[-1])
                   for a in re.split(r'\s+and\s+', fields.get('author', '')) if a.strip()]
        entries[key] = {'authors': authors, 'year': re.sub(r'\D', '', fields.get('year', ''))[:4]}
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


def check(paths, bib, exhibits=None):
    entries = read_bib(bib)
    by_surface = {}
    for key, entry in entries.items():
        for form in surfaces(entry['authors']):
            by_surface.setdefault((form, entry['year']), key)
    names = sorted({form for form, _ in by_surface}, key=len, reverse=True)
    author_year = (re.compile(r'(?<![\w’\'])(' + '|'.join(map(re.escape, names)) + r'),?\s+\(?' + YEAR)
                   if names else None)
    used, missing, labels = set(), set(), {}
    for path, text in documents(paths):
        body = plain(re.sub(r'```.*?```|`[^`\n]*`', ' ', text, flags=re.S))
        for key in PANDOC_KEY.findall(body):
            key = key.rstrip('.,;:')
            (used.add(key) if key in entries else missing.add('@' + key))
        resolved = set()
        if author_year:
            for match in author_year.finditer(body):
                key = by_surface.get((match[1], match[2]))
                if key:
                    used.add(key)
                    resolved.add(match.start())
        # A capitalised name with a year in narrative "Name (2020)" or parenthetical "(Name 2020; ..." form.
        for match in CITATION.finditer(body):
            name, year = match['name1'] or match['name2'], match['year1'] or match['year2']
            tail = body[max(0, match.start() - 2):match.start()] in (', ', '、')  # last names of a longer author list
            if not tail and not any(match.start() <= start < match.end() for start in resolved) and (name, year) not in by_surface:
                missing.add(f'{name} {year}')
        for match in EXHIBIT.finditer(body):
            kind = {'Table': 'table', 'Figure': 'figure', 'Fig.': 'figure', '表': 'table', '図': 'figure'}[match[1] or match[3]]
            labels.setdefault(f'{kind}-{match[2] or match[4]}', str(path))
    report = {'missing_keys': sorted(missing), 'unused_keys': sorted(set(entries) - used),
              'referenced_exhibits': sorted(labels)}
    if exhibits:
        files = {}
        for item in (entry for directory in exhibits for entry in Path(directory).iterdir()):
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
    report = check(args.drafts, args.bib, args.exhibits)
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return int(bool(report['missing_keys'] or report.get('missing_exhibits') or report.get('unreferenced_exhibits')))


if __name__ == '__main__':
    sys.exit(main())
