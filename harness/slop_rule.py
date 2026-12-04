#!/usr/bin/env python3
"""Add or check prose rules in quality/slop_rules.json with their must-fire and must-pass sentences.

  add SPEC.json [--max-native N] [--dry-run]
      SPEC = {"rule": {id, language, action, category, pattern, advice, ...},
              "fire": [sentences the rule must flag], "pass": [sentences it must leave alone]}.
      Writes the rule and its sentences only when the pattern compiles, the id is new, every fire
      sentence is flagged by this rule, no pass sentence is, and the rule flags at most N sentences
      (default 20) of the native exemplar library in its language. Prints a JSON summary.
  native ID [--show K]   count (and show K of) the native library sentences a saved rule flags
  check                  rules file in canonical form; every recorded sentence fires or passes as recorded
  format                 rewrite quality/slop_rules.json in canonical form (json indent 2, UTF-8)

Sentences live in harness/tests/fixtures/rule_cases.json ({"cases": [{"text", "fire": [ids], "pass": [ids]}]});
harness/tests/test_rule_cases.py runs `check`. The native library is $ERS_EXEMPLARS or
~/.local/share/econ-exemplars/library.sqlite; without it `add` records native_hits as null.
"""
import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / 'quality/slop_rules.json'
CASES = ROOT / 'harness/tests/fixtures/rule_cases.json'
sys.path.insert(0, str(ROOT / 'harness'))
import slop  # noqa: E402

REQUIRED = ('id', 'language', 'action', 'pattern', 'advice')


def canonical(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + '\n'


def load_rules():
    return json.loads(RULES.read_text(encoding='utf-8'))


def load_cases():
    return json.loads(CASES.read_text(encoding='utf-8')) if CASES.is_file() else {'cases': []}


def flagged(text, policy):
    """Rule IDs that flag TEXT under the delivery policy (any action)."""
    return {rule['id'] for rule, _ in slop.prose_matches(text, slop.delivery_policy(policy))}


def library_path():
    return Path(os.environ.get('ERS_EXEMPLARS') or Path.home() / '.local/share/econ-exemplars/library.sqlite')


def native_hits(rule, show=0):
    path = library_path()
    if not path.is_file():
        return None, []
    pattern, found = re.compile(rule['pattern']), []
    count = 0
    with contextlib.closing(sqlite3.connect(path)) as connection:
        for (text,) in connection.execute('select text from sentences where lang=?', (rule['language'],)):
            if pattern.search(text):
                count += 1
                if len(found) < show:
                    found.append(text[:200])
    return count, found


def problems_for(policy, cases):
    problems = []
    for case in cases:
        hit = flagged(case['text'], policy)
        problems += [f'must fire {rid}: {case["text"]}' for rid in case.get('fire', []) if rid not in hit]
        problems += [f'must pass {rid}: {case["text"]}' for rid in case.get('pass', []) if rid in hit]
    return problems


def add(spec_path, max_native, dry_run):
    spec = json.loads(Path(spec_path).read_text(encoding='utf-8'))
    rule, fire, keep = spec.get('rule', {}), spec.get('fire', []), spec.get('pass', [])
    errors = [f'rule needs {key}' for key in REQUIRED if not rule.get(key)]
    policy = load_rules()
    if rule.get('id') in {r['id'] for r in policy['rules']}:
        errors.append(f'rule id {rule["id"]} exists; choose a new id')
    try:
        re.compile(rule.get('pattern', ''))
    except re.error as error:
        errors.append(f'pattern does not compile: {error}')
    if not fire or not keep:
        errors.append('give at least one fire and one pass sentence')
    if errors:
        return {'status': 'rejected', 'errors': errors}
    candidate = {**policy, 'rules': [*policy['rules'], rule]}
    cases = [{'text': t, 'fire': [rule['id']]} for t in fire] + [{'text': t, 'pass': [rule['id']]} for t in keep]
    errors = problems_for(candidate, cases)
    count, sample = native_hits(rule, show=5)
    if count is not None and count > max_native:
        errors.append(f'flags {count} native sentences (limit {max_native}); narrow the pattern')
    summary = {'rule': rule['id'], 'fire': len(fire), 'pass': len(keep), 'native_hits': count, 'native_sample': sample}
    if errors:
        return {'status': 'rejected', 'errors': errors, **summary}
    if not dry_run:
        RULES.write_text(canonical(candidate), encoding='utf-8')
        recorded = load_cases()
        recorded['cases'] += cases
        CASES.parent.mkdir(parents=True, exist_ok=True)
        CASES.write_text(canonical(recorded), encoding='utf-8')
    return {'status': 'dry-run' if dry_run else 'added', **summary}


def check():
    problems = []
    if RULES.read_text(encoding='utf-8') != canonical(load_rules()):
        problems.append('quality/slop_rules.json is not canonical; run `python3 harness/slop_rule.py format`')
    policy = load_rules()
    known = {r['id'] for r in policy['rules']}
    cases = load_cases()['cases']
    problems += [f'unknown rule {rid}: {c["text"]}' for c in cases for rid in c.get('fire', []) + c.get('pass', [])
                 if rid not in known]
    problems += problems_for(policy, cases)
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    p_add = sub.add_parser('add')
    p_add.add_argument('spec')
    p_add.add_argument('--max-native', type=int, default=20)
    p_add.add_argument('--dry-run', action='store_true')
    p_native = sub.add_parser('native')
    p_native.add_argument('id')
    p_native.add_argument('--show', type=int, default=0)
    sub.add_parser('check')
    sub.add_parser('format')
    args = parser.parse_args(argv)
    if args.command == 'add':
        result = add(args.spec, args.max_native, args.dry_run)
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return 0 if result['status'] != 'rejected' else 1
    if args.command == 'native':
        rule = next((r for r in load_rules()['rules'] if r['id'] == args.id), None)
        if rule is None:
            print(f'error: no rule {args.id}', file=sys.stderr)
            return 2
        count, sample = native_hits(rule, args.show)
        print(json.dumps({'rule': args.id, 'native_hits': count, 'sample': sample}, ensure_ascii=False, indent=1))
        return 0
    if args.command == 'format':
        RULES.write_text(canonical(load_rules()), encoding='utf-8')
        return 0
    problems = check()
    print('\n'.join(problems) or 'slop_rule check: 0 problems')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
