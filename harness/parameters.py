#!/usr/bin/env python3
"""Standard parameter values with their fetched sources.

A direction question gets a signed number for the named case from standard parameter values
(ECONOMIST stage 6). This registry holds those values. An entry is admitted only with the source
it was read from: the citation, the page, the URL that was fetched, the fetch date and the
verbatim sentence or table cell carrying the number. Values recalled without a fetched source
stay out.

  parameters.py find WORDS...        entries whose quantity, setting or tags contain every word
  parameters.py show ID              one entry as JSON
  parameters.py check                every entry is complete and its quote carries its value
  parameters.py add FILE.json        validate entries (a list or one object) and add them
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REGISTRY = Path(__file__).resolve().parents[1] / 'registry/parameters.json'
FIELDS = ('id', 'quantity', 'value', 'unit', 'setting', 'design', 'citation', 'page', 'url', 'fetched', 'quote')
DATE = re.compile(r'\d{4}-\d{2}-\d{2}$')
NUMBER = re.compile(r'(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+')


def load(path: Path | None = None) -> list[dict]:
    path = path or REGISTRY
    return json.loads(path.read_text(encoding='utf-8'))['parameters'] if path.is_file() else []


def save(entries: list[dict], path: Path | None = None) -> None:
    path = path or REGISTRY
    body = {'parameters': sorted(entries, key=lambda e: e['id'])}
    path.write_text(json.dumps(body, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def numbers(text: str) -> set[float]:
    """Magnitudes written in the text: 13,200,000 and .41 read as 13200000 and 0.41."""
    return {float(m.group().replace(',', '')) for m in NUMBER.finditer(text)}


def problems(entry: dict) -> list[str]:
    key = entry.get('id', '?')
    found = [f'{key}: fill {field}' for field in FIELDS if entry.get(field) in (None, '', [])]
    if found:
        return found
    if not str(entry['url']).startswith(('http://', 'https://')):
        found.append(f'{key}: url is the fetched http(s) address')
    if not DATE.match(str(entry['fetched'])):
        found.append(f'{key}: fetched is the fetch date YYYY-MM-DD')
    value = entry['value']
    wanted = [value] if isinstance(value, (int, float, str)) else list(value)
    written = numbers(entry['quote'])
    missing = [v for v in wanted if abs(float(str(v).replace('−', '-'))) not in written]
    if missing:
        found.append(f'{key}: the quote carries the value {missing[0]} as written in the source')
    return found


def find(words: list[str], entries: list[dict]) -> list[dict]:
    words = [w.lower() for w in words]
    def text(e: dict) -> str:
        return ' '.join(str(e.get(k, '')) for k in ('id', 'quantity', 'setting', 'design', 'tags', 'unit')).lower()
    return [e for e in entries if all(w in text(e) for w in words)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('find').add_argument('words', nargs='+')
    sub.add_parser('show').add_argument('id')
    sub.add_parser('check')
    sub.add_parser('add').add_argument('file', type=Path)
    args = parser.parse_args(argv)
    entries = load()
    if args.command == 'find':
        for e in find(args.words, entries):
            print(f"{e['id']}\t{e['quantity']}\t{e['value']} {e['unit']}\t{e['setting']}\t{e['citation']}, p. {e['page']}")
        return 0
    if args.command == 'show':
        match = [e for e in entries if e['id'] == args.id]
        if not match:
            print(f'no parameter {args.id}; parameters.py find WORDS lists ids', file=sys.stderr)
            return 1
        print(json.dumps(match[0], ensure_ascii=False, indent=2))
        return 0
    if args.command == 'check':
        found = [p for e in entries for p in problems(e)]
        ids = [e.get('id') for e in entries]
        found += [f'{i}: listed twice' for i in sorted({i for i in ids if ids.count(i) > 1})]
        print('\n'.join(found) if found else f'{len(entries)} parameters complete')
        return 1 if found else 0
    new = json.loads(args.file.read_text(encoding='utf-8'))
    new = new if isinstance(new, list) else [new]
    known = {e['id'] for e in entries}
    found = [p for e in new for p in problems(e)] + [f"{e['id']}: id exists" for e in new if e.get('id') in known]
    if found:
        print('\n'.join(found), file=sys.stderr)
        return 1
    save(entries + new)
    print(f'added {len(new)}; {len(entries) + len(new)} parameters')
    return 0


if __name__ == '__main__':
    sys.exit(main())
