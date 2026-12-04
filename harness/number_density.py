"""Count reported numbers per prose paragraph of a Markdown paper draft.

Field-journal prose carries one or two numbers per sentence and a handful per
paragraph; tables and notes carry the rest. Drafts written from a results
ledger drift into number dumps. This check lists every prose paragraph whose
count of reported numbers exceeds the limit.

Counted: numbers in prose (estimates, percentages, intervals, counts).
Skipped: headings, tables, display math, inline math, years 1900-2099,
legal citations (78 F.4th 595, 21 U.S.C. §841, slip op. at 6), units (per 10,000),
cross-references (Section 5.3, Table A4, Figure 2, Appendix B.6, equation (4)),
and citation years.

Usage: python -m harness.number_density FILE... [--max 4] [--intro-max 4] [--abstract-max 8]
Files whose name contains 'abstract' use --abstract-max (8) and 'intro' --intro-max (4). Exit 1 when a paragraph
exceeds its limit.
"""
import argparse
import re
import sys
from pathlib import Path

REFERENCE = re.compile(
    r'\b(?:Sections?|Tables?|Figures?|Appendix|Appendices|Panels?|Propositions?|'
    r'[Ee]quations?|columns?|rows?)\s+[A-Z]?\d+(?:\.\d+)*[a-z]?'
    r'(?:\s*(?:,|and|to|–|-)\s*[A-Z]?\d+(?:\.\d+)*[a-z]?)*')
EQUATION = re.compile(r'\(\d{1,2}\)')
INLINE_MATH = re.compile(r'\$[^$]+\$')
YEAR = re.compile(r'(?<![\d.,$])(?:19|20)\d{2}(?:[–-](?:19|20)?\d{2})?(?!\d|[.,]\d|%|\s?percent)')
LEGAL = re.compile(
    r'\d+\s+(?:F\.\s?(?:\d+(?:th|d))?|U\.S\.C?\.?|C\.F\.R\.|S\.\s?Ct\.|F\.\s?Supp\.(?:\s?\dd)?)\s*§*\s*[\d.()a-z]*'
    r'|§+\s*\d+[\w.()]*|slip op\. at \d+(?:[–-]\d+)?|No\. [\d-]+|\(\d+(?:th|st|nd|rd)? Cir\.[^)]*\)')
UNIT = re.compile(r'\bper\s+\d[\d,]*\b')
NUMBER = re.compile(r'(?<![\w.])[−+-]?\$?\d[\d,]*(?:\.\d+)?(?:\s?percent|%)?(?![\w])')


def paragraphs(text):
    block, start, in_math, fence = [], None, False, None
    for no, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        marker = re.match(r'(`{3,}|~{3,})', stripped)
        if fence or marker:
            # Fenced code is not a paragraph; the fence closes with the same character, at least as long.
            if fence is None:
                fence = marker[1]
                if block:
                    yield start, ' '.join(block)
                    block = []
            elif marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and stripped == marker[1]:
                fence = None
            continue
        if stripped.startswith('$$'):
            in_math = not (in_math or stripped.count('$$') >= 2 and len(stripped) > 2)
            if block:
                yield start, ' '.join(block)
                block = []
            continue
        if in_math:
            continue
        if not stripped or stripped.startswith(('#', '|')):
            if block:
                yield start, ' '.join(block)
                block = []
            continue
        if not block:
            start = no
        block.append(stripped)
    if block:
        yield start, ' '.join(block)


def count_numbers(paragraph):
    text = INLINE_MATH.sub(' ', paragraph)
    text = LEGAL.sub(' ', text)
    text = UNIT.sub(' ', text)
    text = REFERENCE.sub(' ', text)
    text = EQUATION.sub(' ', text)
    text = YEAR.sub(' ', text)
    return [m.group(0) for m in NUMBER.finditer(text)]


def check(path, limit):
    hits = []
    for line, para in paragraphs(Path(path).read_text(encoding='utf-8')):
        found = count_numbers(para)
        if len(found) > limit:
            hits.append((line, len(found), found))
    return hits


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('files', nargs='+')
    parser.add_argument('--max', type=int, default=4)
    parser.add_argument('--intro-max', type=int, default=4)
    parser.add_argument('--abstract-max', type=int, default=8)
    args = parser.parse_args(argv)
    status = 0
    for path in args.files:
        name = Path(path).name.lower()
        limit = (args.abstract_max if 'abstract' in name else
                 args.intro_max if 'intro' in name else args.max)
        for line, n, found in check(path, limit):
            status = 1
            print(f'{path}:{line}: {n} numbers (limit {limit}): {" ".join(found)}')
    return status


if __name__ == '__main__':
    sys.exit(main())
