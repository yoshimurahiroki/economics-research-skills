"""Check the replication comparison and the research task card."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from research_task import REQUIRED_FIELDS, markdown_sections, validate_card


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


if __name__ == '__main__':
    with TemporaryDirectory(prefix='ers replication ') as directory:
        root = Path(directory)
        check_replication_comparison(root)
        check_task_card(root)
