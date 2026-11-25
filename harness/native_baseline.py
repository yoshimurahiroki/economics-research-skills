#!/usr/bin/env python3
"""Measure how native Japanese economists compose sentences and record the rates that the rhythm checks cite.

`build` reads the Japanese sentences of the exemplar library, keeps the documents written in である style and
writes quality/native_baseline.json. `show` prints the saved rates. The library stays outside the repository, so
only the rates are tracked.
"""
import collections
import json
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'quality/native_baseline.json'
sys.path.insert(0, str(ROOT / 'harness'))

import slop  # noqa: E402

POLITE = re.compile(r'(?:です|ます|でした|ました)[。．]?$')
RATES = {
    'author_opening': re.compile(r'^著者(?:ら)?は'),
    'paper_opening': re.compile(r'^(?:本稿|本論文|本研究)は'),
    'connective_opening': slop.CONNECTIVE_OPENING,
    'passive_ending': re.compile(r'(?:れる|られる|れた|られた|れて|られて|れない)[。．]?$'),
    'copular_ending': re.compile(r'(?:である|であった|となる|となった|にある|に当たる|に当たった)[。．]?$'),
    'past_ending': re.compile(r'(?:た|だった)[。．]?$'),
}


def library():
    path = slop.os.environ.get('ERS_EXEMPLARS') or str(Path.home() / '.local/share/econ-exemplars/library.sqlite')
    return sqlite3.connect(path)


def build():
    documents = collections.defaultdict(list)
    for doc, text in library().execute("select doc, text from sentences where lang='ja' and length>=15"):
        documents[doc].append(text)
    plain = [text for texts in documents.values() if sum(bool(POLITE.search(t)) for t in texts) / len(texts) < 0.15
             for text in texts]
    rates = {name: round(sum(bool(pattern.search(text)) for text in plain) / len(plain), 4) for name, pattern in RATES.items()}
    OUTPUT.write_text(json.dumps({'sentences': len(plain), 'documents': len(documents), 'style': 'plain (である調)',
                                  'rates': rates}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{len(plain)} sentences of {len(documents)} documents: {rates}')


def show():
    print(OUTPUT.read_text(encoding='utf-8'))


if __name__ == '__main__':
    if sys.argv[1:] == ['build']:
        build()
    elif sys.argv[1:] == ['show']:
        show()
    else:
        print('usage: native_baseline.py build | show', file=sys.stderr)
        sys.exit(2)
