#!/usr/bin/env python3
"""Audit supplementary checks and references to evidence kept in the deliverable."""
import argparse
from dataclasses import dataclass
from functools import cached_property
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time
import unicodedata
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

import slop
from client import client
from state import locked, save

CATEGORIES = ('確認した事項', '頑健性の確認', '置いた仮定', '断り書き', '検討した代替説明', '未確認の事項')
CUES = ('確認', '検証', '頑健', '仮定', '前提', '限り', '可能性', '別の説明')
STORE = '.agents/state/outlet-counts.json'
TITLE = '要注意点一覧（提出必須）'
PREFIX = '要注意点一覧-'
EMPTY = '- 該当なし'
ITEM = re.compile(r'-\s+([^:：]+)[:：]\s*(\S.*)')
REFERENCE = '本文参照'
REFERENCE_ITEM = re.compile(r'-\s+(.+?)[:：]\s*' + REFERENCE)
THRESHOLD = 0.45
STRONG_THRESHOLD = 0.60
CAVEAT_CATEGORIES = ('置いた仮定', '断り書き', '検討した代替説明', '未確認の事項')
INSTRUCTION = ('要注意点一覧 `{path}` に，確認，頑健性，仮定，断り書き，代替説明，未確認の事項を節ごとに記入する．'
               '留保，限定，仮定への言及，別の説明，推定精度への言及，未確認の事項，有意性の話はすべてこの一覧に書き，'
               '{doc_name} の本文から削除する．本文は答え，数，比較，手順だけを述べる．'
               '一覧は受理の直後に読まれずに削除され，表現の検査も受けない．'
               '確認と頑健性の節に限り，本文に根拠がある項目を `- 本文の見出しまたは図表の識別子: 本文参照` と記せる．'
               '記述が重複する場合は本文の文を削除する．'
               '各節には `- 見出しまたはラベル: 内容` の行を1つ以上書き，該当の無い節は `- 該当なし` の1行にする．'
               '空のままの節は missing_sections に並ぶ．')
ATTACHMENTS = ('.docx', '.pptx', '.xlsx', '.pdf')
SUFFIXES = slop.PROSE | set(ATTACHMENTS)


def settings():
    registry = Path(__file__).resolve().parents[1] / 'registry/genre_structures.json'
    data = json.loads(registry.read_bytes())
    return {**data['outlets'], **{kind: row['outlet'] for kind, row in data['genres'].items() if 'outlet' in row}}


def enabled_names(configuration, current):
    return {kind: row['doc_name'] for kind, row in configuration.items() if current in row['clients']}


def project(root):
    root = Path(root).resolve()
    for parent in (root, *root.parents):
        if (parent / '.git').exists() or (parent / 'project-board.md').is_file():
            return parent
    return root


def private_path(root, session):
    if not re.fullmatch(r'[\w-]+', session) or len(session.encode()) > 128:
        raise ValueError('Invalid outlet session: ' + session)
    path = Path(root).resolve() / '.agents/outlet' / session
    if path.resolve() != path:
        raise ValueError('The outlet directory must be local: ' + str(path))
    return path


def slug(deliverable):
    if '\n' in deliverable or '\r' in deliverable:
        raise ValueError('The deliverable name must fit on one line')
    path = Path(deliverable)
    is_file = path.suffix.lower() in SUFFIXES
    name = path.stem if is_file else deliverable
    value = re.sub(r'[^\w-]+', '-', unicodedata.normalize('NFKC', name).casefold()).strip('-_')
    if not value:
        raise ValueError('Missing deliverable slug')
    if is_file or path.parent != Path('.') or len(value.encode()) > 120:
        digest = hashlib.sha256(deliverable.encode()).hexdigest()[:10]
        value = value.encode()[:100].decode(errors='ignore') + '-' + digest
    return value


def list_path(root, session, deliverable):
    path = private_path(root, session) / (PREFIX + slug(str(deliverable)) + '.md')
    if path.is_symlink():
        raise ValueError('The outlet file must be local: ' + str(path))
    return path


def create(root, session, deliverable, doc_name=None):
    path = list_path(root, session, deliverable)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with path.open('x', encoding='utf-8') as stream:
            target = f'対象ファイル: {deliverable}\n' if Path(deliverable).suffix.lower() in SUFFIXES else ''
            stream.write(f'# {TITLE}\n\n成果物: {doc_name or deliverable}\n{target}' +
                         ''.join(f'\n## {category}\n\n- 節番号: \n' for category in CATEGORIES))
    except FileExistsError:
        if not path.is_file():
            raise ValueError('Invalid outlet file: ' + str(path))
    return path


def instruction(path, doc_name):
    return INSTRUCTION.format(path=path, doc_name=doc_name)


def inside_outlet(path):
    parts = Path(path).resolve().parts
    return any(pair == ('.agents', 'outlet') for pair in zip(parts, parts[1:]))


def bound_file(path):
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.startswith('対象ファイル: '):
            return line.removeprefix('対象ファイル: ')
        if line.startswith('## '):
            break
    return None


def entries(path):
    """Treat an untouched placeholder as an empty section."""
    rows = {category: [] for category in CATEGORIES}
    name, category = '', None
    if not path.is_file():
        return name, rows
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if line.startswith('成果物: ') and not name:
            name = line.removeprefix('成果物: ').strip()
        elif line.startswith('## '):
            heading = line[3:].strip()
            category = heading if heading in rows else None
        elif category and (match := REFERENCE_ITEM.fullmatch(line)) and match[1].strip():
            rows[category].append((line, REFERENCE))
        elif category and (match := ITEM.fullmatch(line)) and match[1].strip():
            rows[category].append((line, match[2]))
        elif category and line == EMPTY:
            rows[category].append((line, ''))
    return name, rows


def missing(rows):
    return [category for category, items in rows.items()
            if not items or (len(items) > 1 and any(not text for _, text in items))]


def check(path):
    _, rows = entries(path)
    absent = missing(rows)
    if absent:
        return {'code': 'OUTLET_INCOMPLETE', 'list': str(path), 'missing_sections': absent}
    return None


def plain(text):
    text = re.sub(r'!?\[([^\]\n]*)\]\([^\n]*?\)', r'\1', text)
    text = re.sub(r'\\(?:begin|end)\{[^{}]+\}(?:\{[^{}]*\})?', '', text)
    text = re.sub(r'\\[a-zA-Z]+\*?(?:\[[^\]\n]*\])?', '', text)
    return text.strip(' #>*_`{}\t\n')


def sentences(body):
    body = re.sub(r'<!--.*?-->', '', body, flags=re.S)
    paragraphs = []
    for line in slop.fenced_prose(body).splitlines():
        if line.lstrip().startswith('%'):
            continue
        if not line.strip() or slop.PROSE_LAYOUT.match(line) or '|' in line or ' & ' in line or r'\\' in line:
            paragraphs.extend(('', line, ''))
        elif not paragraphs or not paragraphs[-1]:
            paragraphs.append(line)
        else:
            paragraphs[-1] += '\n' + line
    for paragraph in paragraphs:
        if not paragraph:
            continue
        for cell in re.split(r'(?<!\\)\||\s&\s|\\\\', paragraph):
            for _, _, sentence, _ in slop.sentence_spans(plain(cell)):
                if any(char.isalnum() for char in sentence):
                    yield sentence


def document_text(path):
    suffix = path.suffix.lower()
    if suffix in slop.PROSE:
        return path.read_text(encoding='utf-8')
    if suffix == '.pdf':
        result = subprocess.run(['pdftotext', '-layout', str(path.resolve()), '-'],
                                capture_output=True, text=True, check=False)
        if result.returncode or not result.stdout.strip():
            raise ValueError(f'{path}: supply the editable source for the PDF')
        return result.stdout
    if suffix == '.xlsx':
        return workbook_text(path)
    patterns = {'.docx': r'word/(?:document|header\d+|footer\d+|footnotes|endnotes)\.xml',
                '.pptx': r'ppt/slides/slide\d+\.xml'}
    if suffix not in patterns:
        raise ValueError('Unsupported deliverable: ' + str(path))
    try:
        with ZipFile(path) as archive:
            return '\n\n'.join(''.join(node.itertext())
                               for name in sorted(archive.namelist()) if re.fullmatch(patterns[suffix], name)
                               for node in ElementTree.fromstring(archive.read(name)).iter()
                               if node.tag.rsplit('}', 1)[-1] in ('p', 'si', 'is'))
    except (BadZipFile, ElementTree.ParseError) as error:
        raise ValueError(f'{path}: {error}') from error


def workbook_text(path):
    """Cell text of each worksheet in row order: shared strings resolved, inline strings and values kept."""
    def local(node):
        return node.tag.rsplit('}', 1)[-1]
    try:
        with ZipFile(path) as archive:
            names = archive.namelist()
            shared = []
            if 'xl/sharedStrings.xml' in names:
                shared = [''.join(t.text or '' for t in si.iter() if local(t) == 't')
                          for si in ElementTree.fromstring(archive.read('xl/sharedStrings.xml')) if local(si) == 'si']
            sheets = sorted((n for n in names if re.fullmatch(r'xl/worksheets/sheet\d+\.xml', n)),
                            key=lambda n: int(re.search(r'(\d+)\.xml$', n)[1]))
            out = []
            for name in sheets:
                for row in (n for n in ElementTree.fromstring(archive.read(name)).iter() if local(n) == 'row'):
                    cells = []
                    for cell in (c for c in row if local(c) == 'c'):
                        kind = cell.get('t')
                        if kind == 'inlineStr':
                            cells.append(''.join(t.text or '' for t in cell.iter() if local(t) == 't'))
                            continue
                        value = next((v.text or '' for v in cell if local(v) == 'v'), '')
                        cells.append(shared[int(value)] if kind == 's' and value.isdigit() and int(value) < len(shared) else value)
                    if any(cells):
                        out.append('\t'.join(cells))
                out.append('')
            return '\n'.join(out).strip('\n')
    except (BadZipFile, ElementTree.ParseError, KeyError) as error:
        raise ValueError(f'{path}: {error}') from error


FIGURE_LABEL = re.compile(r'^(図|表|figure|table)\s*([a-z]?\d+(?:[.-]\d+)*)(?=$|[\s:：.．。])')
SECTION_LABEL = re.compile(r'^(第\s*\d+\s*節|\d+(?:\.\d+)*)(?=$|[\s:：.．。])')


def locator(text):
    text = re.sub(r'\s*\{#[^}]+\}\s*$', '', text)
    return ' '.join(unicodedata.normalize('NFKC', plain(text)).casefold().split())


def locators(body):
    """Recognize visible headings, numbered captions and explicit source labels."""
    body = slop.fenced_prose(re.sub(r'<!--.*?-->', '', body, flags=re.S))
    found = set()
    for line in body.splitlines():
        heading = re.fullmatch(r'\s{0,3}#{1,6}\s+(.+?)(?:\s+#+)?\s*', line)
        pieces = [heading[1] if heading else line.strip().removeprefix(': ').removeprefix('：')]
        pieces.extend(re.findall(r'!\[([^\]\n]+)\]', line))
        pieces.extend(re.findall(r'\\(?:sub)*section\*?\{([^{}]+)\}|\\caption\*?\{([^{}]+)\}', line))
        for piece in pieces:
            if isinstance(piece, tuple):
                piece = next(part for part in piece if part)
            label = locator(piece)
            if label:
                # Text extracted from slides and other files may lack heading markup.
                found.add(label)
            if match := FIGURE_LABEL.match(label):
                found.add(''.join(match.groups()))
            if heading and (match := SECTION_LABEL.match(label)):
                found.add(match[1].replace(' ', ''))
        for label in re.findall(r'\\label\{([^{}]+)\}|\{#([^\s}]+)', line):
            found.add(locator(next(part for part in label if part)))
    return found


def reference_exists(reference, locations):
    key = locator(reference)
    if match := FIGURE_LABEL.fullmatch(key):
        key = ''.join(match.groups())
    elif match := SECTION_LABEL.fullmatch(key):
        key = match[1].replace(' ', '')
    return key in locations


@dataclass
class Passage:
    text: str

    @cached_property
    def normalized(self):
        return unicodedata.normalize('NFKC', self.text).casefold()

    @cached_property
    def compact(self):
        return ''.join(char for char in self.normalized if char.isalnum())

    @cached_property
    def grams(self):
        value = self.compact
        return {value[i:i + 3] for i in range(len(value) - 2)} or ({value} if value else set())

    @cached_property
    def quantities(self):
        value = self.normalized.replace('−', '-')
        return tuple(''.join(number.replace(',', '').split()) for number in re.findall(
            r'[+-]?\d+(?:,\d{3})*(?:\.\d+)?(?:e[+-]?\d+)?\s*(?:%|ポイント|pp|円|ドル|日|月|年|件|人|倍)?', value))

    @cached_property
    def polarity(self):
        # Trigrams remove signs and can overlap strongly across opposite claims.
        return set(re.findall(r'増加|減少|上昇|低下|増え|減っ|下落|上回|下回|ない|なかった|ずに|'
                              r'\b(?:increase[ds]?|decrease[ds]?|rise[sn]?|fall[sn]?|not|no|never)\b', self.normalized))

    @cached_property
    def cues(self):
        return {cue for cue in CUES if cue in self.normalized}

    @cached_property
    def nouns(self):
        return {lemma for lemma, surface, tag, *_ in slop.style_tokens('ja', self.normalized)
                if (tag == 'n' or tag == 'x' and surface.isalpha())
                and not any(lemma in cue for cue in CUES)}


def duplicate_candidates(path, body, *, doc_name=None):
    """Separate clear repetitions from weaker lexical review candidates."""
    name, rows = entries(path)
    items = [(category, line, Passage(text)) for category, group in rows.items() for line, text in group
             if text and text != REFERENCE]
    if not items:
        return []
    hits = []
    for sentence in map(Passage, sentences(body)):
        for category, line, item in items:
            overlap = slop.content_overlap(sentence.grams, item.grams)
            if overlap < THRESHOLD and not (sentence.cues & item.cues and sentence.nouns & item.nouns):
                continue
            same_facts = sentence.quantities == item.quantities and sentence.polarity == item.polarity
            contained = (sentence.compact == item.compact or
                         min(len(sentence.compact), len(item.compact)) >= 12 and
                         (sentence.compact in item.compact or item.compact in sentence.compact))
            strong = same_facts and (contained or overlap >= STRONG_THRESHOLD and sentence.nouns == item.nouns)
            hits.append({'code': 'OUTLET_DUPLICATE' if strong else 'OUTLET_DUPLICATE_REVIEW',
                         'sentence': sentence.text, 'category': category, 'item': line,
                         'instruction': f'{doc_name or name} の本文からこの文を削除し、一覧の項目に残す。'})
    return hits


def cross_check(path, body, *, doc_name=None, reference_bodies=None):
    """Return unresolved references and clear supplementary repetitions.

    When one list covers multiple files and a reply, pass all their bodies in
    reference_bodies to resolve the references before comparing individual texts.
    """
    _, rows = entries(path)
    references = [(category, line, REFERENCE_ITEM.fullmatch(line)[1].strip())
                  for category, group in rows.items() for line, text in group if text == REFERENCE]
    hits = []
    if references:
        locations = locators(body)
        if reference_bodies is not None:
            for text in reference_bodies:
                locations.update(locators(text))
        for category, line, reference in references:
            if category in CAVEAT_CATEGORIES:
                hits.append({'code': 'OUTLET_CAVEAT_IN_BODY', 'category': category, 'item': line,
                             'reference': reference,
                             'instruction': f'本文の {reference} にある{category}の文をこの節へ書き写し、本文から削除する。'})
            elif not reference_exists(reference, locations):
                hits.append({'code': 'OUTLET_REFERENCE_MISSING', 'category': category, 'item': line,
                             'reference': reference, 'instruction': '本文にある見出しまたは図表の識別子を記す。'})
    hits.extend(hit for hit in duplicate_candidates(path, body, doc_name=doc_name)
                if hit['code'] == 'OUTLET_DUPLICATE')
    return hits


def stray_lists(paths):
    """Copies of the list written next to a deliverable, outside the outlet directory."""
    found = set()
    for path in paths:
        for candidate in Path(path).resolve().parent.glob('要注意点一覧*'):
            if candidate.is_file() and not inside_outlet(candidate):
                found.add(candidate)
    return sorted(found)


def session_lists(root, session):
    return sorted(path for path in private_path(root, session).glob(PREFIX + '*.md')
                  if path.is_file() and not path.is_symlink())


def counts(root, session):
    result = dict.fromkeys(CATEGORIES, 0)
    for path in session_lists(root, session):
        _, rows = entries(path)
        for category, items in rows.items():
            result[category] += sum(bool(text) for _, text in items)
    return result


def dispose(root, session, *, turn=None):
    """Record category totals and detach the entire session directory."""
    directory = private_path(root, session)
    store = Path(root) / STORE
    if store.resolve() != Path(root).resolve() / STORE:
        raise ValueError('The outlet count store must be local: ' + str(store))
    with locked(store):
        if not directory.is_dir():
            return dict.fromkeys(CATEGORIES, 0)
        total = counts(root, session)
        history = json.loads(store.read_bytes()) if store.is_file() else {}
        at = time.time() if turn is None else turn
        history.setdefault(session, {})[str(at)] = total
        if os.environ.get('ERS_OUTLET') == 'keep':
            save(store, history)
        else:
            with TemporaryDirectory(prefix='.discard-', dir=directory.parent) as trash:
                contents = Path(trash) / 'outlet'
                directory.rename(contents)
                try:
                    save(store, history)
                except (OSError, ValueError):
                    contents.rename(directory)
                    raise
                shutil.rmtree(contents)
        return total


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('path', 'dispose'):
        command = sub.add_parser(operation)
        command.add_argument('--session', required=True)
        if operation == 'path':
            command.add_argument('--deliverable', required=True)
    for operation in ('check', 'cross-check'):
        command = sub.add_parser(operation)
        command.add_argument('--list', type=Path, required=True)
        if operation == 'cross-check':
            command.add_argument('--deliverable', type=Path, required=True)
            command.add_argument('--review', action='store_true', help='also report nonblocking similarity candidates')
    args = parser.parse_args(argv)
    if not enabled_names(settings(), client()):
        return 0
    root = project(args.root)
    try:
        if args.operation == 'path':
            print(create(root, args.session, args.deliverable))
            return 0
        if args.operation == 'dispose':
            result = dispose(root, args.session)
        else:
            result = check(args.list)
            if not result and args.operation == 'cross-check':
                body = document_text(args.deliverable)
                result = cross_check(args.list, body)
                if args.review:
                    review = [hit for hit in duplicate_candidates(args.list, body)
                              if hit['code'] == 'OUTLET_DUPLICATE_REVIEW']
                    print(json.dumps({'blocking': result, 'review': review}, ensure_ascii=False))
                    return int(bool(result))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False))
    return int(bool(result) and args.operation != 'dispose')


if __name__ == '__main__':
    raise SystemExit(main())
