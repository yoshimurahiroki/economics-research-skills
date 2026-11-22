"""Produce the saved employment comparison and its research documents."""

import argparse
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from statistics import mean
import subprocess


UNIT = 'FTE employees per store'
STATES = {'NJ': 'New Jersey', 'PA': 'Pennsylvania'}
MEASURES = ('before', 'after', 'change')


def read_json(path):
    return json.loads(path.read_bytes())


def write_json(path, payload):
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def statistic(value, unit=UNIT):
    return {'value': value, 'unit': unit}


def estimate(snapshot, result_path, table_path, markdown_path=None):
    with snapshot.open(encoding='utf-8', newline='') as handle:
        stores = list(csv.DictReader(handle))
    ids = {row['store'] for row in stores}
    if '' in ids or len(ids) != len(stores) or {row['state'] for row in stores} != set(STATES):
        raise ValueError('Expected one row per store and both states')

    summary = []
    for state in STATES:
        observations = [(int(row['before']), int(row['after'])) for row in stores if row['state'] == state]
        summary.append({'state': state, 'stores': len(observations),
                        'before': mean(pre for pre, _ in observations),
                        'after': mean(post for _, post in observations),
                        'change': mean(post - pre for pre, post in observations)})
    version = snapshot.stem.removeprefix('employment-')
    result = {
        'result_id': f'employment-change-{version}',
        'input': {'version': version, 'sha256': digest(snapshot)},
        'sample': {'observation_unit': 'store', 'store_ids': sorted(ids)},
        'statistics': {
            'stores': statistic(len(stores), 'stores'),
            'contrast': statistic(summary[0]['change'] - summary[1]['change']),
            'states': {row['state']: {'stores': statistic(row['stores'], 'stores'),
                                     **{key: statistic(row[key]) for key in MEASURES}} for row in summary},
        },
    }
    write_json(result_path, result)
    with table_path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, ('state', 'stores', *MEASURES), lineterminator='\n')
        writer.writeheader()
        writer.writerows(summary)
    if markdown_path is None:
        return
    rows = ['| State | Stores | Before | After | Change |', '|:--|--:|--:|--:|--:|']
    for row in summary:
        cells = ' | '.join(f'{row[key]:.2f}' for key in MEASURES)
        rows.append(f"| {STATES[row['state']]} | {row['stores']} | {cells} |")
    markdown_path.write_text('\n'.join(rows) + f'\n\n: Mean {UNIT} by state and period.\n', encoding='utf-8')


def adopt(snapshot, trial, decision, result, table, gallery=None):
    card = read_json(decision)
    selected = read_json(trial)
    if (card['decision'] != 'adopted' or card['trial_result_id'] != selected['result_id']
            or card['initial_input'] != f"employment-{selected['input']['version']}.csv"
            or card['outcome_unit'] != selected['statistics']['contrast']['unit']
            or card['observation_unit'] != selected['sample']['observation_unit']):
        raise ValueError('Adoption record must select the trial result and its units')
    estimate(snapshot, result, table)
    if gallery is not None:
        saved = read_json(result)
        key = 'employment'
        statistics = {f'{key}.{name}': saved['statistics'][name] for name in ('stores', 'contrast')}
        write_json(gallery, {'schema': 'research-artifact-registry-v1', 'statistics': statistics,
                            'records': {key: {'source_result': saved}}, 'items': {}})


def draw(table, theme, output, pdf=None):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    settings = read_json(theme)
    with table.open(encoding='utf-8', newline='') as handle:
        rows = list(csv.DictReader(handle))
    width, height, font = {'paper': (6.3, 3.9, 11), 'projection': (12.8, 7.2, 28)}[settings['style']]
    with plt.rc_context({'font.size': font, 'svg.hashsalt': 'ers-employment', 'svg.fonttype': 'none'}):
        figure, axis = plt.subplots(figsize=(width, height), layout='constrained')
        for row, linestyle, marker in zip(rows, ('-', '--'), ('o', 's'), strict=True):
            state = row['state']
            axis.plot(('Before', 'After'), [float(row[key]) for key in ('before', 'after')],
                      label=STATES[state], color=settings[state], linestyle=linestyle, marker=marker)
        axis.set_ylabel(UNIT)
        axis.legend(frameon=False)
        axis.spines[['top', 'right']].set_visible(False)
        figure.savefig(output, metadata={'Date': None})
        if pdf is not None:
            figure.savefig(pdf, metadata={'CreationDate': None})
        plt.close(figure)


def render(source):
    environment = os.environ.copy()
    if 'DENO_DOM_PLUGIN' in environment:
        environment['QUARTO_DENO_DOM'] = environment['DENO_DOM_PLUGIN']
    subprocess.run(['quarto', 'render', source.name], cwd=source.parent, env=environment, check=True)


def note(source, table, summary, theme, target):
    shutil.copyfile(source, target)
    shutil.copyfile(summary, target.with_name('summary.md'))
    draw(table, theme, target.with_name('employment.svg'))
    render(target)


def freeze(source, release, result, table, theme, target):
    pins = read_json(release)
    actual = {'result_id': read_json(result)['result_id'], 'result_sha256': digest(result),
              'theme_sha256': digest(theme), 'table_sha256': digest(table), 'source_sha256': digest(source)}
    if any(pins[key] != value for key, value in actual.items()):
        raise ValueError('Seminar input diverges from its release pin')
    shutil.copyfile(result, target.with_name('result.json'))
    shutil.copyfile(theme, target.with_name('theme.json'))
    shutil.copyfile(release, target.with_name('release.json'))
    shutil.copyfile(table, target.with_name('summary.csv'))
    shutil.copyfile(source, target)
    draw(table, theme, target.with_name('employment.svg'))
    render(target)


def paper(source, bibliography, target):
    shutil.copyfile(source, target)
    shutil.copyfile(bibliography, target.with_name('references.bib'))
    render(target)


def publish(source, html, bibliography, table, theme, target, figure, pdf):
    for origin in (source, html, bibliography):
        shutil.copyfile(origin, target.with_name(origin.name))
    draw(table, theme, figure, pdf)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    for name, command, arguments in (
        ('estimate', estimate, 'snapshot result_path table_path markdown_path'),
        ('adopt', adopt, 'snapshot trial decision result table'),
        ('note', note, 'source table summary theme target'),
        ('freeze', freeze, 'source release result table theme target'),
        ('paper', paper, 'source bibliography target'),
        ('publish', publish, 'source html bibliography table theme target figure pdf'),
    ):
        subparser = commands.add_parser(name)
        subparser.set_defaults(command=command)
        if name == 'adopt':
            subparser.add_argument('--gallery', type=Path)
        for argument in arguments.split():
            subparser.add_argument(argument, type=Path)
    args = vars(parser.parse_args())
    args.pop('command')(**args)


if __name__ == '__main__':
    main()
