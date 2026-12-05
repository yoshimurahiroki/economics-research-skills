#!/usr/bin/env python3
"""Open the same part of several exemplar documents side by side.

The writer reads each exemplar through and writes the draft section by section, paragraph by
paragraph and sentence by sentence with the corresponding units of several exemplars open next to
it (runtime/WRITING.md, Imitate exemplar documents). This script finds those units in the PDFs and
hands over their text and pages; it measures nothing and summarizes nothing.

  exemplar_pages.py map PDF...                      where each part starts: abstract, introduction,
                                                    numbered sections, figure and table captions, conclusion
  exemplar_pages.py open PART PDF... [--render DIR] [--paragraphs | --sentences]
                                                    the text of PART in each paper, one after another,
                                                    with the pages it spans; --paragraphs numbers its
                                                    paragraphs (¶1, ¶2 ...), --sentences numbers each
                                                    sentence within them (¶2.3); --render writes the
                                                    pages as PNG files to read the exhibits as printed
  exemplar_pages.py record PATH                     start an imitation record (TSV) at PATH
  exemplar_pages.py check PATH [--document DRAFT]   rows missing two saved exemplar units or one of the
                                                    five columns; with --document, every section,
                                                    paragraph and sentence of DRAFT needs its row

PART is abstract, introduction, conclusion, "figure N" (or 図N), "table N" (or 表N), "section WORDS" (the first
numbered section whose heading contains WORDS) or "page N" / "pages N-M" (a slide or a report page).
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# One row per section, paragraph or sentence of the draft. `exemplars` names two or more exemplar units
# separated by ';' (file, page, ¶ or ¶.sentence); the last five columns say what was taken from them.
RECORD_COLUMNS = ('unit', 'draft_location', 'exemplars', 'content', 'argument', 'expression', 'phrasing',
                  'vocabulary')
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


def lines(pdf: Path) -> list[tuple[int, str]]:
    """Text lines with their page; a line holding only ABSTRACT_START marks the first line of the abstract
    paragraph when the journal prints it without a heading."""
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
    raise ValueError(f'unknown part {part!r}')


FOOTNOTE = re.compile(r'^(?:[*†‡∗§¶\[©]|\d{1,3}[\u2009 ]+[A-Z]|(?:Correspondence|DOI|Received|Accepted)\b)')
FURNITURE = re.compile(r'Downloaded from|Terms and Conditions|All rights reserved|https?://doi\.org/\S+\s*$')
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
        if found and not SENTENCE_END.search(found[-1][1]):
            found[-1] = (found[-1][0], join(found[-1][1], text))
        else:
            found.append((page, text))
    return found


def sentences(text: str) -> list[str]:
    parts, start = [], 0
    for match in re.finditer(r'[.?!]["”’)]?\s+(?=[A-Z“"(])|[。．！？][」』）)]?', text):
        if ABBREVIATION.search(text[start:match.start() + 1]):
            continue
        parts.append(text[start:match.end()].strip())
        start = match.end()
    return parts + ([text[start:].strip()] if text[start:].strip() else [])


TEX_COMMAND = re.compile(r'\\[A-Za-z]+\*?(?:\[[^\]]*\])?')


def draft_units(text: str, suffix: str = '.md') -> dict[str, int]:
    """Sections, paragraphs and sentences of a draft, the units its imitation record covers. A section is a
    heading, a slide frame or a LaTeX section; a paragraph is a prose block or a list item; a sentence is each
    sentence of those and each title."""
    titles, blocks = [], []
    if suffix in ('.tex', '.qmd') and '\\begin{frame}' in text or suffix == '.tex':
        body = re.sub(r'(?m)%.*$', '', text.split('\\begin{document}')[-1])
        titles = re.findall(r'\\(?:begin\{frame\}(?:\[[^\]]*\])?|(?:sub)*section\*?|frametitle)\{([^{}]*)\}', body)
        body = re.sub(r'\\begin\{(?:tabular|table|figure|equation|align)\*?\}.*?\\end\{(?:tabular|table|figure|equation|align)\*?\}',
                      '\n\n', body, flags=re.S)
        body = re.sub(r'\\(?:begin\{frame\}(?:\[[^\]]*\])?|(?:sub)*section\*?|frametitle)\{[^{}]*\}', '\n\n', body)
        body = body.replace('\\item', '\n\n')
        body = re.sub(r'\\(?:begin|end)\{[^{}]*\}|\\(?:includegraphics|label|ref|cite[pt]?|src|url)(?:\[[^\]]*\])?\{[^{}]*\}', ' ', body)
        body = TEX_COMMAND.sub(' ', body).replace('{', ' ').replace('}', ' ')
        blocks = [' '.join(block.split()) for block in re.split(r'\n\s*\n', body)]
    else:
        body = re.sub(r'(?s)<!--.*?-->|```.*?```', '', text)
        for block in re.split(r'\n\s*\n', body):
            lines = [line.strip() for line in block.splitlines() if line.strip()]
            prose = []
            for line in lines:
                if line.startswith('#'):
                    titles.append(line.lstrip('#').strip())
                elif line.startswith('|') or line.startswith('!['):
                    continue
                elif re.match(r'^(?:[-*+]|\d+[.)])\s', line):
                    blocks.append(re.sub(r'^(?:[-*+]|\d+[.)])\s+', '', line))
                else:
                    prose.append(line)
            blocks.append(' '.join(prose))
    blocks = [block for block in blocks if re.search(r'\w', block)]
    return {'section': len(titles), 'paragraph': len(blocks),
            'sentence': len(titles) + sum(len(sentences(block)) for block in blocks)}


def coverage_problems(path: Path, documents: list[tuple[str, str]]) -> list[str]:
    """Each delivered document has a record row for every one of its sections, paragraphs and sentences.
    Documents built from one structure (one deck per region) share rows, so the largest one sets the count."""
    if not path.is_file() or not documents:
        return []
    rows = [line.split('\t', 1)[0].strip() for line in path.read_text(encoding='utf-8').splitlines()[1:] if line.strip()]
    found = []
    for name, text in documents:
        units = draft_units(text, Path(name).suffix.lower())
        found += [f'{path}: {rows.count(level)} {level} rows for the {units[level]} {level}s of {name}; record each '
                  f'{level} with the exemplar units it was written beside'
                  for level in UNITS if rows.count(level) < units[level]]
    return found[:3] if found else []


def record_problems(path: Path) -> list[str]:
    """What an imitation record lacks: each row names its unit, location, two or more exemplar units whose
    files are saved (beside the record, in exemplars/ or in data/literatures) and the five things taken; the
    record has rows at the section, paragraph and sentence levels."""
    if not path.is_file():
        return [f'{path}: no imitation record; start it with exemplar_pages.py record {path}']
    rows = [line.split('\t') for line in path.read_text(encoding='utf-8').splitlines()[1:] if line.strip()]
    folders = [path.parent, path.parent / 'exemplars', *(parent / 'data/literatures' for parent in path.resolve().parents)]
    found, levels = [], set()
    for number, row in enumerate(rows, 2):
        row += [''] * (len(RECORD_COLUMNS) - len(row))
        entry = dict(zip(RECORD_COLUMNS, (cell.strip() for cell in row)))
        if entry['unit'] not in UNITS:
            found.append(f'{path}:{number}: unit is one of {", ".join(UNITS)}')
            continue
        levels.add(entry['unit'])
        units = [unit.strip() for unit in entry['exemplars'].split(';') if unit.strip()]
        if len(units) < 2:
            found.append(f'{path}:{number}: name two or more exemplar units separated by ;')
        for unit in units:
            name = unit.split()[0]
            if not any((folder / name).is_file() for folder in folders):
                found.append(f'{path}:{number}: {name} is no saved exemplar; save it beside the record, in exemplars/ '
                             'or in data/literatures')
        empty = [column for column in RECORD_COLUMNS[1:] if not entry[column]]
        if empty:
            found.append(f'{path}:{number}: fill {", ".join(empty)}')
    found += [f'{path}: no {level} row; record each {level} of the draft with its exemplar units'
              for level in UNITS if level not in levels]
    return found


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


def render(pdf: Path, pages: list[int], folder: Path) -> list[Path]:
    import pymupdf
    folder.mkdir(parents=True, exist_ok=True)
    written = []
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
    sub.add_parser('record').add_argument('path', type=Path)
    checker = sub.add_parser('check')
    checker.add_argument('path', type=Path)
    checker.add_argument('--document', type=Path, action='append', default=[],
                         help='a delivered draft whose every section, paragraph and sentence needs a row')
    args = parser.parse_args(argv)
    if args.command == 'record':
        if not args.path.exists():
            args.path.parent.mkdir(parents=True, exist_ok=True)
            args.path.write_text('\t'.join(RECORD_COLUMNS) + '\n', encoding='utf-8')
        print(args.path)
        return 0
    if args.command == 'check':
        found = record_problems(args.path) + coverage_problems(
            args.path, [(str(d), d.read_text(encoding='utf-8')) for d in args.document])
        print('\n'.join(found) if found else f'{args.path}: complete')
        return 1 if found else 0
    status = 0
    for pdf in args.pdfs:
        print(f'===== {pdf.name}')
        if args.command == 'map':
            print('\n'.join(part_map(pdf)))
            continue
        rows = lines(pdf)
        where = span(rows, args.part)
        if where is None:
            print(f'{args.part}: not found; `map` lists the parts this file prints')
            status = 1
            continue
        pages = sorted({rows[i][0] for i in range(*where)})
        print(f'pp. {pages[0]}–{pages[-1]}')
        selected = rows[where[0]:where[1]]
        if args.paragraphs or args.sentences:
            for number, (page, text) in enumerate(paragraphs(selected), 1):
                if args.paragraphs:
                    print(f'¶{number} (p. {page}) {text}')
                else:
                    print('\n'.join(f'¶{number}.{i} (p. {page}) {sentence}'
                                    for i, sentence in enumerate(sentences(text), 1)))
        else:
            print('\n'.join(text for _, text in selected if text != BREAK))
        if args.render:
            print('\n'.join(str(path) for path in render(pdf, pages, args.render)))
    return status


if __name__ == '__main__':
    sys.exit(main())
