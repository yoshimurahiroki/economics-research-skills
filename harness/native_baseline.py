#!/usr/bin/env python3
"""Measure sentence rates in Japanese economists' documents for mining regulated-expression rules (slopmine), and plan, generate and screen comparison corpora.

No draft is compared with these rates; drafts are written beside their exemplar documents.

`build` reads the Japanese sentences of the exemplar library, keeps the documents written in である style and
writes quality/native_baseline.json. `show` prints the saved rates. The library stays outside the repository, so
only the rates are tracked.
"""
import ast
import collections
import contextlib
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
import unicodedata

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
    with contextlib.closing(library()) as connection:
        for doc, text in connection.execute("select doc, text from sentences where lang='ja' and length>=15"):
            documents[doc].append(text)
    selected = [texts for texts in documents.values() if sum(bool(POLITE.search(t)) for t in texts) / len(texts) < 0.15]
    plain = [text for texts in selected for text in texts]
    if not plain:
        raise ValueError('No eligible Japanese plain-style sentences')
    rates = {name: round(sum(bool(pattern.search(text)) for text in plain) / len(plain), 4) for name, pattern in RATES.items()}
    OUTPUT.write_text(json.dumps({'sentences': len(plain), 'documents': len(selected), 'examined_documents': len(documents), 'style': 'plain (である調)',
                                  'rates': rates}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{len(plain)} sentences of {len(selected)} plain-style documents ({len(documents)} examined): {rates}')


def show():
    print(OUTPUT.read_text(encoding='utf-8'))


# Explicit benchmarks use saved documents, not the private exemplar database.
TOPICS = {
    'empirical': ('paper', 'Explain a DiD estimate of a 2.6 percentage point employment increase, SE 0.8 points, conditional on parallel trends.'),
    'theory': ('paper', 'Explain how a binding budget constraint affects household demand in a two-good model.'),
    'referee': ('referee_report', 'Request an IV exclusion restriction justification and a first-stage table from the authors.'),
    'reading': ('reading_notes', 'Summarize a hypothetical study of entry subsidies, distinguishing its estimate from its identification assumption.'),
    'policy': ('memo', 'Explain a childcare subsidy evaluation for an agency choosing a reimbursement rate.'),
    'seminar': ('seminar', 'Present the estimand and comparison group of a hypothetical event study at a seminar.'),
    'reproduction': ('replication_readme', 'Describe how to reproduce a clustered standard error from a fixed employment dataset and specification.'),
    'correspondence': ('coauthor_request', 'Ask a coauthor to confirm the sample definition and source version before circulating Table 2.'),
}
STYLES = ('paper', 'explanatory', 'correspondence')
ARMS = ('raw', 'blacklist', 'old', 'new')
ANNOTATIONS = {
    'meaning': ('preserved', 'changed', 'ambiguous'),
    'necessity': ('necessary', 'unnecessary', 'ambiguous'),
    'sufficiency': ('sufficient', 'insufficient', 'ambiguous'),
    'sentence_readability': ('improved', 'unchanged', 'worse', 'ambiguous'),
    'document_readability': ('improved', 'unchanged', 'worse', 'ambiguous'),
}


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def json_digest(value):
    return digest(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')))


def comparison_plan(*, version, model, model_version, prompt_version, settings, seed, instructions, regex):
    """Matched generation plan; making a plan never calls a model."""
    if (not all(isinstance(x, str) and x.strip() for x in (version, model, model_version, prompt_version))
            or type(seed) is not int or not isinstance(settings, dict)
            or not isinstance(regex, dict) or not regex or set(instructions) != set(ARMS)
            or not all(isinstance(x, str) and x.strip() for x in instructions.values())):
        raise ValueError('versioned model, prompts, settings, seed and four instructions required')
    generation = dict(method='model', model=model, model_version=model_version,
                      prompt_version=prompt_version, settings=settings, seed=seed)
    cells = [dict(id=f'{topic}-{style}', topic=topic, genre=genre, style=style,
                  task=task + f' Style: {style}.', generation=generation,
                  prompts={arm: instructions[arm] for arm in ARMS})
             for topic, (genre, task) in TOPICS.items() for style in STYLES]
    return dict(version=version, cells=cells, regex=regex)


def generate_comparison(plan, generate, *, split='heldout'):
    """Call an explicitly supplied generator(prompt, model, model_version, settings, seed).

    The old/new arms see the same raw draft. Save actual outputs and exact prompts;
    labels and reader judgments are supplied later, independently of generation.
    """
    records = []
    for cell in plan['cells']:
        raw = None
        for arm in ARMS:
            prompt = cell['task'] + '\n' + cell['prompts'][arm]
            if arm in ('old', 'new'):
                prompt += '\nOriginal draft:\n' + raw
            meta = cell['generation']
            body = generate(prompt, model=meta['model'], model_version=meta['model_version'],
                            settings=meta['settings'], seed=meta['seed'])
            if not isinstance(body, str) or not body.strip():
                raise ValueError('generator returned an empty or invalid draft')
            if arm == 'raw':
                raw = body
            records.append(dict(id=cell['id'] + '-' + arm, group=cell['id'], variant=arm,
                                topic=cell['topic'], style=cell['style'], genre=cell['genre'],
                                source_kind='constructed', source={'citation': cell['id'], 'version': plan['version']},
                                split=split, generation={**meta, 'prompt': prompt, 'task': cell['task']}, text=body))
    corpus = {'version': plan['version'], 'records': records, 'regex': plan['regex']}
    validate_corpus(corpus)
    return corpus


def validate_corpus(corpus):
    """Validate provenance, paired arms, labels and independent human annotations."""
    def present(value):
        return isinstance(value, str) and bool(value.strip())

    if not present(corpus.get('version')) or not isinstance(corpus.get('records'), list) or not corpus['records']:
        raise ValueError('nonempty versioned corpus required')
    ids, groups, seen, unit_splits = set(), collections.defaultdict(dict), {}, {}
    for row in corpus['records']:
        key = row.get('id')
        if not present(key) or not re.fullmatch(r'[A-Za-z0-9_.:-]+', key) or key in ids:
            raise ValueError('missing or duplicate document ID')
        ids.add(key)
        if not all(present(row.get(k)) for k in ('text', 'topic', 'style', 'genre')):
            raise ValueError(f'{key}: document text, topic, style and genre required')
        kind, split = row.get('source_kind'), row.get('split')
        source = row.get('source', {})
        if kind not in ('human', 'constructed') or split not in ('train', 'heldout') or not all(
                present(source.get(k)) for k in ('citation', 'version')):
            raise ValueError(f'{key}: source kind, split, citation and version required')
        norm = normalized_hash(row['text'])
        if norm in seen and seen[norm] != split:
            raise ValueError(f'{key}: exact draft overlap across train and heldout')
        seen[norm] = split
        for unit in evaluation_hashes(row['text']):
            if unit in unit_splits and unit_splits[unit] != split:
                raise ValueError(f'{key}: exact evaluation unit overlap across train and heldout')
            unit_splits[unit] = split
        if kind == 'human':
            if (not all(present(source.get(k)) for k in ('author', 'permission'))
                    or source.get('permission_confirmed') is not True or row.get('generation') is not None):
                raise ValueError(f'{key}: human attribution and permission required; no model metadata')
        else:
            meta = row.get('generation', {})
            if meta.get('method') not in ('manual', 'model'):
                raise ValueError(f'{key}: constructed provenance required')
            if meta['method'] == 'manual' and not present(meta.get('author')):
                raise ValueError(f'{key}: constructed example author required')
            if meta['method'] == 'model' and (not all(present(meta.get(k)) for k in
                    ('model', 'model_version', 'prompt', 'prompt_version', 'task'))
                    or type(meta.get('seed')) is not int or not isinstance(meta.get('settings'), dict)
                    or not present(row.get('group'))):
                raise ValueError(f'{key}: model version, prompt, task, settings, seed and group required')
        labels = row.get('labels', {})
        if not isinstance(labels, dict) or any(not present(rid) or type(val) is not bool for rid, val in labels.items()):
            raise ValueError(f'{key}: rule labels must be boolean')
        if labels and not present(row.get('label_reviewer')):
            raise ValueError(f'{key}: label reviewer required')
        for axis, judgment in row.get('annotations', {}).items():
            if (axis not in ANNOTATIONS or judgment.get('status') not in ANNOTATIONS[axis]
                    or not all(present(judgment.get(k)) for k in ('reviewer', 'evidence'))):
                raise ValueError(f'{key}: invalid reader annotation')
        if 'group' in row:
            group, arm = row['group'], row.get('variant')
            if not present(group) or arm not in ARMS or arm in groups[group]:
                raise ValueError(f'{key}: invalid or duplicate comparison arm')
            groups[group][arm] = row
        elif row.get('variant') not in (None, 'standalone'):
            raise ValueError(f'{key}: comparison arm needs a group')
    for key, arms in groups.items():
        if 'raw' not in arms:
            raise ValueError(f'{key}: comparison group lacks original draft')
        def fingerprint(row):
            meta = row.get('generation') or {}
            return (row['topic'], row['style'], row['genre'], row['source_kind'], row['split'],
                    {k: v for k, v in meta.items() if k != 'prompt'})
        original = arms['raw']
        if any(fingerprint(row) != fingerprint(original) for row in arms.values()):
            raise ValueError(f'{key}: unmatched comparison arms')
        if (original.get('generation') or {}).get('method') == 'model':
            if set(arms) != set(ARMS):
                raise ValueError(f'{key}: model comparison requires all four arms')
            if any(original['text'] not in arms[arm]['generation']['prompt'] for arm in ('old', 'new')):
                raise ValueError(f'{key}: both revision prompts must contain the same original draft')
    return corpus['records']


def normalized_hash(text):
    text = unicodedata.normalize('NFKC', text)
    text = re.sub(r'\*\*|__|`', '', text)
    text = re.sub(r'\s+', '', text).strip("。.!?、,;；:\"'「」『』“”‘’")
    return digest(text)


def pieces(text):
    """Whole units, lines, sentences, clauses, table cells and delimited quotes."""
    text = re.sub(r'(?m)^\s*(?:[-*+]\s+|\d+[.)]\s+|>\s*|#+\s+)', '', text)
    yield text
    for part in re.split(r'\n+|[。！？!?]|\.(?=\s|$)|[、，,；;|]', text):
        if part.strip():
            yield part
    # Keep whole sentences, even if they contain commas.
    yield from (part for part in re.split(r'\n+|[。！？!?]|\.(?=\s|$)', text) if part.strip())
    # Soft-wrapped paragraphs may contain complete sentences across lines.
    for paragraph in re.split(r'\n\s*\n', text):
        yield from (part for part in re.split(r'[。！？!?]|\.(?=\s|$)', paragraph) if part.strip())
    for match in re.finditer(r'「([^」]+)」|『([^』]+)』|"([^"\n]+)"|`([^`\n]+)`', text):
        yield next(value for value in match.groups() if value is not None)


def evaluation_hashes(text):
    return {normalized_hash(part) for part in pieces(text) if len(part.strip()) >= 10}


def holdout_hashes(corpus):
    """Export just full digests and opaque IDs, not evaluation wording."""
    return sorted((dict(id=row['id'], sha256=value) for row in validate_corpus(corpus)
                   if row['split'] == 'heldout'
                   for value in evaluation_hashes(row['text'])),
                  key=lambda item: (item['id'], item['sha256']))


def publication_overlaps(hashes, paths):
    """Check explicit proposed public files. Report locations and IDs, never text."""
    index = collections.defaultdict(set)
    for row in hashes:
        if not re.fullmatch(r'[0-9a-f]{64}', row.get('sha256', '')) or not re.fullmatch(r'[A-Za-z0-9_.:-]+', row.get('id', '')):
            raise ValueError('holdout index must contain IDs and complete SHA-256 digests')
        index[row['sha256']].add(row['id'])

    def values(value, at=''):
        if isinstance(value, str):
            yield at or '/', value
        elif isinstance(value, list):
            for i, child in enumerate(value):
                yield from values(child, f'{at}/{i}')
        elif isinstance(value, dict):
            # Numeric positions avoid printing private text from JSON keys.
            for i, (key, child) in enumerate(value.items()):
                yield f'{at}/key:{i}', key
                yield from values(child, f'{at}/{i}')

    hits = set()
    for path in map(Path, paths):
        try:
            raw = path.read_text(encoding='utf-8')
            units = list(enumerate(raw.splitlines(), 1)) + [('document', raw)]
            if path.suffix == '.json':
                units += list(values(json.loads(raw)))
            elif path.suffix == '.jsonl':
                for n, line in enumerate(raw.splitlines(), 1):
                    units += [(f'{n}:{at}', value) for at, value in values(json.loads(line))]
            elif path.suffix == '.py':
                units += [(node.lineno, node.value) for node in ast.walk(ast.parse(raw))
                          if isinstance(node, ast.Constant) and isinstance(node.value, str)]
        except (OSError, ValueError, SyntaxError) as error:
            # Parser exceptions can retain source lines; do not print them.
            raise ValueError(f'cannot inspect publication candidate: {path}') from None
        for at, text in units:
            for part in pieces(text):
                for key in index.get(normalized_hash(part), ()):
                    hits.add((str(path), str(at), key))
    return [dict(path=path, location=at, id=key) for path, at, key in sorted(hits)]


def saved_statistics():
    """Reference the legacy human-prose rates without opening or rebuilding the library."""
    raw = OUTPUT.read_bytes()
    return {'source': 'quality/native_baseline.json', 'sha256': hashlib.sha256(raw).hexdigest(),
            'statistics': json.loads(raw), 'source_kind': 'human', 'comparable_to_benchmark': False}


if __name__ == '__main__':
    if sys.argv[1:] == ['build']:
        build()
    elif sys.argv[1:] == ['show']:
        show()
    else:
        print('usage: native_baseline.py build | show', file=sys.stderr)
        sys.exit(2)
