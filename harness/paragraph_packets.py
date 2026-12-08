#!/usr/bin/env python3
"""Write a document paragraph by paragraph through fresh agents, each sentence from exemplar sentences.

A long context buries the instructions and the exemplars, and the writer drifts back to its own sentences.
Once the content and order of a document are settled (worksheet, W1-W2/G1), each paragraph goes through
three fresh agents in turn, each given one packet file and nothing else:

  select   reads the counterpart part of the exemplars, sentence-numbered, the paragraph's claim and facts;
           it chooses three or more exemplar paragraphs from two or more exemplars, names the moves they
           share, takes from them the number of sentences and the facts each carries, picks inside them the
           exemplar sentences each new sentence follows, and lists the facts they give no place to; a review
           that drops, adds or moves a sentence or a fact returns here with its departures
  write    gets the chosen paragraphs whole, the chosen exemplar sentences verbatim, the facts placed in each
           sentence and the previous paragraph; it writes each sentence from its exemplar sentences
  review   reads the new paragraph whole beside the chosen paragraphs (moves, the hand-on from sentence to
           sentence, connectives, one name for each thing, what the paragraph establishes against its claim),
           then each new sentence above its exemplar sentences, and returns what departs

The host session spawns the agents (one new agent per packet, in order); this script only builds the
packets, checks what comes back and records it.

  paragraph_packets.py select PLAN ID     packet for the selector       -> packets/ID-select.md
  paragraph_packets.py write PLAN ID      packet for the writer         -> packets/ID-write.md
  paragraph_packets.py ingest PLAN ID     check the written paragraph, scan its expressions, trace its rows
  paragraph_packets.py review PLAN ID     packet for the reviewer       -> packets/ID-review.md
  paragraph_packets.py accept PLAN ID     read the review; when every verdict reads "same", log the rows as read beside their exemplars
  paragraph_packets.py assemble PLAN      the accepted paragraphs in plan order

PLAN is work/<topic>/plan.json:
  {"record": "work/<topic>/imitation.tsv", "language": "en", "voice": "I",
   "exemplars": ["akey.pdf", "soliman.pdf", "frakes.pdf"],
   "question": "the question the document answers", "answer": "its answer in one sentence",
   "claims": {"C1": {"claim": "...", "parent": null}, "C2": {"claim": "...", "parent": "C1"}},
   "paragraphs": [{"id": "abstract", "section": "Abstract", "part": "abstract", "claim": "C1",
                   "job": "problem, variation, finding with its size, implication",
                   "facts": {"F1": "content with its number and source", "F2": "..."}}]}
The claims form one tree under the answer (Minto 1996): each paragraph argues one claim, and each claim
with no claim below it has a paragraph; load rejects a paragraph outside the tree and a claim no paragraph
argues. A part's plan carries the subtree of that part: its root claims support the document's answer.
A fact is a note of content; its wording is no model, and review marks a draft sentence that keeps it.
`part` is the exemplar part that does the paragraph's job (abstract, introduction, "section WORDS",
conclusion, "page N" for a slide); the selector sees that part of every exemplar. A fact the selector
leaves unplaced stays out of the text: whether and where a matter is written follows the exemplars, and
being a fact earns it no place.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exemplar_pages  # noqa: E402

FIXED = ('Fixed principles: the model\'s default sentences are slop; every sentence is built from its exemplar '
         'sentences. No hedge, caveat, limitation, concession or deferral; no significance, p-value or talk of an '
         'interval containing zero; no rival explanations left open. State each fact directly. Where an exemplar '
         'sentence carries a hedge word (may, might, suggesting, likely), keep its structure and put a direct verb '
         'in that place (implies, shows, so that).')


def load(plan_path: Path) -> dict:
    plan = json.loads(plan_path.read_text(encoding='utf-8'))
    ids = [p['id'] for p in plan['paragraphs']]
    if len(ids) != len(set(ids)) or not plan.get('exemplars') or not plan.get('record'):
        raise ValueError('plan needs a record, exemplars and distinct paragraph ids')
    claims = plan.get('claims') or {}
    problems = [f'the plan needs its {key}' for key in ('question', 'answer', 'claims') if not plan.get(key)]
    problems += [f'claim {key} needs its text' for key, node in claims.items() if not node.get('claim')]
    problems += [f'claim {key}: its parent {node["parent"]} is no claim' for key, node in claims.items()
                 if node.get('parent') is not None and node['parent'] not in claims]
    for key in claims:
        seen, current = set(), key
        while current in claims and current not in seen:
            seen.add(current)
            current = claims[current].get('parent')
        problems += [f'claim {key}: its parents form a loop'] if current in seen else []
    problems += [f'{p["id"]}: its claim {p.get("claim")} is no claim' for p in plan['paragraphs'] if p.get('claim') not in claims]
    used = {node.get('parent') for node in claims.values()} | {p.get('claim') for p in plan['paragraphs']}
    problems += [f'claim {key} is a leaf; give it a paragraph' for key in claims if key not in used]
    if problems:
        raise ValueError('plan: ' + '; '.join(problems))
    return plan


def claim_line(plan: dict, item: dict) -> str:
    node = plan['claims'][item['claim']]
    parent = plan['claims'][node['parent']]['claim'] if node.get('parent') else plan['answer']
    return f'Its claim: {node["claim"].rstrip(".")}. It supports: {parent.rstrip(".")}. The document answers: {plan["question"]}'


def paragraph(plan: dict, ident: str) -> dict:
    for item in plan['paragraphs']:
        if item['id'] == ident:
            return item
    raise ValueError(f'no paragraph {ident} in the plan')


def folder(plan: dict) -> Path:
    path = Path(plan['record']).parent / 'packets'
    path.mkdir(parents=True, exist_ok=True)
    return path


def exemplar_files(plan: dict) -> list:
    record = Path(plan['record'])
    places = exemplar_pages.folders(record)
    found = []
    for name in plan['exemplars']:
        file = exemplar_pages.find(name, places)
        if file is None:
            raise ValueError(exemplar_pages.NOT_FOUND.format(name=name))
        found.append(file)
    return found


def printed_part(files: list, part: str) -> tuple[str, set[str]]:
    """The part of each exemplar, one numbered sentence per line, and the labels printed."""
    out, labels = [], set()
    for file in files:
        rows = exemplar_pages.lines(file)
        where = exemplar_pages.span(rows, part)
        if where is None:
            continue
        out.append(f'===== {file.name}')
        for number, (page, text) in enumerate(exemplar_pages.units_of(rows[where[0]:where[1]], part), 1):
            for index, sentence in enumerate(exemplar_pages.sentences(text), 1):
                label = f'{file.name} {part} ¶{number}.{index}'
                labels.add(label)
                out.append(f'[{label}] {sentence}')
    return '\n'.join(out), labels


def facts_text(item: dict, keys=None) -> str:
    return '\n'.join(f'{key}. {value}' for key, value in item['facts'].items() if keys is None or key in keys)


def build_select(plan: dict, ident: str) -> Path:
    item = paragraph(plan, ident)
    text, labels = printed_part(exemplar_files(plan), item['part'])
    if len({label.rpartition(f' {item["part"]} ¶')[0] for label in labels}) < 2:
        raise ValueError(f'fewer than two exemplars print the part {item["part"]!r}; choose a part they print (exemplar_pages.py map)')
    out_dir = folder(plan)
    (out_dir / f'{ident}-labels.json').write_text(json.dumps(sorted(labels), ensure_ascii=False), encoding='utf-8')
    target = out_dir / f'{ident}-select.json'
    departures = out_dir / f'{ident}-departures.txt'
    review = (f'\nThe review of the last paragraph built from this plan names where it departs; plan so that none '
              f'recurs:\n{departures.read_text(encoding="utf-8").strip()}\n') if departures.is_file() else ''
    body = f'''You choose the exemplar paragraphs a new paragraph is built from, and the exemplar sentences each of its
sentences follows. You write no prose.

Paragraph: {item.get("section", "")}, {ident}. Its job: {item["job"]}.
{claim_line(plan, item)}

FACTS (content only; their wording is no model)
{facts_text(item)}

EXEMPLARS: the "{item["part"]}" of each exemplar, one sentence per line, labelled [FILE PART ¶P.S]
{text}

1. Read every exemplar paragraph above. Choose three or more paragraphs, from two or more exemplars, that do
   this paragraph's job, and copy their labels without the sentence number: "FILE PART ¶P".
2. Read the chosen paragraphs whole. In "moves", name what they share: the order of their moves from claim to
   evidence to consequence, how many claims each of their sentences carries (two facts can share a sentence as
   a clause or an apposition; one fact can take two sentences), and how each sentence takes up the word or idea
   that ends the sentence before it.
3. Plan the new paragraph as those moves: the chosen paragraphs set the number of sentences and the facts each
   sentence carries. For each sentence give "from": two or more labels of sentences inside the chosen
   paragraphs that do the same job; "facts": the fact IDs it carries (none, one or several). A fact goes where
   the chosen sentences carry content of its kind and amount: a number where they give a number.
4. List in "unplaced" every fact the chosen paragraphs give no place to.
{review}
Save JSON to {target}:
{{"paragraphs": ["FILE PART ¶P", "FILE PART ¶P", "FILE PART ¶P"], "moves": "...",
 "sentences": [{{"n": 1, "job": "...", "from": ["LABEL", "LABEL"], "facts": ["F1", "F2"]}}], "unplaced": ["F3"]}}
Reply with the path only.'''
    path = out_dir / f'{ident}-select.md'
    path.write_text(body + '\n', encoding='utf-8')
    return path


def selection(plan: dict, ident: str) -> dict:
    out_dir = folder(plan)
    chosen = json.loads((out_dir / f'{ident}-select.json').read_text(encoding='utf-8'))
    labels = set(json.loads((out_dir / f'{ident}-labels.json').read_text(encoding='utf-8')))
    item = paragraph(plan, ident)
    facts = item['facts']
    problems = []
    chosen['paragraphs'] = list(dict.fromkeys(ref.strip().strip('[]') for ref in chosen.get('paragraphs', [])))
    paragraphs = set(chosen['paragraphs'])
    if len(paragraphs) < 3 or len({ref.rpartition(f' {item["part"]} ¶')[0] for ref in paragraphs}) < 2:
        problems.append('choose three or more paragraphs from two or more exemplars')
    printed = {ref.rsplit('.', 1)[0] for ref in labels}
    problems += [f'{ref} was not printed in the packet' for ref in sorted(paragraphs - printed)]
    placed = set()
    for sentence in chosen.get('sentences', []):
        refs = [ref.strip().strip('[]') for ref in sentence.get('from', [])]
        if len(set(refs)) < 2:
            problems.append(f'sentence {sentence.get("n")}: two or more exemplar sentences')
        problems += [f'sentence {sentence.get("n")}: {ref} was not printed in the packet' for ref in refs if ref not in labels]
        problems += [f'sentence {sentence.get("n")}: {ref} outside the chosen paragraphs' for ref in refs if ref.rsplit('.', 1)[0] not in paragraphs]
        problems += [f'sentence {sentence.get("n")}: no fact {key}' for key in sentence.get('facts', []) if key not in facts]
        placed.update(sentence.get('facts', []))
        sentence['from'] = refs
    unplaced = set(chosen.get('unplaced', []))
    problems += [f'fact {key} is neither assigned nor unplaced' for key in facts if key not in placed | unplaced]
    problems += [f'unplaced: no fact {key}' for key in sorted(unplaced - facts.keys())]
    if not chosen.get('sentences'):
        problems.append('no sentences planned')
    if problems:
        raise ValueError(f'{ident}-select.json: ' + '; '.join(problems) + '; run the select packet again in a new agent')
    return chosen


def previous_text(plan: dict, ident: str) -> str:
    order = [p['id'] for p in plan['paragraphs']]
    index = order.index(ident)
    if index == 0:
        return ''
    path = folder(plan) / f'{order[index - 1]}-text.txt'
    return path.read_text(encoding='utf-8').strip() if path.is_file() else ''


def exemplar_paragraphs(plan: dict, ident: str, chosen: dict) -> list[str]:
    places = exemplar_pages.folders(Path(plan['record']))
    out_dir = folder(plan)
    labels = json.loads((out_dir / f'{ident}-labels.json').read_text(encoding='utf-8'))
    blocks = ['EXEMPLAR PARAGRAPHS (read each whole: how it moves from claim to evidence to consequence, how many claims each sentence carries, how each sentence takes up the end of the one before)']
    for ref in chosen['paragraphs']:
        refs = sorted((label for label in labels if label.rsplit('.', 1)[0] == ref), key=lambda label: int(label.rsplit('.', 1)[1]))
        blocks.append(f'[{ref}]\n' + ' '.join(exemplar_pages.resolve(label, places) for label in refs))
    return blocks


def build_write(plan: dict, ident: str) -> Path:
    item, chosen = paragraph(plan, ident), selection(plan, ident)
    places = exemplar_pages.folders(Path(plan['record']))
    out_dir = folder(plan)
    blocks = exemplar_paragraphs(plan, ident, chosen)
    for sentence in chosen['sentences']:
        lines = [f'SENTENCE {sentence["n"]} ({sentence.get("job", "")})']
        lines += [f'  EXEMPLAR: {exemplar_pages.resolve(ref, places)}' for ref in sentence['from']]
        lines += [f'  FACT {key} (content only; its wording is no model): {item["facts"][key]}' for key in sentence.get('facts', [])]
        blocks.append('\n'.join(lines))
    notes = [(out_dir / f'{ident}-{kind}.txt') for kind in ('departures', 'hits')]
    notes = [path.read_text(encoding='utf-8').strip() for path in notes if path.is_file()]
    last = out_dir / f'{ident}-text.txt'
    repair = (f'\nThe last version, to rewrite from the exemplar sentences:\n{last.read_text(encoding="utf-8").strip()}\n'
              f'Each point below names where it departs from its exemplars or the facts; fix every one:\n'
              + '\n'.join(notes) + '\n') if notes and last.is_file() else ''
    before = previous_text(plan, ident)
    target = out_dir / f'{ident}-text.txt'
    body = f'''You write one paragraph, sentence by sentence.
{claim_line(plan, item)}
Build each sentence from the exemplar sentences listed under
it: keep their structure, the order of their clauses, their connectives and their kind of words, and put the facts
listed for it in place of their content. State each fact in the form its exemplar sentences use (a change as they
state a change, a size as they state a size). Of the exemplar sentences' words, drop each one that carries nothing
in the new sentence: a qualifier of degree (very, quite, rather), an adverb that repeats its verb, an adjective that
repeats its noun, a stock phrase where one word says the same (Zinsser 2001, ch. 3 and 10). Carry no fact, number,
interval or qualifier beyond those listed,
and of a listed fact only the parts its exemplar sentences carry: a number, interval, share or sample count that
none of them carries is left out. What a sentence states agrees with its facts: a direction stays as the
fact gives it, and a part left out leaves the rest claiming no more than the fact supports.
Language: {plan.get("language", "en")}. Voice: {plan.get("voice", "I")}. {FIXED}
{('The previous paragraph, for continuity: ' + before) if before else ''}
{repair}
{chr(10).join(blocks)}

Save the paragraph to {target}, one sentence per line, in the order above. Reply with the path only.'''
    path = out_dir / f'{ident}-write.md'
    path.write_text(body + '\n', encoding='utf-8')
    return path


def written(plan: dict, ident: str) -> list[str]:
    path = folder(plan) / f'{ident}-text.txt'
    return [line.strip() for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def regulated(sentences: list[str]) -> list[str]:
    import slop
    policy = slop.dictionary()
    found = []
    for number, sentence in enumerate(sentences, 1):
        for rule, match in slop.prose_matches(sentence, policy):
            if rule['action'] == 'flag':
                start, end = slop.match_span(rule, match)
                found.append(f'sentence {number}: "{sentence[start:end]}" ({rule["id"]})')
    return found


def ingest(plan: dict, ident: str) -> list[str]:
    chosen, record = selection(plan, ident), Path(plan['record'])
    sentences = written(plan, ident)
    if len(sentences) != len(chosen['sentences']):
        return [f'{ident}: {len(sentences)} sentences written for {len(chosen["sentences"])} planned; run the write packet again in a new agent']
    out_dir = folder(plan)
    hits = regulated(sentences)
    if hits:
        (out_dir / f'{ident}-hits.txt').write_text('\n'.join(hits) + '\n', encoding='utf-8')
        return [f'{ident}: regulated expressions; rebuild the write packet (it lists them) and run it in a new agent'] + hits
    for stale in ('hits.txt', 'review.txt', 'accepted'):
        (out_dir / f'{ident}-{stale}').unlink(missing_ok=True)
    item = paragraph(plan, ident)
    for name, part in {(ref.rpartition(f' {item["part"]} ¶')[0], item['part']) for s in chosen['sentences'] for ref in s['from']}:
        exemplar_pages.log(record, 'open', name, part)
    problems = []
    first = chosen['sentences'][0]['from']
    problems += exemplar_pages.trace(record, 'paragraph', ident, sentences[0], first)
    for sentence, text in zip(chosen['sentences'], sentences):
        problems += exemplar_pages.trace(record, 'sentence', f'{ident} s{sentence["n"]}', text, sentence['from'],
                                         'facts ' + ','.join(sentence.get('facts', [])))
    return problems


def rows_of(plan: dict, ident: str) -> list[dict]:
    record = Path(plan['record'])
    return [row for row in exemplar_pages.read_rows(record)
            if row['draft_location'] == ident or row['draft_location'].startswith(f'{ident} s')]


def build_review(plan: dict, ident: str) -> Path:
    out_dir = folder(plan)
    item, chosen = paragraph(plan, ident), selection(plan, ident)
    lines = ['DRAFT PARAGRAPH\n' + ' '.join(written(plan, ident))] + exemplar_paragraphs(plan, ident, chosen)
    planned = {f'{ident} s{s["n"]}': s.get('facts', []) for s in chosen['sentences']}
    for row in rows_of(plan, ident):
        if row['unit'] != 'sentence':
            continue
        lines.append(f'--- {row["draft_location"]}\nDRAFT     {row["draft_text"]}')
        lines += [f'EXEMPLAR  {text.strip()}' for text in row['exemplar_text'].split('‖')]
        lines += [f'FACT      {item["facts"][key]}' + ('  [the draft sentence keeps this wording]' if difflib.SequenceMatcher(
            None, row['draft_text'], item['facts'][key]).ratio() >= 0.8 else '') for key in planned.get(row['draft_location'], [])]
    target = out_dir / f'{ident}-review.txt'
    body = f'''First read the DRAFT PARAGRAPH whole beside the EXEMPLAR PARAGRAPHS.
{claim_line(plan, item)}
The paragraph departs when its moves,
their order, the number of claims its sentences carry or the way each sentence takes up the end of the one
before differ from what the exemplar paragraphs share; when a sentence ends on new information that the next
sentence leaves unused where the exemplar sentences use theirs; when a connective (so, because, thus, then)
claims an inference that its two sentences do not carry; or when one actor, group, measure or symbol takes two
names. It departs too when its sentences together establish less than, or other than, its claim.
Then read the sentences one by one as below.
Read each DRAFT sentence above its EXEMPLAR sentences, one by one. The draft sentence was meant to be built
from them: the same job, the same kind and amount of content, the same order of clauses, the same kind of
expression, phrasing and words, with new facts in place of theirs. A FACT line gives content; its wording is no
model, and a draft that keeps the FACT's wording where the exemplars state such content in another form (a size
word for a count, a result clause for a description) departs, and so does a number, interval, share or sample
count that none of the exemplar sentences carries. Whether a FACT, or a part of it, appears follows the
exemplar sentences: one left out is in order. A sentence departs on facts when what it states goes against its
FACT lines (a direction reversed, a claim stated beyond what the FACT supports) or carries content no FACT
line gives.
{FIXED} A direct verb standing where an exemplar has a hedge word is no departure; never ask for a hedge. A word
of the exemplars dropped because it carries nothing in the draft sentence (a qualifier of degree, an adverb that
repeats its verb, a stock phrase where one word says the same) is no departure either.

{chr(10).join(lines)}

Save to {target} the paragraph's two lines first:
PARAGRAPH form: the exemplar paragraphs' moves and how their sentences hand on, then the draft's
PARAGRAPH verdict: same
or, when it departs,
PARAGRAPH verdict: departs: what departs and how the exemplar paragraphs do it
Then save two lines per sentence, in order:
LOCATION form: the exemplars' clause order and the words that carry each clause, then the draft's, clause by clause
LOCATION verdict: same
or, when it departs,
LOCATION verdict: departs: what departs and how the exemplar sentences do it, or which fact changed and how
Reply with the path only.'''
    path = out_dir / f'{ident}-review.md'
    path.write_text(body + '\n', encoding='utf-8')
    return path


def verdicts(plan: dict, ident: str) -> tuple[list[str], list[str]]:
    text = (folder(plan) / f'{ident}-review.txt').read_text(encoding='utf-8')
    found, forms = {}, set()
    for line in text.splitlines():
        head, sep, _ = line.partition(' form:')
        if sep:
            forms.add(head.strip())
        head, sep, rest = line.partition(' verdict:')
        if sep:
            found[head.strip()] = rest.strip()
    places = ['PARAGRAPH'] + [row['draft_location'] for row in rows_of(plan, ident) if row['unit'] == 'sentence']
    missing = [f'{place}: no verdict line' for place in places if place not in found]
    missing += [f'{place}: no form line' for place in places if place not in forms]
    departs = [f'{place}: {found[place]}' for place in places
               if place in found and re.match(r'same\b', found[place].lower()) is None]
    return missing, departs


def accept(plan: dict, ident: str) -> list[str]:
    out_dir, record = folder(plan), Path(plan['record'])
    missing, departs = verdicts(plan, ident)
    if missing:
        return [f'{ident}: the review is incomplete; run the review packet again in a new agent'] + missing
    if departs:
        (out_dir / f'{ident}-departures.txt').write_text('\n'.join(departs) + '\n', encoding='utf-8')
        return [f'{ident}: the review names departures; rebuild the write packet (it lists them), run it in a new agent, '
                'then ingest and review again; where a point drops, adds or moves a sentence or a fact, rebuild '
                'and run the select packet first'] + departs
    reviewed = [line.removeprefix('DRAFT     ') for line in
                (out_dir / f'{ident}-review.md').read_text(encoding='utf-8').splitlines()
                if line.startswith('DRAFT     ')]
    sentences = written(plan, ident)
    for number in range(max(len(reviewed), len(sentences))):
        old = reviewed[number] if number < len(reviewed) else None
        new = sentences[number] if number < len(sentences) else None
        if old != new:
            return [f'{ident}: sentence {number + 1} differs from the review packet: '
                    f'reviewed {old!r}; current {new!r}; rebuild the review packet and run it in a new agent']
    for row in rows_of(plan, ident):
        exemplar_pages.log(record, 'beside', digest=exemplar_pages.digest(row))
    (out_dir / f'{ident}-departures.txt').unlink(missing_ok=True)
    (out_dir / f'{ident}-accepted').write_text('\n'.join(sentences) + '\n', encoding='utf-8')
    return []


PAPER = re.compile(r'\\begin\{abstract\}|^#{1,3}[ \t]+(?:Abstract|要旨|概要)[ \t]*$|^abstract:', re.M)


def accepted_problems(record: Path, documents: list[tuple[str, str]]) -> list[str]:
    """Each paragraph of a delivered paper (a document with an abstract) is a paragraph accepted through
    select, write and review: its sentences are those of an accepted mark in the record's packets folder."""
    marks = set()
    for path in (Path(record).parent / 'packets').glob('*-accepted'):
        lines = [line for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
        marks.add(tuple(exemplar_pages.key(line) for line in lines))
    found = []
    for name, text in documents:
        if not PAPER.search(text):
            continue
        paragraphs = exemplar_pages.draft_units(text, Path(name).suffix.lower())['paragraph']
        missing = [p for p in paragraphs
                   if tuple(exemplar_pages.key(s) for s in exemplar_pages.sentences(p) if exemplar_pages.key(s)) not in marks]
        if missing:
            found.append(f'{name}: {len(missing)} of {len(paragraphs)} paragraphs carry no accepted mark, first: '
                         f'"{missing[0][:90]}"; write each paragraph through harness/paragraph_packets.py '
                         '(select, write, ingest, review, accept) and put the accepted text in the paper')
    return found


def assemble(plan: dict) -> str:
    out_dir, out, section = folder(plan), [], None
    for item in plan['paragraphs']:
        accepted = out_dir / f'{item["id"]}-accepted'
        if not accepted.is_file():
            raise ValueError(f'{item["id"]} is not accepted yet')
        if item.get('section') != section:
            section = item.get('section')
            out.append(f'## {section}')
        out.append(' '.join(line.strip() for line in accepted.read_text(encoding='utf-8').splitlines() if line.strip()))
    return '\n\n'.join(out) + '\n'


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=('select', 'write', 'ingest', 'review', 'accept', 'assemble'))
    parser.add_argument('plan', type=Path)
    parser.add_argument('ident', nargs='?')
    args = parser.parse_args(argv)
    try:
        plan = load(args.plan)
        if args.command == 'assemble':
            print(assemble(plan), end='')
            return 0
        if not args.ident:
            raise ValueError('name the paragraph id')
        if args.command in ('select', 'write', 'review'):
            print({'select': build_select, 'write': build_write, 'review': build_review}[args.command](plan, args.ident))
            print('Give this file, and nothing else, to a new agent; then run the next step.')
            return 0
        problems = ingest(plan, args.ident) if args.command == 'ingest' else accept(plan, args.ident)
        print('\n'.join(problems) if problems else f'{args.ident}: {args.command} done')
        return 1 if problems else 0
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
