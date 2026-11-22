"""Check local replication, execution records and research task cards."""

import json
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory

import reproduction
from research_task import REQUIRED_FIELDS, markdown_sections, validate_card

from export_project import export, load_routes, resolve_operation


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / 'skills/econ-data/references/reproducible-workflow.md'
TEMPLATE = ROOT / 'skills/econ-data/templates/replication-comparison.json'
CARD = ROOT / 'skills/project-work/templates/research-task.md'
MASKED = '## Hand off a masked manuscript for independent replication'


def run(tool, *args, cwd=ROOT):
    command = [sys.executable, str(ROOT / 'harness' / tool), *map(str, args)]
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True)


def check_replication_comparison(root):
    folder = root / 'replication evaluation'
    folder.mkdir()
    workflow = WORKFLOW.read_text().split(MASKED, 1)[1].split('\n## ', 1)[0]
    answer, independent = re.findall(r'```csv\n(.*?)```', workflow, re.S)
    (folder / 'answer.csv').write_text(answer + 'EMP-06,reference_period,pre,period,employment-fit-v3,employment-panel,value\n'
                                      'EMP-07,employment_effect,,pp,employment-fit-v3,employment-panel,undefined\n')
    candidate = folder / 'replication.csv'
    independent += ('EMP-06,reference_period,pre,period,employment-panel,value\n'
                    'EMP-07,employment_effect,,pp,employment-panel,undefined\n')
    candidate.write_text(independent)
    config = folder / TEMPLATE.name
    shutil.copyfile(TEMPLATE, config)
    result = run('reproduction.py', 'compare', config.relative_to(root), cwd=root)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report['counts'] == {'within_tolerance': 7, 'missing_key': 0, 'comparison_failure': 0}, report

    candidate.write_text(independent.replace('EMP-05,n_obs,1240', 'EMP-05,n_obs,1241')
                         .replace('EMP-01,employment_effect,1.360000001', 'EMP-01,employment_effect,1.37')
                         .replace('EMP-02,employment_se,0.42857142857142855,pp,employment-panel',
                                  'EMP-02,employment_se,0.42857142857142855,fraction,other-panel')
                         .replace('EMP-04,employment_ci_high,2.20,pp,employment-panel,value\n', '')
                         .replace('EMP-06,reference_period,pre', 'EMP-06,reference_period,post')
                         + 'EMP-08,n_obs,5,observations,employment-panel,value\n')
    result = run('reproduction.py', 'compare', config, cwd=root)
    assert result.returncode == 1, (result.stderr, result.stdout)
    report = json.loads(result.stdout)
    assert report['counts'] == {'within_tolerance': 2, 'missing_key': 2, 'comparison_failure': 4}, report
    assert {row['key']: row['differences'] for row in report['rows']} == {
        'EMP-01': ['value'], 'EMP-02': ['unit', 'sample_id'], 'EMP-03': [],
        'EMP-04': ['independent_result'], 'EMP-05': ['value'], 'EMP-06': ['value'],
        'EMP-07': [], 'EMP-08': ['answer'],
    }, report
    candidate.write_text(independent + independent.splitlines()[1] + '\n')
    result = run('reproduction.py', 'compare', config, cwd=root)
    assert result.returncode == 2 and 'duplicate replication key EMP-05' in result.stderr, result
    print('masked replication: within tolerance, missing keys, comparison failures and duplicate keys')


def check_execution_record(root):
    helper_files = ['harness/research.py', 'harness/state.py', 'harness/local_checks.py',
                    'harness/research_evidence.py', 'harness/paragraph.py', 'scripts/route_registry.py']
    for name in helper_files:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    source = root / 'data/raw/employment panel.csv'
    source.parent.mkdir(parents=True)
    source.write_text('store,employment\nNJ03,12\n')
    wrapper = root / 'scripts/replicate.sh'
    wrapper.write_text('''#!/bin/sh
printf '%s\\n' "$OMP_NUM_THREADS" > "$2"
cat "$1" >> "$2"
''')
    wrapper.chmod(0o755)
    lock = root / 'pixi.lock'
    lock.write_text('version: 1\n')
    inputs = ['scripts/replicate.sh', 'data/raw/employment panel.csv', 'pixi.lock']
    stage = {
        'id': 'replicate', 'inputs': inputs, 'depends': {}, 'outputs': {'table': 'independent.csv'},
        'argv': [sys.executable, '-c', 'import subprocess,sys; sys.exit(subprocess.call(sys.argv[1:]))',
                 '{root}/scripts/replicate.sh', '{root}/data/raw/employment panel.csv', '{out:table}'],
        'env': {'PATH': '/usr/bin:/bin', 'OMP_NUM_THREADS': '1'},
        'runtime': {'language': 'python', 'probe_argv': [sys.executable], 'files': ['pixi.lock'], 'packages': {}},
    }
    (root / 'research.json').write_text(json.dumps({'pipeline': 'local-replication', 'stages': [stage]}))

    def execute():
        result = run('research.py', '--root', root, 'research.json')
        assert result.returncode == 0, (result.stderr, result.stdout)
        return json.loads(result.stdout)['replicate']

    first = execute()
    assert execute()['task'] == first['task'], first
    lock.write_text('version: 1\n# Pinned fixture revision 2\n')
    current = execute()
    assert current['status'] == 'executed' and current['task'] != first['task'], current
    assert (root / current['outputs']['table']).read_text() == '1\n' + source.read_text()
    config = {'manifest': 'research.json', 'tasks': {'replicate': current['task']},
              'outputs': {'replicate': {'table': {'method': 'sha256'}}},
              'allow_inputs': inputs, 'allow_env': ['PATH', 'OMP_NUM_THREADS'], 'interpreters': {}}
    (root / 'package.json').write_text(json.dumps(config))
    package = root / 'package'
    result = run('reproduction.py', 'build', '--root', root, '--config', 'package.json', package)
    assert result.returncode == 0, (result.stderr, result.stdout)
    receipt = json.loads((package / 'metadata.json').read_text())['provenance']['replicate']
    assert receipt['argv'][-2] == str(source) and len(receipt['argv']) == len(stage['argv']), receipt
    assert str(Path(receipt['argv'][-1]).parent) == str(root / receipt['cwd']), receipt
    assert receipt['execution_returncode'] == 0 and set(receipt['environment_sha256']) == {'PATH', 'OMP_NUM_THREADS'}
    runtime = receipt['runtime']
    assert runtime['files']['pixi.lock'] == reproduction.state.digest(lock), runtime
    assert runtime['observed']['executable']['sha256'] == reproduction.state.digest(Path(sys.executable).resolve()), runtime
    result = run('reproduction.py', 'reproduce', package)
    assert result.returncode == 0 and json.loads(result.stdout)['compared'] == ['replicate:table'], result
    packaged_wrapper = package / 'project/scripts/replicate.sh'
    assert packaged_wrapper.stat().st_mode & stat.S_IXUSR
    packaged_wrapper.chmod(0o644)
    result = run('reproduction.py', 'verify', package)
    assert result.returncode == 1 and 'Package executable bits differ from inventory' in result.stderr, result
    print('execution record: executable bit, environment, argv boundary, cwd, exit and locked runtime')


def check_task_card(root):
    body = CARD.read_text()
    result = run('research_task.py', CARD)
    assert result.returncode == 0, result.stderr
    lines, headings = markdown_sections(body)
    for field in REQUIRED_FIELDS:
        section = next(heading for heading in headings if heading['title'] == field)
        for start in (section['start'], section['start'] + 1):
            try:
                validate_card(''.join(lines[:start] + lines[section['end']:]))
            except ValueError as error:
                assert field in str(error), error
            else:
                raise AssertionError('Accepted a task card with missing or empty ' + field)
    try:
        validate_card(re.sub(r'```sh\n.*?```', '', body, flags=re.S))
    except ValueError as error:
        assert 'Regeneration command' in str(error), error
    else:
        raise AssertionError('Accepted a task card with a regeneration heading and no command')
    print('task card: every missing or empty required field is rejected')

    routes = load_routes(ROOT)
    for operation, condition, resources in [
        ('project-work:manage', 'weekly_research_meeting', ('research-meetings',)),
        ('econ-data:run', 'masked_manuscript_replication', ('replication-comparison-template', 'research-reproduction')),
    ]:
        selected = resolve_operation(routes, operation, conditions=[condition])['resource_sections']
        assert set(resources) <= selected.keys(), (condition, selected.keys())
    package = root / 'task-resources'
    export(package, task='project-work', mode='manage', conditions=('research_task_card',))
    card_path = package / routes['resources']['project-task-card']['export_alias']
    exported = card_path.read_text()
    validator = package / routes['resources']['project-task-validator']['export_alias']
    result = subprocess.run([sys.executable, str(validator), str(card_path)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    for resource in ('data-intake-project', 'publication-example-adoption'):
        target = routes['resources'][resource]['export_alias']
        assert f']({target})' in exported and (package / target).is_file(), (resource, target)
    print('task card distribution: routed template, validator and registered references resolve')


if __name__ == '__main__':
    with TemporaryDirectory(prefix='ers replication ') as directory:
        root = Path(directory)
        check_replication_comparison(root)
        check_execution_record(root)
        check_task_card(root)
