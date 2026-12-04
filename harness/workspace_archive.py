#!/usr/bin/env python3
"""Move finished work records into an archive by a reviewed manifest, and index result packages.

The manifest is a TSV with columns src, dst (paths relative to --root) and an optional category.

  refs MANIFEST [--scan DIR ...]   list kept text files that name a src path; exit 1 when any does
  move MANIFEST --log FILE         rename each src to dst; a missing src or an existing dst is skipped,
                                   logged and makes the exit code 1; FILE.undo.tsv gains a reverse row
                                   after each rename (apply it from the last row up)
  index DIR [--output FILE]        table of DIR's subdirectories with their report.md title
  context ENTRY [--depth N] [--budget CHARS] [--base DIR ...]
                                   the files a session reads from ENTRY: paths named in links or
                                   backticks, characters of the Markdown it opens to depth N, missing
                                   paths and older versions (draft-v20 while draft-v21 exists); exit 1
                                   when a path is missing or the Markdown exceeds the budget

Run refs first and repoint or keep the referenced items, then move. The procedure moved 2,009 Ruan
records on 2026-12-04 (work/ruan-archive/2026-12-04/records/verification/). --scan names the
directories to search; walking all of a large work/ on a network mount took 143 s, so name only the
live trees."""
import argparse
import csv
import datetime
import json
import os
import re
import sys
from pathlib import Path

TEXT = {'.md', '.qmd', '.tex', '.py', '.R', '.sh', '.json', '.tsv', '.csv', '.txt', '.toml', '.yml', '.yaml', '.bib'}
SKIP_DIRS = {'.git', '__pycache__', '.pixi', 'node_modules', '.cache'}
MAX_BYTES = 2_000_000


def read_manifest(path):
    with open(path, encoding='utf-8', newline='') as handle:
        rows = list(csv.DictReader(handle, delimiter='\t'))
    if not rows or not {'src', 'dst'} <= set(rows[0]):
        raise SystemExit(f'{path}: a TSV with src and dst columns is required')
    return rows


def refs(root, rows, scan):
    sources = sorted({row['src'].rstrip('/') for row in rows}, key=len, reverse=True)
    moving = {root / s for s in sources}

    def moved(path):
        return path in moving or any(parent in moving for parent in path.parents)

    # A source path counts only as a whole path: old matches old and old/file.md, never oldish/file.md.
    pattern = re.compile(r'(?<![\w./-])(' + '|'.join(re.escape(s) for s in sources) + r')(?=$|[/\s"\'`)\]>,;:])', re.M)
    hits = []
    for base in scan:
        for folder, names, files in os.walk(root / base):
            folder = Path(folder)
            names[:] = [n for n in names if n not in SKIP_DIRS and not moved(folder / n)]
            for name in files:
                path = folder / name
                if path.suffix not in TEXT or moved(path):
                    continue
                try:
                    if path.stat().st_size > MAX_BYTES:
                        continue
                    found = set(pattern.findall(path.read_text(encoding='utf-8', errors='replace')))
                except OSError:
                    continue
                hits += [(path.relative_to(root).as_posix(), src) for src in sorted(found)]
    return hits


def move(root, rows, log):
    """Rename each row; a source already at its destination counts as moved before, others as skipped.

    The undo journal gains a row right after each rename, so an interrupted run can still be reversed
    (apply it from the last row up)."""
    moved, skipped = 0, 0
    with open(log, 'w', encoding='utf-8') as out, \
            open(str(log) + '.undo.tsv', 'w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=['src', 'dst', 'category'], delimiter='\t')
        writer.writeheader()
        for row in rows:
            src, dst = root / row['src'], root / row['dst']
            if not os.path.lexists(src):
                kind = 'MOVED-BEFORE' if os.path.lexists(dst) else 'MISSING'
                out.write(f"{kind}\t{row['src']}\n"); skipped += kind == 'MISSING'; continue
            if os.path.lexists(dst):
                out.write(f"EXISTS\t{row['dst']}\n"); skipped += 1; continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.rename(src, dst)
            writer.writerow({'src': row['dst'], 'dst': row['src'], 'category': 'undo'})
            handle.flush()
            moved += 1
        out.write(f'DONE moved={moved} skipped={skipped} at {datetime.datetime.now().astimezone().isoformat()}\n')
    return moved, skipped


def index(directory):
    def order(name):
        return [int(part) if part.isdigit() else part for part in re.split(r'(\d+)', name)]
    lines = [f'# {directory.name} の索引（{datetime.date.today().isoformat()}）', '',
             '| パッケージ | 報告の題 | 報告の更新日 |', '|---|---|---|']
    for sub in sorted((p for p in directory.iterdir() if p.is_dir() and p.name not in SKIP_DIRS), key=lambda p: order(p.name)):
        report, title, when = sub / 'report.md', '', ''
        if report.is_file():
            title = next((line.lstrip('# ').strip() for line in report.read_text(encoding='utf-8', errors='replace').splitlines()
                          if line.startswith('#')), '')
            when = datetime.date.fromtimestamp(report.stat().st_mtime).isoformat()
        lines.append(f"| {sub.name} | {title.replace('|', '／')[:80]} | {when} |")
    return '\n'.join(lines) + '\n'


LINK = re.compile(r'\]\(([^)\s#]+)(?:#[^)]*)?\)')
CODE = re.compile(r'`([^`\s]+)`')
VERSION = re.compile(r'^(.*?v)(\d+)(\D.*)?$')
PLACEHOLDER = re.compile(r'(^|/)[A-Z]{2,}(-|/|$)')


def named_paths(text):
    names = [m.group(1) for m in LINK.finditer(text) if '://' not in m.group(1)]
    for m in CODE.finditer(text):
        token = m.group(1).rstrip('.,;:)）')
        if '/' in token and not any(c in token for c in '*|{}<>$=') and '://' not in token:
            names.append(token)
    return list(dict.fromkeys(names))


def newer_version(path):
    match = VERSION.match(path.name)
    if not match or not path.parent.is_dir():
        return None
    prefix, number, rest = match.group(1), int(match.group(2)), match.group(3) or ''
    newer = []
    for sibling in path.parent.iterdir():
        other = VERSION.match(sibling.name)
        if other and other.group(1) == prefix and (other.group(3) or '') == rest and int(other.group(2)) > number:
            newer.append((int(other.group(2)), sibling))
    return max(newer)[1] if newer else None


def context(entry, bases, depth=0, budget=40000):
    entry = entry.resolve()
    files, missing, older, seen = [], [], [], set()
    queue = [(entry, 0)]
    while queue:
        doc, level = queue.pop(0)
        if doc in seen:
            continue
        seen.add(doc)
        text = doc.read_text(encoding='utf-8', errors='replace')
        files.append((doc, len(text), level))
        ancestors = [d for d in doc.parents if any(d == b or d.is_relative_to(b) for b in bases)]
        named_dirs = []
        for name in named_paths(text):
            candidates = [doc.parent, *ancestors, *bases, *named_dirs]
            found = next((b / name for b in candidates if (b / name).exists()), None)
            if found is None:
                if not PLACEHOLDER.search(name):
                    missing.append((doc, name))
                continue
            found = found.resolve()
            named_dirs[:0] = [found, found.parent] if found.is_dir() else [found.parent]
            if (newer := newer_version(found)) is not None:
                older.append((doc, name, newer))
            if found.suffix == '.md' and found.is_file() and level < depth:
                queue.append((found, level + 1))
    total = sum(size for _, size, _ in files)
    return {'files': files, 'characters': total, 'missing': missing, 'older': older,
            'over_budget': total > budget}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest='command', required=True)
    r = sub.add_parser('refs'); r.add_argument('manifest'); r.add_argument('--scan', action='append', default=None)
    m = sub.add_parser('move'); m.add_argument('manifest'); m.add_argument('--log', required=True)
    i = sub.add_parser('index'); i.add_argument('directory', type=Path); i.add_argument('--output', type=Path)
    c = sub.add_parser('context'); c.add_argument('entry', type=Path)
    c.add_argument('--depth', type=int, default=0); c.add_argument('--budget', type=int, default=40000)
    c.add_argument('--base', type=Path, action='append', default=[])
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.command == 'refs':
        hits = refs(root, read_manifest(args.manifest), args.scan or ['.'])
        for path, src in hits:
            print(f'{path}\t{src}')
        return int(bool(hits))
    if args.command == 'move':
        moved, skipped = move(root, read_manifest(args.manifest), args.log)
        print(f'moved {moved} skipped {skipped}')
        return int(bool(skipped))
    if args.command == 'context':
        found = context(args.entry, [b.resolve() for b in args.base] or [root], args.depth, args.budget)
        for doc, size, level in found['files']:
            print(f'read\t{level}\t{size}\t{doc}')
        for doc, name in found['missing']:
            print(f'missing\t{doc.name}\t{name}')
        for doc, name, newer in found['older']:
            print(f'older\t{doc.name}\t{name}\tcurrent {newer.name}')
        print(json.dumps({'files': len(found['files']), 'characters': found['characters'],
                          'budget': args.budget, 'missing': len(found['missing']), 'older': len(found['older'])}))
        return int(bool(found['missing']) or found['over_budget'])
    text = index(args.directory)
    if args.output:
        args.output.write_text(text, encoding='utf-8')
    else:
        sys.stdout.write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
