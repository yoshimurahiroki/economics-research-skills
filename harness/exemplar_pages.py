#!/usr/bin/env python3
"""Open the same part of several exemplar documents side by side.

The writer reads each exemplar through and writes the draft section by section, paragraph by
paragraph and sentence by sentence with the corresponding units of several exemplars open next to
it (runtime/WRITING.md, Imitate exemplar documents). This script finds those units in the PDFs and
hands over their text and pages; it measures nothing and summarizes nothing. A document of the exemplar
library (skills/econ-writing/scripts/exemplars.py) needs no file: the library keeps its text page by page, and
its ID, the first column `exemplars.py list` prints, names it wherever FILE or PDF stands below.

  exemplar_pages.py map PDF...                      where each part starts: abstract, introduction,
                                                    numbered sections, figure and table captions, conclusion
  exemplar_pages.py read FILE... --record PATH [--pages N-M]
                                                    print a whole exemplar (or a page range) paragraph by
                                                    paragraph and log it as read; finish needs every page of
                                                    every exemplar the record names read this way
  exemplar_pages.py open PART PDF... [--render DIR] [--paragraphs | --sentences] [--record PATH]
                                                    the text of PART in each paper, one after another,
                                                    with the pages it spans; --paragraphs numbers its
                                                    paragraphs (¶1, ¶2 ...), --sentences numbers each
                                                    sentence within them (¶2.3); --render writes the
                                                    pages as PNG files to read the exhibits as printed
  exemplar_pages.py record PATH                     start an imitation record (TSV) at PATH
  exemplar_pages.py trace PATH UNIT LOCATION DRAFT_TEXT --from REF --from REF [--taken TEXT]
  exemplar_pages.py trace PATH --batch ROWS.tsv     the same for many units: unit, location, draft text,
                                                    REFs separated by ';', taken
                                                    add the row for one section title, paragraph (its first
                                                    sentence) or sentence of the draft, with the exemplar
                                                    units it was written from; the script copies their text
                                                    and replaces an earlier row of the same unit and location
  exemplar_pages.py beside PATH [--unit UNIT] [--location WORDS]
                                                    print each draft unit above the exemplar units it was
                                                    built from, to read them side by side (WRITING step 6)
  exemplar_pages.py prune PATH --document DRAFT     drop the rows whose draft text is no longer in DRAFT (after
                                                    a unit was cut or rewritten), so finish asks no stale row read
  exemplar_pages.py check PATH [--document DRAFT]   rows whose exemplar units fail to resolve; with
                                                    --document, every title, paragraph and sentence of DRAFT
                                                    needs the row that carries its text

With --record, `open` logs the parts it prints in PATH's reading log (PATH-reads.tsv); `trace` takes an exemplar unit
only from a part printed that way, and `beside` logs the rows it prints: finish needs every current row read beside
its exemplar units after its last change. Summaries, abstracts, search snippets and a delegate's excerpts are no
reading and leave no entry.

REF names one exemplar unit as printed by `open --sentences`: "FILE PART ¶P" or "FILE PART ¶P.S", for example
"akey.pdf introduction ¶3.2" or "a4f7b75cbfcd all ¶1.1". FILE sits beside the record, in exemplars/ or in
data/literatures, or is a library ID; a .txt or .md exemplar has the single part "all".
PART is abstract, introduction, conclusion, "figure N" (or 図N), "table N" (or 表N), "section WORDS" (the first
numbered section whose heading contains WORDS), "page N" / "pages N-M" (a slide or a report page), or a heading
as `map` prints it.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sqlite3
import sys
from contextlib import closing
from functools import lru_cache
from pathlib import Path

# One row per section title, paragraph or sentence of the draft: the draft's own text, two or more exemplar
# units (REF, separated by ';'), their text as copied by `trace`, and what was taken from them.
RECORD_COLUMNS = ('unit', 'draft_location', 'draft_text', 'exemplars', 'exemplar_text', 'taken')
UNITS = ('section', 'paragraph', 'sentence')
BREAK = '\x00'
HEADING = re.compile(r'^(?:(?:[IVX]{1,5}|\d{1,2})\.?\s+(?:[A-Z][A-Za-z’\'\-,:&() ]{2,80})'
                     r'|(?:\d{1,2}|[１-９])[.．]?\s*[\u3040-\u30ff\u3400-\u9fff][^。、，．]{1,30}'
                     r'|第[0-9０-９一二三四五六七八九十]+[章節][\s　]*[^。、，．]{0,30})$')
ABSTRACT = re.compile(r'^(?:Abstract|ABSTRACT|要旨|要約|概要)')
INTRODUCTION = re.compile(r'^(?:(?:[IVX]{1,5}|\d{1,2}|[１-９])[.．]?\s*)?(?:Introduction|INTRODUCTION|はじめに|序論|序)\s*$')
CONCLUSION = re.compile(r'^(?:(?:[IVX]{1,5}|\d{1,2}|[１-９])[.．]?\s*)?(?:Conclusions?|CONCLUSIONS?|Concluding Remarks|CONCLUDING REMARKS|おわりに|結論|むすび)')
BACK_MATTER = re.compile(r'^(?:References|REFERENCES|Appendix|APPENDIX|参考文献|付録)\s*$')


def caption(kind: str, number: str | None = None) -> re.Pattern:
    word = {'figure': r'(?:Figure|FIGURE|Fig\.|図)', 'table': r'(?:Table|TABLE|表)'}[kind]
    label = number or r'[A-Z]?\d+(?:-\d+)?'
    # A caption starts the line and is followed by punctuation, a dash, a space before a Japanese title or the
    # line end; "Figure 1 shows" and 「図1は」 are references in the text.
    return re.compile(rf'^{word}\s*({label})(?:\s*[.:—–\-．：]|\s+(?=[\u3040-\u30ff\u3400-\u9fff])|\s*$)')


def lines(pdf) -> list[tuple[int, str]]:
    """Text lines with their page; a line holding only ABSTRACT_START marks the first line of the abstract
    paragraph when the journal prints it without a heading."""
    if isinstance(pdf, LibraryDocument):
        return library_lines(pdf)
    if pdf.suffix.lower() in ('.txt', '.md'):
        rows = []
        for block in re.split(r'\n\s*\n', pdf.read_text(encoding='utf-8')):
            rows.append((1, BREAK))
            rows.extend((1, line.strip()) for line in block.splitlines() if line.strip())
        return rows
    import pymupdf
    rows = []
    with pymupdf.open(pdf) as document:
        for number, page in enumerate(document):
            blocks = [block[4] for block in page.get_text('blocks') if block[6] == 0]
            start = abstract_block(blocks) if number == 0 else None
            for index, block in enumerate(blocks):
                rows.append((number + 1, BREAK))
                if index == start:
                    rows.append((number + 1, ABSTRACT_START))
                rows.extend((number + 1, line.strip()) for line in block.splitlines() if line.strip())
                if index == start:
                    rows.append((number + 1, ABSTRACT_END))
    return rows


ABSTRACT_START, ABSTRACT_END = '[abstract]', '[end of abstract]'


class LibraryDocument:
    """A document of the exemplar library, named by its ID: its text comes from the library's blocks (page and
    reading order as extracted when it was added), or from its paragraphs for a document stored without blocks."""

    def __init__(self, library: Path, doc: str, title: str, path: str):
        self.library, self.name, self.title, self.path = library, doc, title, path
        self.suffix = Path(title).suffix.lower()
        self.stem = doc

    def __eq__(self, other):
        return isinstance(other, LibraryDocument) and (self.library, self.name) == (other.library, other.name)

    def __hash__(self):
        return hash((self.library, self.name))

    def __str__(self):
        return f'{self.name} ({self.title})'


def library_file() -> Path:
    """The library `exemplars.py` uses (its library_path): $ERS_EXEMPLARS or the user data directory."""
    if os.environ.get('ERS_EXEMPLARS'):
        return Path(os.environ['ERS_EXEMPLARS']).expanduser()
    base = os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_DATA_HOME') or str(Path.home() / '.local' / 'share')
    return Path(base) / 'econ-exemplars' / 'library.sqlite'


def library_connection(library: Path):
    return closing(sqlite3.connect(f'{library.resolve().as_uri()}?mode=ro', uri=True))


def library_document(name: str) -> LibraryDocument | None:
    """The library document whose ID, name or recorded path is NAME, read only; None without a library."""
    return stored_document(name, library_file()) if name else None


@lru_cache(maxsize=None)
def stored_document(name: str, library: Path) -> LibraryDocument | None:
    if not library.is_file():
        return None
    with library_connection(library) as db:
        row = db.execute('select id, name, path from docs where id = ? or name = ? or path = ? order by id = ? desc '
                         'limit 1', (name, Path(name).name, name, name)).fetchone()
    return LibraryDocument(library, *row) if row else None


def library_lines(document: LibraryDocument) -> list[tuple[int, str]]:
    """The rows `lines` gives for a PDF, from the library's text blocks; text inside figures stays out as the
    library classed it. A document stored as paragraphs only gives each paragraph with its section heading."""
    with library_connection(document.library) as db:
        blocks = db.execute("select page, text from blocks where doc = ? and kind != 'figure' and trim(text) != '' "
                            'order by page, seq', (document.name,)).fetchall()
        units = [] if blocks else db.execute('select page, section, text from units where doc = ? order by seq',
                                             (document.name,)).fetchall()
    rows = []
    if blocks:
        pages: dict[int, list[str]] = {}
        for page, text in blocks:
            pages.setdefault(page, []).append(text)
        for number, texts in pages.items():
            start = abstract_block(texts) if number == min(pages) else None
            for index, text in enumerate(texts):
                rows.append((number, BREAK))
                if index == start:
                    rows.append((number, ABSTRACT_START))
                rows.extend((number, line.strip()) for line in text.splitlines() if line.strip())
                if index == start:
                    rows.append((number, ABSTRACT_END))
        return rows
    section = ''
    for page, heading, text in units:
        page = page or 1
        if heading and heading != section:
            section = heading
            rows += [(page, BREAK), (page, heading.strip())]
        rows.append((page, BREAK))
        rows.extend((page, line.strip()) for line in (text or '').splitlines() if line.strip())
    return rows


def abstract_block(blocks: list[str]) -> int | None:
    """The abstract paragraph on the first page: the block after an ABSTRACT heading, or else the first
    paragraph of 40 words or more that is no footnote."""
    for index, block in enumerate(blocks):
        if ABSTRACT.match(block.strip()) and len(block.split()) <= 2:
            return index + 1 if index + 1 < len(blocks) else None
    for index, block in enumerate(blocks):
        text = block.strip()
        if len(text.split()) >= 40 and not re.match(r'^[*†‡∗\d\u2009 ]', text) and '@' not in text:
            return index
    return None


def headings(rows: list[tuple[int, str]]) -> list[int]:
    return [i for i, (_, text) in enumerate(rows)
            if HEADING.match(text) or INTRODUCTION.match(text) or CONCLUSION.match(text) or BACK_MATTER.match(text)]


def span(rows: list[tuple[int, str]], part: str) -> tuple[int, int] | None:
    """Row indices [start, end) of PART."""
    marks = headings(rows)
    def until_next(start: int) -> int:
        return next((i for i in marks if i > start), len(rows))
    part = part.strip().lower()
    if part == 'all':
        return 0, len(rows)
    if part == 'abstract':
        start = next((i for i, (_, t) in enumerate(rows) if t == ABSTRACT_START), None)
        if start is None:
            return None
        return start + 1, next(i for i in range(start, len(rows)) if rows[i][1] == ABSTRACT_END)
    if part == 'introduction':
        start = next((i for i, (_, t) in enumerate(rows) if INTRODUCTION.match(t)), None)
        if start is None:
            # Journals that print no heading for the introduction start it after the abstract block.
            abstract = span(rows, 'abstract')
            first = next((i for i in marks if HEADING.match(rows[i][1])), None)
            if first is None:
                return None
            start = abstract[1] + 1 if abstract and abstract[1] < first else 0
            return start, first
        return start, until_next(start)
    if part == 'conclusion':
        start = next((i for i, (_, t) in enumerate(rows) if CONCLUSION.match(t)), None)
        return None if start is None else (start, until_next(start))
    if part.startswith('section '):
        words = part.split(None, 1)[1]
        start = next((i for i in marks if words in rows[i][1].lower()), None)
        return None if start is None else (start, until_next(start))
    pages = re.fullmatch(r'pages?\s+(\d+)(?:\s*[-–]\s*(\d+))?', part)
    if pages:
        first, last = int(pages[1]), int(pages[2] or pages[1])
        inside = [i for i, (page, _) in enumerate(rows) if first <= page <= last]
        return (inside[0], inside[-1] + 1) if inside else None
    part = {'図': 'figure ', '表': 'table '}.get(part[:1], '') + part[1:] if part[:1] in '図表' else part
    match = re.fullmatch(r'(figure|table)\s*([a-z]?\d+(?:-\d+)?)', part)
    if match:
        pattern = caption(match[1], match[2].upper())
        start = next((i for i, (_, t) in enumerate(rows) if pattern.match(t)), None)
        if start is None:
            return None
        page = rows[start][0]
        end = next((i for i in range(start, len(rows)) if rows[i][0] != page), len(rows))
        return start, end
    if part.startswith(('figure', 'table', 'page')) or not marks:
        raise ValueError(f'unknown part {part!r}; {PART_FORMS}')
    # A heading as `map` prints it names its section.
    start = next((i for i in marks if part in rows[i][1].lower()), None)
    return None if start is None else (start, until_next(start))


PART_FORMS = ('PART is abstract, introduction, conclusion, "figure N" (図N), "table N" (表N), "section WORDS", '
              '"page N", "pages N-M", or a heading as `map` prints it')


FOOTNOTE = re.compile(r'^(?:[*†‡∗§¶\[©]|\d{1,3}[\u2009 ]+[A-Z]|(?:Correspondence|DOI|Received|Accepted)\b)')
FURNITURE = re.compile(r'Downloaded from|Terms and Conditions|All rights reserved|Author Manuscript|https?://doi\.org/\S+\s*$')
SENTENCE_END = re.compile(r'(?:[.?!:;]["”’)]?|[。．！？][」』）)]?)$')
CJK = re.compile(r'[\u3040-\u30ff\u3400-\u9fff\uff00-\uffef]')


def size(text: str) -> int:
    """Words in English; for Japanese, characters divided by three as a comparable length."""
    return len(CJK.findall(text)) // 3 + len(CJK.sub(' ', text).split())


def join(text: str, line: str) -> str:
    if text.endswith('-') and line[:1].islower():
        return text[:-1] + line
    if CJK.search(text[-1:]) or CJK.search(line[:1]):
        return text + line
    return (text + ' ' + line).strip()
ABBREVIATION = re.compile(r'(?:\b(?:et al|e\.g|i\.e|cf|vs|Fig|No|Vol|pp|Dr|Mr|Ms|St|Jr|U\.S|U\.K)\.|\b[A-Z]\.)$')


def paragraphs(rows: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """The paragraphs of a part with the page each starts on. A text block that ends mid-sentence continues
    in the next block (a page or column break); footnotes, page numbers and running heads drop out."""
    chunks, current = [], None
    for page, text in rows:
        if text == BREAK:
            current = None
            continue
        if text in (ABSTRACT_START, ABSTRACT_END):
            continue
        if current is None:
            current = [page, []]
            chunks.append(current)
        current[1].append(text)
    found, initial = [], ''
    for page, block in chunks:
        text = ''
        for line in block:
            line = line.replace('\xad', '')
            text = join(text, line)
        if re.fullmatch(r'[A-Z]', text):
            initial = text  # a drop capital printed as its own block
            continue
        text, initial = initial + text, ''
        if FOOTNOTE.match(text) or FURNITURE.search(text) or size(text) < 8 and not SENTENCE_END.search(text):
            continue
        words = text.split()
        if len(words) >= 8 and not CJK.search(text) and sum(bool(re.search(r'[a-z]{3}', w)) for w in words) < len(words) / 2:
            continue  # axis labels and table cells printed as a text block
        if found and not SENTENCE_END.search(found[-1][1]):
            found[-1] = (found[-1][0], join(found[-1][1], text))
        else:
            found.append((page, text))
    return found


BULLET = re.compile(r'^[•・◦▪■□●○◆◇–\-—*\d\s]*$')


def slide_blocks(rows: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """The units of a slide or report page: each printed text block, short lines kept, bullet marks and page
    numbers dropped."""
    found, current, marked = [], None, True
    for page, text in rows:
        if text == BREAK:
            current = None
            continue
        if text in (ABSTRACT_START, ABSTRACT_END):
            continue
        if BULLET.match(text):
            marked = True
            continue
        if current is None:
            # a block after no bullet mark continues an unfinished line of the item above it on the same page
            if not marked and found and found[-1][0] == page and not SENTENCE_END.search(found[-1][1]):
                current = found[-1]
            else:
                current = [page, '']
                found.append(current)
            marked = False
        if re.match(r'^[•・◦▪■□●○◆◇–—]\s*', text):
            marked = False
        current[1] = join(current[1], text.lstrip('•・◦▪■□●○◆◇–—- '))
    return [(page, text) for page, text in found if text.strip() and not FURNITURE.search(text)]


def units_of(rows: list[tuple[int, str]], part: str) -> list[tuple[int, str]]:
    """Paragraphs of a part; a page part (a slide or a report page) keeps each printed block."""
    return slide_blocks(rows) if part.strip().lower().startswith('page') else paragraphs(rows)


def sentences(text: str) -> list[str]:
    parts, start = [], 0
    for match in re.finditer(r'[.?!]["”’)]?\s+(?=[A-Z“"(])|[。．！？][」』）)]?', text):
        if ABBREVIATION.search(text[start:match.start() + 1]):
            continue
        parts.append(text[start:match.end()].strip())
        start = match.end()
    return parts + ([text[start:].strip()] if text[start:].strip() else [])


TEX_COMMAND = re.compile(r'\\[A-Za-z]+\*?(?:\[[^\]]*\])?')


def draft_texts(text: str, suffix: str = '.md') -> tuple[list[str], list[str]]:
    """The titles and prose paragraphs of a draft, the units its imitation record covers. A title is a
    heading, a slide frame title or a LaTeX section; a paragraph is a prose block or a list item."""
    titles, blocks = [], []
    if suffix in ('.tex', '.qmd') and '\\begin{frame}' in text or suffix == '.tex':
        body = re.sub(r'(?m)(?<!\\)%.*$', '', text.split('\\begin{document}')[-1])
        if '\\begin{abstract}' in body:  # title, authors and affiliations precede the abstract
            body = '\\section{Abstract}\n\n' + body.split('\\begin{abstract}', 1)[1]
        titles = re.findall(r'\\(?:begin\{frame\}(?:\[[^\]]*\])?|(?:sub)*section\*?|frametitle)\{([^{}]*)\}', body)
        # a displayed equation continues its paragraph; floats, keywords and the bibliography stand apart
        body = re.sub(r'[ \t]*\n?\s*(?:\\begin\{(equation|align|gather|multline)\*?\}.*?\\end\{\1\*?\}|\\\[.*?\\\])\s*',
                      ' ', body, flags=re.S)
        body = re.sub(r'\\begin\{(tabular|table|figure|keyword|thebibliography)\*?\}.*?\\end\{\1\*?\}',
                      '\n\n', body, flags=re.S)
        body = re.sub(r'\\(?:begin\{frame\}(?:\[[^\]]*\])?|(?:sub)*section\*?|frametitle)\{[^{}]*\}', '\n\n', body)
        body = re.sub(r'\\begin\{frame\}(?:\[[^\]]*\])?', '\n\n', body)
        body = body.replace('\\item', '\n\n')
        body = re.sub(r'\\(?:begin|end)\{[^{}]*\}|\\(?:includegraphics|label|ref|eqref|cite[pt]?|src|url|bibliography'
                      r'|bibliographystyle|input|kwd)(?:\[[^\]]*\])?\{[^{}]*\}', ' ', body)
        blocks = [' '.join(block.split()) for block in re.split(r'\n\s*\n', body)]
    else:
        body = re.sub(r'(?s)\A---\n.*?\n---\n|<!--.*?-->|```.*?```', '', text)
        for block in re.split(r'\n\s*\n', body):
            prose = []
            for line in (line.strip() for line in block.splitlines() if line.strip()):
                if line.startswith('#'):
                    titles.append(line.lstrip('#').strip())
                elif line.startswith('|') or line.startswith('!['):
                    continue
                elif re.match(r'^(?:[-*+]|\d+[.)])\s', line):
                    blocks.append(re.sub(r'^(?:[-*+]|\d+[.)])\s+', '', line))
                else:
                    prose.append(line)
            blocks.append(' '.join(prose))
    return [t for t in titles if key(t)], [b for b in blocks if key(b)]


def key(text: str) -> str:
    """The words of a unit with markup, numbers and punctuation removed: a row matches its unit after a
    number is updated."""
    text = TEX_COMMAND.sub(' ', text.replace('\\%', ' '))
    return ''.join(ch for ch in text.lower() if ch.isalpha() or CJK.match(ch))


def draft_units(text: str, suffix: str = '.md') -> dict[str, list[str]]:
    titles, blocks = draft_texts(text, suffix)
    clean = lambda t: ' '.join(TEX_COMMAND.sub(' ', t).replace('{', ' ').replace('}', ' ').split())
    return {'section': titles, 'paragraph': [clean(b) for b in blocks],
            'sentence': [s for b in blocks for s in sentences(clean(b)) if key(s)]}


def traced_units(text: str, suffix: str = '.md') -> dict[str, list[str]]:
    """The text each record row carries: titles, the first sentence of each paragraph, and sentences."""
    units = draft_units(text, suffix)
    units['paragraph'] = [(sentences(p) or [p])[0] for p in units['paragraph']]
    return units


def read_rows(path: Path) -> list[dict]:
    rows = []
    for number, line in enumerate(path.read_text(encoding='utf-8').splitlines()[1:], 2):
        if line.strip():
            cells = line.split('\t') + [''] * len(RECORD_COLUMNS)
            rows.append({'line': number, **dict(zip(RECORD_COLUMNS, (c.strip() for c in cells)))})
    return rows


def coverage_problems(path: Path, documents: list[tuple[str, str]]) -> list[str]:
    """Each title, paragraph and sentence of a delivered document has the row that carries its text (a paragraph
    is matched by its first sentence)."""
    if not path.is_file() or not documents:
        return []
    keys = {unit: set() for unit in UNITS}
    for row in read_rows(path):
        if row['unit'] in keys:
            keys[row['unit']].add(key(row['draft_text']))
    found = []
    for name, text in documents:
        units = traced_units(text, Path(name).suffix.lower())
        for level in UNITS:
            missing = [u for u in units[level] if key(u) not in keys[level]]
            if missing:
                found.append(f'{name}: {len(missing)} of {len(units[level])} {level} units have no {level} row carrying '
                             f'their text, first: "{missing[0][:90]}"; write the unit from exemplar units opened with '
                             '`open PART FILE... --sentences` and add its row with `trace`')
    return found


def folders(path: Path) -> list[Path]:
    return [path.parent, path.parent / 'exemplars', *(parent / 'data/literatures' for parent in path.resolve().parents)]


NOT_FOUND = ('{name} is no saved exemplar; save it beside the record, in exemplars/ or in data/literatures, or name a '
             'library document by the ID `exemplars.py list` prints first')


def find(name: str, places: list[Path]):
    """The exemplar NAME: a file in one of PLACES, or else a document of the exemplar library."""
    file = next((folder / name for folder in places if name and (folder / name).is_file()), None)
    return file or library_document(name)


def source(argument: Path):
    """An exemplar named on the command line: a file, or else a library document; None when neither exists."""
    return argument if argument.is_file() else library_document(str(argument))


def unsaved(record: Path, file) -> str:
    """The note for an exemplar that `trace` and finish will not find from RECORD."""
    if isinstance(file, LibraryDocument) or any((folder / file.name).is_file() for folder in folders(record)):
        return ''
    return (f'note: {file.name} is outside the folders `trace` reads; copy it to {record.parent / "exemplars"}/ '
            'before tracing units from it')


REF = re.compile(r'^(.+?)\s+¶(\d+)(?:\.(\d+))?$')


def reference(ref: str, places: list[Path]):
    """Resolve the longest saved file name preceding a part and paragraph number."""
    match = REF.match(ref.strip())
    candidates = list(re.finditer(r'\s+', match[1])) if match else []
    if not candidates:
        raise ValueError(f'{ref!r}: write FILE PART ¶P or FILE PART ¶P.S as `open --sentences` prints it')
    prefix, paragraph, sentence = match.groups()
    for boundary in reversed(candidates):
        name, part = prefix[:boundary.start()], prefix[boundary.end():]
        file = find(name, places)
        if file is not None:
            return name, file, part, paragraph, sentence
    raise ValueError(NOT_FOUND.format(name=prefix.split()[0]))


def resolve(ref: str, places: list[Path], cache: dict | None = None) -> str:
    """The text of an exemplar unit "FILE PART ¶P[.S]"; ValueError says why it fails."""
    name, file, part, paragraph, sentence = reference(ref, places)
    cache = {} if cache is None else cache
    row_key = ('lines', file)
    unit_key = ('units', file, part)
    if unit_key not in cache:
        if row_key not in cache:
            cache[row_key] = lines(file)
        rows = cache[row_key]
        where = span(rows, part)
        if where is None:
            raise ValueError(f'{ref}: {name} prints no part {part!r}; `map` lists its parts')
        cache[unit_key] = units_of(rows[where[0]:where[1]], part)
    found = cache[unit_key]
    if not 1 <= int(paragraph) <= len(found):
        raise ValueError(f'{ref}: {part} of {name} has {len(found)} paragraphs')
    text = found[int(paragraph) - 1][1]
    if sentence is None:
        return text
    split = sentences(text)
    if not 1 <= int(sentence) <= len(split):
        raise ValueError(f'{ref}: that paragraph has {len(split)} sentences')
    return split[int(sentence) - 1]


def tokens(text: str) -> set[str]:
    """Words of English text and character pairs of Japanese text."""
    cjk = ''.join(CJK.findall(text))
    return {w for w in re.findall(r'[a-z]{3,}', text.lower())} | {cjk[i:i + 2] for i in range(len(cjk) - 1)}


def copied(piece: str, files: list[Path], cache: dict) -> bool:
    """The copied unit's words are the words of one of the files it names (nine in ten or more)."""
    words = tokens(piece)
    for file in files:
        if file not in cache:
            cache[file] = tokens(' '.join(text for _, text in lines(file)))
        if words and len(words & cache[file]) >= 0.9 * len(words):
            return True
    return False


def log_path(record: Path) -> Path:
    return record.with_name(record.stem + '-reads.tsv')


def log(record: Path, kind: str, name: str = '', part: str = '', digest: str = '') -> None:
    log_path(record).parent.mkdir(parents=True, exist_ok=True)
    with log_path(record).open('a', encoding='utf-8') as handle:
        handle.write('\t'.join((kind, name, part.strip().lower(), digest)) + '\n')


def logged(record: Path) -> list[tuple[str, str, str, str]]:
    path = log_path(record)
    if not path.is_file():
        return []
    return [tuple((line.split('\t') + [''] * 4)[:4]) for line in path.read_text(encoding='utf-8').splitlines() if line]


def digest(row: dict) -> str:
    import hashlib
    return hashlib.sha1('\t'.join((row['unit'], row['draft_text'], row['exemplars'])).encode()).hexdigest()[:16]


def pages_of(file: Path, cache: dict) -> set[int]:
    if ('pages', file) not in cache:
        cache[('pages', file)] = {page for page, _ in lines(file)}
    return cache[('pages', file)]


def read_pages(entries, name: str) -> set[int]:
    found = set()
    for kind, logged_name, part, _ in entries:
        if kind == 'read' and logged_name == name:
            match = re.fullmatch(r'pages (\d+)-(\d+)', part)
            found |= set(range(int(match[1]), int(match[2]) + 1)) if match else {-1}
    return found


def reading_problems(path: Path, rows: list[dict], files: dict, cache: dict) -> list[str]:
    """Every exemplar named is read through, page by page, and every row is read beside its exemplar units."""
    entries, found = logged(path), []
    for name, file in sorted(files.items()):
        read = read_pages(entries, name)
        if -1 not in read and (missing := sorted(pages_of(file, cache) - read)):
            found.append(f'{name}: pages {missing[0]}-{missing[-1]} unread ({len(missing)} pages); read the whole '
                         f'exemplar with `exemplar_pages.py read {name} --record {path}` before writing from it')
    seen = {d for kind, _, _, d in entries if kind == 'beside'}
    unread = [row for row in rows if digest(row) not in seen]
    if unread:
        found.append(f'{path}: {len(unread)} of {len(rows)} rows unread beside their exemplar units since their last '
                     f'change, first line {unread[0]["line"]}; read them with `exemplar_pages.py beside {path}` (by '
                     '--location in parts) and rewrite each unit that departs from its exemplars; rows of cut or rewritten units '
                     f'go with `exemplar_pages.py prune {path} --document DRAFT`')
    return found


def record_problems(path: Path) -> list[str]:
    """Rows whose unit is unknown, whose draft text is empty, whose exemplar units are fewer than two or name
    no saved file, or whose copied exemplar text stands in none of those files. The text is matched against
    the whole file, so a record stays valid when the paragraph splitter changes its numbering."""
    if not path.is_file():
        return [f'{path}: no imitation record; start it with exemplar_pages.py record {path}']
    header = path.read_text(encoding='utf-8').split('\n', 1)[0].split('\t')
    if header != list(RECORD_COLUMNS):
        return [f'{path}: the header is {chr(9).join(RECORD_COLUMNS)}; add rows with exemplar_pages.py trace']
    found, cache, places, named = [], {}, folders(path), {}
    rows = read_rows(path)
    for row in rows:
        where = f"{path}:{row['line']}"
        if row['unit'] not in UNITS:
            found.append(f'{where}: unit is one of {", ".join(UNITS)}')
            continue
        if not key(row['draft_text']):
            found.append(f'{where}: draft_text carries the unit as it stands in the draft')
        refs = [r.strip() for r in row['exemplars'].split(';') if r.strip()]
        if len(refs) < 2:
            found.append(f'{where}: name two or more exemplar units separated by ;')
        files = []
        for ref in refs:
            try:
                _, file, _, _, _ = reference(ref, places)
            except ValueError as error:
                found.append(f'{where}: {error}')
            else:
                files.append(file)
                named[file.name] = file
        pieces = [piece for piece in row['exemplar_text'].split('‖') if key(piece)]
        if files and len(files) == len(refs) and (len(pieces) < len(refs) or any(
                not copied(piece, files, cache) for piece in pieces)):
            found.append(f'{where}: exemplar_text is no text of the units named; add the row with `trace`')
    return (found + reading_problems(path, [r for r in rows if r['unit'] in UNITS], named, cache))[:20]


def trace(path: Path, unit: str, location: str, draft: str, refs: list[str], taken: str = '') -> list[str]:
    if unit not in UNITS:
        return [f'unit is one of {", ".join(UNITS)}']
    if len(refs) < 2:
        return ['name two or more exemplar units with --from']
    texts, found, places = [], [], folders(path)
    opened = {(name, part) for kind, name, part, _ in logged(path) if kind == 'open'}
    cache = {}
    for ref in refs:
        try:
            name, named, part, _, _ = reference(ref, places)
            if (named.name, part.strip().lower()) not in opened:
                found.append(f'{ref}: print {part} of {name} with `exemplar_pages.py open "{part}" "{name}" '
                             f'--sentences --record {path}` and write the unit from its sentences')
                continue
            texts.append(resolve(ref, places, cache))
        except ValueError as error:
            found.append(str(error))
    if found:
        return found
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('\t'.join(RECORD_COLUMNS) + '\n', encoding='utf-8')
    flat = lambda t: ' '.join(t.replace('\t', ' ').split())
    row = [unit, flat(location), flat(draft), '; '.join(r.strip() for r in refs), ' ‖ '.join(map(flat, texts)), flat(taken)]
    # a unit traced again at the same location replaces its earlier row
    kept = [line for line in path.read_text(encoding='utf-8').splitlines()
            if line.split('\t')[:2] != [unit, flat(location)]]
    path.write_text('\n'.join(kept + ['\t'.join(row)]) + '\n', encoding='utf-8')
    return []


def part_map(pdf: Path) -> list[str]:
    rows = lines(pdf)
    found = []
    for name in ('abstract', 'introduction'):
        if (where := span(rows, name)):
            found.append(f'p. {rows[where[0]][0]}\t{name}')
    for i in headings(rows):
        found.append(f'p. {rows[i][0]}\t{rows[i][1]}')
    for kind in ('figure', 'table'):
        seen = set()
        for page, text in rows:
            if (m := caption(kind).match(text)) and m[1] not in seen:
                seen.add(m[1])
                found.append(f'p. {page}\t{text[:100]}')
    return found


def render(pdf, pages: list[int], folder: Path) -> list[Path]:
    """PNG files of PAGES; a library document gives the page images the library saved (slides), or its file's
    pages when the file is still where the library recorded it."""
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    if isinstance(pdf, LibraryDocument):
        with library_connection(pdf.library) as db:
            images = dict(db.execute('select page, image from layouts where doc = ?', (pdf.name,)).fetchall())
        if not images and pdf.path and Path(pdf.path).is_file():
            return render(Path(pdf.path), pages, folder)
        for page in pages:
            if images.get(page) and Path(images[page]).is_file():
                written.append(Path(shutil.copyfile(images[page], folder / f'{pdf.stem}-p{page}.png')))
        return written
    import pymupdf
    with pymupdf.open(pdf) as document:
        for page in pages:
            path = folder / f'{pdf.stem[:60]}-p{page}.png'
            document[page - 1].get_pixmap(dpi=110).save(path)
            written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('map').add_argument('pdfs', nargs='+', type=Path)
    opener = sub.add_parser('open')
    opener.add_argument('part')
    opener.add_argument('pdfs', nargs='+', type=Path)
    opener.add_argument('--render', type=Path)
    units = opener.add_mutually_exclusive_group()
    units.add_argument('--paragraphs', action='store_true')
    units.add_argument('--sentences', action='store_true')
    opener.add_argument('--record', type=Path, help='log the printed parts in the reading log of this record')
    reader = sub.add_parser('read')
    reader.add_argument('pdfs', nargs='+', type=Path)
    reader.add_argument('--record', type=Path, required=True)
    reader.add_argument('--pages', help='N-M: a page range of a long document')
    sub.add_parser('record').add_argument('path', type=Path)
    tracer = sub.add_parser('trace')
    tracer.add_argument('path', type=Path)
    tracer.add_argument('unit', nargs='?', choices=UNITS)
    tracer.add_argument('location', nargs='?')
    tracer.add_argument('draft', nargs='?')
    tracer.add_argument('--batch', type=Path, help='a TSV of unit, location, draft text, REFs separated by ; and taken')
    tracer.add_argument('--from', dest='refs', action='append', default=[], help='an exemplar unit FILE PART ¶P[.S]')
    tracer.add_argument('--taken', default='', help='what was taken: content, argument, expression, phrasing, words')
    beside = sub.add_parser('beside')
    beside.add_argument('path', type=Path)
    beside.add_argument('--unit', choices=UNITS)
    beside.add_argument('--location', default='')
    pruner = sub.add_parser('prune')
    pruner.add_argument('path', type=Path)
    pruner.add_argument('--document', type=Path, action='append', required=True,
                        help='a draft whose titles, paragraphs and sentences the kept rows carry')
    checker = sub.add_parser('check')
    checker.add_argument('path', type=Path)
    checker.add_argument('--document', type=Path, action='append', default=[],
                         help='a delivered draft whose every title, paragraph and sentence needs its row')
    args = parser.parse_args(argv)
    if args.command == 'record':
        if not args.path.exists():
            args.path.parent.mkdir(parents=True, exist_ok=True)
            args.path.write_text('\t'.join(RECORD_COLUMNS) + '\n', encoding='utf-8')
        print(args.path)
        return 0
    if args.command == 'trace':
        rows = ([(args.unit, args.location, args.draft, args.refs, args.taken)] if not args.batch else
                [(c[0], c[1], c[2], [r for r in c[3].split(';') if r.strip()], c[4])
                 for c in ((line.split('\t') + [''] * 5) for line in args.batch.read_text(encoding='utf-8').splitlines())
                 if c[0].strip()])
        found = [f'{location}: {problem}' for unit, location, draft, refs, taken in rows
                 for problem in trace(args.path, unit, location or '', draft or '', refs, taken)]
        print('\n'.join(found) if found else f'{args.path}: {len(rows)} rows added')
        return 1 if found else 0
    if args.command == 'beside':
        for row in read_rows(args.path):
            if (args.unit and row['unit'] != args.unit) or args.location.lower() not in row['draft_location'].lower():
                continue
            print(f"--- {row['unit']} {row['draft_location']}\nDRAFT     {row['draft_text']}")
            for ref, text in zip(row['exemplars'].split(';'), row['exemplar_text'].split('‖')):
                print(f'EXEMPLAR  [{ref.strip()}] {text.strip()}')
            log(args.path, 'beside', digest=digest(row))
        return 0
    if args.command in ('read', 'open', 'map'):
        missing = [str(pdf) for pdf in args.pdfs if source(pdf) is None]
        if missing:
            print('\n'.join(f'{name}: no such file and no library document of that ID, name or path; '
                             '`exemplars.py list` prints the IDs' for name in missing))
            return 2
        args.pdfs = [source(pdf) for pdf in args.pdfs]
    if args.command == 'read':
        for pdf in args.pdfs:
            rows = lines(pdf)
            pages = sorted({page for page, _ in rows})
            first, last = (map(int, args.pages.split('-')) if args.pages else (pages[0], pages[-1]))
            selected = [(page, text) for page, text in rows if first <= page <= last]
            print(f'===== {pdf} pp. {first}–{last} of {pages[-1]}' if isinstance(pdf, LibraryDocument) else
                  f'===== {pdf.name} pp. {first}–{last} of {pages[-1]}')
            for number, (page, text) in enumerate(paragraphs(selected), 1):
                print(f'(p. {page}) {text}')
            log(args.record, 'read', pdf.name, f'pages {first}-{last}')
            if note := unsaved(args.record, pdf):
                print(note)
        return 0
    if args.command == 'prune':
        present = {unit: set() for unit in UNITS}
        for document in args.document:
            for level, units in traced_units(document.read_text(encoding='utf-8'), document.suffix.lower()).items():
                present[level] |= {key(unit) for unit in units}
        record = args.path.read_text(encoding='utf-8').splitlines()
        rows = read_rows(args.path)
        kept = [row for row in rows if key(row['draft_text']) in present.get(row['unit'], set())]
        args.path.write_text('\n'.join([record[0], *(record[row['line'] - 1] for row in kept)]) + '\n', encoding='utf-8')
        print(f'{args.path}: {len(kept)} rows kept, {len(rows) - len(kept)} dropped')
        return 0
    if args.command == 'check':
        found = record_problems(args.path) + coverage_problems(
            args.path, [(str(d), d.read_text(encoding='utf-8')) for d in args.document])
        print('\n'.join(found) if found else f'{args.path}: complete')
        return 1 if found else 0
    status = 0
    for pdf in args.pdfs:
        print(f'===== {pdf if isinstance(pdf, LibraryDocument) else pdf.name}')
        if args.command == 'map':
            print('\n'.join(part_map(pdf)))
            continue
        rows = lines(pdf)
        try:
            where = span(rows, args.part)
        except ValueError as error:
            print(error)
            return 2
        if where is None:
            print(f'{args.part}: not found; `map` lists the parts this file prints')
            status = 1
            continue
        pages = sorted({rows[i][0] for i in range(*where)})
        print(f'pp. {pages[0]}–{pages[-1]}')
        selected = rows[where[0]:where[1]]
        if args.record and (args.paragraphs or args.sentences):
            log(args.record, 'open', pdf.name, args.part)
            if note := unsaved(args.record, pdf):
                print(note)
        if args.paragraphs or args.sentences:
            for number, (page, text) in enumerate(units_of(selected, args.part), 1):
                if args.paragraphs:
                    print(f'[{pdf.name} {args.part} ¶{number}] (p. {page}) {text}')
                else:
                    print('\n'.join(f'[{pdf.name} {args.part} ¶{number}.{i}] (p. {page}) {sentence}'
                                    for i, sentence in enumerate(sentences(text), 1)))
        else:
            print('\n'.join(text for _, text in selected if text != BREAK))
        if args.render:
            written = render(pdf, pages, args.render)
            print('\n'.join(str(path) for path in written))
            if len(written) < len(pages):
                print(f'{pdf.name}: no page image of {len(pages) - len(written)} of these pages; the library keeps '
                      'page images of slides only, and the file it was added from is gone')
    return status


if __name__ == '__main__':
    sys.exit(main())
