#!/usr/bin/env python3
"""Generate the project and perspective boards from the project-work records."""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
from html import escape
import json
import os
from pathlib import Path
import re
import tempfile

from research_task import (BOARD_COLUMNS, BOARD_STATES, HYPOTHESIS_COLUMNS, OPEN_IDEAS, SCORES, board_cells,
                           board_purpose, board_section, board_sections, board_title, board_value,
                           markdown_table, score_key, validate_board as validate_base_board, validate_exploration)
from state import content_hash, locked, relative, save

RECORDS = 'project-board.md'
OVERALL = 'board.md'
LEDGER = 'board/feedback.json'
REPORTS = 'reports'
JST = timezone(timedelta(hours=9), 'JST')
MARKER = '<!-- ERS project board -->'
INPUT = '## フィードバック（ここに書く）'
HELP = '> 入力例 `- W1 やり直し: 指示`、`- W1 修正: 指示`、`図1の集計値を確認する`。'
FEEDBACK = re.compile(r'([A-Za-z][A-Za-z0-9_-]*)\s+(やり直し|修正)\s*[:：]\s*(.*)')
LANES = ('実行中', '差し戻し', '待ち', '完了')
WORK_PLAN_STATES = (*BOARD_STATES, '停止')
OPTIONAL_LANES = ('停止', '打切り')
LINK = re.compile(r'\]\((?!(?:[A-Za-z][A-Za-z0-9+.-]*:|[/#]))(?=[^\s)])')
IDEA_LIMIT = 15
EXPLORE_LIST = '探索記録'
EXPLORE_LOG = '論点の更新履歴'
EXPLORE_COLUMNS = ('親ID', '分け方の軸', '影響点', '不確実性点', '解決可能性点', '探索状態', '仮説への影響')
EXPLORE_LOG_COLUMNS = ('記録', '回', '論点ID', '影響', '内容')



PROGRESS_LINE = re.compile(r'- (?:[01]\d|2[0-3]):[0-5]\d *\| *([^|]+)\| *([^|]+)\| *([^|]+)')
PROGRESS_PAST = re.compile(r'(?:した|しました|だった|でした)[。．]?$')
PROGRESS_PLAN = re.compile(r'予定|方針|引き上げ|これから|次に[^。．]*する')
PROGRESS_EVIDENCE = re.compile(
    r'`[^\s`]+(?:/[^\s`]+|\.[A-Za-z0-9]+)`|(?:[\w.-]+/)+[\w.-]+'
    r'|\brun:[0-9a-f]{8}\b|(?<![\w:/.-])[0-9a-f]{7,40}(?![\w/])')


def check_progress(path):
    """Validate the completed-work field of each driver progress row."""
    for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip():
            continue
        row = PROGRESS_LINE.fullmatch(line)
        if not row or not all(field.strip() for field in row.groups()):
            raise ValueError(f'{path}:{number}: use time, work, finding and next finding')
        work = row[1].strip()
        if PROGRESS_PLAN.search(work) or not PROGRESS_PAST.search(work) or not PROGRESS_EVIDENCE.search(work):
            raise ValueError(f'{path}:{number}: cite completed work in the work field')


def timestamp(value=None):
    when = datetime.fromisoformat(value) if value else datetime.now(JST)
    return (when if when.tzinfo else when.replace(tzinfo=JST)).astimezone(JST).strftime('%Y-%m-%d %H:%M JST')


def generated_boards(root):
    boards = {}
    for name in (OVERALL, *sorted(path.relative_to(root).as_posix() for path in (root / 'board').glob('*.md'))):
        path = root / relative(root, name, exists=False)
        if path.is_file() and (body := path.read_text(encoding='utf-8')).startswith(MARKER + '\n'):
            boards[path] = body
    return boards


def feedback_rows(root):
    path = root / relative(root, LEDGER, exists=False)
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else []


def ingest(root, boards, rows, when):
    seen = {row['id'] for row in rows}
    additions = []
    for path, body in boards.items():
        name = path.relative_to(root).as_posix()
        header, _, block = body.partition('\n' + INPUT + '\n')
        batch = next((line for line in header.splitlines() if line.startswith('<!-- Feedback batch ')), '')
        for raw in block.splitlines():
            line = raw.strip()
            if not line or line == HELP:
                continue
            line = line.removeprefix('- ').strip()
            match = FEEDBACK.fullmatch(line)
            target, kind, message = match.groups() if match else (
                '全体' if name == OVERALL else path.stem, 'メモ', line)
            if not message:
                continue
            key = hashlib.sha256('\0'.join((batch, name, target, kind, message)).encode()).hexdigest()[:12]
            if key not in seen:
                additions.append({'id': key, 'time': when, 'board': name, 'target': target,
                                  'kind': kind, 'text': message, 'status': '受付'})
                seen.add(key)
    return additions


def feedback_context(root, cwd):
    if (root / OVERALL).is_file() or (root / 'board').is_dir():
        path = root / relative(root, LEDGER, exists=False)
        with locked(path):
            rows = feedback_rows(root)
            if additions := ingest(root, generated_boards(root), rows, timestamp()):
                rows.extend(additions)
                save(path, rows)
    else:
        rows = feedback_rows(root)
    count = sum(row['status'] != '対応済' for row in rows)
    return f'未対応フィードバック {count}件｜{os.path.relpath(root / OVERALL, cwd)}'


def validate_board(body, path=None):
    """Validate the board before publishing, preserving explicitly stopped tasks."""
    lines, headings = board_sections(body)
    block = board_section(lines, headings, 'ワークプラン')
    plan = markdown_table(block, BOARD_COLUMNS['ワークプラン'], 'ワークプラン')
    for row in plan:
        if row['状態'] not in WORK_PLAN_STATES:
            raise ValueError(f'{path or RECORDS}: ワークプラン {row["ID"]}: '
                             f'状態 {row["状態"]!r} は無効です。許容値: {", ".join(WORK_PLAN_STATES)}')
    stopped = {row['ID'] for row in plan if row['状態'] == '停止'}
    if not stopped:
        return validate_base_board(body, path)

    # The shared validator treats a dropped task as inactive. Use that state
    # for its structural and priority checks, then restore the original status.
    heading = next(h for h in headings if h['level'] == 2 and h['title'] == 'ワークプラン')
    indices = [i for i in range(heading['start'], heading['end'])
               if lines[i].strip().startswith('|') and lines[i].strip().endswith('|')]
    column = [value.strip('`') for value in board_cells(lines[indices[0]])].index('状態')
    for i, row in zip(indices[2:], plan):
        if row['状態'] == '停止':
            cells = board_cells(lines[i])
            cells[column] = '打切り'
            lines[i] = '| ' + ' | '.join(cells) + ' |\n'
    tables = validate_base_board(''.join(lines), path)
    for row in tables['ワークプラン']:
        if row['ID'] in stopped:
            row['状態'] = '停止'
    return tables


def apply_reports(root, tasks):
    findings = {}
    for task in tasks:
        key = task['ID']
        path = root / relative(root, f'{REPORTS}/{key}.md', exists=False)
        if not path.is_file():
            continue
        lines, headings = board_sections(path.read_text(encoding='utf-8'))
        japanese = any(heading['title'] == '残り' for heading in headings)
        remaining_title, findings_title = ('残り', '分かったこと') if japanese else ('Remaining', 'Findings')
        remaining = board_section(lines, headings, remaining_title)
        count_line = next((line.strip() for line in remaining if line.strip()), '')
        count = re.fullmatch(r'([0-9]+)\s*(?:件|items?)', count_line, flags=re.I)
        if not count:
            raise ValueError(f'{path}: {remaining_title} needs a count')
        if task['状態'] not in ('差し戻し', '停止'):
            task['状態'] = '実行中' if int(count[1]) else '完了'
        learning = next((line.partition('→')[2].strip() for line in remaining if '→' in line), '') or next(
            (line.strip()[2:] for line in remaining if line.lstrip().startswith('- ')), '')
        if learning:
            task['次に分かること'] = learning
        findings[key] = ' / '.join(line.strip()[2:] for line in board_section(lines, headings, findings_title)
                                   if line.lstrip().startswith('- '))
    return findings


def issue_key(issue, *, exploration):
    dropped = issue.get('探索状態') == '打切り'
    if '点数' in issue:
        return dropped, *score_key(issue['点数'])
    high = 5 if exploration else 2
    impact = high if issue['影響'] == '影響大' else 1
    uncertainty = high if issue['不確実性'] == '不確実性大' else 1
    return dropped, -impact * uncertainty, -impact


def verification_key(task, issues, *, exploration=False):
    return (*issue_key(issues[task['論点ID']], exploration=exploration), task['ID'])


def apply_exploration(root, body, tables):
    lines, headings = board_sections(body)
    if not any(h['level'] == 2 and h['title'] == EXPLORE_LIST for h in headings):
        return []
    entries = markdown_table(board_section(lines, headings, EXPLORE_LIST), ('記録', '観点'), EXPLORE_LIST)
    issues = {row['ID']: row for row in tables['論点']}
    views = {row['ID']: row for row in tables['観点']}
    histories = []

    def show_issue(issue, points):
        key = issue['論点ID']
        row = issues.get(key)
        decision = issue['何が決まるか']
        if not board_value(decision):
            decision = row['決める判断'] if row is not None else tables['サマリ'][0]['問い']
        if row is None:
            row = {'ID': key, '未解決性': issue['問い'], '重要性': decision,
                   '解決可能性': '探索記録の点数で判定する'}
            issues[key] = row
            tables['論点'].append(row)
        row.update({'問い': issue['問い'], '決める判断': decision, '親ID': issue['親ID'],
                    '分け方の軸': issue['分け方の軸'], '探索状態': '対象'})
        score_issue(row, points)

    def score_issue(row, points):
        row['点数'] = points
        for field, point in zip(SCORES, points):
            row[field + '点'] = str(point)
            if field != '解決可能性':
                row[field] = field + ('大' if point >= 3 else '小')

    registered = set()
    for entry in entries:
        name = relative(root, entry['記録'].strip('`'))
        view = views.get(entry['観点'])
        if view is None or name in registered or Path(name).suffix != '.md':
            raise ValueError(f'board_exploration_record: {name} requires a record and a perspective')
        registered.add(name)
        try:
            tree, scores, rounds, updates = validate_exploration((root / name).read_text(encoding='utf-8'))
        except ValueError as error:
            raise ValueError(f'{name}: {error}') from error
        view_ids = ([item.strip() for item in view['論点ID'].split(',')] if board_value(view['論点ID']) else [])
        for issue in tree:
            key = issue['論点ID']
            if not any(key in {part.strip() for part in row['論点ID'].split(',')} for row in views.values()):
                view_ids.append(key)
            show_issue(issue, scores[key])
        link = f'[{Path(name).name}]({name})'
        round_changes = {row['回']: [] for row in rounds}
        for change in updates:
            round_changes[change['回']].append(change)
        for observation in rounds:
            number = observation['回']
            changes = round_changes[number]
            if not changes or board_value(observation['幅を広げた理由']):
                widened = observation['幅を広げた理由']
                histories.append([link, number, '—', '探索の拡大' if board_value(widened) else '0件',
                                  widened if board_value(widened) else observation['観察']])
            for change in changes:
                key, effect, detail = (change[field] for field in ('論点ID', '影響', '内容'))
                if effect == '追加':
                    if key in issues:
                        raise ValueError(f'board_exploration_record: {name} repeats issue ID {key}')
                    added = change['論点']
                    show_issue(added, change['点数'])
                    view_ids.append(key)
                    detail = added['問い']
                elif effect == '順位変更':
                    previous = ' '.join(map(str, issues[key]['点数']))
                    score_issue(issues[key], change['点数'])
                    detail = f'{previous} → {detail}'
                elif effect == '打切り':
                    issues[key]['探索状態'] = effect
                else:
                    issues[key]['仮説への影響'] = f'{effect}：{detail}'
                    matching = [row for row in tables['仮説'] if row['論点ID'] == key
                                and (effect == '仮説修正' or row['現在の仮説'] == detail)]
                    if len(matching) == 1:
                        matching[0]['現在の仮説'] = detail
                        matching[0]['検証状況'] = effect
                histories.append([link, number, key, effect, detail])
        view['論点ID'] = ', '.join(dict.fromkeys(view_ids)) or '—'
    if histories:
        tables['論点'].sort(key=lambda issue: issue_key(issue, exploration=True))
        for task in tables['ワークプラン']:
            if issues[task['論点ID']].get('探索状態') == '打切り' and task['状態'] != '完了':
                task['状態'] = '打切り'
    return histories


def idea_key(idea):
    state = idea['状態']
    return state not in OPEN_IDEAS, -idea_score(idea), OPEN_IDEAS.index(state) if state in OPEN_IDEAS else 0, idea['ID']


def idea_score(idea):
    return int(idea['影響']) * int(idea['解決可能性'])


def meter(tasks):
    done = sum(row['状態'] == '完了' for row in tasks)
    total = len(tasks)
    filled = round(10 * done / total) if total else 0
    return '■' * filled + '□' * (10 - filled) + f' {done}/{total}'


def cell(value):
    return re.sub(r'(?<!\\)\|', r'\\|', value.replace('\n', ' '))


def table(columns, rows):
    headers = [f'`{column}`' if column in ('未解決性', '重要性') else column for column in columns]
    return '\n'.join('| ' + ' | '.join(map(cell, row)) + ' |'
                     for row in (headers, ['---'] * len(columns), *rows))


def section(name, content):
    return f'## {name}\n\n{content}'


def record_table(name, rows, extra=(), *, prefix=()):
    columns = (*prefix, *BOARD_COLUMNS[name], *extra)
    return table(columns, [['`未着手`' if column == '状態' and row.get(column) == '未着手' else row.get(column, '—')
                            for column in columns] for row in rows])


def idea_table(ideas, findings, top=None):
    open_rows = [row for row in ideas if row['状態'] in OPEN_IDEAS]
    closed = [row for row in ideas if row['状態'] not in OPEN_IDEAS]
    shown = open_rows[:top]
    rows = [{**row, '順位': str(index), '優先度': str(idea_score(row)),
             '分かったこと': findings.get(row['ワークプランID']) or '—'}
            for index, row in enumerate(shown + closed, 1)]
    note = f'影響 × 解決可能性。対応対象 {len(open_rows)}件、完了・採用・棄却 {len(closed)}件。'
    if len(shown) < len(open_rows):
        note += f' 対応対象の上位{top}件を表示。'
    return note + '\n\n' + record_table('アイデア', rows, ('優先度', '分かったこと'), prefix=('順位',))


def feedback_table(records, rows):
    received = [{'受付': row['time'], '対象': row['target'], '内容': row['text'],
                  '対応': row['status'], 'ID': row['id'], '種類': row['kind'], '入力元': row['board']}
                for row in sorted(rows, key=lambda row: row['status'] == '対応済')]
    return record_table('フィードバック', [*received, *records], ('ID', '種類', '入力元'))


def render(title, purpose, sections, when, batch, backlink=''):
    header = f'{MARKER}\n<!-- Feedback batch {batch} -->\n# {title}'
    update_line = backlink + f'更新 {when}'
    return '\n\n'.join((header, update_line,
                        section('目的', '\n'.join('- ' + item for item in purpose)), *sections,
                        INPUT + '\n\n' + HELP)) + '\n'


def kanban(tasks):
    lanes = []
    lanes_to_show = (*LANES, *(lane for lane in OPTIONAL_LANES if any(row['状態'] == lane for row in tasks)))
    for lane in lanes_to_show:
        group = [row for row in tasks if row['状態'] == lane]
        heading = f'### {lane}（{len(group)}件）'
        lanes.append(heading + '\n\n' + record_table('ワークプラン', group) if group else heading)
    return '\n\n'.join(lanes)



def dashboard_findings(root):
    directory = root / relative(root, 'analysis/dashboard/findings', exists=False)
    records = {}
    for path in sorted(directory.glob('F-*.json')):
        from research_dashboard import validate_finding

        saved = json.loads(path.read_bytes())
        identity = saved['finding_id']
        if path.stem != identity:
            raise ValueError(f'R4 finding filename: {path.name}')
        gallery = saved.pop('gallery')
        finding = validate_finding(root, saved, gallery, finding_id=identity)
        records[identity] = {'id': identity, 'path': path.relative_to(root).as_posix(), 'saved': saved, **finding}
    return records


def import_finding(root, body, tables, records, stub_path, gallery, hypothesis):
    from research_dashboard import validate_finding

    stub = json.loads(Path(stub_path).read_bytes())
    if Path(gallery).is_absolute():
        raise ValueError('R4 finding Gallery path must be project-relative')
    gallery = relative(root, gallery)
    spec_path = root / relative(root, 'analysis/dashboard/spec.json')
    validate_finding(root, stub, gallery, spec=json.loads(spec_path.read_bytes()))
    hypothesis_row = next((row for row in tables['仮説'] if row.get('仮説ID') == hypothesis), None)
    if hypothesis and hypothesis_row is None:
        raise ValueError(f'R4 unknown hypothesis {hypothesis}')
    fingerprint = content_hash(stub)
    identity = next((key for key, record in records.items()
                     if content_hash({**record['saved'], 'finding_id': None}) == fingerprint), None)
    if identity is None:
        used = set(records)
        sources = {
            name for _, name in re.findall(r'\[(F-\d+)\]\(([^)]+)\)', body)}
        for source in sources:
            saved = json.loads((root / relative(root, source)).read_bytes())
            used.update(saved.get('exploration', {}).get('findings', {}))
        used.update(re.findall(r'\bF-\d{3,}\b', body))
        identity = f'F-{max((int(key[2:]) for key in used), default=0) + 1:03d}'
        path = root / relative(root, f'analysis/dashboard/findings/{identity}.json', exists=False)
        path.parent.mkdir(parents=True, exist_ok=True)
        save(path, {**stub, 'finding_id': identity, 'gallery': gallery})
    else:
        path = root / records[identity]['path']
    if hypothesis_row is not None:
        link = f'[{identity}]({path.relative_to(root).as_posix()})'
        refs = hypothesis_row['発見ID']
        if link not in [value.strip() for value in refs.split(',')]:
            lines, headings = board_sections(body)
            block = board_section(lines, headings, '仮説')
            rows = [line for line in block if line.strip().startswith('|') and line.strip().endswith('|')]
            headers = [header.strip(chr(96)) for header in board_cells(rows[0])]
            id_column = headers.index('仮説ID')
            refs_column = headers.index('発見ID')
            old = next(line for line in rows[2:] if board_cells(line)[id_column] == hypothesis)
            cells = board_cells(old)
            cells[refs_column] = (refs + ', ' if board_value(refs) else '') + link
            newline = old[len(old.rstrip('\r\n')):]
            body = body.replace(old, '| ' + ' | '.join(cells) + ' |' + newline, 1)
    return identity, body


def discovery_section(records, hypotheses=None):
    ids = (set(records) if hypotheses is None else
           {key for row in hypotheses for key in re.findall(r'\[(F-\d+)\]', row.get('発見ID', ''))} & records.keys())
    listing = [[f'[{key}]({records[key]["path"]})', cell(records[key]['observation'])] for key in sorted(ids)]
    return [section('発見', table(('ID', '観察'), listing))] if listing else []


def promotion_table(root):
    path = root / '.agents/state/promotion.json'
    if not path.is_file():
        return ''
    entries = json.loads(path.read_text(encoding='utf-8'))['entries']
    rows = []
    for identity, entry in sorted(entries.items()):
        if entry['status'] not in {'task', 'closed'}:
            continue
        key = escape(entry['key'])
        examples = ', '.join(f"{escape(row['ref'])} {escape(row['example'])}"
                             for row in entry['occurrences'][:3])
        # Japanese task label, kept as escapes to preserve the reviewed literals.
        title = (f'{key} \u3092\u6c7a\u5b9a\u8ad6\u306e\u691c\u67fb\u304b\u30b9\u30ad\u30eb\u306b\u3059\u308b'
                 f"\uff08{entry['count']} \u56de\u3001\u4f8b\uff1a{examples}\uff09")
        rows.append((identity, LANES[-1] if entry['status'] == 'closed' else LANES[-2], title, entry['source']))
    return table(('ID', 'Status', 'Task', 'Source'), rows) if rows else ''


def render_boards(body, tables, rows, when, findings, discoveries=None, exploration_log=(),
                  material_decisions=None, maintenance=(), promotions=''):
    lines, headings = board_sections(body)
    title = board_title(headings)
    issues = {row['ID']: row for row in tables['論点']}
    tasks = sorted(tables['ワークプラン'], key=lambda task: verification_key(
        task, issues, exploration=bool(exploration_log)))
    open_issues = {key for key, row in issues.items() if row.get('探索状態') != '打切り'}
    extra_issue_columns = EXPLORE_COLUMNS if exploration_log else ()
    hypothesis_extra = tuple(key for key in HYPOTHESIS_COLUMNS if any(
        board_value(row.get(key, '')) for row in tables['仮説']))
    task_by_id = {row['ID']: row for row in tasks}
    discoveries = discoveries or {}
    hypotheses = sorted(tables['仮説'], key=lambda row: verification_key(
        task_by_id[row['次の作業']], issues, exploration=bool(exploration_log))
        if board_value(row.get('仮説ID', '')) else (False, 0, 0, ''))
    ideas = sorted(tables['アイデア'], key=idea_key)
    running = [row for row in tasks if row['状態'] == '実行中' and row['論点ID'] in open_issues]
    perspectives, boards = [], {}
    work_columns = ('ID', '検証内容', '担当', '期限', '次に分かること')
    for view in tables['観点']:
        key = view['ID']
        path = f'board/{key}.md'
        mine = [row for row in tasks if row['観点'] == key]
        active = [row for row in running if row['観点'] == key]
        pending = active or [row for row in mine if row['状態'] not in ('完了', '停止') and row['論点ID'] in open_issues]
        ids = {row['ID'] for row in mine}
        issue_ids = {item.strip() for item in view['論点ID'].split(',')}
        my_ideas = [row for row in ideas if row['観点'] == key]
        targets = ids | issue_ids | {key, *(row['ID'] for row in my_ideas)}
        perspectives.append({**view, '進捗': meter(mine), '実行中': '、'.join(row['ID'] for row in active) or '—',
                             '次に分かること': pending[0]['次に分かること'] if pending else '—',
                             'ボード': f'[{key}.md]({path})'})
        sections = [
            section('進捗', meter(mine)),
            section('論点', record_table('論点', [row for row in issues.values() if row['ID'] in issue_ids],
                                       extra_issue_columns)),
            *([section(EXPLORE_LOG, table(EXPLORE_LOG_COLUMNS, [row for row in exploration_log if row[2] in issue_ids]))]
              if any(row[2] in issue_ids for row in exploration_log) else []),
            section('仮説', record_table('仮説', [row for row in hypotheses if row['論点ID'] in issue_ids],
                                     hypothesis_extra)),
            *discovery_section(discoveries, [row for row in hypotheses if row['論点ID'] in issue_ids]),
            section('ストーリー', record_table('ストーリー', [row for row in tables['ストーリー']
                                                             if row['ワークプランID'] in ids
                                                             or not board_value(row['ワークプランID'])])),
            section('アイデア', idea_table(my_ideas, findings)),
            section('ワークプラン', kanban(mine)),
            section('フィードバック', feedback_table([row for row in tables['フィードバック'] if row['対象'] in targets],
                                                   [row for row in rows if row['target'] in targets or row['board'] == path])),
        ]
        purpose = [item.strip() for item in view['目的'].split('<br>')]
        boards[path] = render(view['観点'], [LINK.sub('](../', item) for item in purpose],
                              [LINK.sub('](../', item) for item in sections], when, len(rows),
                              backlink=f'[全体のボード](../{OVERALL})\n\n')
    sections = [
        section('サマリ', record_table('サマリ', tables['サマリ'])),
        section('観点', meter(tasks) + '\n\n' + record_table('観点', perspectives, ('進捗', '実行中', '次に分かること', 'ボード'))),
        section('実行中の作業', table(('観点', *work_columns),
                                      [[row[column] for column in ('観点', *work_columns)] for row in running])),
        section('アイデア', idea_table(ideas, findings, top=IDEA_LIMIT)),
        section('論点', record_table('論点', tables['論点'], extra_issue_columns)),
        *([section(EXPLORE_LOG, table(EXPLORE_LOG_COLUMNS, exploration_log))] if exploration_log else []),
        section('仮説', record_table('仮説', hypotheses, hypothesis_extra)),
        *discovery_section(discoveries),
        section('ストーリー', record_table('ストーリー', tables['ストーリー'])),
        section('ワークプラン', record_table('ワークプラン', tasks, ('優先順の理由',))
                + ('\n\n' + table(('ID', '状態', '作業'), maintenance) if maintenance else '')),
        *([section('\u691c\u67fb\u3068\u30b9\u30ad\u30eb\u306e\u4f5c\u696d', promotions)] if promotions else []),
        section('決定', material_decisions if material_decisions is not None else record_table('決定', tables['決定'])),
        section('フィードバック', feedback_table(tables['フィードバック'], rows)),
    ]
    boards[OVERALL] = render(title, board_purpose(lines, headings), sections, when, len(rows))
    return boards


def publish(path, body):
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as stream:
        staged = Path(stream.name)
        stream.write(body)
    try:
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def publish_context(root, lines, limit):
    if len(lines) > limit or any('\n' in line for line in lines):
        raise ValueError('CONTEXT.md exceeds its line ceiling')
    publish(root / relative(root, 'CONTEXT.md', exists=False), '\n'.join(lines) + '\n')


def update(root, *, now=None, resolved=(), finding_stub=None, finding_gallery=None, hypothesis=None,
           material_decisions=None, maintenance=()):
    root = Path(root).resolve()
    path = root / relative(root, RECORDS)
    if bool(finding_stub) != bool(finding_gallery) or hypothesis and not finding_stub:
        raise ValueError('R4 provide finding stub and Gallery together')
    when = timestamp(now)
    ledger = root / relative(root, LEDGER, exists=False)
    imported = None
    with locked(ledger):
        body = path.read_text(encoding='utf-8')
        tables = validate_board(body, path)
        discoveries = dashboard_findings(root)
        if finding_stub:
            imported, amended = import_finding(root, body, tables, discoveries, finding_stub, finding_gallery, hypothesis)
            if amended != body:
                tables = validate_board(amended, path)
                publish(path, amended)
                body = amended
            discoveries = dashboard_findings(root)
        previous = generated_boards(root)
        saved = feedback_rows(root)
        rows = saved + ingest(root, previous, saved, when)
        unknown = set(resolved) - {row['id'] for row in rows}
        if unknown:
            raise ValueError('Unknown feedback ID: ' + ', '.join(sorted(unknown)))
        changed = len(rows) != len(saved)
        for row in rows:
            if row['id'] in resolved and row['status'] != '対応済':
                row['status'] = '対応済'
                changed = True
        findings = apply_reports(root, tables['ワークプラン'])
        redo = {row['target'] for row in rows if row['status'] != '対応済' and row['kind'] == 'やり直し'}
        for task in tables['ワークプラン']:
            if task['ID'] in redo and task['状態'] == '完了':
                task['状態'] = '差し戻し'
        exploration_log = apply_exploration(root, body, tables)
        if material_decisions is None and (root / 'curation.json').is_file():
            from research_curation import board_records
            material_decisions, maintenance = board_records(root)
        boards = render_boards(body, tables, rows, when, findings, discoveries, exploration_log,
                              material_decisions, maintenance, promotion_table(root))
        outputs = {root / relative(root, path, exists=False): content for path, content in boards.items()}
        for path in outputs:
            if path.exists() and path not in previous:
                raise ValueError(f'Choose a location for the existing file before generating {path}')
        if changed:
            save(ledger, rows)
        for path in dict.fromkeys((*outputs, *previous)):
            current = path.read_text(encoding='utf-8') if path.exists() else None
            if current != previous.get(path):
                raise ValueError(f'Board changed during generation: {path}')
            if path not in outputs:
                path.unlink()
            elif current != outputs[path]:
                publish(path, outputs[path])
    return {'boards': list(boards), 'open_feedback': sum(row['status'] != '対応済' for row in rows),
            **({'finding_id': imported} if imported else {})}


def check_example():
    import subprocess
    import sys

    from research_meetings import CLOSURE_LISTS, create_bundle
    from research_task import BOARD_EXAMPLE, EXPLORE_EXAMPLE, board_tables
    import slop

    harness = Path(__file__).resolve().parent
    fixed = '2026-11-20T06:00:00+00:00'

    def run(script, *args, stdin=None, env=None):
        result = subprocess.run([sys.executable, str(script), *map(str, args)], input=stdin,
                                text=True, capture_output=True, env=env)
        assert result.returncode == 0, (result.stdout, result.stderr)
        return result.stdout

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        overall = root / OVERALL
        view = root / 'board/estimation.md'
        baseline, _, _ = BOARD_EXAMPLE.read_text(encoding='utf-8').partition('\n## 探索記録\n')
        (root / RECORDS).write_text(baseline, encoding='utf-8')

        def generate(*args):
            return json.loads(run(Path(__file__).resolve(), 'update', '--root', root, '--now', fixed, *args))

        result = generate()
        paths = [root / name for name in result['boards']]
        expected_views = ['data', 'estimation', 'writing']
        assert {path.stem for path in paths if path != overall} == set(expected_views)
        first = [path.read_bytes() for path in paths]
        assert generate() == result and [path.read_bytes() for path in paths] == first
        run(harness / 'research_task.py', 'board', overall)
        assert all('2026-11-20 15:00 JST' in path.read_text(encoding='utf-8') for path in paths)
        print('PB1 deterministic boards, JST and overall validator')

        progress = root / 'F5a-progress.md'
        for work, passes in (
            ('`work/paper.md` と論文を照合しました', True),
            ('run:0123abcd で図と本文を照合した', True),
            ('abc1234 で原稿を保存しました', True),
            ('解説の中心に引き上げ、その構成方針を記録しました', False),
            ('`work/paper.md` を次に確認する予定です', False),
            ('論文を確認しました', False),
        ):
            progress.write_text(f'- 12:34 | {work} | 第3節に表がありました | 係数の値が分かります\n',
                                encoding='utf-8')
            try:
                check_progress(progress)
            except ValueError:
                assert not passes, work
            else:
                assert passes, work
        print('F5a progress accepts completed work with evidence')

        text = overall.read_text(encoding='utf-8')
        tables = board_tables(text)
        assert [row['ID'] for row in tables['アイデア']] == ['I1', 'I4', 'I2', 'I3']
        assert [row['優先度'] for row in tables['アイデア']] == ['20', '15', '8', '25']
        assert [row['ID'] for row in tables['ワークプラン']] == ['W1', 'W3', 'W2']
        assert '■■■□□□□□□□ 1/3' in text
        summaries = {row['ID']: row for row in tables['観点']}
        for key, done in zip(expected_views, (1, 0, 0)):
            sub = (root / f'board/{key}.md').read_text(encoding='utf-8')
            assert f'[{key}.md](board/{key}.md)' in text and '[全体のボード](../board.md)' in sub
            assert summaries[key]['進捗'].endswith(f' {done}/1') and summaries[key]['進捗'] in sub
        for path in paths:
            body = path.read_text(encoding='utf-8')
            cleaned, receipt = slop.fix(body, path)
            assert cleaned == body and not receipt['flagged'], receipt
        print('PB1 ranking, meters, links and P4 prose gate')

        def append(path, text):
            with path.open('a', encoding='utf-8') as stream:
                stream.write('\n' + text + '\n')

        append(overall, '- W3 やり直し: 共通店舗を集計する')
        append(view, '- W1 修正: 州ごとに除外差を保存する')
        append(view, '店舗ごとの前後差も確認する')
        assert generate()['open_feedback'] == 3
        ledger = feedback_rows(root)
        assert [(row['target'], row['kind'], row['board']) for row in ledger] == [
            ('W3', 'やり直し', OVERALL), ('W1', '修正', 'board/estimation.md'), ('estimation', 'メモ', 'board/estimation.md')]
        assert generate()['open_feedback'] == 3 and feedback_rows(root) == ledger
        assert '### 差し戻し（1件）' in (root / 'board/data.md').read_text(encoding='utf-8')
        print('PB1 feedback capture, deduplication and redo')

        append(view, '次のターンで店舗IDを確認する')
        hook = harness.parent / 'hooks/check.py'
        env = {**os.environ, 'ERS_HARNESS_ROLE': 'coordinator', 'PLUGIN_DATA': str(root / 'hook-state')}
        for event in ('SessionStart', 'UserPromptSubmit'):
            payload = json.dumps({'session_id': 'pb1', 'cwd': str(root / 'board'), 'prompt': '続けて'})
            output = json.loads(run(hook, event, stdin=payload, env=env))
            context = output['hookSpecificOutput']['additionalContext']
            assert '未対応フィードバック 4件｜../board.md' in context and '店舗ID' not in context, output
        assert feedback_rows(root)[-1]['text'] == '次のターンで店舗IDを確認する'
        print('PB1 SessionStart and UserPromptSubmit feedback context')

        reports = root / REPORTS
        reports.mkdir()
        finding = 'E1：店舗を1件ずつ除いた → 仮説を支持'
        (reports / 'W1.md').write_text(f'## 分かったこと\n\n1件\n- {finding}\n\n## 残り\n\n0件\n', encoding='utf-8')
        learning = '図1を生成すると、両形式で色がそろうか分かります。'
        (reports / 'W2.md').write_text(f'## 分かったこと\n\n0件\n\n## 残り\n\n1件\n- {learning}\n',
                                      encoding='utf-8')
        create_bundle(root, 'meeting', [], date='2026-11-20', project_view={
            'project_id': 'employment', 'target_state': '共通標本の店舗IDを採用',
            **{field: [] for field in CLOSURE_LISTS}})
        run(harness / 'research_meetings.py', 'confirm', '--root', root, '--bundle', 'meeting')
        tables = board_tables(overall.read_text(encoding='utf-8'))
        assert [row['状態'] for row in tables['ワークプラン']] == ['完了', '差し戻し', '実行中']
        assert [row['分かったこと'] for row in tables['アイデア']] == [finding, finding, '—', '—']
        assert tables['観点'][2]['次に分かること'] == learning
        assert generate('--resolve', ledger[0]['id'])['open_feedback'] == 3
        assert feedback_rows(root)[0]['status'] == '対応済'
        print('PB1 task reports, feedback resolution and meeting confirmation')

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        overall = root / OVERALL
        (root / RECORDS).write_bytes(BOARD_EXAMPLE.read_bytes())
        record = root / EXPLORE_EXAMPLE.name
        record.write_bytes(EXPLORE_EXAMPLE.read_bytes())
        generate()
        run(harness / 'research_task.py', 'board', overall)
        published = overall.read_text(encoding='utf-8')
        issues = board_tables(published)['論点']
        assert [row['ID'] for row in issues[:3]] == ['E8', 'E4', 'E9'], issues
        assert [row['ID'] for row in issues].index('E1') > 2
        assert '3 1 5' in published and '| E4 | 仮説修正 |' in published and '| 4 | — | 探索の拡大 |' in published
        assert '[exploration-record.md](../exploration-record.md)' in (root / 'board/estimation.md').read_text()
        generate()
        assert overall.read_text(encoding='utf-8') == published
        assert (root / RECORDS).read_bytes() == BOARD_EXAMPLE.read_bytes()
        print('PX1 board: E8, E4, E9 lead after the widening round; the source and history replay deterministically')



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['update', 'check', 'progress'])
    parser.add_argument('--progress', action='append', type=Path, default=[])
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('--now', help='ISO 8601 timestamp, defaults to Japan time')
    parser.add_argument('--resolve', action='append', default=[], metavar='FEEDBACK_ID')
    parser.add_argument('--finding-stub', type=Path)
    parser.add_argument('--finding-gallery')
    parser.add_argument('--hypothesis')
    args = parser.parse_args()
    if args.operation == 'check':
        check_example()
        return
    try:
        for path in args.progress:
            check_progress(path)
        if args.operation == 'progress':
            if not args.progress:
                parser.error('Supply --progress PATH')
            return
        result = update(args.root, now=args.now, resolved=args.resolve, finding_stub=args.finding_stub,
                        finding_gallery=args.finding_gallery, hypothesis=args.hypothesis)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
