"""Check the exploration, dated release and current-paper profiles."""

import argparse
from hashlib import sha256
import importlib.util
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import slop


ROOT = Path(__file__).resolve().parents[1]
PROJECT = Path('skills/econ-data/templates/research-project.json')
MODELS = Path('skills/econ-writing/references/models/research-publication')
READING = Path('skills/econ-literature/references/source-discovery.md')
STORE = '.agents/state/publication-check.json'


def read_json(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run_project(root):
    command = [sys.executable, str(ROOT / 'harness/research.py'), '--root', str(root), '--store', STORE,
               '--profile', 'publication', str(PROJECT)]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        tasks = read_json(root / STORE)['tasks'] if (root / STORE).exists() else {}
        logs = [task.get('outputs', {}).get('research:execution', {}).get('value', {}).get('log', '')
                for task in tasks.values() if task['status'] == 'failed']
        raise AssertionError('\n'.join([result.stdout, result.stderr, *logs]))
    return json.loads(result.stdout)


def outputs(root, run, stage):
    return {name: root / path for name, path in run[stage]['outputs'].items()}


def check_exploration_and_adoption(root, run):
    trial = outputs(root, run, 'explore')
    note = outputs(root, run, 'exploration-note')
    adopted = outputs(root, run, 'current-result')
    snapshot = root / MODELS / 'employment-v1.csv'
    result = read_json(trial['result'])
    assert result['input'] == {'version': 'v1', 'sha256': digest(snapshot)}
    assert result['result_id'] == read_json(root / MODELS / 'adoption.json')['trial_result_id']
    assert trial['result'].read_bytes() == adopted['result'].read_bytes()
    assert trial['table'].read_bytes() == adopted['table'].read_bytes()
    assert note['summary'].read_bytes() == trial['markdown'].read_bytes()
    assert '{{< include summary.md >}}' in note['source'].read_text()
    cells = re.findall(r'<td\b[^>]*>\s*([\d.]+)\s*</td>', note['html'].read_text())
    assert cells == ['4', '20.00', '22.00', '2.00', '4', '21.00', '21.00', '0.00'], cells
    tasks = read_json(root / STORE)['tasks']
    for stage, names in [('explore', ('publication.py', 'employment-v1.csv')),
                         ('exploration-note', ('exploration.qmd', 'seminar-theme.json', 'publication.py'))]:
        task = tasks[run[stage]['task']]
        prepared = task['outputs']['research:prepared']['value']
        for name in names:
            path = MODELS / name
            assert prepared['definitions'][f'input:{path}'] == digest(root / path)
    print('publication exploration: fixed input, code and theme; saved table and adopted result agree')


def check_frozen_pins(root, run):
    frozen = outputs(root, run, 'frozen-seminar')
    pins = read_json(frozen['release'])
    assert pins == read_json(root / MODELS / 'seminar-release.json')
    assert pins['result_id'] == read_json(frozen['result'])['result_id'] == 'employment-change-v1'
    assert 'Employment rose by 2.00 more per store in New Jersey' in frozen['html'].read_text()
    actual = {f'{name}_sha256': digest(frozen[name]) for name in ('result', 'theme', 'table', 'source')}
    assert all(actual[name] == pins[name] for name in actual), (actual, pins)


class Article(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.ids = []
        self.links = []
        self.images = []
        self.feed(html)

    def handle_starttag(self, tag, attributes):
        values = dict(attributes)
        if 'id' in values:
            self.ids.append(values['id'])
        if tag == 'a' and 'href' in values:
            self.links.append(values['href'])
        if tag == 'img' and 'src' in values:
            self.images.append(values['src'])


def check_paper_references(root, run, contrast):
    paper = outputs(root, run, 'paper-drawing')
    source = paper['source'].read_text()
    html = paper['html'].read_text()
    article = Article(html)
    references = set(re.findall(r'@([\w-]+)', source))
    exhibits = {ref for ref in references if ref.startswith(('fig-', 'tbl-'))}
    citations = references - exhibits
    assert {'fig-employment', 'tbl-employment'} <= exhibits
    assert 'card1994minimum' in citations
    for target in exhibits | {'ref-' + key for key in citations}:
        assert article.ids.count(target) == 1 and f'#{target}' in article.links, target
    assert not references.intersection(re.findall(r'@([\w-]+)', html)), references
    bibliography = paper['bib'].read_text()
    bib_keys = re.findall(r'^@\w+\{([^,]+),', bibliography, re.M)
    assert all(bib_keys.count(key) == 1 for key in citations)
    assert '<span class="citation"' in html and 'Card and Krueger 1994' in html
    assert '10.2307/2118030' in bibliography
    reading = (ROOT / READING).read_text().split('## Bind a reading note to a citation key\n', 1)[1].split('\n## ', 1)[0]
    assert '| BibTeX key | `card1994minimum` |' in reading and '`10.2307/2118030`' in reading
    assert 'p. 780, Table 3, row 4, column (iii)' in reading
    assert 'figures/employment.svg' in article.images
    assert paper['html'].parent / 'figures/employment.svg' == paper['figure'] and paper['figure'].is_file()
    assert '{{stat:' not in source and f'{contrast:.2f} more employees per store' in html
    assert 'follows 8 stores' in html
    print('publication references: rendered figure, table and BibTeX links resolve')


def check_changed_stages(before, after, executed):
    assert before.keys() == after.keys()
    actual = {stage for stage, info in after.items() if info['status'] == 'executed'}
    assert actual == executed, after
    for stage in before.keys() - executed:
        assert after[stage]['status'] == 'reused' and after[stage]['outputs'] == before[stage]['outputs'], after[stage]


def check_latex(root, run):
    paper = outputs(root, run, 'paper-drawing')
    directory = root / 'latex'
    (directory / 'figures').mkdir(parents=True)
    shutil.copyfile(paper['figure-pdf'], directory / 'figures/employment.pdf')
    shutil.copyfile(paper['bib'], directory / 'references.bib')
    for name in ('employment-paper', 'employment-beamer'):
        source = directory / f'{name}.tex'
        shutil.copyfile(ROOT / MODELS / source.name, source)
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/build_latex.py'), str(source)],
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        log = source.with_suffix('.log').read_text(errors='replace')
        assert 'figures/employment.pdf' in log and 'undefined references' not in log
    article_pdf = directory / 'employment-paper.pdf'
    body = subprocess.check_output(['pdftotext', str(article_pdf), '-'], text=True)
    assert 'Card and Krueger' in body and 'Figure 1' in body
    assert 'card1994minimum' in article_pdf.with_suffix('.bbl').read_text()
    metadata = subprocess.check_output(['pdfinfo', str(directory / 'employment-beamer.pdf')], text=True)
    size = re.search(r'^Page size:\s+([\d.]+) x ([\d.]+) pts', metadata, re.M)
    assert size and abs(float(size[1]) / float(size[2]) - 16 / 9) < 0.001, metadata
    print('publication LaTeX: relative figure, BibTeX and 16:9 Beamer build')


def check_regulated_text(generated):
    policy = slop.dictionary()

    for path in generated:
        body = path.read_text()
        if path.suffix == '.qmd':
            body = re.sub(r'(?m)^\{\{< include [\w./-]+ >\}\}$', r'`\g<0>`', body)
        hits = [(rule['id'], match.group(rule.get('group', 0)))
                for rule, match in slop.prose_matches(body, policy, action='flag')]
        assert not hits, (path, hits)
    print('publication text: regulated-expression gate passed')


def prepare_curation(root, names):
    models = root / MODELS
    models.mkdir(parents=True)
    for file in ('adoption.json', 'publication.py', 'employment-v1.csv'):
        shutil.copyfile(ROOT / MODELS / file, models / file)
    fixtures = ROOT / MODELS / 'curation'
    shutil.copyfile(fixtures / 'curation.json', root / 'curation.json')
    board = (ROOT / 'skills/project-work/templates/project-board.md').read_text(encoding='utf-8')
    summary = '共通標本では、ニュージャージー州の改定前後の雇用変化からペンシルベニア州の雇用変化を引いた値は [R-001] です'
    (root / 'project-board.md').write_text(
        board.replace('共通標本では州間の平均変化差が1店舗当たり +2.00 FTE', summary)
             .replace('| D1 |', '| D-002 |'), encoding='utf-8')
    shutil.copyfile(ROOT / 'skills/project-work/templates/exploration-record.md', root / 'exploration-record.md')
    store = root / '.agents/state/team.json'
    store.parent.mkdir(parents=True)
    shutil.copyfile(fixtures / 'decisions.json', store)
    shutil.copytree(fixtures / 'documents', root / 'documents')
    for name in names:
        shutil.copyfile(fixtures / 'defects' / name, root / 'documents' / name)

    producer = importlib.util.spec_from_file_location('publication_fixture', models / 'publication.py')
    publication = importlib.util.module_from_spec(producer)
    producer.loader.exec_module(publication)
    snapshot = models / 'employment-v1.csv'
    results = root / 'analysis/employment'
    results.mkdir(parents=True)
    publication.estimate(snapshot, results / 'trial.json', results / 'trial.csv')
    publication.adopt(snapshot, results / 'trial.json', models / 'adoption.json',
                      results / 'result.json', results / 'summary.csv', results / 'gallery.json')


def check_curation(directory):
    import research_curation as curator

    cases = {'copied-value': '3.2', 'superseded-decision': '3.2', 'stale-dependency': '3.3',
             'missing-conclusion': '3.4', 'duplicate': '3.5'}
    names = [name + '.md' for name in cases] + ['duplicate-peer.md']
    clean = directory / 'clean'
    prepare_curation(clean, [])
    assert not curator.check(clean)
    print('curation clean: passed')
    for name, rule in cases.items():
        root = directory / name
        files = [name + '.md']
        if name == 'duplicate':
            files.append('duplicate-peer.md')
        prepare_curation(root, files)
        findings = curator.check(root)
        assert set(findings) == {'documents/' + file for file in files}, findings
        assert all({issue[0] for issue in rows} == {rule} for rows in findings.values()), findings
        print(f'curation {name}: rejected by {rule}')
    root = directory / 'defects'
    prepare_curation(root, names)
    _, findings = curator.refresh(root)
    index = (root / 'MATERIALS.md').read_text(encoding='utf-8').split('## 要対応の資料', 1)[1].split('##', 1)[0]
    assert all(f'(documents/{name})' in index for name in names), (findings, index)
    print(f'curation index: 5 defects across {len(findings)} materials')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--curation', action='store_true')
    parser.add_argument('--directory', type=Path)
    args = parser.parse_args()
    if args.curation:
        if args.directory:
            check_curation(args.directory.resolve())
        else:
            with TemporaryDirectory(prefix='ers-curation-check-') as directory:
                check_curation(Path(directory))
        return
    manifest = read_json(ROOT / PROJECT)
    profiles = manifest['profiles']
    inputs = {name for stage in manifest['stages'] if stage['id'] in profiles['publication']['stages']
              for name in stage['inputs']}
    next_snapshot = MODELS / 'employment-v2.csv'
    inputs.add(str(next_snapshot))
    with TemporaryDirectory(prefix='ers-publication-') as directory:
        root = Path(directory)
        for name in sorted(inputs | {str(PROJECT)}):
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        initial = run_project(root)
        assert all(info['status'] == 'executed' for info in initial.values()), initial
        check_exploration_and_adoption(root, initial)
        check_frozen_pins(root, initial)
        check_paper_references(root, initial, 2.00)

        theme = root / MODELS / 'paper-theme.json'
        palette = read_json(theme)
        palette['NJ'] = '#007256'
        theme.write_text(json.dumps(palette))
        restyled = run_project(root)
        check_changed_stages(initial, restyled, {'paper-drawing'})
        before = outputs(root, initial, 'paper-drawing')
        after = outputs(root, restyled, 'paper-drawing')
        for name in ('source', 'html', 'bib'):
            assert before[name].read_bytes() == after[name].read_bytes()
        assert before['figure'].read_bytes() != after['figure'].read_bytes()
        check_frozen_pins(root, restyled)
        print('publication display edit: paper-drawing alone executes')

        current = next(stage for stage in manifest['stages'] if stage['id'] == 'current-result')
        prior_snapshot = MODELS / 'employment-v1.csv'
        current['inputs'][current['inputs'].index(str(prior_snapshot))] = str(next_snapshot)
        current['argv'][current['argv'].index(f'{{root}}/{prior_snapshot}')] = f'{{root}}/{next_snapshot}'
        (root / PROJECT).write_text(json.dumps(manifest))
        revised = run_project(root)
        check_changed_stages(restyled, revised, {'current-result', 'paper-source', 'paper-html', 'paper-drawing'})
        result = read_json(outputs(root, revised, 'current-result')['result'])
        assert result['input'] == {'version': 'v2', 'sha256': digest(root / next_snapshot)}
        assert result['result_id'] == 'employment-change-v2' and result['statistics']['contrast']['value'] == 2.5
        check_frozen_pins(root, revised)
        check_paper_references(root, revised, 2.50)
        assert after['figure'].read_bytes() != outputs(root, revised, 'paper-drawing')['figure'].read_bytes()
        print('publication input revision: current-paper stages execute; frozen result and theme hashes match')
        check_latex(root, revised)
        check_regulated_text(outputs(root, revised, stage)['source']
                             for stage in ('exploration-note', 'frozen-seminar', 'paper-drawing'))


if __name__ == '__main__':
    main()
