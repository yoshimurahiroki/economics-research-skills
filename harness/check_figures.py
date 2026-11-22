"""Check the saved-result publication path through the research runner."""

import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from matplotlib.collections import LineCollection
from PIL import Image

import research_artifacts as artifacts
import slop


ROOT = Path(__file__).resolve().parents[1]
MODELS = Path('skills/econ-writing/references/models')
MODEL = MODELS / 'figure-tables'
STORE = '.agents/state/figure-check.json'


def run_project(root):
    command = [sys.executable, str(ROOT / 'harness/research.py'), '--root', str(root), '--store', STORE, 'project.json']
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        tasks = json.loads((root / STORE).read_text()).get('tasks', {}) if (root / STORE).exists() else {}
        logs = [task.get('outputs', {}).get('research:execution', {}).get('value', {}).get('log', '')
                for task in tasks.values() if task['status'] == 'failed']
        raise AssertionError(result.stdout + result.stderr + '\n'.join(logs))
    return json.loads(result.stdout)


def load_example():
    spec = importlib.util.spec_from_file_location('figure_table_example', ROOT / MODEL / 'figure-table-example.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def coordinates(items, figure_id, mark):
    return [row for row in items[figure_id]['coordinate_table']['rows'] if row['mark'] == mark]


def check_saved_geometry(root, run):
    _, gallery = artifacts.gallery_registry(root, run['coordinates']['outputs']['gallery'])
    items = gallery['items']
    line = items['fig-trend']
    paths = [(row['x'], row['x_end']) for row in coordinates(items, 'fig-trend', 'segment') if row['series'] == 'control']
    assert paths == [(2018, 2019), (2021, 2022), (2024, 2025)], paths
    assert all(row['x_end'] - row['x'] == 1 for row in coordinates(items, 'fig-trend', 'segment'))
    figure = artifacts.gallery_plot(line)
    actual = [collection for collection in figure.axes[0].collections if isinstance(collection, LineCollection)]
    assert [tuple(points[:, 0]) for points in actual[0].get_segments()] == paths
    assert tuple(actual[0].get_colors()[0]) != tuple(actual[1].get_colors()[0])
    assert actual[0].get_linestyle()[0][1] is not None and actual[1].get_linestyle()[0][1] is None
    assert figure.axes[0].collections[1].get_paths()[0].vertices.shape != figure.axes[0].collections[3].get_paths()[0].vertices.shape

    bar = items['fig-choices']['coordinate_table']
    assert bar['axes']['ticks'] == ['Job search', 'Training', 'Employment']
    bars = coordinates(items, 'fig-choices', 'rectangle')
    assert [(row['y_base'], row['y_end'], row['denominator']) for row in bars] == [
        (0, 3 / 6, 6), (0, 1 / 6, 6), (0, 2 / 6, 6)]
    stacked = coordinates(items, 'fig-composition', 'rectangle')
    for group in (stacked[:3], stacked[3:]):
        assert [row['series'] for row in group] == bar['axes']['ticks']
        assert group[0]['y_base'] == 0 and group[-1]['y_end'] == 1
        assert {row['denominator'] for row in group} == {3}
    axis = artifacts.gallery_plot(items['fig-choices']).axes[0]
    assert all(rect.get_y() == 0 for rect in axis.patches) and axis.get_ylim()[0] == 0
    assert [label.get_text() for label in axis.get_xticklabels()] == bar['axes']['ticks']

    histogram = coordinates(items, 'fig-wages', 'rectangle')
    assert [(row['y_base'], row['y_end']) for row in histogram] == [(0, 3 / 5), (0, 5 / 10), (0, 3 / 15)]
    assert sum((row['x_right'] - row['x_left']) * row['y_end'] for row in histogram) == 11
    counts = coordinates(items, 'fig-hours-dense', 'polygon')
    assert sum(row['value'] for row in counts) == 5000
    for item, expected in (('fig-hours', 'N = 5'), ('fig-hours-dense', 'N = 5,000')):
        axis = artifacts.gallery_plot(items[item]).axes[0]
        assert expected in [label.get_text() for label in axis.texts]
    for figure_id in ('fig-coefficients', 'fig-event'):
        item = items[figure_id]
        bounds = coordinates(items, figure_id, 'interval')
        for bound in bounds:
            source, = bound['source_rows']
            row = item['rows'][source]
            assert row.get('role') != 'reference'
            assert [bound['lower'], bound['upper']] == [row['lower'], row['upper']]
        axis = artifacts.gallery_plot(item).axes[0]
        drawn = [marks for marks in axis.collections if isinstance(marks, LineCollection)]
        coordinate = 0 if figure_id == 'fig-coefficients' else 1
        assert [tuple(segment[:, coordinate]) for marks in drawn for segment in marks.get_segments()] == [
            (bound['lower'], bound['upper']) for bound in bounds]
    assert -1 not in [row['x'] for row in coordinates(items, 'fig-event', 'point')]
    assert items['fig-event']['coordinate_table']['audit']['confidence_level'] == .95

    audit = items['fig-regions']['coordinate_table']['audit']
    assert (audit['geographic_key'], audit['boundary_version'], audit['crs']) == (
        'district_code', 'district-grid-2025-v1', 'Local projected grid, metres')
    assert audit['unmatched_region_count'] == 1 and audit['unmatched_regions'] == ['004']
    assert audit['missing_value_region_count'] == 1 and audit['missing_value_regions'] == ['003']
    assert {mark['region']: mark['value'] for mark in coordinates(items, 'fig-regions', 'polygon')} == {
        '001': 25 / 70, '002': 42 / 95, '003': None}
    regression = items['tab-regression']
    regression['display']['show_ci'] = True
    presentation = artifacts.gallery_table_presentation(regression)
    for cell in presentation['source_cells']:
        if 'source_row' in cell:
            assert cell['base_value'] == regression['rows'][cell['source_row']][cell['field']]
            assert '*' not in cell['displayed_value']
    assert {cell['field'] for cell in presentation['source_cells']} >= {
        'estimate', 'lower', 'upper', 'n', 'cluster', 'specification', 'confidence_level'}
    for item in items.values():
        if 'coordinate_table' in item:
            rows = item['coordinate_table']['rows']
            assert [row['element_id'] for row in rows] == list(range(1, len(rows) + 1))
    print('saved figure geometry: line gaps, zero bars, denominators, bin area, scatter N, saved intervals, geographic join, regression')


def slide_typography(measurements, page):
    sizes = {'body': 28, 'heading': 32, 'title': 40}
    return measurements.keys() == sizes.keys() and all(
        abs(measurements[role]['size'] - size) <= 1
        and 'HaranoAji' in measurements[role]['family'].replace(' ', '')
        and 0 <= measurements[role]['rect'][0] < measurements[role]['rect'][2] <= page[0]
        and 0 <= measurements[role]['rect'][1] < measurements[role]['rect'][3] <= page[1]
        for role, size in sizes.items())


def check_slide_template(root):
    source = (ROOT / 'tex/slides/main.tex').read_text()
    source = source.replace(r'\title{Title}', r'\title{表題試料}')
    start, end = '%% BEGIN BODY', '%% END BODY'
    source = source[:source.index(start)] + r'''
\begin{frame}{見出試料}
本文試料
\end{frame}
'''
    source += '\n' + (ROOT / 'tex/slides/main.tex').read_text().split(end, 1)[1]
    path = root / 'type.tex'
    path.write_text(source, encoding='utf-8')
    command = ['lualatex', '-interaction=nonstopmode', '-halt-on-error', path.name]
    rendered = subprocess.run(command, cwd=root, capture_output=True, text=True)
    assert rendered.returncode == 0, rendered.stdout + rendered.stderr
    xml = subprocess.check_output(['pdftohtml', '-xml', '-stdout', '-zoom', '1', str(path.with_suffix('.pdf'))])
    fonts, found = {}, {}
    samples = {'表題試料': 'title', '見出試料': 'heading', '本文試料': 'body'}
    for page in ElementTree.fromstring(xml).findall('page'):
        fonts.update((node.get('id'), node.attrib) for node in page.findall('fontspec'))
        for child in page.findall('text'):
            name = samples.get(''.join(child.itertext()).replace(' ', '').strip())
            if name:
                font = fonts[child.get('font')]
                x, y, w, h = [float(child.get(key)) for key in ('left', 'top', 'width', 'height')]
                found[name] = {'size': float(font['size']), 'family': font['family'], 'rect': (x, y, x + w, y + h)}
    assert slide_typography(found, (960, 540)), found
    for size in (32, 26):
        bad = {**found, 'body': {**found['body'], 'size': size}}
        assert not slide_typography(bad, (960, 540))
    css = (ROOT / 'tex/slides/meeting_template.qmd').read_text().split('  revealjs:', 1)[1]
    style = re.search(r'<style>(.*?)</style>', css, re.S)[1]
    sizes = {'body': ('--r-main-font-size', 28), 'heading': ('.reveal h2', 32),
             'title': ('.reveal h1', 40), 'caption': ('.reveal figcaption', 28), 'table': ('.reveal table', 28)}
    for selector, size in sizes.values():
        assert re.search(re.escape(selector) + rf'[^}}]*?{size}pt', style), selector
    browser = os.environ.get('ERS_SLIDE_BROWSER') or shutil.which('chromium') or shutil.which('google-chrome')
    if browser:
        computed = measure_slide_css(root, style, browser)
        assert computed.keys() == sizes.keys(), computed
        for role, (_, size) in sizes.items():
            assert abs(computed[role]['px'] * 72 / 96 - size) < .02, computed
            assert 'Harano Aji Gothic' in computed[role]['family'], computed
            x, y, right, bottom = computed[role]['rect']
            assert 0 <= x < right <= 1280 and 0 <= y < bottom <= 720, computed
    print('slide typography: Japanese PDF sizes, families and bounds; ' +
          ('browser computed CSS' if browser else 'Reveal CSS declarations'))


def measure_slide_css(root, style, browser):
    path = root / 'slide-css.html'
    html = ('<!doctype html><html lang="ja"><meta charset="utf-8"><style>'
            '.reveal{font-family:var(--r-main-font);font-size:var(--r-main-font-size)}'
            '.reveal h1,.reveal h2{font-family:var(--r-heading-font)}'
            + style + '</style><div class="reveal"><div class="slides"><section>'
            '<h1 id="title">表題試料</h1><h2 id="heading">見出試料</h2><p id="body">本文試料</p>'
            '<figcaption id="caption">注記試料</figcaption><table><tr><td id="table">表の値</td></tr></table>'
            '</section></div></div><pre id="measurements"></pre><script>')
    javascript = """document.getElementById('measurements').textContent =
      JSON.stringify(Object.fromEntries(['body','heading','title','caption','table'].map(id => {
        const node = document.getElementById(id), style = getComputedStyle(node), box = node.getBoundingClientRect();
        return [id, {px: parseFloat(style.fontSize), family: style.fontFamily,
                     rect: [box.left, box.top, box.right, box.bottom]}];
      })));"""
    path.write_text(html + javascript + '</script></html>', encoding='utf-8')
    command = [browser, '--headless', '--no-sandbox', '--disable-gpu', '--window-size=1280,720',
               '--no-first-run', '--user-data-dir=' + str(root / 'slide-browser'),
               '--dump-dom', path.as_uri()]
    result = subprocess.run(command, text=True, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr
    contents = re.search(r'<pre id="measurements">([^<]+)</pre>', result.stdout)
    assert contents, result.stdout + result.stderr
    return json.loads(contents[1])


def publication_size(preset):
    expected = {'paper': (6.3, 3.9, 11), 'projection': (12.8, 7.2, 28)}[preset]
    assert artifacts.publication_preset({'preset': preset}) == expected
    return expected


def check_export_sizes(root, run):
    paths = run['display']['outputs']
    for preset in ('paper', 'projection'):
        width, height, _ = publication_size(preset)
        stem = f'{preset}-fig-trend-'
        png = root / paths[stem + 'png']
        with Image.open(png) as image:
            assert image.size == (round(width * 300), round(height * 300))
            assert all(abs(value - 300) < .01 for value in image.info['dpi'])
        pdf = (root / paths[stem + 'pdf']).read_bytes()
        assert len(re.findall(rb'/Type\s*/Page\b', pdf)) == 1
        media = re.search(rb'/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]', pdf)
        assert tuple(map(float, media.groups())) == (round(width * 72, 8), round(height * 72, 8))
        svg_path = root / paths[stem + 'svg']
        svg = ElementTree.parse(svg_path).getroot()
        assert tuple(map(float, svg.attrib['viewBox'].split())) == (0, 0, round(width * 72, 8), round(height * 72, 8))
        assert 'NotoSansCJK' in svg_path.read_text()
        for suffix in ('pdf', 'svg', 'png', 'coordinates.json'):
            assert (png.parent / ('fig-trend.' + suffix)).stat().st_size > 0
    result = artifacts.load(root / run['compute']['outputs']['result'])['records']['employment-worked-example']['source_result']
    left = artifacts.load(root / paths['paper-fig-trend-coordinates'])
    right = artifacts.load(root / paths['projection-fig-trend-coordinates'])
    assert left == right and left['result_fingerprint'] == artifacts.state.content_hash(result)
    assert 'fig-trend.pdf' in (root / paths['paper']).read_text()
    assert 'fig-trend.svg' in (root / paths['slides']).read_text()
    print('figure export: paper and projection dimensions, 300 dpi, Japanese SVG glyphs, document references')


def check_edit_invalidation(root, initial):
    specs = root / MODEL / 'figure-table-display.json'
    body = json.loads(specs.read_text())
    body['fig-trend']['colors'] = {'control': '#006B96'}
    body['fig-trend']['x_label'] = '年次'
    specs.write_text(json.dumps(body, ensure_ascii=False))
    updated = run_project(root)
    assert [updated[stage]['status'] for stage in ('compute', 'coordinates', 'display')] == ['reused', 'reused', 'executed'], updated
    old, new = initial['display']['outputs'], updated['display']['outputs']
    assert (root / old['paper-fig-trend-coordinates']).read_bytes() == (root / new['paper-fig-trend-coordinates']).read_bytes()
    assert (root / old['paper-fig-trend-svg']).read_bytes() != (root / new['paper-fig-trend-svg']).read_bytes()
    old_result = initial['compute']['outputs']['result']
    assert old_result == updated['compute']['outputs']['result']
    compute = root / MODEL / 'figure-table-compute.json'
    options = json.loads(compute.read_text())
    previous = updated
    for key, value, figure_id in [('wage_edges', [0, 5, 10, 30], 'fig-wages'),
                                  ('choice_sample', 'eligible', 'fig-choices'),
                                  ('confidence_level', .90, 'fig-event')]:
        options[key] = value
        compute.write_text(json.dumps(options))
        changed = run_project(root)
        assert [changed[stage]['status'] for stage in ('compute', 'coordinates', 'display')] == [
            'executed', 'executed', 'executed'], changed
        _, old_gallery = artifacts.gallery_registry(root, previous['coordinates']['outputs']['gallery'])
        _, new_gallery = artifacts.gallery_registry(root, changed['coordinates']['outputs']['gallery'])
        before = old_gallery['items'][figure_id]['coordinate_table']
        after = new_gallery['items'][figure_id]['coordinate_table']
        assert before['result_fingerprint'] != after['result_fingerprint'] and before['rows'] != after['rows'], key
        previous = changed
    print('figure DAG: display changes reuse calculation and coordinates; bin, denominator and interval changes recalculate')


def check_regulated_text(root, run):
    report = slop.count([root / run['display']['outputs'][name] for name in ('paper', 'slides')])
    assert not report['block'], report
    print('figure examples: regulated-expression gate passed')


def main():
    example = load_example()
    project = example.manifest(sys.executable, ('fig-trend',))
    with TemporaryDirectory(prefix='ers-figures-') as directory:
        root = Path(directory).resolve()
        for name in sorted({name for stage in project['stages'] for name in stage['inputs']}):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, root / name)
        (root / 'project.json').write_text(json.dumps(project))
        initial = run_project(root)
        assert all(record['status'] == 'executed' for record in initial.values()), initial
        check_saved_geometry(root, initial)
        check_export_sizes(root, initial)
        check_slide_template(root)
        check_edit_invalidation(root, initial)
        check_regulated_text(root, initial)


if __name__ == '__main__':
    main()
