#!/usr/bin/env python3
"""Method guides: the procedures and decision criteria of methodological guide papers as checklists.

  method_guides.py build [--triggers T.json] CARD.json ...
                                         write registry/method_guides.json from guide cards; T.json maps
                                         guide ids to the runner methods that make the guide mandatory
  method_guides.py check                 validate the registry (pages, ids, families, runner methods and options)
  method_guides.py show NAME             print the checklist for a runner method, guide id or family

Each guide lists ordered decision steps, diagnostics and inference rules with the page that states them.
`project_registry.py check` requires every contracted analysis to record a decision for each required item
of the guides that cover its method (runner method, named guide, or clustering).
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / 'registry/method_guides.json'
RUNNER = ROOT / 'skills/econ-data/scripts/research_causal.py'
FAMILIES = ('did', 'event_study', 'rd', 'iv', 'cluster_inference', 'shift_share', 'synthetic_control',
            'local_projection', 'dml', 'deep_learning', 'causal_framework', 'experimental_benchmark',
            'moment_inequalities', 'model_averaging', 'forecasting', 'descriptive_and_model', 'survey_design',
            'rct_and_structural', 'partial_identification', 'factorial_experiment', 'interacted_regression',
            'decision_under_uncertainty', 'welfare_analysis', 'empirical_io', 'static_games', 'discrete_choice',
            'spatial_equilibrium', 'algorithmic_subsampling')
KINDS = {'steps': 'decision', 'diagnostics': 'what', 'inference': 'rule'}
_RANGE = r'[0-9ivxlc]+(?:[–-][0-9ivxlc]+)?'
PAGE = re.compile(rf'^(?:pdf )?pp?\. ?{_RANGE}(?:, ?(?:(?:pdf )?pp?\. ?)?{_RANGE})*$')


def runner_vocabulary():
    text = RUNNER.read_text(encoding='utf-8')
    methods = set(re.findall(r"'([a-z][a-z0-9_]+)'", text))
    return methods, methods


def problems(guides):
    methods, keys = runner_vocabulary()
    found, ids = [], [g.get('id') for g in guides]
    found += [f'{i}: listed twice' for i in sorted({i for i in ids if ids.count(i) > 1})]
    for g in guides:
        gid = g.get('id', '?')
        if g.get('family') not in FAMILIES:
            found.append(f'{gid}: family is one of {", ".join(FAMILIES)}')
        citation = g.get('citation') or {}
        found += [f'{gid}: citation.{k} is required' for k in ('authors', 'year', 'title') if not citation.get(k)]
        seen = set()
        for kind, field in KINDS.items():
            for item in g.get(kind, []):
                iid = item.get('id', '?')
                if iid in seen:
                    found.append(f'{gid} {iid}: id repeats; give each step, diagnostic and inference rule its own id')
                seen.add(iid)
                if not str(item.get(field, '')).strip():
                    found.append(f'{gid} {iid}: {kind} items state {field}')
                if not PAGE.match(str(item.get('page', '')).strip()):
                    found.append(f'{gid} {iid}: page must read "p. N" (journal page) or "pdf p. N"')
        if not g.get('steps'):
            found.append(f'{gid}: steps lists the guide\'s decisions in order')
        ers = g.get('ers') or {}
        found += [f'{gid}: runner method {m} is absent from research_causal.py'
                  for m in [*ers.get('runner_methods', []), *ers.get('triggers', [])] if m not in methods]
        for sid, key in (ers.get('option_keys') or {}).items():
            if sid not in seen:
                found.append(f'{gid}: option_keys names {sid}, which no item has')
            if not str(key).startswith('options.args.') and str(key).split('.')[-1] not in keys:
                found.append(f'{gid} {sid}: option key {key} is absent from research_causal.py')
    return found


def load(path=REGISTRY):
    return json.loads(Path(path).read_text(encoding='utf-8')).get('guides', []) if Path(path).is_file() else []


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ('build', 'check', 'show'):
        print(__doc__)
        return 2
    if argv[0] == 'build':
        args, triggers = argv[1:], {}
        if args[:1] == ['--triggers']:
            triggers, args = json.loads(Path(args[1]).read_text(encoding='utf-8')), args[2:]
        guides = [json.loads(Path(p).read_text(encoding='utf-8')) for p in args]
        unknown = set(triggers) - {g.get('id') for g in guides}
        if unknown:
            print(f'triggers name guides that no card has: {", ".join(sorted(unknown))}')
            return 1
        for g in guides:
            g.setdefault('ers', {})['triggers'] = triggers.get(g['id'], [])
        if found := problems(guides):
            print('\n'.join(found))
            return 1
        guides.sort(key=lambda g: (FAMILIES.index(g['family']), g['id']))
        REGISTRY.write_text(json.dumps({'schema': 'ers-method-guides-v1', 'guides': guides}, ensure_ascii=False, indent=2) + '\n',
                            encoding='utf-8')
        print(f'{REGISTRY.relative_to(ROOT)}: {len(guides)} guides')
        return 0
    if argv[0] == 'check':
        found = problems(load())
        print('\n'.join(found) or f'method guides: {len(load())} guides')
        return 1 if found else 0
    if len(argv) != 2:
        print('show takes one name: a runner method, guide id or family')
        return 2
    sys.path.insert(0, str(ROOT / 'harness'))
    import project_registry
    return project_registry.main(['guide', argv[1]])


if __name__ == '__main__':
    sys.exit(main())
