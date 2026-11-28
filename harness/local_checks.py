#!/usr/bin/env python3
"""Local checks and exact snapshot writing using Python's standard library.

Text matches use NFKC/casefold views mapped to raw source coordinates. Snapshot writes
stage exact bytes before an atomic no-overwrite directory rename.
"""
import argparse
from bisect import bisect_left, bisect_right
import ctypes
import errno
import hashlib
import html
import importlib
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import sys
import unicodedata


MAX_BYTES = 16 * 1024 * 1024
TEXT_SUFFIXES = {'.txt', '.md', '.tex', '.bib', '.csv', '.tsv', '.json', '.yaml', '.yml', '.rst', '.html', '.xml', '.py', '.r', '.jl', '.sql', '.sh', '.toml', '.js', '.ts', '.css', '.qmd', '.svg', '.ipynb', '.do', '.ado', '.m', '.c', '.cpp', '.h'}


class GateError(ValueError):
    pass

def require(condition, message):
    if not condition:
        raise GateError(message)


def lock_fd(fd):
    """One nonblocking OS-owned lock; closing the descriptor releases it."""
    if sys.platform == 'win32':
        import msvcrt
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise BlockingIOError(exc.errno, 'writer active') from exc
            raise
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def windows_extended_path(path):
    value = str(Path(path).absolute())
    if value.startswith('\\\\?\\'):
        return value
    if value.startswith('\\\\'):
        return '\\\\?\\UNC\\' + value[2:]
    return '\\\\?\\' + value


def _windows_move(source, target, replace=False):
    move = ctypes.WinDLL('kernel32', use_last_error=True).MoveFileExW
    move.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong]
    move.restype = ctypes.c_int
    # No cross-volume copy fallback; retain atomic same-volume rename semantics.
    if not move(windows_extended_path(source), windows_extended_path(target), 8 | int(replace)):
        number = ctypes.get_last_error()
        if number in (80, 183):
            raise FileExistsError(errno.EEXIST, 'destination exists', str(target))
        raise ctypes.WinError(number)


def sync_directory(path):
    # Windows namespace writes below use MOVEFILE_WRITE_THROUGH, not a directory
    # fd (unsupported by the Windows CRT). File contents are fsynced first.
    if sys.platform != 'win32':
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def replace_path(source, target):
    if sys.platform == 'win32':
        _windows_move(source, target, replace=True)
    else:
        os.replace(source, target)


def publish_file(source, target):
    if sys.platform == 'win32':
        _windows_move(source, target)
    else:
        os.link(source, target, follow_symlinks=False)

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')

def sha(data):
    if isinstance(data, FileSnapshot):
        for _ in data.chunks():
            pass
        return data.sha256
    return hashlib.sha256(data).hexdigest()

class FileSnapshot(io.BufferedIOBase):
    """Read-only, versioned file content with bounded text access."""
    snapshot_kind = 'fixed-file-v1'

    def __init__(self, path, size, digest):
        super().__init__()
        self.path, self.size, self.sha256 = Path(path).absolute(), size, digest
        self.position = 0

    def __len__(self):
        return self.size

    def readable(self):
        return True

    def writable(self):
        return False

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        self._checkClosed()
        require(type(offset) is int and type(whence) is int, 'invalid snapshot seek')
        position = offset + (self.position if whence == 1 else self.size if whence == 2 else 0)
        require(type(offset) is int and whence in (0, 1, 2) and position >= 0, 'invalid snapshot seek')
        self.position = position
        return position

    def __getitem__(self, key):
        if isinstance(key, int):
            start = key if key >= 0 else self.size + key
            require(0 <= start < self.size, 'snapshot index outside file')
            return self[start:start + 1][0]
        require(isinstance(key, slice) and key.step in (None, 1), 'invalid snapshot slice')
        start, end, _ = key.indices(self.size)
        require(end - start <= MAX_BYTES, 'text or inspection range exceeds byte budget')
        with _open_regular(self.path) as handle:
            handle.seek(start)
            return handle.read(max(0, end - start))

    def read(self, size=-1):
        self._checkClosed()
        require(size is None or type(size) is int, 'invalid snapshot parsing size')
        size = max(0, self.size - self.position) if size is None or size < 0 else size
        data = self[self.position:self.position + size]
        self.position += len(data)
        return data

    def startswith(self, prefix):
        return self[:len(prefix)] == prefix

    def chunks(self):
        value, size = hashlib.sha256(), 0
        with _open_regular(self.path) as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b''):
                size += len(chunk)
                value.update(chunk)
                yield chunk
        require(size == self.size and value.hexdigest() == self.sha256,
                'pinned file changed: ' + str(self.path))

    def decode(self, encoding='utf-8', errors='strict'):
        require(self.size <= MAX_BYTES, 'text body exceeds byte budget')
        return b''.join(self.chunks()).decode(encoding, errors)

    def strip(self, *args):
        require(self.size <= MAX_BYTES, 'text body exceeds byte budget')
        return b''.join(self.chunks()).strip(*args)


def _open_regular(path):
    path = Path(path).absolute()
    for component in [path, *path.parents]:
        require(not component.is_symlink(), 'symlink prohibited: ' + str(component))
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise GateError('nonregular file: ' + str(path))
    return os.fdopen(fd, 'rb')


def file_snapshot(path):
    value, size = hashlib.sha256(), 0
    with _open_regular(path) as handle:
        before = os.fstat(handle.fileno())
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            size += len(chunk)
            value.update(chunk)
        after = os.fstat(handle.fileno())
    require((before.st_ino, before.st_size, before.st_mtime_ns, before.st_mode) ==
            (after.st_ino, after.st_size, after.st_mtime_ns, after.st_mode) and size == after.st_size,
            'file changed while fixing its version')
    return FileSnapshot(path, size, value.hexdigest())


def is_content(data):
    return isinstance(data, (bytes, FileSnapshot))


def write_content(handle, data):
    require(is_content(data), 'snapshot content must be bytes or a fixed file')
    if isinstance(data, FileSnapshot):
        for chunk in data.chunks():
            handle.write(chunk)
    else:
        handle.write(data)


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate JSON key')
        result[key] = value
    return result

def regular_bytes(path):
    path = Path(path).absolute()
    for component in [path, *path.parents]:
        require(not component.is_symlink(), 'symlink prohibited: ' + str(component))
    require(stat.S_ISREG(path.stat().st_mode), 'nonregular file: ' + str(path))
    require(path.stat().st_size <= MAX_BYTES, 'file too large')
    # O_NOFOLLOW additionally protects the last component on supported hosts.
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
    with os.fdopen(fd, 'rb') as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), 'nonregular file')
        data = stream.read(MAX_BYTES + 1)
    require(len(data) <= MAX_BYTES, 'file too large')
    return data

def parse_json(data):
    def number(value):
        result = float(value)
        require(math.isfinite(result), 'nonfinite JSON')
        return result
    try:
        return json.loads(data.decode('utf-8'), object_pairs_hook=_pairs,
                          parse_float=number,
                          parse_constant=lambda x: (_ for _ in ()).throw(GateError('nonfinite JSON')))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise GateError('invalid UTF-8 JSON') from exc

def hexhash(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None

def safe_relative(value):
    require(isinstance(value, str) and value and '\\' not in value and '\x00' not in value,
            'invalid relative artifact path')
    path = PurePosixPath(value)
    require(not path.is_absolute() and all(p not in ('', '.', '..') for p in value.split('/')),
            'path escape or ambiguous path')
    require(':' not in value, 'platform-ambiguous path')
    return value

def norm(text):
    return unicodedata.normalize('NFKC', text).casefold()

# Conservative text extraction, not a browser or a complete Markdown renderer.
# Retain source scanning as well: markup, comments, code and quotations are not
# exemptions. Internal view spans are composed back to raw-source characters
# by text_views; no normalized offset is presented as a raw-source offset.
_VISIBLE_TOKEN = re.compile(
    r"<!--.*?-->|<![A-Za-z][^>]*>|<\?.*?\?>|"
    r"</?[A-Za-z][A-Za-z0-9:.-]*(?:\s+(?:[^\"'<>]|\"[^\"]*\"|'[^']*')*)?\s*/?>|"
    r"&(?:\#[xX][0-9a-fA-F]+;?|\#[0-9]+;?|[A-Za-z][A-Za-z0-9]+;)|"
    r"\\[!\"#$%&'()*+,\-./:;<=>?@\[\\\]\^_`{|}~]|[*_`~]+",
    re.DOTALL)


def invisible(character):
    # Format controls include ZWSP, ZWJ, ZWNJ, BOM, soft hyphen and bidi controls.
    # Variation selectors are also visually empty in isolation. This deliberately
    # errs toward extra review; language-sensitive shaping still needs a reviewer.
    code = ord(character)
    return (unicodedata.category(character) == 'Cf'
            or 0xFE00 <= code <= 0xFE0F or 0xE0100 <= code <= 0xE01EF
            or code == 0x034F)


def tex_arguments(text, mapping):
    """Project single braced control-word arguments without executing TeX.

    Preserve multi-argument commands and escaped delimiters. This is an extra
    detection view; original code and markup always remain separately scanned.
    """
    hidden = set()
    for command in re.finditer(r'(?<!\\)\\[A-Za-z@]+\*?(?=\{)', text):
        start = command.end()
        depth, cursor = 1, start + 1
        while cursor < len(text) and depth:
            if text[cursor] == '\\':
                cursor += 2
                continue
            if text[cursor] == '{':
                depth += 1
            elif text[cursor] == '}':
                depth -= 1
            cursor += 1
        if depth or text[cursor:cursor + 1] == '{':
            continue
        hidden.update(range(command.start(), start + 1))
        hidden.add(cursor - 1)
    keep = [index for index in range(len(text)) if index not in hidden]
    return ''.join(text[index] for index in keep), [mapping[index] for index in keep]


def markdown_parser():
    # Dictionary loading also executes this module from pinned source bytes.
    # Resolve the parser only when the display scan actually needs it.
    route_directory = Path(__file__).resolve().parent
    route_module = 'TOOL_route_registry' if (route_directory / 'TOOL_route_registry.py').is_file() else 'route_registry'
    if not (route_directory / (route_module + '.py')).is_file():
        route_directory = route_directory.parent / 'scripts'
    if str(route_directory) not in sys.path:
        sys.path.insert(0, str(route_directory))
    return importlib.import_module(route_module)


def markdown_projection(source, *, keep_footnotes=False):
    """Shared label projection, including original intervals removed as metadata."""
    clean = ''.join(c for c in source if not invisible(c))
    clean_spans = [(i, i + 1) for i, c in enumerate(source) if not invisible(c)]
    if '[' not in clean:
        return clean, clean_spans, []
    # Markdown reference definitions and footnotes can share the same surface
    # grammar. In the academic view, a footnote body is a visible, protected block.
    parse_input = clean
    if keep_footnotes and '[^' in clean:
        parse_input = re.sub(r'(?m)^( {0,3})\[(?=\^[^\]\n]+\]:)', r'\1［', clean)
    _, indices = markdown_parser().markdown_labels(parse_input, [(i, i + 1) for i in range(len(clean))])
    cursor, metadata, spans = 0, [], []
    for left, right in [*indices, (len(clean), len(clean))]:
        if cursor < left and clean[cursor:left] not in ('[', ']'):
            metadata.append((clean_spans[cursor][0], clean_spans[left - 1][1], 'link_metadata'))
        if left < len(clean):
            spans.append(clean_spans[left])
        cursor = right
    return ''.join(clean[left] for left, _ in indices), spans, metadata


def display_projection(source, markdown=None):
    """Conservative inspection projection: never execute markup or hide tag bodies."""

    chars, spans = [], []

    def emit(value, start, end):
        for character in value:
            if not invisible(character):
                chars.append(character)
                spans.append((start, end))

    # Strip controls before token recognition so controls within markup cannot
    # prevent recognizing that markup. Map every token back through this view.
    clean, clean_spans, _ = markdown_projection(source) if markdown is None else markdown
    clean, clean_spans = tex_arguments(clean, clean_spans)

    def emit_clean(start, end):
        for i in range(start, end):
            emit(clean[i], *clean_spans[i])

    # Unpaired/intraword underscores are identifier constituents, not markup.
    emphasis = set()
    for match in re.finditer(r'(?<!\w)(_{1,2})(?=\S)(.+?)(?<=\S)\1(?!\w)', clean, re.S):
        width = len(match.group(1))
        emphasis.update(range(match.start(), match.start() + width))
        emphasis.update(range(match.end() - width, match.end()))
    cursor = 0
    for token in _VISIBLE_TOKEN.finditer(clean):
        emit_clean(cursor, token.start())
        value = token.group()
        begin, end = clean_spans[token.start()][0], clean_spans[token.end() - 1][1]
        if value.startswith('&'):
            emit(html.unescape(value), begin, end)
        elif re.match(r'</?(?:p|div|section|article|aside|header|footer|main|nav|ul|ol|dl|dt|dd|li|table|thead|tbody|tfoot|tr|td|th|h[1-6]|blockquote|pre|hr)(?=[\s/>])', value, re.I):
            emit('\n\n', begin, end)
        elif re.match(r'<br(?=[\s/>])', value, re.I):
            emit('\n', begin, end)
        elif value.startswith('\\'):
            emit(value[1:], *clean_spans[token.end() - 1])
        elif '_' in value:
            for index in range(token.start(), token.end()):
                if clean[index] == '_' and index not in emphasis:
                    emit_clean(index, index + 1)
        # Otherwise omit recognized markup, keeping its body via later tokens.
        cursor = token.end()
    emit_clean(cursor, len(clean))
    return ''.join(chars), spans


def visible_text(source):
    """Compatibility view: retain original coordinates and inspect markup bodies."""
    return display_projection(source)


def merge_intervals(records):
    merged = []
    for start, end, *_ in sorted(records):
        if start >= end:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


_HEADING = re.compile(r'^ {0,3}#{1,6}[ \t]+')
_TEX_HEADING = re.compile(r'^\s*\\(?:chapter|section|subsection|subsubsection|paragraph)\*?(?:\[[^\]]*\])?\{')
_LIST = re.compile(r'^[ \t]*(?:[-+*]|\d+[.)])[ \t]+|^[ \t]*\\item(?:\[[^\]]*\])?[ \t]*')
_QUOTE = re.compile(r'^[ \t]*(?:>[ \t]?)+')
_FOOTNOTE = re.compile(r'^[ \t]{0,3}\[\^[^\]\r\n]+\]:[ \t]*')
_TABLE_RULE = re.compile(r'[ \t]*:?-{1,}:?[ \t]*')
_BLOCK_PROTECTIONS = {'header': 'frontmatter', 'fence': 'code', 'quarto': 'cell-option',
                      'code': 'code', 'math': 'equation', 'dollars': 'equation',
                      'table': 'table', 'quote': 'quote', 'block_quote': 'quote',
                      'reference_definition': 'reference', 'html_comment': 'comment',
                      'html_code': 'code', 'tex_footnote': 'footnote', 'tex_comment': 'comment',
                      'doi': 'metadata', 'url': 'metadata', 'link_metadata': 'metadata',
                      'tex_hidden': 'metadata', 'citation': 'metadata', 'shortcode': 'metadata',
                      'claim_marker': 'comment'}


def protection_analysis(source, lexical, *, kind=None, markdown=None, academic=True):
    """One layout/interval analysis for academic and legacy adapters.

    The caller supplies slop's lexical protections (including policy allowlist).
    Layout adds only syntactically identified metadata and non-prose blocks.
    """
    records = list(lexical)
    if academic and '[' in source:
        projection = markdown_projection(source) if markdown is None else markdown
        records.extend(projection[2])
        if ']:' in source:
            records.extend((entry['start'], entry['end'], 'reference_definition')
                           for entry in markdown_parser().reference_definition_spans(source)
                           if not entry['label'].startswith('^'))
    if academic and '<' in source:
        records.extend((*match.span(), 'html_code') for match in re.finditer(
            r'<(script|style|pre|textarea)(?:\s[^>]*|)>(.*?)</\1\s*>', source, re.I | re.S))
    if academic and kind == 'tex':
        # A percent sign preceded by an even number of backslashes starts a comment.
        for match in re.finditer(r'(?<!\\)(?:\\\\)*(%[^\n]*)', source):
            records.append((*match.span(1), 'tex_comment'))
    # Keep offsets at physical LF lines; raw CRs remain part of the legacy input.
    lines = [dict(start=m.start(), end=m.end(), text=m.group().rstrip('\r\n'))
             for m in re.finditer(r'[^\n]*\n|[^\n]+$', source)]
    intervals = sorted(record for record in records if record[2] in _BLOCK_PROTECTIONS)
    active, index = [], 0
    continuation = None
    for number, line in enumerate(lines):
        start, end, text = line['start'], line['end'], line['text']
        content_start = start + len(text) - len(text.lstrip())
        content_end = start + len(text.rstrip())
        while index < len(intervals) and intervals[index][0] <= content_start:
            active.append(intervals[index]); index += 1
        active = [record for record in active if record[1] > start]
        enclosing = next((record for record in active if record[1] >= content_end and
                          record[0] <= content_start), None)
        block_kind, prefix = 'body', 0
        if enclosing:
            block_kind = _BLOCK_PROTECTIONS[enclosing[2]]
        elif not text.strip():
            block_kind = 'blank'
        elif match := _FOOTNOTE.match(text):
            block_kind, prefix = 'footnote', match.end()
            continuation = ('footnote', 4)
        elif match := _HEADING.match(text):
            block_kind, prefix = 'heading', match.end()
        elif _TEX_HEADING.match(text):
            block_kind = 'heading'
        elif match := _QUOTE.match(text):
            block_kind, prefix = 'quote', match.end()
        elif match := _LIST.match(text):
            block_kind, prefix = 'list', match.end()
            continuation = ('list', prefix)
        elif continuation and len(text) - len(text.lstrip(' \t')) >= continuation[1]:
            block_kind, prefix = continuation
        elif text.startswith(('    ', '\t')) and (number == 0 or lines[number - 1]['block_kind'] in ('blank', 'code')) and kind != 'tex':
            block_kind = 'code'
        elif '|' in text and (text.lstrip().startswith('|') or (number and lines[number - 1]['block_kind'] == 'table')):
            block_kind = 'table'
        if block_kind not in ('list', 'footnote'):
            continuation = None
        # Source-confirmed table separator retroactively classifies the header row.
        if '|' in text and number and all(_TABLE_RULE.fullmatch(cell) for cell in text.strip().strip('|').split('|')):
            previous = lines[number - 1]
            if '|' in previous['text'] and previous['block_kind'] in ('body', 'table'):
                previous['block_kind'] = block_kind = 'table'
        elif number and re.fullmatch(r' {0,3}(?:=+|-+)[ \t]*', text):
            previous = lines[number - 1]
            if previous['block_kind'] == 'body':
                previous['block_kind'], block_kind = 'heading', 'heading-marker'
        if block_kind == 'quote' and not prefix and (match := _QUOTE.match(text)):
            prefix = match.end()
        line.update(block_kind=block_kind, prefix=prefix)
    # Block distinctions are made even when an unsourced quotation is inspected
    # under delivery policy; its text is not newly excluded by classification.
    for line in lines:
        block_kind = line['block_kind']
        if academic and block_kind in ('table', 'footnote', 'code', 'reference'):
            records.append((line['start'], line['end'], block_kind))
    return lines, merge_intervals(records), sorted(set(records))


def compose_span(mapping, start, end, *, empty=0):
    """Project a half-open range through a monotone character mapping."""
    require(0 <= start <= end <= len(mapping), 'invalid source-view range')
    if start < end:
        return mapping[start][0], mapping[end - 1][1]
    point = mapping[start][0] if start < len(mapping) else mapping[-1][1] if mapping else empty
    return point, point


def layout_source(raw, normalize=True):
    start = int(normalize and raw.startswith('\ufeff'))
    if not normalize:
        return raw, [(i, i + 1) for i in range(len(raw))]
    chars, mapping = [], []
    while start < len(raw):
        end = start + (2 if raw.startswith('\r\n', start) else 1)
        chars.append('\n' if raw[start] == '\r' else raw[start])
        mapping.append((start, end))
        start = end
    return ''.join(chars), mapping


_NONDISPLAY = frozenset(('header', 'fence', 'quarto', 'shortcode', 'claim_marker', 'html_comment',
                         'html_tag', 'html_code', 'doi', 'url', 'footnote_ref', 'backticks', 'citation',
                         'dollars', 'math', 'code', 'tex_hidden', 'tex_footnote', 'tex_comment',
                         'reference_definition', 'reference', 'link_metadata'))


def academic_display(source, projection, rows, records, kind):
    """Extract prose-bearing display and keep its constituent source intervals.

    Quotations/tables are visible, but classified separately from body prose.
    Hidden syntax, code, formulas, reference metadata and inline footnotes are
    represented in protection ranges rather than counted as visible prose.
    """
    hidden = [record[:2] for record in records if record[2] in _NONDISPLAY]
    for row in rows:
        start, end, prefix = row['start'], row['end'], row['prefix']
        text, block = row['text'], row['block_kind']
        if prefix:
            hidden.append((start, start + prefix))
        if block == 'heading-marker' or (block == 'table' and '|' in text and
                all(_TABLE_RULE.fullmatch(cell) for cell in text.strip().strip('|').split('|'))):
            hidden.append((start, end))
        elif block == 'table':
            hidden.extend((start + m.start(), start + m.end()) for m in re.finditer(r'(?<!\\)\|', text))
            if kind == 'tex':
                hidden.extend((start + m.start(), start + m.end()) for m in re.finditer(r'(?<!\\)&|\\\\', text))
        elif block == 'heading' and _HEADING.match(text):
            trailing = re.search(r'[ \t]+#+[ \t]*$', text)
            if trailing:
                hidden.append((start + trailing.start(), start + trailing.end()))
    if kind == 'tex':
        for match in re.finditer(r'\\(?:begin|end)\{[^{}]+\}(?:\[[^\]]*\])?(?:\{[^{}]*\})?', source):
            hidden.append(match.span())
        for start, end, category in records:
            if category != 'tex_markup':
                continue
            match = re.match(r'\\[A-Za-z@]+\*?(?:\[[^\]]*\])?\{', source[start:end])
            if match:
                hidden.append((start, start + match.end()))
                if source[end - 1:end] == '}':
                    hidden.append((end - 1, end))
    hidden = merge_intervals(hidden)
    ends = [end for _, end in hidden]
    text, mapping = projection
    chars, spans = [], []
    for c, (left, right) in zip(text, mapping):
        index = bisect_right(ends, left)
        if c in '\r\n' or index == len(hidden) or hidden[index][0] >= right:
            chars.append(c)
            spans.append((left, right))
    return ''.join(chars), spans


class SourceView:
    """Fixed input, normalized layout, display and raw-source Unicode positions.

    `source` strips an initial UTF-8 BOM and folds CRLF/CR to LF. `mapping`
    and `display_mapping` map individual characters to half-open raw Unicode
    ranges. Protection ranges and block start/end use normalized coordinates;
    `location` returns both bases. SHA-256 identifies the unmodified UTF-8 bytes.
    """

    def __init__(self, data, path, policy, protection, *, genre=None, normalize=True, academic=True):
        if isinstance(data, str):
            data = data.encode('utf-8')
        require(is_content(data) and len(data) <= MAX_BYTES, 'source view requires bounded UTF-8 bytes')
        self.raw = data.decode('utf-8')
        self.raw_sha256 = sha(data)
        self.source, self.mapping = layout_source(self.raw, normalize)
        suffix = Path(path).suffix.lower().lstrip('.') or 'txt'
        self.kind, self.genre = suffix, genre
        self._starts = [left for left, _ in self.mapping]
        self._ends = [right for _, right in self.mapping]
        self._line_starts = [0] + [m.end() for m in re.finditer('\n', self.source)]
        markdown = markdown_projection(self.source, keep_footnotes=academic)
        projection = display_projection(self.source, markdown)
        self.inspection_text, inspected_mapping = projection
        self.inspection_mapping = [compose_span(self.mapping, left, right) for left, right in inspected_mapping]
        records = protection(self.source, policy, academic=academic)
        if not academic:
            # Legacy local_checks callers need only these fields. Avoid building
            # academic blocks/metrics (and several more maps) in every old scan.
            self.protected_spans = merge_intervals(records)
            self.raw_protected_spans = [compose_span(self.mapping, left, right) for left, right in self.protected_spans]
            return
        rows, self.protected_spans, records = protection_analysis(self.source, records, kind=suffix,
                                                                 markdown=markdown, academic=academic)
        self.protected_ranges = [{'start': left, 'end': right, 'reason': reason,
                                  'raw_start': self.mapping[left][0], 'raw_end': self.mapping[right - 1][1]}
                                 for left, right, reason in records if left < right]
        self.raw_protected_spans = [compose_span(self.mapping, left, right) for left, right in self.protected_spans]
        self.display, display_spans = academic_display(self.source, projection, rows, records, suffix)
        self.display_mapping = [compose_span(self.mapping, left, right) for left, right in display_spans]
        self._display_normalized = display_spans
        self.blocks, self._row_sections = self._blocks(rows)
        self.metrics = self._metrics(rows, records)

    def original_span(self, start, end):
        """Map a display range to its original raw-source envelope."""
        return compose_span(self.display_mapping, start, end, empty=len(self.raw))

    def normalized_span(self, start, end):
        """Translate a raw-source range to its overlapping normalized range."""
        require(0 <= start <= end <= len(self.raw), 'invalid raw-source range')
        if start == end:
            index = bisect_left(self._starts, start)
            return index, index
        return bisect_right(self._ends, start), bisect_left(self._starts, end)

    def location(self, start, end):
        """Return normalized coordinates and original range; lines/columns start at one."""
        raw_start, raw_end = compose_span(self.mapping, start, end, empty=len(self.raw))
        line = bisect_right(self._line_starts, start)
        end_line = bisect_right(self._line_starts, end)
        section, block_kind = self._row_sections[line - 1] if line <= len(self._row_sections) else ('', 'blank')
        return {'start': start, 'end': end, 'raw_start': raw_start, 'raw_end': raw_end,
                'line': line, 'column': start - self._line_starts[line - 1] + 1,
                'end_line': end_line, 'end_column': end - self._line_starts[end_line - 1] + 1,
                'section': section, 'block_kind': block_kind}

    def _blocks(self, rows):
        blocks, sections, section_stack, cursor = [], [], [], 0
        for line, row in enumerate(rows, 1):
            start, end, kind = row['start'], row['end'], row['block_kind']
            begin = cursor
            while cursor < len(self._display_normalized) and self._display_normalized[cursor][0] < end:
                cursor += 1
            display = self.display[begin:cursor]
            if kind == 'heading':
                text = row['text']
                marker = _HEADING.match(text)
                tex = _TEX_HEADING.match(text)
                level = len(marker.group().strip()) if marker else ({'chapter': 1, 'section': 2,
                    'subsection': 3, 'subsubsection': 4, 'paragraph': 5}.get(
                    re.search(r'\\([a-z]+)', text)[1], 1) if tex else 1)
                while section_stack and section_stack[-1][0] >= level:
                    section_stack.pop()
                section_stack.append((level, display.strip()))
            section = ' / '.join(title for _, title in section_stack if title)
            sections.append((section, kind))
            if kind == 'blank':
                continue
            raw_start, raw_end = compose_span(self.mapping, start, end)
            if (blocks and kind not in ('heading', 'heading-marker', 'list') and blocks[-1]['kind'] == kind
                    and blocks[-1]['end'] == start and blocks[-1]['section'] == section):
                block = blocks[-1]
                block.update(end=end, raw_end=raw_end, end_line=line, display_end=cursor)
            else:
                blocks.append(dict(kind=kind, block_kind=kind, section=section, line=line, column=1,
                                   end_line=line, start=start, end=end, raw_start=raw_start, raw_end=raw_end,
                                   display_start=begin, display_end=cursor))
        for block in blocks:
            left, right = block['display_start'], block['display_end']
            block.update(display=self.display[left:right], display_mapping=self.display_mapping[left:right])
        return blocks, sections

    def _metrics(self, rows, records):
        by_kind = {}
        quotes = merge_intervals((left, right) for left, right, reason in records if reason == 'quote')
        quote_ends = [end for _, end in quotes]
        inline_quote_chars = 0
        for block in self.blocks:
            group = by_kind.setdefault(block['kind'], {'blocks': 0, 'lines': 0, 'visible_chars': 0,
                                                        'prose_chars': 0})
            group['blocks'] += 1
            group['lines'] += block['end_line'] - block['line'] + 1
            group['visible_chars'] += sum(not c.isspace() for c in block['display'])
            if block['kind'] in ('body', 'list'):
                for c, (left, right) in zip(block['display'], self._display_normalized[block['display_start']:block['display_end']]):
                    if c.isspace():
                        continue
                    index = bisect_right(quote_ends, left)
                    if index < len(quotes) and quotes[index][0] < right:
                        inline_quote_chars += 1
                    else:
                        group['prose_chars'] += 1
        excluded = {}
        for left, right, reason in records:
            entry = excluded.setdefault(reason, {'ranges': 0, 'source_chars': 0})
            entry['ranges'] += 1
            entry['source_chars'] += right - left
        prose_kinds = ('body', 'list')
        prose_chars = sum(by_kind.get(kind, {}).get('prose_chars', 0) for kind in prose_kinds)
        prose_lines = sum(by_kind.get(kind, {}).get('lines', 0) for kind in prose_kinds)
        bold = [m.span(1) for pattern in (r'\*\*(.+?)\*\*', r'__(.+?)__')
                for m in re.finditer(pattern, self.source, re.S)]
        bold.extend((left + len(r'\textbf{'), right - 1) for left, right, reason in records
                    if reason == 'tex_markup' and self.source.startswith(r'\textbf{', left) and self.source[right - 1] == '}')
        bold = merge_intervals(bold)
        ends = [end for _, end in bold]
        bold_chars = 0
        for block in self.blocks:
            if block['kind'] not in prose_kinds:
                continue
            for c, (left, right) in zip(block['display'], self._display_normalized[block['display_start']:block['display_end']]):
                index = bisect_right(ends, left)
                quoted = bisect_right(quote_ends, left)
                bold_chars += int(not c.isspace() and index < len(bold) and bold[index][0] <= left and right <= bold[index][1]
                                  and (quoted == len(quotes) or quotes[quoted][0] >= right))
        return {'genre': self.genre, 'document_kind': self.kind, 'by_kind': by_kind, 'excluded': excluded,
                'protected_source_chars': sum(end - start for start, end in self.protected_spans),
                'visible_chars': sum(group['visible_chars'] for group in by_kind.values()),
                'body_chars': by_kind.get('body', {}).get('prose_chars', 0), 'prose_chars': prose_chars,
                'quote_chars': by_kind.get('quote', {}).get('visible_chars', 0) + inline_quote_chars,
                'inline_quote_chars': inline_quote_chars,
                'table_chars': by_kind.get('table', {}).get('visible_chars', 0),
                'list_chars': by_kind.get('list', {}).get('visible_chars', 0),
                'bold': {'count': bold_chars, 'denominator': prose_chars},
                'list_lines': {'count': by_kind.get('list', {}).get('lines', 0), 'denominator': prose_lines}}


def source_view(raw, path, policy, *, genre=None, protection=None, normalize=True, academic=True):
    """Build the shared source view; no rendering or source mutation takes place."""
    if protection is None:
        from importlib.util import module_from_spec, spec_from_file_location
        spec = spec_from_file_location('ers_source_view_slop', Path(__file__).with_name('slop.py'))
        slop = module_from_spec(spec)
        spec.loader.exec_module(slop)
        protection = slop.protection_records
    return SourceView(raw, path, policy, protection, genre=genre, normalize=normalize, academic=academic)


def japanese_character(character):
    code = ord(character)
    return (0x3041 <= code <= 0x3096 or 0x30A1 <= code <= 0x30FA
            or 0x3400 <= code <= 0x4DBF or 0x4E00 <= code <= 0x9FFF
            or 0x20000 <= code <= 0x323AF or character in '々ー')


def whitespace_view(text, spans):
    """Fold layout whitespace without joining English words or sentences.

    A single wrapped line or horizontal spacing between Japanese characters may
    be omitted. Punctuation, blank lines, and non-layout separators remain. This
    is a detection approximation, not a claim that arbitrary sentences join.
    """
    chars, mapped = [], []
    cursor = 0
    for match in re.finditer(r'[ \t\r\n]+', text):
        chars.extend(text[cursor:match.start()])
        mapped.extend(spans[cursor:match.start()])
        run = match.group().replace('\r\n', '\n').replace('\r', '\n')
        # Preserve paragraph boundaries even for regexes using a literal space.
        if run.count('\n') >= 2:
            chars.extend(text[match.start():match.end()])
            mapped.extend(spans[match.start():match.end()])
        elif not (match.start() > 0 and match.end() < len(text)
                  and japanese_character(text[match.start() - 1])
                  and japanese_character(text[match.end()])):
            chars.append(' ')
            mapped.append((spans[match.start()][0], spans[match.end() - 1][1]))
        cursor = match.end()
    chars.extend(text[cursor:])
    mapped.extend(spans[cursor:])
    return ''.join(chars), mapped


def character_spans(text, mapping, start, end):
    """Exact source constituents; layout whitespace is not lexical content."""
    return [list(mapping[i] if mapping is not None else (i, i + 1))
            for i in range(start, end) if not text[i].isspace()]


def english_continuation(character):
    """One lexical boundary for English rules and Latin term candidates.

    Japanese adjacency delimits Latin tokens; identifier letters, numbers,
    underscores and combining marks do not split a token.
    """
    return not japanese_character(character) and (bool(re.match(r'\w', character))
                                                  or unicodedata.category(character).startswith('M'))


def english_pattern(pattern, characters):
    """Bind regex word assertions to the shared lexical alphabet, not the Unicode word class.

    Only characters present in the scan views are needed beyond ASCII. No text
    is rewritten, so regex spans still address the original mapped view.
    """
    extra = ''.join(sorted(c for c in set(characters)
                           if not c.isascii() and english_continuation(c)))
    word = '[a-zA-Z0-9_' + re.escape(extra) + ']'
    boundary = '(?:(?<!{0})(?={0})|(?<={0})(?!{0}))'.format(word)
    # Preserve literal escapes and character classes (where \b is backspace).
    output, in_class = [], False
    for token in re.findall(r'\\.|[^\\]', pattern):
        if token == '[':
            in_class = True
        elif token == ']':
            in_class = False
        if not in_class and token == r'\b':
            output.append(boundary)
        elif not in_class and token == r'\w':
            output.append(word)
        else:
            output.append(token)
    return ''.join(output)


def normalized_source(raw):
    """Normalize Unicode clusters while retaining actual source constituents.

    Combining marks and Hangul composition can change preceding characters;
    each composed cluster therefore maps to its entire raw source span. Check
    whole-string equivalence and fail closed rather than fabricate coordinates.
    """
    groups = []
    start = 0
    for index, char in enumerate(raw):
        decomposition = unicodedata.normalize('NFKD', char)
        continuation = bool(decomposition and unicodedata.combining(decomposition[0]))
        # Hangul Jamo composition has canonical combining class zero.
        continuation = continuation or (decomposition and 0x1160 <= ord(decomposition[0]) <= 0x11FF)
        if index and not continuation:
            groups.append((start, index))
            start = index
    if raw:
        groups.append((start, len(raw)))
    chars, mapping = [], []
    for start, end in groups:
        value = norm(raw[start:end])
        chars.append(value)
        mapping.extend([(start, end)] * len(value))
    text = ''.join(chars)
    require(text == norm(raw), 'normalization source mapping could not be established')
    return text, mapping


def text_views(data, view=None):
    """Common normalized and display views in raw-source coordinates."""
    require(is_content(data), 'inspection requires fixed text bytes')
    raw = data.decode('utf-8') if view is None else view.raw
    source, source_spans = normalized_source(raw)
    visible, visible_spans = visible_text(raw) if view is None else (view.inspection_text, view.inspection_mapping)
    display, display_spans = normalized_source(visible)
    spans = [(visible_spans[start][0], visible_spans[end - 1][1])
             for start, end in display_spans]
    folded, folded_spans = whitespace_view(display, spans)
    return ((source, source_spans), (display, spans), (folded, folded_spans))


def expand_dictionary(dictionary):
    """Restore the legacy logical rule records from a recognized compact source."""
    require(isinstance(dictionary, dict), 'invalid dictionary')
    if 'format' not in dictionary:
        require('rule_defaults' not in dictionary and 'functional_check_defaults' not in dictionary,
                'dictionary defaults require a format')
        return dictionary
    extended = dictionary['format'] == 'shared-rule-and-functional-defaults-v1'
    require((dictionary['format'] == 'shared-rule-defaults-v1' or extended) and dictionary.get('version') == '1.8',
            'unsupported dictionary format')
    require(extended or 'functional_check_defaults' not in dictionary, 'unexpected functional defaults')
    defaults = dictionary.get('rule_defaults')
    require(isinstance(defaults, dict) and set(defaults) == {'instruction', 'action', 'explanation', 'repair'},
            'invalid dictionary defaults')
    require(defaults['instruction'] == 'Each rule inherits action, explanation, and repair from these defaults unless the rule explicitly supplies its own value for that field.',
            'invalid dictionary inheritance instruction')
    require(defaults['action'] in ('block', 'review') and all(isinstance(defaults[k], str) and defaults[k].strip()
            for k in ('explanation', 'repair')), 'invalid dictionary defaults')
    rules = dictionary.get('rules')
    require(isinstance(rules, list) and all(isinstance(row, dict) for row in rules), 'invalid dictionary rules')
    values = {key: defaults[key] for key in ('action', 'explanation', 'repair')}
    result = {key: value for key, value in dictionary.items()
              if key not in ('format', 'rule_defaults', 'functional_check_defaults')}
    result['rules'] = [{**values, **row} for row in rules]
    require(all(isinstance(row['explanation'], str) and row['explanation'].strip()
                and isinstance(row['repair'], str) and row['repair'].strip() for row in result['rules']),
            'invalid rule explanation or repair')
    if extended:
        functional = dictionary.get('functional_check_defaults')
        require(isinstance(functional, dict) and set(functional) == {'instruction', 'required_action'}
                and functional['instruction'] == 'Each functional check inherits required_action from these defaults unless it explicitly supplies its own value.'
                and isinstance(functional['required_action'], str) and functional['required_action'].strip(),
                'invalid functional check defaults')
        checks = dictionary.get('functional_checks')
        require(isinstance(checks, list) and all(isinstance(row, dict) for row in checks),
                'invalid functional checks')
        result['functional_checks'] = [{**row, 'required_action': row.get('required_action', functional['required_action'])}
                                       for row in checks]
        require(all(isinstance(row['required_action'], str) and row['required_action'].strip()
                    for row in result['functional_checks']), 'invalid functional check action')
    return result


def scan(artifacts, dictionary, *, inspect=False, source_views=None):
    dictionary = expand_dictionary(dictionary)
    require(isinstance(dictionary, dict) and dictionary.get('version') in ('1.0', '1.1', '1.2', '1.3', '1.4', '1.5', '1.6', '1.7', '1.8', '2.0', '3.0') and isinstance(dictionary.get('rules'), list),
            'invalid dictionary')
    slop_policy = dictionary['version'] == '3.0'
    protected = {}
    analyses = {} if source_views is None else dict(source_views)
    if slop_policy:
        from importlib.util import module_from_spec, spec_from_file_location
        spec = spec_from_file_location('ers_slop_policy', Path(__file__).with_name('slop.py'))
        slop = module_from_spec(spec)
        spec.loader.exec_module(slop)
        for path, data in artifacts.items():
            if path not in analyses:
                analyses[path] = source_view(data, path, dictionary, protection=slop.protection_records,
                                             normalize=False, academic=False)
            else:
                require(analyses[path].raw_sha256 == sha(data), 'source view/input hash mismatch')
            spans = analyses[path].raw_protected_spans
            protected[path] = ([end for _, end in spans], spans)
    hits, ids, contextual = [], set(), []
    # Build views once, rather than once per dictionary rule.
    views = {path: text_views(data, analyses.get(path)) for path, data in artifacts.items()}
    hashes = {path: analyses[path].raw_sha256 if path in analyses else sha(data) for path, data in artifacts.items()}
    # English boundary expansion needs only non-ASCII continuation characters.
    alphabet = {char for path_views in views.values() for text, _ in path_views for char in text}
    alphabet = {char for char in alphabet if not char.isascii() and english_continuation(char)}
    for rule in dictionary['rules']:
        require(isinstance(rule, dict), 'malformed dictionary rule')
        rid, pattern, action = rule.get('id'), rule.get('pattern'), rule.get('action')
        if slop_policy and rule['language'].startswith('code-'):
            continue
        require(isinstance(rid, str) and rid and rid not in ids, 'invalid/duplicate rule id')
        ids.add(rid)
        require(isinstance(pattern, str) and pattern and len(pattern) <= 4096, 'invalid rule pattern')
        require(action in (('delete', 'replace', 'flag', 'review') if slop_policy else ('block', 'review')),
                'invalid rule action')
        if slop_policy and action == 'review' and not inspect:
            continue
        if slop_policy and ('feature' in rule or 'category' in rule):
            contextual.append(rule)
            continue
        # Patterns themselves are regex source; NFKC/casefold applies to input.
        # Case-insensitive matching handles ordinary literal pattern casing.
        try:
            regex = re.compile(english_pattern(pattern, alphabet) if rid.startswith('en-') else pattern,
                               re.IGNORECASE)
        except re.error as exc:
            raise GateError('invalid dictionary regex: ' + rid) from exc
        for path, path_views in views.items():
            seen = set()
            for view_name, (text, mapping) in zip(('source', 'visible', 'whitespace'), path_views):
                for match in regex.finditer(text):
                    require(match.end() > match.start(), 'zero-width dictionary match')
                    start, end = match.start(), match.end()
                    if mapping is not None:
                        start, end = mapping[start][0], mapping[end - 1][1]
                    if slop_policy:
                        ends, spans = protected[path]
                        index = bisect_right(ends, start)
                        if index < len(spans) and spans[index][0] < end:
                            continue
                    if (start, end) in seen:
                        continue
                    seen.add((start, end))
                    hit_spans = character_spans(text, mapping, match.start(), match.end())
                    hit = {'rule_id': rid, 'path': path, 'start': start,
                           'end': end, 'action': action, 'character_spans': hit_spans,
                           'input_sha256': hashes[path], 'view': view_name,
                           'offset_basis': 'raw-source-unicode',
                           'matched_text': text[match.start():match.end()],
                           'resolution': 'integrated-review'}
                    hits.append(hit)
                    require(len(hits) <= 10000, 'too many dictionary hits')
    if contextual:
        policy = {**dictionary, 'rules': contextual}
        for path, data in artifacts.items():
            view = analyses[path]
            source = view.source
            for rule, match in slop.prose_matches(source, policy, spans=view.protected_spans):
                start, end = compose_span(view.mapping, *slop.match_span(rule, match))
                hits.append({'rule_id': rule['id'], 'path': path, 'start': start, 'end': end,
                             'action': rule['action'], 'character_spans': character_spans(view.raw, None, start, end),
                             'input_sha256': hashes[path], 'view': 'source', 'offset_basis': 'raw-source-unicode',
                             'matched_text': view.raw[start:end], 'resolution': 'integrated-review',
                             **({'category': rule['category']} if 'category' in rule else {})})
                require(len(hits) <= 10000, 'too many dictionary hits')
    return hits

NO_REPLACE_RENAME_ERRORS = {errno.EINVAL, errno.ENOSYS, errno.ENOTSUP, errno.EOPNOTSUPP}


def _tree_snapshot(root):
    """Map each regular file under root to its sha256 and executable bit."""
    snapshot = {}
    for directory, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            require(not (Path(directory) / name).is_symlink(), 'Symlink in published directory')
        for name in files:
            path = Path(directory) / name
            snapshot[path.relative_to(root).as_posix()] = (
                hashlib.sha256(path.read_bytes()).hexdigest(), bool(path.stat().st_mode & stat.S_IXUSR))
    return snapshot


def atomic_publish(staging, output):
    """Install a staged local directory at a new name without replacing anything.

    The no-replace rename is atomic where the filesystem supports it. Filesystems such as 9p
    refuse it, so the name is claimed with mkdir (which fails when the target exists), the staged
    tree is renamed over that empty directory, and a copy verified against the staged hashes
    covers a filesystem that refuses the rename as well.
    """
    staging, output = Path(staging), Path(output)
    try:
        return _rename_no_replace(staging, output)
    except OSError as error:
        if error.errno not in NO_REPLACE_RENAME_ERRORS:
            raise
    output.mkdir()
    try:
        try:
            os.rename(staging, output)
            return
        except OSError:
            pass
        require(not any(output.iterdir()), 'Publication target is not empty: ' + str(output))
        expected = _tree_snapshot(staging)
        shutil.copytree(staging, output, dirs_exist_ok=True, copy_function=shutil.copy2)
        require(_tree_snapshot(output) == expected, 'Published directory differs from the staged directory')
    except BaseException:
        shutil.rmtree(output, ignore_errors=True)
        raise


def _rename_no_replace(staging, output):
    if sys.platform == 'win32':
        return _windows_move(staging, output)
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == 'darwin':
        rename = getattr(libc, 'renamex_np', None)
        require(rename is not None, 'atomic no-replace directory rename unavailable')
        rename.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        rename.restype = ctypes.c_int
        result = rename(os.fsencode(staging), os.fsencode(output), 4)  # RENAME_EXCL
    else:
        require(sys.platform.startswith('linux'), 'unsupported atomic publication platform')
        rename = getattr(libc, 'renameat2', None)
        require(rename is not None, 'atomic no-replace directory rename unavailable')
        rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        rename.restype = ctypes.c_int
        result = rename(-100, os.fsencode(staging), -100, os.fsencode(output), 1)
    if result != 0:
        number = ctypes.get_errno()
        raise OSError(number, os.strerror(number), str(output))

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('scan-text',))
    parser.add_argument('--dictionary')
    parser.add_argument('--input')
    parser.add_argument('--inspect', action='store_true')
    parser.add_argument('--require-clean', action='store_true')
    args = parser.parse_args(argv)
    try:
        require(args.input, 'text check requires --input')
        path = Path(args.input)
        require(path.suffix.lower() in TEXT_SUFFIXES, 'scan-text requires a supported text suffix')
        data = regular_bytes(path)
        decoded = data.decode('utf-8')
        require(not any(ord(c) < 32 and c not in '\t\n\r\f' for c in decoded),
                'unsupported binary artifact')
        require(args.dictionary, 'scan-text requires --dictionary')
        dictionary_raw = regular_bytes(args.dictionary)
        dictionary = parse_json(dictionary_raw)
        hits = scan({path.name: data}, dictionary, inspect=args.inspect)
        has_counted_hits = any(hit['action'] != 'review' for hit in hits) if dictionary['version'] == '3.0' else bool(hits)
        sentences = list(re.finditer(r'.+?(?:[。．!?！？]|\.(?=\s|$)|\n|$)', decoded, re.S))
        starts = [sentence.start() for sentence in sentences]
        rules = {rule['id']: rule for rule in dictionary['rules']}
        for hit in hits:
            sentence = sentences[max(0, bisect_right(starts, hit['start']) - 1)]
            hit['sentence'] = sentence.group().strip()
            category = rules[hit['rule_id']].get('category')
            hit['repair'] = rules[hit['rule_id']].get('note') or dictionary.get('categories', {}).get(category, {}).get(
                'repair', 'Apply WRITING section 3 to the marked sentence.')
        status = ('blocked' if has_counted_hits else 'lexical-clean') if args.require_clean else 'scanned'
        print(json.dumps({'status': status,
                          'dictionary_version': dictionary['version'],
                          'scan_complete': True, 'hit_count': len(hits),
                          'semantic_review': 'not-performed',
                          'next_action': 'Read the whole draft under WRITING section 3, including unflagged recommendations and deferrals. '
                                         'State the adopted action in affirmative clauses, preserve evidence and save the complete body through write-answer.',
                          'coordinate_system': 'raw-source-characters',
                          'hits': [{key: hit[key] for key in
                                    ('rule_id', 'action', 'start', 'end', 'character_spans', 'matched_text', 'sentence', 'repair')}
                                   for hit in hits]}, ensure_ascii=False))
        return int(args.require_clean and has_counted_hits)
    except (GateError, OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        print(json.dumps({'status': 'blocked', 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())
