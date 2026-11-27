"""Check the dashboard DAG, conformance CLI, interaction and PB1 import."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import io
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from xml.etree import ElementTree

import check_figures
import research_artifacts as p6
import research_dashboard as dashboard
import state

ROOT = dashboard.ROOT
PROJECT = Path('skills/econ-data/templates/research-project.json')
EXAMPLE = PROJECT.parent / 'dashboard'
SPEC = Path('analysis/dashboard/spec.json')
STAGES = ('store-assemble', 'store-describe', 'store-explore', 'store-dashboard-results', 'dashboard')
CLI = ROOT / 'harness/research_dashboard.py'
BOARD = ROOT / 'harness/project_board.py'


def command(*args, expected=None):
    run = subprocess.run(list(map(str, args)), text=True, capture_output=True)
    if expected:
        assert run.returncode != 0 and expected in run.stderr, (args, run.stdout, run.stderr)
    else:
        assert run.returncode == 0, (args, run.stdout, run.stderr)
    return run.stdout


def read(path):
    return dashboard.read_json(path.read_bytes())


def copy(root, source, target=None):
    target = root / (target or source)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / source, target)
    return target


def initialize(root):
    manifest = read(ROOT / PROJECT)
    paths = {PROJECT}
    for stage in manifest['stages']:
        if stage['id'] in STAGES:
            paths.update(Path(path) for path in stage['inputs'] if not path.startswith('analysis/dashboard/'))
    local_cache = Path('.cache/nltk_data')
    pixi_root = Path(os.environ.get('PIXI_PROJECT_ROOT') or ROOT)
    dictionary = Path(os.environ.get('CHECK_NLTK_DATA') or pixi_root / local_cache)
    for path in sorted(paths):
        source = dictionary / path.relative_to(local_cache) if path.is_relative_to(local_cache) else path
        copy(root, source, path)
    copy(root, EXAMPLE / 'spec.json', SPEC)
    theme = read(root / SPEC)['theme']
    font_source = Path(os.environ.get('ERS_DASHBOARD_FONT', '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'))
    license_source = Path(os.environ.get('ERS_DASHBOARD_FONT_LICENSE', '/usr/share/doc/fonts-noto-cjk/copyright'))
    copy(root, font_source, theme['font'])
    copy(root, license_source, theme['license'])


def dag(root, profile):
    run = subprocess.run([sys.executable, str(ROOT / 'harness/research.py'), '--root', str(root),
                          '--profile', profile, str(PROJECT)], capture_output=True, text=True)
    if run.returncode:
        store = root / '.agents/state/team.json'
        tasks = read(store).get('tasks', {}) if store.exists() else {}
        logs = [f"{key}\n{task['outputs']['research:execution']['value']['log']}" for key, task in tasks.items()
                if task['status'] == 'failed' and 'research:execution' in task.get('outputs', {})]
        raise AssertionError(run.stdout + run.stderr + '\n'.join(logs))
    return json.loads(run.stdout)


def item_for(source, kind):
    panel = next(p for p in source['spec']['panels'] if p['type'] == kind)
    return panel['slices'][0]['item_id']


def block_for(source, iid):
    return p6.gallery_source_block(source, source['items'][iid]['metadata']['display_source'])


def check_panels(page, source, payload, root, gallery):
    _, registry = p6.gallery_registry(root, gallery)
    assert set(p['type'] for p in payload['panels']) == set(dashboard.RULES)
    hist = item_for(source, 'histogram')
    rectangles = check_figures.coordinates(registry['items'], hist, 'rectangle')
    assert len({r['x_right']-r['x_left'] for r in rectangles}) > 1
    line = item_for(source, 'time')
    assert [(r['x'], r['x_end']) for r in check_figures.coordinates(registry['items'], line, 'segment')] == [(600,601)]
    assert [r['value'] for r in check_figures.coordinates(registry['items'], line, 'reference')] == [601]
    for kind in ('group', 'coefficient'):
        iid = item_for(source, kind)
        rows = block_for(source, iid)['rows']
        bounds = check_figures.coordinates(registry['items'], iid, 'interval')
        assert [(r['lower'], r['upper']) for r in bounds] == [(r['lower'], r['upper']) for r in rows]
    assert all(r['y_base'] == 0 for r in check_figures.coordinates(registry['items'], 'bars-original', 'rectangle'))
    pair = payload['displays'][item_for(source, 'scatter')]
    assert pair['audit']['n'] == 5
    hexes = payload['displays'][item_for(source, 'hexbin')]
    assert hexes['audit']['n'] == 5000
    geo = payload['displays'][item_for(source, 'map')]
    assert geo['audit']['unmatched_regions'] == ['004'] and geo['audit']['missing_value_regions'] == ['003']
    assert any(c['display'] == '001' for c in geo['cells'])
    assert [(r['count'], r['row_denominator'], r['column_denominator'])
            for r in block_for(source, item_for(source, 'crosstab'))['rows']][1] == (0, 3, 1)
    change = block_for(source, item_for(source, 'decomposition'))['metadata']
    assert (change['base_rate'], change['rate'], change['rate_effect'], change['total_change']) == (19, 4, -17.4, -15)
    print('dashboard-panels: ten types, P6 geometry and P11 totals')
    scatter = block_for(source, item_for(source, 'scatter'))
    meta = scatter['metadata']
    contract = deepcopy(scatter)
    contract['metadata']['n'] = 500
    dashboard.validate_geometry('scatter','scatter',contract,None,{'axes':{}},'G07')
    assert meta['n'] < 500 < hexes['audit']['n']
    print('dashboard-panel-rules: dictionary, scatter cutoff and aggregate geometry')
    check_theme(page, payload, 'paper')


def check_theme(page, payload, preset):
    width, height, points = check_figures.publication_size(preset)
    for panel in payload['panels']:
        for row in panel['slices']:
            body = dashboard.section('template', row['template'], page)
            if body.startswith('<svg'):
                root = ElementTree.fromstring(body[:body.index('</svg>')+6])
                assert all(math.isclose(actual, expected, abs_tol=1e-7) for actual, expected in
                           zip(map(float, root.attrib['viewBox'].split()), (0, 0, width*96, height*96), strict=True))
                assert math.isclose(float(root.attrib['font-size']) * 72/96, points, abs_tol=1e-7)
    assert '--type-size:' + str(points) in page and 'data:font/woff;base64,' in page


def replace_script(page, identity, change):
    value = dashboard.section('script', identity, page)
    data = dashboard.read_json(value)
    change(data)
    return page.replace(value, dashboard.embedded(data), 1)


def bind(source, *, result=False):
    if result:
        for panel in source['spec']['panels']:
            for slice_ in panel['slices']:
                slice_['result_version'] = state.content_hash(source['records'][slice_['result_id']]['source_result'])
    source['inputs']['spec'] = state.content_hash(source['spec'])


def source_edit(page, change, *, result=False):
    def edit(source):
        change(source)
        bind(source, result=result)
    return replace_script(page, 'dashboard-source', edit)


def fixtures(page, source, payload):
    wanted = {'descriptive': 'n_missing', 'histogram': 'bin_low', 'group': 'lower', 'time': 'institutions',
              'crosstab': 'row_denominator', 'scatter': 'n', 'hexbin': 'count',
              'map': 'region', 'decomposition': 'contribution', 'coefficient': 'confidence_level'}
    for kind, field in wanted.items():
        def remove(package):
            block = block_for(package, item_for(package, kind))
            if field in block['metadata']:
                del block['metadata'][field]
            else:
                del block['rows'][0][field]
        yield 'R1', kind + '-contract', source_edit(page, remove, result=True)
    for kind, label, needle, replacement in [
        ('histogram','area','height="','height="1'),
        ('time','missing-month','x2="','x2="1'),
        ('time','institution-position','x1="','x1="1'),
        ('coefficient','interval-coordinate','y2="','y2="1'),
        ('map','leading-zero','001','1'),
    ]:
        panel = next(p for p in payload['panels'] if p['type'] == kind)
        if kind == 'map':
            def numeric_key(package):
                block_for(package, item_for(package, 'map'))['rows'][0]['region'] = 1
            altered = source_edit(page, numeric_key, result=True)
        else:
            body = dashboard.section('template', panel['slices'][0]['template'], page)
            if label in ('missing-month', 'interval-coordinate'):
                line = next(mark for mark in re.findall(r'<line[^>]+/>', body) if 'stroke-width="2"' in mark)
                altered = page.replace(body, body.replace(line, line.replace(needle,replacement,1),1),1)
            else:
                altered = page.replace(body, body.replace(needle,replacement,1),1)
        yield 'R1', label, altered

    def wrong_rule(package):
        next(p for p in package['spec']['panels'] if p['type'] == 'time')['rule'] = 'G21'
    yield 'R2', 'rule-plot', source_edit(page, wrong_rule)

    def source_more(package):
        block_for(package, item_for(package, 'scatter'))['metadata'].update(source_n=501, selection='Saved selection')
    yield 'R2', '501-pairs', source_edit(page, source_more, result=True)

    def old_version(package):
        block_for(package, item_for(package, 'coefficient'))['metadata']['adopted_result_version'] = 'f'*64
    yield 'R5', 'older-report-result', source_edit(page, old_version, result=True)
    yield 'R5', 'data-record', source_edit(page, lambda package: package.update(data_record='e30='))
    panel = next(p for p in payload['panels'] if p['type'] == 'descriptive')
    table = dashboard.section('template', panel['slices'][0]['template'], page)
    yield 'R5', 'handwritten-cell', page.replace(table, re.sub(r'(</td><td[^>]*>)\d+', r'\g<1>9999', table, count=1), 1)

    def change_endpoint(data):
        cells = data['displays'][item_for(source,'coefficient')]['cells']
        next(cell for cell in cells if cell['source_path'][-1] == 'upper')['display'] = '99'
    yield 'R5', 'interval-provenance', replace_script(page, 'dashboard-payload', change_endpoint)
    yield 'R6', 'clock', replace_script(page, 'dashboard-payload', lambda data: data.update(generated_at='2027-01-01T10:00:00Z'))
    yield 'R6', 'absolute-path', source_edit(page, lambda data: data['inputs'].update(manifest_path='/tmp/project.json'))
    for name, node in [('external-script', '<script src="https://example.org/app.js"></script>'),
                       ('relative-css', '<link rel="stylesheet" href="plot.css">'),
                       ('external-map-tile', '<img src="https://example.org/tile.png">')]:
        yield 'R7', name, page.replace('</head>', node + '</head>', 1)
    yield 'R7', 'system-font', page.replace('data:font/woff;base64,', 'local("Noto Sans"),', 1)

    def too_many(package):
        slices = next(p for p in package['spec']['panels'] if p['type'] == 'time')['slices']
        slices.append(slices[0])
    yield 'R8', 'seventh-slice', source_edit(page, too_many)
    yield 'R8', 'total-bytes', page + ' ' * (8*dashboard.MIB)
    def more_targets(package):
        identity = item_for(package, 'descriptive')
        block = block_for(package, identity)
        package['items'][identity]['display']['column_order'] = ['variable', 'n', 'mean']
        block['rows'] += [deepcopy(block['rows'][0]) for _ in range(665)]
    yield 'R8', 'targets', source_edit(page, more_targets, result=True)
    def more_vertices(package):
        polygon = block_for(package, item_for(package,'map'))['boundary']['rows'][0]['geometry']['coordinates'][0]
        polygon[1:1] = [polygon[0]] * 99986
    yield 'R8', 'vertices', source_edit(page, more_vertices, result=True)

    from fontTools import subset
    from fontTools.ttLib import TTFont
    woff = dashboard.stylesheet_font(page)
    with TTFont(io.BytesIO(base64.b64decode(woff)), recalcTimestamp=False) as face:
        subsetter = subset.Subsetter()
        subsetter.populate(unicodes=sorted(set(face.getBestCmap()) - {ord('店')}))
        subsetter.subset(face)
        out = io.BytesIO()
        face.save(out)
    yield 'R9', 'font-glyph', page.replace(woff, base64.b64encode(out.getvalue()).decode(), 1)
    yield 'R9', 'role-color', page.replace('stroke="#0072B2"', 'stroke="#111111"', 1)
    def bar_limit(package):
        axis = block_for(package, 'bars-original')['metadata']['dashboard']['axes']['y']
        axis['domain'][0] = .01
        axis['ticks'].pop(0)
    yield 'R9', 'bar-zero', source_edit(page, bar_limit, result=True)
    def missing_denominator(package):
        del block_for(package, item_for(package,'descriptive'))['metadata']['dashboard']['context']['denominator']
    yield 'R9', 'denominator', source_edit(page, missing_denominator, result=True)
    def empty_title(package):
        block_for(package, item_for(package,'map'))['title'] = ''
    yield 'R9', 'empty-title', source_edit(page, empty_title, result=True)
    for name, probe in [
        ('P4','統計的に有意な上昇が見られた。'),
        ('ja-affirmative-predicate','取込・キー・標本・結合・縦横変換・文字列操作の不足行を実装した。'),
    ]:
        yield 'R10', name, page.replace('</main>', f'<p>{probe}</p></main>', 1)
    # Rhythm findings are editorial candidates. A tampered frame still fails R6.
    for name, probe in [
        ('ja-ending-run','取込処理を追加した。キーの検査を照合した。標本の脱落数を更新した。'),
        ('ja-noun-chain','家計・所得・雇用・資産・消費・貯蓄の各変数を調べた。'),
        ('ja-short-run','賃金が上がる。雇用が減る。物価も動く。'),
    ]:
        hits = dashboard.slop.ja_rhythm(probe, include_review=True)
        assert any(hit['rule'] == name and hit.get('action') == 'review' for hit in hits), hits
        dashboard.prose_gate([probe])
        yield 'R6', name, page.replace('</main>', f'<p>{probe}</p></main>', 1)
    for name, mutation in [
        ('unknown-property', lambda s: s.update(extra='x')),
        ('duplicate-panel', lambda s: s['panels'].append(s['panels'][0])),
        ('unknown-item', lambda s: s['panels'][0]['slices'][0].update(item_id='bogus')),
        ('unknown-version', lambda s: s['panels'][0]['slices'][0].update(result_version='0'*64)),
        ('axis-order', lambda s: next(p for p in s['panels'] if p['type']=='time')['dimensions'].reverse()),
    ]:
        yield 'spec', name, source_edit(page, lambda d: mutation(d['spec']))


def check_negative(root, page, source, payload):
    paths = []
    for number, (rule, case, body) in enumerate(fixtures(page, source, payload), 1):
        assert body != page, case
        path = root / 'fail' / f'{number:02}-{rule}-{case}' / 'index.html'
        path.parent.mkdir(parents=True)
        path.write_text(body, encoding='utf-8')
        paths.append((rule, path))
    # The fixtures are independent files; one CLI process each runs in parallel.
    with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as pool:
        list(pool.map(lambda row: command(sys.executable, CLI, 'check', row[1], expected=row[0] + ' '), paths))
    (root / 'fail.json').write_text(json.dumps([(rule, str(path)) for rule, path in paths]), encoding='utf-8')
    print(f'dashboard-conformance: rejected {len(paths)} independent CLI fixtures')


DENO_CHECKS = """
const verify = (test, name) => { if (!test) throw new Error(name); };
const panel = kind => payload.panels.find(p => p.type === kind);
const time = panel("time");
const seen = new Set();
const visit = slice => {
  if (seen.has(slice.id)) return;
  seen.add(slice.id);
  for (const axis of time.dimensions)
    for (const value of interaction.choices(time, slice, axis)) visit(interaction.change(time, slice, axis, value));
};
visit(interaction.fallback(time));
verify(seen.size === time.slices.length, "R3 reachability");
const first = interaction.fallback(time);
verify(!interaction.choices(time, first, "period").has("jan") &&
  interaction.change(time, first, "period", "jan") === first, "R3 unavailable tuple");
const b = interaction.change(time, first, "group", "B");
verify(b.values.period === "jan-feb" && interaction.differences(b, first.values, "group").includes("period"),
  "R3 dependent axis report");
const group = panel("group");
const source = interaction.fallback(group);
const display = payload.displays[source.item_id];
const interval = Object.keys(display.targets).find(key => interaction.groupKeys(display, key).includes("store:A")
  && display.targets[key].cells.some(i => display.cells[i].source_path.at(-1) === "lower"));
const hover = interaction.inspect(payload, source, interval);
const expected = saved.records[source.result_id].source_result.displays[source.item_id].rows[0];
verify(hover.some(cell => cell.source_path.at(-1) === "lower" && cell.display === String(expected.lower)
  && cell.result_id === source.result_id && cell.result_version === source.result_version), "R3 exact inspection value");
verify(hover.some(cell => cell.source_path.at(-1) === "n" && cell.display === String(expected.n)) &&
  hover.some(cell => cell.label === "分母" && cell.unit === "件" && cell.display === String(expected.denominator)),
  "R3 saved N, denominator and unit");
const cross = payload.displays[interaction.fallback(panel("crosstab")).item_id];
verify(interaction.highlight(display, "store:A").length && interaction.highlight(cross, "store:A").length &&
  !interaction.highlight(cross, "another:A").length, "R3 group key across table and plot");
const hex = panel("hexbin");
verify(interaction.globalChoices(payload.panels, "group").includes(time)
  && interaction.globalChoices(payload.panels, "group").includes(hex), "R3 shared filter scope");
verify(interaction.hexGroup(payload, hex, interaction.fallback(hex), "store:A").values.group === "A" &&
  interaction.hexGroup(payload, hex, interaction.fallback(hex), "another:A").values.group === "all", "R3 aggregate switch");
verify(interaction.switchPanel(source, time) === first, "R3 panel default");
const change = panel("decomposition");
const slice = interaction.fallback(change);
const d = payload.displays[slice.item_id];
const ids = Object.keys(d.targets).filter(id => d.targets[id].cells.some(i => d.cells[i].source_path.at(-1) === "contribution"));
const stubs = interaction.draft(payload, change, slice, ids, observation);
verify(stubs.length === 1 && stubs[0].finding.n_observations === 4 && stubs[0].finding.n_entities === 2
  && stubs[0].evidence.some(cell => cell.field === "contribution")
  && stubs[0].finding.source_rows.join(",") === "0,1,2,3", "R4 original evidence scope");
verify(interaction.draft(payload, change, slice, ids.slice(0,2), observation).length === 2, "R4 separate evidence scopes");
console.log(JSON.stringify(stubs[0]));
"""
OBSERVATION = '成約率は1月の19％から2月の4％へ下がり、店舗内の寄与は−17.4ポイントだった。'


def check_interaction(root, page, payload, source):
    deno = os.environ.get('CHECK_DENO') or shutil.which('deno') or ROOT / '.pixi/envs/default/bin/deno'
    intro = ('const payload = ' + dashboard.embedded(payload) + ';\nconst saved = '
             + dashboard.embedded(source) + ';\nconst observation = ' + dashboard.embedded(OBSERVATION) + ';\n')
    module = dashboard.section('script', 'dashboard-interaction', page)
    path = root / 'interaction.js'
    path.write_text(intro + module + DENO_CHECKS, encoding='utf-8')
    stub = json.loads(command(deno, 'run', '--no-config', '--no-prompt', path))
    for label, old, new in [
        ('unavailable', 'return new Set(panel.slices', 'return new Set([...["jan"], ...panel.slices'),
        ('precision', '...display.cells[i], result_id:', '...display.cells[i], display: "0.00", result_id:'),
        ('classification', 'groupKeys(display, id).includes(key)', 'groupKeys(display, id).some(g => g.split(":")[1] === key.split(":")[1])'),
    ]:
        altered = module.replace(old, new, 1)
        if label == 'unavailable':
            altered = altered.replace('.map(slice => slice.values[axis]));', '.map(slice => slice.values[axis])]);', 1)
        assert altered != module
        path.write_text(intro + altered + DENO_CHECKS, encoding='utf-8')
        command(deno, 'run', '--no-config', '--no-prompt', path, expected='Error: R3')
    path.write_text(intro + module + DENO_CHECKS, encoding='utf-8')
    print('dashboard-interaction: Deno sparse tuples, exact inspection and classification-qualified groups')
    return stub


def check_board(root, stages, stub):
    import research_task

    origin = stages['store-explore']['outputs']
    exploration = root / origin['result']
    shutil.copyfile(root / origin['records'], root / 'project-board.md')
    shutil.copyfile(exploration, root / 'result.json')
    gallery = stages['store-dashboard-results']['outputs']['gallery']
    stub_file = root / 'finding-conversion-change-original-jan-feb.json'

    def update(value, hypothesis='H-001a', expected=None):
        state.save(stub_file, value)
        return command(sys.executable, BOARD, 'update', '--root', root, '--finding-stub', stub_file,
                       '--finding-gallery', gallery, '--hypothesis', hypothesis, '--now', '2026-11-20T00:00:00Z',
                       expected=expected)

    imported = json.loads(update(stub))
    identity = imported['finding_id']
    assert identity == 'F-004'
    link = f'[{identity}](analysis/dashboard/findings/{identity}.json)'
    assert json.loads(update(stub)) == imported
    for path in ('board.md', 'board/sales.md'):
        body = (root / path).read_text()
        assert '## 発見' in body and OBSERVATION in body and link in body.replace('../analysis', 'analysis')
    tables = research_task.validate_board((root / 'project-board.md').read_text(), root / 'project-board.md')
    hypothesis = next(row for row in tables['仮説'] if row['仮説ID'] == 'H-001a')
    assert hypothesis['発見ID'].count(link) == 1
    for key in ('evidence', 'result_version'):
        bad = deepcopy(stub)
        if key == 'evidence':
            bad[key][0]['row'] = 999
        else:
            bad[key] = 'f' * 64
        update(bad, expected='R4 ')
    update(stub, hypothesis='H-999', expected='R4 unknown hypothesis')
    state.save(stub_file, stub)
    previous = read(root / SPEC)
    state.save(root / SPEC, {**previous, 'title': '店舗月の採用結果'})
    command(sys.executable, BOARD, 'update', '--root', root, '--now', '2026-11-20T00:00:00Z')
    state.save(root / SPEC, previous)
    print('dashboard-finding-board: saved evidence, H-001a link, both boards and stable F-ID')


def build_variant(root, stages, folder, spec, gallery=None, expected=None):
    folder.mkdir(parents=True)
    inputs = stages['store-dashboard-results']['outputs']
    spec_path = folder / 'spec.json'
    state.save(spec_path, spec)
    guide = ROOT / 'skills/econ-data/references/dashboard.md'
    example = next(line for line in guide.read_text().splitlines()
                   if line.startswith('pixi run --locked python harness/research_dashboard.py build '))
    paths = {'.': root, str(SPEC): spec_path, 'GALLERY': gallery or inputs['gallery'],
             'DATA_RECORD': inputs['record'], 'PROJECT_MANIFEST': PROJECT,
             'index.html': folder/'index.html', 'version.json': folder/'version.json'}
    command(sys.executable, CLI, *(paths.get(arg, arg) for arg in shlex.split(example)[5:]), expected=expected)
    if expected:
        assert not (folder / 'index.html').exists() and not (folder / 'version.json').exists()
    return folder / 'index.html'


def budget_variant(root, stages, source, folder):
    spec = deepcopy(source['spec'])
    _, registry = p6.gallery_registry(root, stages['store-dashboard-results']['outputs']['gallery'])
    result = next(iter(registry['records'].values()))['source_result']
    panels = [next(p for p in spec['panels'] if p['type'] == kind) for kind in ('crosstab', 'map', 'time')]
    weighted = []
    # Six saved tuples of identical synthetic inputs provide the fixed capacity case.
    options = [{'id': f'case-{i}', 'label': f'表示{i}'} for i in range(6)]
    spec['dimensions'] = {'period': {'label': '表示', 'options': options}}
    for panel in panels:
        origin = panel['slices'][0]
        block = block_for(registry, origin['item_id'])
        clones = []
        for i, option in enumerate(options):
            iid = f"{origin['item_id']}-case-{i}"
            clone = deepcopy(block)
            clone['figure_id'] = iid
            values = {'period': option['id']}
            clone['metadata']['dashboard_slice'] = values
            result['displays'][iid] = clone
            clones.append({**origin, 'id': option['id'], 'item_id': iid, 'values': values})
        weighted.append({**panel, 'dimensions': ['period'], 'slices': clones, 'default_slice': clones[0]['id']})
    spec['panels'] = [{**weighted[i % len(weighted)], 'id': f'panel-{i:02}'} for i in range(50)]
    version = state.content_hash(result)
    for panel in spec['panels']:
        for slice_ in panel['slices']:
            slice_['result_version'] = version
    registry['items'] = p6.prepare_gallery_items({'records': registry['records']})
    target = root / 'budget-gallery.json'
    p6.save_registry(target, registry)
    page = build_variant(root, stages, folder, spec, target)
    returned = read(folder / 'version.json')
    assert returned['panels'] == 50 and returned['slices'] == 300 and page.stat().st_size <= 8 * dashboard.MIB
    assert_latency(2000, 150)
    for timing in ((2001,150),(2000,151)):
        try:
            assert_latency(*timing)
        except ValueError as exc:
            assert 'R8 ' in str(exc)
        else:
            raise AssertionError(timing)
    print('dashboard-budget: 50 panels, 300 slices, page', page.stat().st_size, 'bytes; timing thresholds')
    return page


def assert_latency(initial, switch):
    dashboard.cap(initial, 2000, 'reference initial load ms')
    dashboard.cap(switch, 150, 'reference switch ms')


def check_browser(root, page, budget, expected_stub):
    browser = os.environ.get('ERS_SLIDE_BROWSER') or shutil.which('chromium') or shutil.which('google-chrome')
    reference = os.environ.get('ERS_DASHBOARD_REFERENCE') == '1'
    if not browser:
        assert not reference, 'R8 Chromium required by ERS_DASHBOARD_REFERENCE=1'
        print('dashboard-offline: static conformance; Chromium 0')
        return expected_stub
    from websocket import create_connection

    profile = root / 'chromium'
    proc = subprocess.Popen([browser, '--headless', '--no-sandbox', '--disable-gpu', '--no-first-run',
                             '--window-size=1280,720', '--disable-background-networking', '--remote-debugging-port=0',
                             '--user-data-dir=' + str(profile), 'about:blank'], stderr=subprocess.PIPE, text=True)
    try:
        port = next(line.strip().split(':')[2].split('/')[0] for line in proc.stderr if 'DevTools listening on' in line)
        with urlopen(f'http://127.0.0.1:{port}/json/list', timeout=15) as response:
            pages = json.load(response)
        transport = create_connection(next(tab['webSocketDebuggerUrl'] for tab in pages if tab['type']=='page'),
                                      suppress_origin=True, timeout=20)
        events = []
        seq = 0

        def send(method, **params):
            nonlocal seq
            seq += 1
            transport.send(json.dumps({'id': seq, 'method': method, 'params': params}))
            while True:
                result = json.loads(transport.recv())
                if result.get('id') == seq:
                    assert 'error' not in result, (method, result)
                    return result['result']
                events.append(result)

        def evaluate(expression):
            result = send('Runtime.evaluate', expression=expression, awaitPromise=True, returnByValue=True)
            assert 'exceptionDetails' not in result, result
            return result['result'].get('value')

        def open_page(path):
            send('Page.navigate', url=path.as_uri())
            return evaluate('new Promise(resolve => {const poll = () => window.dashboardReady ? '
                            'window.dashboardReady.then(resolve) : setTimeout(poll, 10); poll()})')

        send('Network.enable')
        send('Network.emulateNetworkConditions', offline=True, latency=0, downloadThroughput=0, uploadThroughput=0)
        send('Page.enable')
        send('Emulation.setDeviceMetricsOverride', width=1280, height=720, deviceScaleFactor=1, mobile=False)
        download = root / 'downloads'
        download.mkdir()
        send('Page.setDownloadBehavior', behavior='allow', downloadPath=str(download))
        try:
            open_page(page)
            assert evaluate('document.fonts.check("14px Research", "店舗") && '
                            'document.querySelectorAll(".chart").length > document.querySelectorAll(".chart > *").length')
            for panel in json.loads(dashboard.section('script', 'dashboard-payload', page.read_text()))['panels']:
                pid = json.dumps('panel-' + panel['id'])
                assert evaluate('new Promise(resolve => {const p = document.getElementById(' + pid + '); '
                                'p.scrollIntoView(); const poll = () => p.querySelector(".chart > *") ? '
                                'resolve(true) : requestAnimationFrame(poll); poll()})')
            evaluate("""(() => {
              const panel = document.querySelector("#panel-conversion-change");
              for (const row of panel.querySelectorAll("tbody tr")) row.lastElementChild.click();
              panel.querySelector("textarea").value = """ + json.dumps(expected_stub['finding']['observation']) + """;
              panel.querySelector(".save").click();
            })()""")
            filename = download / 'finding-conversion-change-original-jan-feb.json'
            for _ in range(30):
                if filename.exists():
                    break
                evaluate('new Promise(resolve => setTimeout(resolve, 50))')
            downloaded = read(filename)
            assert downloaded['finding'] == expected_stub['finding']
            assert not [e for e in events if e.get('method') == 'Network.requestWillBeSent'
                        and e['params']['request']['url'].startswith(('http:', 'https:'))], events
            if reference:
                initial, switching = [], []
                for _ in range(5):
                    initial.append(open_page(budget))
                    switching.append(evaluate("""new Promise(resolve => {
                      const start = performance.now();
                      const select = document.querySelector('[data-filter="period"]');
                      select.value = "case-1";
                      select.dispatchEvent(new Event("change"));
                      requestAnimationFrame(() => requestAnimationFrame(() => resolve(performance.now() - start)));
                    })"""))
                print('dashboard-budget timing ms:', max(initial), max(switching))
        finally:
            transport.close()
    finally:
        proc.terminate()
        proc.wait(timeout=15)
    print('dashboard-offline: Chromium file://, zero external requests and download')
    return downloaded


def check(root):
    one, two = root/'first', root/'second'
    initialize(one)
    first = dag(one, 'dashboard')
    initialize(two)
    second = dag(two, 'dashboard')
    assert all(stage['status'] == 'executed' for run in (first, second) for stage in run.values())
    for output in ('html','record'):
        assert (one / first['dashboard']['outputs'][output]).read_bytes() == (two / second['dashboard']['outputs'][output]).read_bytes()
    path = one / first['dashboard']['outputs']['html']
    page = path.read_text(encoding='utf-8')
    source = dashboard.read_json(dashboard.section('script', 'dashboard-source', page))
    payload = dashboard.read_json(dashboard.section('script', 'dashboard-payload', page))
    command(sys.executable, CLI, 'check', path, '--record', one / first['dashboard']['outputs']['record'])
    print('dashboard-byte-identical: independent DAG runs, HTML and version record')
    check_panels(page, source, payload, one, first['store-dashboard-results']['outputs']['gallery'])
    changed = deepcopy(source['spec'])
    changed['title'] = '店舗月の来店件数と成約件数'
    state.save(one/SPEC, changed)
    reused = dag(one, 'dashboard')
    assert all(stage['status'] == ('executed' if name == 'dashboard' else 'reused') for name, stage in reused.items())
    state.save(one/SPEC, source['spec'])
    spec = deepcopy(source['spec'])
    spec['theme']['preset'] = 'projection'
    projection = build_variant(one, first, root/'projection', spec).read_text()
    check_theme(projection, payload, 'projection')
    print('dashboard-theme: paper and projection type, geometry, font and result context')
    invalid = deepcopy(source['spec'])
    invalid['data']['version'] = '0'*64
    build_variant(one, first, root/'invalid-build', invalid, expected='R5 ')
    stub = check_interaction(root, page, payload, source)
    check_negative(root, page, source, payload)
    capacity = budget_variant(one, first, source, root/'budget')
    stub = check_browser(root, path, capacity, stub)
    check_board(one, first, stub)
    (root / 'worked-html').write_text(str(path) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workdir', type=Path, default=os.environ.get('ERS_DASHBOARD_CHECK_DIR'),
                        help='retain the separate evaluation directories and CLI fixtures')
    args = parser.parse_args()
    if args.workdir:
        args.workdir.mkdir(parents=True, exist_ok=True)
        check(args.workdir.resolve())
    else:
        with TemporaryDirectory(prefix='ers-dashboard-check-') as folder:
            check(Path(folder))


if __name__ == '__main__':
    main()
