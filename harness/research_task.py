#!/usr/bin/env python3
"""Validate research task cards, exploration records and project boards."""

import argparse
import csv
from datetime import date
import json
from pathlib import Path
import re
import sys


directory = Path(__file__).resolve().parent
if (directory / 'TOOL_route_registry.py').is_file():
    from TOOL_route_registry import markdown_sections
else:
    sys.path.insert(0, str(directory.parent / 'scripts'))
    from route_registry import markdown_sections


REQUIRED_FIELDS = ('Inputs', 'Outputs', 'Adopted result', 'Acceptance condition', 'Regeneration command')
BOARD_COLUMNS = {
    'サマリ': ('問い', '現在の主張', '論理の骨格'),
    '観点': ('ID', '観点', '目的', '論点ID'),
    '論点': ('ID', '問い', '決める判断', '未解決性', '重要性', '解決可能性', '影響', '不確実性'),
    '仮説': ('論点ID', '現在の仮説', '理由', '検証項目', '判定条件', '検証状況', '次の作業'),
    'ストーリー': ('論拠', '根拠', '検証状況', 'ワークプランID'),
    'アイデア': ('ID', '種類', '内容', '観点', '影響', '解決可能性', '状態', 'ワークプランID', '出典'),
    'ワークプラン': ('ID', '論点ID', '観点', '検証内容', '成果物', '判定条件', '情報源', '担当', '期限', '状態', '次に分かること'),
    '決定': ('ID', '内容', '決定者', '日付', '根拠'),
    'フィードバック': ('受付', '対象', '内容', '対応'),
}
BOARD_STATES = ('待ち', '実行中', '完了', '差し戻し', '打切り')
OPEN_IDEAS = ('対応中', '未着手', '保留')
IDEA_STATES = (*OPEN_IDEAS, '完了', '採用', '棄却')
IDEA_KINDS = ('疑問', '仮説', '提案', '改善')
BOARD_ID = re.compile(r'[A-Za-z][A-Za-z0-9_-]*')
FINDING_LINK = re.compile(r'\[(F-[0-9]{3,})\]\(([^\s()#]+\.json)\)')
HYPOTHESIS_COLUMNS = ('仮説ID', '発見ID')
BOARD_EXAMPLE = directory.parent / 'skills/project-work/templates/project-board.md'
EXPLORE_EXAMPLE = BOARD_EXAMPLE.with_name('exploration-record.md')
EXPLORE_KINDS = ('理論とモデル', 'データと推定', '文献と制度', '実務の事例')
EXPLORE_STOPS = ('判断が確定', '残りの不確実性で判断は変わらない', '追加調査の価値が費用を下回る', '期限に到達')
EXPLORE_EFFECTS = ('追加', '順位変更', '打切り', '仮説支持', '仮説修正', '仮説棄却')
SCORES = ('影響', '不確実性', '解決可能性')
TREE_COLUMNS = ('論点ID', '親ID', '分け方の軸', '問い', '何が決まるか')
EXPLORE_TABLES = {
    '区分': ('区分', '根拠'),
    '目的と判断': ('決める人', '決めること', '期限'),
    '論点の木': TREE_COLUMNS,
    '候補': ('論点ID', '系統', '確かめ方'),
    '優先順位': ('論点ID', *SCORES, 'So what', 'Why so'),
    '最初の一手': ('論点ID', '一手', '予想'),
    '結果ごとの分岐': ('結果', '次の一手'),
    '実行と更新': ('回', '観察', '出所', '木への影響件数', '判断への影響', '次の一手',
               '系統', '分け方の軸', '幅を広げた理由'),
    '論点の木への更新': ('回', '論点ID', '影響', '内容'),
    '止める条件': ('理由', '最善の判断', '残った論点'),
    '定型への引き渡し': ('対象', '型', '検査'),
}
ANSWER_TABLES = {
    '判断': ('決める人', '決めること'),
    '論点の木': TREE_COLUMNS,
    '候補': ('論点ID', '系統', '問い'),
    '優先順位': ('論点ID', *SCORES),
    '最初の一手': EXPLORE_TABLES['最初の一手'],
}
BRANCH_HEADING = '結果ごとの分岐'



def validate_card(body):
    lines, headings = markdown_sections(re.sub(r'<!--.*?-->', '', body, flags=re.S))
    if not headings or headings[0]['level'] != 1 or sum(item['level'] == 1 for item in headings) != 1:
        raise ValueError('A research card needs one task title')
    for field in REQUIRED_FIELDS:
        sections = [item for item in headings if item['level'] == 2 and item['title'] == field]
        if len(sections) != 1:
            raise ValueError(f'Research card needs one {field} section')
        section = sections[0]
        start = section['start'] + (1 if lines[section['start']].lstrip().startswith('#') else 2)
        content = lines[start:section['end']]
        if not any(line.strip() and not re.fullmatch(r'\s*(?:`{3,}|~{3,}).*', line) for line in content):
            raise ValueError(f'Research card needs content for {field}')
        if field == 'Regeneration command':
            commands = re.findall(r'^ {0,3}(`{3,}|~{3,})[^\n]*\n(.*?)^ {0,3}\1[ \t]*$', ''.join(content), re.M | re.S)
            if not any(line.strip() and not line.lstrip().startswith('#')
                       for _, command in commands for line in command.splitlines()):
                raise ValueError('Research card needs a fenced Regeneration command')


def board_cells(line):
    return [cell.strip() for cell in re.split(r'(?<!\\)\|', line.strip()[1:-1])]


def board_sections(body):
    return markdown_sections(re.sub(r'<!--.*?-->', '', body, flags=re.S))


def board_section(lines, headings, name, *, error='board_section'):
    sections = [heading for heading in headings if heading['level'] == 2 and heading['title'] == name]
    if len(sections) != 1:
        raise ValueError(f'{error}: {name}')
    section = sections[0]
    start = section['start']
    offset = 1 if lines[start].lstrip().startswith('#') else 2
    return lines[start + offset:section['end']]


def board_purpose(lines, headings):
    purpose = [line.strip()[2:].strip() for line in board_section(lines, headings, '目的')
               if line.startswith('- ')]
    if not purpose or not all(map(board_value, purpose)):
        raise ValueError('board_purpose: the board needs a purpose')
    return purpose


def board_title(headings):
    titles = [heading['title'] for heading in headings if heading['level'] == 1]
    if len(titles) != 1:
        raise ValueError('board_title: project name')
    return titles[0]


def markdown_table(lines, required, name, prefix='board'):
    cells = [board_cells(line) for line in lines
             if line.strip().startswith('|') and line.strip().endswith('|')]
    if len(cells) < 2:
        raise ValueError(f'{prefix}_table: {name}')
    columns, separator, *rows = cells
    columns = [column.strip('`') for column in columns]
    missing = set(required) - set(columns)
    if missing or len(set(columns)) != len(columns):
        raise ValueError(f'{prefix}_columns: {name} {", ".join(sorted(missing))}')
    if (len(separator) != len(columns) or any(not re.fullmatch(r':?-{3,}:?', cell) for cell in separator)
            or any(len(row) != len(columns) for row in rows)):
        raise ValueError(f'{prefix}_table: {name}')
    result = [dict(zip(columns, row)) for row in rows]
    if '状態' in columns:
        for row in result:
            row['状態'] = row['状態'].strip('`')
    return result


def board_tables(body):
    lines, headings = board_sections(body)
    return {name: markdown_table(board_section(lines, headings, name), required, name)
            for name, required in BOARD_COLUMNS.items()}


def board_value(value):
    return bool(value.strip()) and value not in {'-', '—', '–'}


def board_date(value):
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def board_ids(rows, section):
    result = {row['ID']: row for row in rows}
    if len(result) != len(rows) or any(not board_value(key) for key in result):
        raise ValueError(f'board_id: {section}')
    return result


def validate_board(body, path=None):
    tables = board_tables(body)
    lines, headings = board_sections(body)
    board_title(headings)
    board_purpose(lines, headings)
    summary = tables['サマリ']
    if len(summary) != 1 or any(not board_value(summary[0][key]) for key in BOARD_COLUMNS['サマリ']):
        raise ValueError('board_summary: the summary needs a question, current claim and reasoning')
    issues = board_ids(tables['論点'], '論点')
    plan = board_ids(tables['ワークプラン'], 'ワークプラン')
    perspectives = board_ids(tables['観点'], '観点')
    if not perspectives:
        raise ValueError('board_perspective: the board needs at least one perspective')
    issue_links = {}
    for key, row in perspectives.items():
        if not BOARD_ID.fullmatch(key) or not board_value(row['観点']) or not all(
                board_value(item.strip()) for item in row['目的'].split('<br>')):
            raise ValueError(f'board_perspective: a perspective needs an ID, name and purpose {key}')
        issue_links[key] = {item.strip() for item in row['論点ID'].split(',')} if board_value(row['論点ID']) else set()
        if issue_links[key] - issues.keys():
            raise ValueError(f'board_perspective: the issue ID is unknown {key}')
    for key, row in issues.items():
        for field in ('問い', '決める判断', '未解決性', '重要性', '解決可能性'):
            if not board_value(row[field]):
                raise ValueError(f'board_issue: {key} {field}')
        for field in ('影響', '不確実性'):
            if row[field] not in (field + '大', field + '小'):
                raise ValueError(f'board_priority: {key} {field}')
    hypothesis_ids, finding_sources = set(), {}
    for row in tables['仮説']:
        if row['論点ID'] not in issues or not board_value(row['判定条件']):
            raise ValueError(f'board_hypothesis: an issue ID and decision criterion are required {row["論点ID"]}')
        identity, refs = (row.get(key, '') for key in HYPOTHESIS_COLUMNS)
        if board_value(identity) or board_value(refs):
            if (not re.fullmatch(r'H-[0-9]{3,}[a-z]?', identity) or identity in hypothesis_ids
                    or any(not board_value(row[key]) for key in ('現在の仮説', '検証状況', '次の作業'))
                    or row['次の作業'] not in plan or plan[row['次の作業']]['論点ID'] != row['論点ID']):
                raise ValueError(f'board_exploration: a hypothesis ID, verification status and next step are required {identity}')
            hypothesis_ids.add(identity)
            origin_ids = set()
            for link in refs.split(','):
                match = FINDING_LINK.fullmatch(link.strip())
                if not match or match[1] in origin_ids:
                    raise ValueError(f'board_exploration: a finding ID is required {identity}')
                origin_ids.add(match[1])
                if path is not None:
                    from research_artifacts import exploration_findings

                    base = Path(path).resolve().parent
                    source = (base / match[2]).resolve()
                    if Path(match[2]).is_absolute() or not source.is_relative_to(base):
                        raise ValueError(f'board_exploration: the finding ID needs a saved location {identity}')
                    if source not in finding_sources:
                        saved = json.loads(source.read_bytes())
                        if saved.get('schema') == 'ers-dashboard-finding-v1':
                            from research_dashboard import validate_finding

                            identity = saved['finding_id']
                            if source.name != identity + '.json':
                                raise ValueError(f'board_exploration: {identity} finding filename')
                            gallery = saved.pop('gallery')
                            finding_sources[source] = {identity: validate_finding(base, gallery=gallery,
                                stub=saved, finding_id=identity)}
                        else:
                            finding_sources[source] = exploration_findings(saved)
                    if match[1] not in finding_sources[source]:
                        raise ValueError(f'board_exploration: unknown finding ID {identity}, {match[1]}')
    for row in tables['ストーリー']:
        if row['検証状況'] not in ('確認済み', '要検証'):
            raise ValueError(f'board_story: the verification status is invalid {row["論拠"]}')
        if (row['検証状況'] == '要検証' or board_value(row['ワークプランID'])) and row['ワークプランID'] not in plan:
            raise ValueError(f'board_story: the work plan ID is unknown {row["論拠"]}')
    for key, row in plan.items():
        if not BOARD_ID.fullmatch(key) or row['論点ID'] not in issue_links.get(row['観点'], ()):
            raise ValueError(f'board_plan: an ID, perspective and issue ID are required {key}')
        for field in ('検証内容', '成果物', '判定条件', '情報源', '担当', '次に分かること'):
            if not board_value(row[field]):
                raise ValueError(f'board_plan: {key} {field}')
        if not board_date(row['期限']) or row['状態'] not in BOARD_STATES:
            raise ValueError(f'board_plan: review the due date and status {key}')
    if any(row['状態'] == '待ち' and issues[row['論点ID']]['影響'] == '影響大'
           and issues[row['論点ID']]['不確実性'] == '不確実性大' for row in plan.values()):
        for key, row in plan.items():
            if (row['状態'] == '実行中' and issues[row['論点ID']]['影響'] == '影響小'
                    and not board_value(row.get('優先順の理由', ''))):
                raise ValueError(f'board_priority_reason: explain the priority ranking {key}')
    for key, row in board_ids(tables['アイデア'], 'アイデア').items():
        if row['種類'] not in IDEA_KINDS or row['状態'] not in IDEA_STATES:
            raise ValueError(f'board_idea: review the type and status {key}')
        for field in ('影響', '解決可能性'):
            if not re.fullmatch(r'[1-5]', row[field]):
                raise ValueError(f'board_idea: {key} {field}')
        if row['観点'] not in perspectives or row['ワークプランID'] not in plan:
            raise ValueError(f'board_idea: review the perspective and work plan ID {key}')
        for field in ('内容', '出典'):
            if not board_value(row[field]):
                raise ValueError(f'board_idea: {key} {field}')
    for key, row in board_ids(tables['決定'], '決定').items():
        if not board_value(row['決定者']) or not board_date(row['日付']):
            raise ValueError(f'board_decision: a decision maker and date are required {key}')
    return tables


def score_key(scores):
    impact, uncertainty, solvability = scores
    return -impact * uncertainty, -solvability


def exploration_scores(values):
    if isinstance(values, (tuple, list)) and len(values) == 3:
        if all(re.fullmatch(r'[1-5]', str(value)) for value in values):
            return tuple(map(int, values))
    raise ValueError('explore_scores: impact, uncertainty and tractability each require a score from 1 to 5')


def exploration_row(rows, name, fields):
    if len(rows) != 1 or not all(board_value(rows[0][key]) for key in fields):
        raise ValueError(f'explore_fields: {name}')
    return rows[0]


def exploration_tree(tree):
    active = {row['論点ID']: row for row in tree}
    if len(active) != len(tree) or any(not BOARD_ID.fullmatch(key) for key in active):
        raise ValueError('explore_tree: the issue IDs must be unique')
    splits = {}
    for key, row in active.items():
        parent = row['親ID']
        if not all(board_value(row[field]) for field in ('分け方の軸', '問い')):
            raise ValueError(f'explore_tree: name the partition criterion and question {key}')
        splits.setdefault(parent, []).append(row)
        seen = {key}
        while parent != '—':
            if parent not in active:
                raise ValueError(f'explore_tree: the parent ID is unknown {key}')
            if parent in seen:
                raise ValueError(f'explore_tree: the parent IDs form a cycle {key}')
            seen.add(parent)
            parent = active[parent]['親ID']
    if '—' not in splits or len(splits) < 2:
        raise ValueError('explore_tree: the issue tree needs at least two levels')
    for parent, children in splits.items():
        if len(children) < 2 or len({row['分け方の軸'] for row in children}) != 1:
            raise ValueError(f'explore_tree: siblings need the same partition criterion {parent}')
    for key, row in active.items():
        if key not in splits and not board_value(row['何が決まるか']):
            raise ValueError(f'explore_leaf: state what answering the question will decide {key}')
    return active, splits


def exploration_choices(choices, description):
    if len({text for _, text in choices}) < 3 or len({kind for kind, _ in choices}) < 2:
        raise ValueError(f'explore_candidates: provide at least three {description} from two evidence families')


def exploration_priorities(priorities, issues):
    scores = {}
    for row in priorities:
        key = row['論点ID']
        if key not in issues or key in scores:
            raise ValueError(f'explore_priority: {key}')
        scores[key] = exploration_scores([row[field] for field in SCORES])
    if scores.keys() != issues:
        raise ValueError('explore_priority: score every issue')
    return scores


def exploration_first(scores, first):
    best = min(map(score_key, scores.values()))
    leaders = {key for key, points in scores.items() if score_key(points) == best}
    if first['論点ID'] not in leaders:
        raise ValueError('explore_first: start with the highest-ranked issue')
    return leaders


def exploration_reasons(reasons, leaders):
    for key in sorted(leaders):
        for field in ('So what', 'Why so'):
            values = reasons.get((key, field), [])
            if len(values) != 1 or not board_value(values[0]):
                raise ValueError(f'explore_priority: {key} requires one {field} line')


def exploration_branches(branches):
    if (len({row['結果'] for row in branches}) < 2
            or not all(board_value(value) for row in branches for value in row.values())):
        raise ValueError('explore_branches: record the next step for each possible result')


def validate_problem_setting_answer(body):
    lines, headings = board_sections(body)
    names = [heading['title'] for heading in headings if heading['level'] == 2
             and heading['title'] in ANSWER_TABLES]
    if names != list(ANSWER_TABLES):
        raise ValueError('explore_section: use these headings in order: ' + ', '.join(ANSWER_TABLES))
    sections = {name: board_section(lines, headings, name, error='explore_section') for name in names}
    first_step = sections['最初の一手']
    _, step_headings = markdown_sections(''.join(first_step))
    branch_start = [heading['start'] for heading in step_headings
                    if heading['level'] == 3 and heading['title'] == BRANCH_HEADING]
    if len(branch_start) != 1:
        raise ValueError(f'explore_section: {BRANCH_HEADING}')
    start = branch_start[0]
    sections['最初の一手'] = first_step[:start]
    tables = {name: markdown_table(sections[name], columns, name, 'explore')
              for name, columns in ANSWER_TABLES.items()}
    exploration_row(tables['判断'], '判断', ANSWER_TABLES['判断'])
    active, _ = exploration_tree(tables['論点の木'])
    candidates = {}
    for row in tables['候補']:
        key, kind, question = (row[field] for field in ANSWER_TABLES['候補'])
        if key not in active or key in candidates or kind not in EXPLORE_KINDS or not board_value(question):
            raise ValueError(f'explore_candidates: provide a question and evidence family for each candidate {key}')
        candidates[key] = (kind, question)
    exploration_choices(candidates.values(), 'candidate questions')

    scores = exploration_priorities(tables['優先順位'], candidates.keys())
    ranking = list(map(score_key, scores.values()))
    if ranking != sorted(ranking):
        raise ValueError('explore_priority: rank the candidates using the three scores')
    first = exploration_row(tables['最初の一手'], '最初の一手', ANSWER_TABLES['最初の一手'])
    leaders = exploration_first(scores, first)
    reasons = {}
    for line in sections['優先順位']:
        if match := re.fullmatch(r'\s*-\s+(\S+)\s+(So what|Why so)\s*[:：]\s*(.*?)\s*', line):
            key, field, value = match.groups()
            reasons.setdefault((key, field), []).append(value)
    exploration_reasons(reasons, leaders)
    branches = first_step[start + 1:]
    exploration_branches(markdown_table(branches, EXPLORE_TABLES[BRANCH_HEADING], BRANCH_HEADING, 'explore'))


LITERATURE_COLUMNS = ('issue_id', 'user_condition', 'estimand', 'required_evidence',
                      'status', 'passage_id', 'unresolved_reason')
LITERATURE_CONDITIONS = ('population', 'policy', 'institution', 'identification_variation', 'estimand', 'outcome')
LITERATURE_STATES = {'candidate', 'acquired', 'read', 'adopted', 'unreachable'}
ORIGINAL_EVIDENCE_TYPES = {'effect', 'causal_effect', 'policy_effect', 'estimate', 'identification',
                           'institution_scope', 'institution', 'event', 'frequency', 'measurement',
                           'data', 'official_statistics', 'law', 'implementation', 'model',
                           'definition', 'proposition', 'standard_error', 'policy_evaluation'}
NON_ORIGINAL_ROLES = {'secondary', 'secondary_overview', 'overview', 'reproduction', 'repost',
                      'summary', 'secondary_summary', 'index', 'existence'}
LEAD_TYPES = {'abstract', 'search_result', 'index', 'secondary_summary'}
LITERATURE_STOPS = {'evidence_satisfied', 'decision_settled', 'no_decision_change', 'cost_exceeds_value',
                    'deadline', 'budget_exhausted', 'access_blocked'}


def select_literature_mode(purpose, *, known_field=True):
    """Choose a mode *within* investigate from an interpreted research purpose."""
    if purpose in ('explain_read', 'local_knowledge'):
        return None, 'Use the existing reading or knowledge operation'
    if purpose == 'monitor':
        return 'monitor', 'The request calls for continuing literature tracking'
    if purpose in ('single_claim', 'definition', 'date', 'citation'):
        return 'targeted', 'A determining source passage can answer the claim'
    if not known_field or purpose in ('broad_review', 'unfamiliar_field', 'catch_up', 'landscape'):
        return 'landscape', 'Map the field and cover the pending economic questions'
    raise ValueError(f'literature_mode: unknown investigation purpose {purpose}')


def literature_text(value):
    return isinstance(value, str) and board_value(value) and value.strip() == value


def literature_ids(values, name):
    if (not isinstance(values, list) or not all(map(literature_text, values))
            or len(values) != len(set(values))):
        raise ValueError(f'literature_ids: unique {name} required')
    return set(values)


def literature_rows(rows, identity, name):
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f'literature_rows: {name}')
    literature_ids([row.get(identity) for row in rows], name)
    return {row[identity]: row for row in rows}


def literature_fields(row, fields, name):
    if not all(literature_text(row.get(field)) for field in fields):
        raise ValueError(f'literature_fields: {name} requires {", ".join(fields)}')


def literature_sources(contract, issues):
    sources = literature_rows(contract.get('sources'), 'source_id', 'source IDs')
    passages = literature_rows(contract.get('passages'), 'passage_id', 'passage IDs')
    for key, source in sources.items():
        literature_fields(source, ('url', 'source_type', 'evidence_role'), key)
        linked = literature_ids(source.get('issue_ids'), f'{key} issue IDs')
        if not linked or linked - issues:
            raise ValueError(f'literature_source: {key} has unknown or missing issues')
        status = source.get('status')
        if not isinstance(status, str) or status not in LITERATURE_STATES:
            raise ValueError(f'literature_source: invalid state {key}')
        if status in ('acquired', 'read', 'adopted') or source.get('document_id') or source.get('raw_sha256'):
            literature_fields(source, ('document_id', 'raw_sha256'), key)
            if not re.fullmatch(r'[0-9a-f]{64}', source['raw_sha256']):
                raise ValueError(f'literature_source: record the original edition hash {key}')
        if status == 'unreachable':
            literature_fields(source, ('unreachable_reason',), key)
            literature_ids(source.get('alternate_urls'), f'{key} attempted alternate URLs')
    for key, passage in passages.items():
        literature_fields(passage, ('source_id', 'locator', 'evidence_type'), key)
        source = sources.get(passage['source_id'])
        if source is None or source['status'] not in ('read', 'adopted'):
            raise ValueError(f'literature_passage: read the actual edition before recording {key}')
        for field in ('document_id', 'raw_sha256'):
            if field in passage and passage[field] != source[field]:
                raise ValueError(f'literature_passage: {key} is from a different edition')
    return sources, passages


def literature_coverage(questions, conditions, sources, passages, leaf_ids):
    rows = literature_rows(questions, 'issue_id', 'question IDs')
    if not rows or leaf_ids is not None and rows.keys() != set(leaf_ids):
        raise ValueError('literature_coverage: record every existing leaf issue ID exactly once')
    if not isinstance(conditions, dict) or set(conditions) != set(LITERATURE_CONDITIONS):
        raise ValueError('literature_conditions: record population, policy, institution, variation, estimand and outcome')
    for key, row in rows.items():
        literature_fields(row, ('user_condition', 'estimand', 'required_evidence', 'status'), key)
    for field, value in conditions.items():
        if value is not None and (not literature_text(value) or not any(
                value in row.get('user_condition', '') for row in rows.values())):
            raise ValueError(f'literature_conditions: preserve the original request condition {field} in a question')
    settled, missing = set(), {}
    for key, row in rows.items():
        required = set(row['required_evidence'].split(';'))
        if not all(map(literature_text, required)):
            raise ValueError(f'literature_coverage: name the required evidence type {key}')
        refs = row.get('passage_id') or ''
        if not isinstance(refs, str):
            raise ValueError(f'literature_passage: malformed passage IDs {key}')
        refs = [] if not board_value(refs) else refs.split(';')
        literature_ids(refs, f'{key} passage IDs')
        verified = set()
        for ref in refs:
            if ref not in passages:
                raise ValueError(f'literature_passage: unknown passage {ref}')
            passage = passages[ref]
            source = sources[passage['source_id']]
            if key not in source['issue_ids']:
                raise ValueError(f'literature_passage: {ref} does not support {key}')
            evidence_type = passage['evidence_type']
            category = evidence_type.lower().replace(' ', '_').replace('-', '_')
            lead = re.sub(r'[\s-]+', '_', source['source_type'].lower()) in LEAD_TYPES
            original = re.sub(r'[\s-]+', '_', source['evidence_role'].lower()) not in NON_ORIGINAL_ROLES
            if (source['status'] == 'adopted' and (not lead or category == 'existence')
                    and (original or category not in ORIGINAL_EVIDENCE_TYPES)):
                verified.add(evidence_type)
        status = row['status']
        if status == 'settled':
            if not required <= verified or literature_text(row.get('unresolved_reason')):
                raise ValueError(f'literature_coverage: {key} lacks adopted evidence of the required type')
            settled.add(key)
        elif status in ('open', 'partial'):
            literature_fields(row, ('unresolved_reason',), key)
            missing[key] = sorted(required - verified)
        else:
            raise ValueError(f'literature_coverage: unknown question status {key}')
    return settled, missing


def literature_rounds(contract, sources):
    rounds = contract.get('rounds')
    planned, completed = contract.get('planned_rounds'), contract.get('completed_rounds')
    if (not isinstance(rounds, list) or type(planned) is not int or planned < 0
            or type(completed) is not int or completed < 0 or completed > planned):
        raise ValueError('literature_budget: record planned and completed search rounds')
    first = 1 if contract['mode'] == 'targeted' else 0
    closed, known = [], set()
    for number, row in enumerate(rounds, first):
        if not isinstance(row, dict) or row.get('round') != number:
            raise ValueError('literature_round: record consecutive rounds')
        routes = literature_ids(row.get('planned_routes'), f'round {number} planned routes')
        if not routes:
            raise ValueError(f'literature_round: plan an evidence route {number}')
        actual = literature_rows(row.get('route_results'), 'route_id', f'round {number} route IDs')
        if actual.keys() - routes:
            raise ValueError(f'literature_round: unplanned route {number}')
        synchronized = actual.keys() == routes
        for route in actual.values():
            status = route.get('status')
            if status not in ('searched', 'zero', 'failed', 'unsearched', 'pending'):
                raise ValueError(f'literature_round: unknown route status {number}')
            candidates = literature_ids(route.get('candidate_ids'), f'round {number} candidate IDs')
            if (candidates - sources.keys() or status == 'searched' and not candidates
                    or status in ('zero', 'unsearched', 'pending') and candidates):
                raise ValueError(f'literature_round: reconcile route results with candidates {number}')
            known |= candidates
            if status in ('failed', 'unsearched'):
                literature_fields(route, ('reason',), f'round {number} route')
            synchronized &= status != 'pending'
        tasks = literature_rows(row.get('delegations'), 'task_id', f'round {number} delegate IDs')
        for task in tasks.values():
            status = task.get('status')
            if status not in ('completed', 'failed', 'blocked', 'pending'):
                raise ValueError(f'literature_round: unknown delegate status {number}')
            if status in ('failed', 'blocked'):
                literature_fields(task, ('reason',), f'round {number} delegate')
            synchronized &= status != 'pending'
        states = row.get('source_states')
        if (not isinstance(states, dict) or states.keys() - sources.keys() or known - states.keys()
                or any(not isinstance(state, str) or state not in LITERATURE_STATES for state in states.values())):
            raise ValueError(f'literature_round: reconcile known sources with this round {number}')
        known = set(states)
        pending = literature_ids(row.get('unretrieved_ids'), f'round {number} unretrieved sources')
        if pending != {key for key, state in states.items() if state in ('candidate', 'unreachable')}:
            raise ValueError(f'literature_round: reconcile unretrieved sources {number}')
        if synchronized:
            closed.append(number)
        elif number != first + len(rounds) - 1:
            raise ValueError(f'literature_round: finish each assigned round before proceeding {number}')
    if completed != sum(number > 0 for number in closed):
        raise ValueError('literature_budget: completed rounds disagree with route and delegation receipts')
    if rounds and rounds[-1]['source_states'] != {key: row['status'] for key, row in sources.items()}:
        raise ValueError('literature_round: latest states disagree with the source record')
    return closed


def validate_literature_contract(contract, questions, *, leaf_ids=None):
    """Check a literature search record, without interpreting the scientific claim or writing files."""
    if not isinstance(contract, dict):
        raise ValueError('literature_contract: expected an object')
    literature_fields(contract, ('task_id', 'purpose', 'mode', 'mode_reason', 'user_request', 'deadline'), 'contract')
    if type(contract.get('known_field')) is not bool or not board_date(contract['deadline']):
        raise ValueError('literature_contract: record field familiarity and a deadline (YYYY-MM-DD)')
    mode, _ = select_literature_mode(contract['purpose'], known_field=contract['known_field'])
    if mode != contract['mode']:
        raise ValueError('literature_mode: mode must serve the investigation purpose')
    if mode == 'monitor':
        monitor = contract.get('monitor')
        if not isinstance(monitor, dict):
            raise ValueError('literature_monitor: record the requested scope and cadence')
        literature_fields(monitor, ('scope', 'cadence'), 'monitor')
    issues = literature_rows(questions, 'issue_id', 'question IDs')
    findings = contract.get('finding_refs', [])
    if not isinstance(findings, list) or any(
            not isinstance(row, dict) or not isinstance(row.get('finding_id'), str)
            or not re.fullmatch(r'F-[0-9]{3,}', row['finding_id'])
            or not isinstance(row.get('issue_id'), str) or row['issue_id'] not in issues
            for row in findings):
        raise ValueError('literature_finding: link an existing exploration finding ID and question ID')
    sources, passages = literature_sources(contract, issues.keys())
    settled, missing = literature_coverage(questions, contract.get('conditions'), sources, passages, leaf_ids)
    if not any(contract['conditions'].values()) and not any(
            row['user_condition'] in contract['user_request'] for row in questions):
        raise ValueError('literature_conditions: retain the request in at least one question')
    closed = literature_rounds(contract, sources)
    stop = contract.get('stop')
    if stop is not None:
        if (not isinstance(stop, dict) or not isinstance(stop.get('reason'), str)
                or stop['reason'] not in LITERATURE_STOPS):
            raise ValueError('literature_stop: choose a stopping reason')
        literature_fields(stop, ('rationale', 'additional_search_value', 'additional_search_cost'), 'stop')
        if literature_ids(stop.get('unresolved_issue_ids'), 'unresolved issues') != missing.keys():
            raise ValueError('literature_stop: report every unresolved issue')
        if len(closed) != len(contract['rounds']):
            raise ValueError('literature_stop: synchronize all search routes and delegated tasks first')
        reason = stop['reason']
        if reason == 'evidence_satisfied' and (missing or mode == 'landscape' and not contract['completed_rounds']):
            raise ValueError('literature_stop: completing the map or exhausting the budget is not evidence coverage')
        if reason == 'budget_exhausted' and contract['completed_rounds'] != contract['planned_rounds']:
            raise ValueError('literature_budget: planned rounds have not been exhausted')
        if reason == 'access_blocked' and (not missing or not any(
                source['status'] == 'unreachable' and set(source['issue_ids']) & missing.keys()
                for source in sources.values())):
            raise ValueError('literature_stop: name unreachable sources and the affected open issues')
    return {'mode': mode, 'settled_issue_ids': sorted(settled), 'unresolved_issue_ids': sorted(missing),
            'missing_evidence': missing, 'evidence_satisfied': not missing,
            'closed_rounds': closed, 'stopped': stop is not None}


def load_literature_contract(path, *, leaf_ids=None):
    path = Path(path)
    contract = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(contract, dict) or not literature_text(contract.get('questions_file')):
        raise ValueError('literature_contract: link the questions.tsv file')
    questions = Path(contract['questions_file'])
    if questions.is_absolute() or questions.suffix != '.tsv':
        raise ValueError('literature_contract: use a relative TSV path')
    with (path.parent / questions).open(encoding='utf-8', newline='') as stream:
        reader = csv.DictReader(stream, delimiter='\t')
        if tuple(reader.fieldnames or ()) != LITERATURE_COLUMNS:
            raise ValueError('literature_contract: use the question coverage columns')
        rows = list(reader)
        if any(None in row or None in row.values() for row in rows):
            raise ValueError('literature_contract: malformed question coverage row')
    return validate_literature_contract(contract, rows, leaf_ids=leaf_ids)


def validate_literature_reference(lines, headings, leaf_ids, path):
    if not any(heading['level'] == 2 and heading['title'] == '文献探索' for heading in headings):
        return
    section = board_section(lines, headings, '文献探索', error='literature_reference')
    content = ''.join(section).strip()
    link = re.fullmatch(r'\[探索契約\]\(([^\s()]+\.json)\)', content)
    if not link or Path(link[1]).is_absolute():
        raise ValueError('literature_reference: link the relative exploration contract JSON')
    if path is not None:
        result = load_literature_contract(Path(path).parent / link[1], leaf_ids=leaf_ids)
        if not result['stopped']:
            raise ValueError('literature_reference: finish the literature contract before closing exploration')


def validate_exploration(body, path=None):
    lines, headings = board_sections(body)
    tables = {}
    for name, columns in EXPLORE_TABLES.items():
        section = board_section(lines, headings, name, error='explore_section')
        tables[name] = markdown_table(section, columns, name, 'explore')

    def one(name, fields=None):
        return exploration_row(tables[name], name, fields or EXPLORE_TABLES[name])

    mode = one('区分')
    if mode['区分'] != '探索':
        raise ValueError('explore_mode: select exploratory work')
    one('目的と判断')
    if not any(re.match(r'^\s*>\s*\S', line) for line in board_section(lines, headings, '目的と判断')):
        raise ValueError('explore_quote: quote the purpose and name the decision')

    tree = tables['論点の木']
    active, splits = exploration_tree(tree)
    candidates = {row['論点ID']: [] for row in splits['—']}
    for row in tables['候補']:
        key, kind, method = (row[field] for field in EXPLORE_TABLES['候補'])
        if key not in candidates or kind not in EXPLORE_KINDS or not board_value(method):
            raise ValueError(f'explore_candidates: specify the evidence family and verification method {key}')
        candidates[key].append((kind, method))
    for key, choices in candidates.items():
        exploration_choices(choices, f'approaches for {key}')

    priorities = tables['優先順位']
    scores = exploration_priorities(priorities, active.keys())
    leaders = exploration_first(scores, one('最初の一手'))
    exploration_reasons({(row['論点ID'], field): [row[field]]
                         for row in priorities for field in ('So what', 'Why so')}, leaders)
    exploration_branches(tables[BRANCH_HEADING])

    rounds = tables['実行と更新']
    by_round = {str(i): [] for i in range(1, len(rounds) + 1)}
    for row in tables['論点の木への更新']:
        if row['回'] not in by_round:
            raise ValueError('explore_update: the round ID is unknown')
        by_round[row['回']].append(row)
    current = active.copy()
    latest = scores.copy()
    updates, zero = [], 0
    previous = None
    for (number, changes), row in zip(by_round.items(), rounds):
        effect_count = row['木への影響件数']
        if row['回'] != number or effect_count != str(len(changes)):
            raise ValueError(f'explore_round: review the round number and the number of changes to the tree {number}')
        fields = ('観察', '出所', '判断への影響', '次の一手', '分け方の軸')
        if not all(board_value(row[field]) for field in fields) or row['系統'] not in EXPLORE_KINDS:
            raise ValueError(f'explore_round: record the observation, source, decision, next step, evidence family and partition criterion {number}')
        widened = board_value(row['幅を広げた理由'])
        changed = previous and any(row[field] != previous[field] for field in ('系統', '分け方の軸'))
        if (zero >= 2 and not widened) or (widened and not changed):
            raise ValueError(f'explore_widen: change the evidence family or partition criterion {number}')
        if widened:
            zero = 0
        for change in changes:
            key, effect, value = (change[field] for field in ('論点ID', '影響', '内容'))
            if effect not in EXPLORE_EFFECTS or not board_value(value):
                raise ValueError(f'explore_update: review the change type and its details {number}, {key}')
            update = dict(change)
            if effect == '追加':
                try:
                    detail = json.loads(value.strip('`'))
                except json.JSONDecodeError as error:
                    raise ValueError(f'explore_update: provide the new issue as a JSON object {number}, {key}') from error
                fields = (*TREE_COLUMNS[1:], *SCORES)
                if (key in latest or not BOARD_ID.fullmatch(key) or not isinstance(detail, dict)
                        or detail.keys() != set(fields)
                        or any(not isinstance(detail[field], str) or not board_value(detail[field])
                               for field in TREE_COLUMNS[2:])
                        or not isinstance(detail['親ID'], str)
                        or detail['親ID'] != '—' and detail['親ID'] not in current):
                    raise ValueError(f'explore_update: review the fields for a new issue {number}, {key}')
                update['論点'] = current[key] = {'論点ID': key, **detail}
                update['点数'] = latest[key] = exploration_scores([detail[field] for field in SCORES])
            elif key not in current:
                raise ValueError(f'explore_update: the issue ID is unknown {number}, {key}')
            elif effect == '順位変更':
                points = exploration_scores(value.split())
                if points == latest[key]:
                    raise ValueError(f'explore_update: provide the updated scores {number}, {key}')
                update['点数'] = latest[key] = points
            elif effect == '打切り':
                if any(issue['親ID'] == key for issue in current.values()):
                    raise ValueError(f'explore_update: close child issues first {number}, {key}')
                del current[key]
            updates.append(update)
        zero = zero + 1 if not changes else 0
        previous = row
    if not rounds or zero >= 2:
        raise ValueError('explore_widen: record execution rounds and widen the search after two rounds without a change')

    stop = one('止める条件')
    if stop['理由'] not in EXPLORE_STOPS:
        raise ValueError('explore_stop: select a stopping reason')
    handoff = one('定型への引き渡し', ('対象',))
    if handoff['対象'] != 'なし' and not all(board_value(handoff[field]) for field in ('型', '検査')):
        raise ValueError('explore_handoff: record the procedure and its check')
    # Preserve closed leaves and include leaves added by the recorded updates.
    all_issues = {**active, **{row['論点']['論点ID']: row['論点'] for row in updates if '論点' in row}}
    parents = {row['親ID'] for row in all_issues.values()}
    validate_literature_reference(lines, headings, all_issues.keys() - parents, path)
    return tree, scores, rounds, updates


def check_exploration():
    import importlib.util

    root = directory.parent
    body = EXPLORE_EXAMPLE.read_text(encoding='utf-8')
    tree, scores, rounds, updates = validate_exploration(body)
    assert len(tree) == len(scores) == 6
    assert [row['木への影響件数'] for row in rounds] == ['2', '0', '0', '5']
    assert [row['影響'] for row in updates].count('追加') == 2

    def rejects(fixture, expected):
        try:
            validate_exploration(fixture)
        except ValueError as error:
            assert str(error).startswith(expected + ':'), (expected, error)
        else:
            raise ValueError(f'{expected}: accepted a missing or invalid field')

    def replace(section, row_number, column, value):
        lines, headings = board_sections(body)
        block = board_section(lines, headings, section)
        rows = [line for line in block if line.startswith('|')]
        target = rows[row_number + 2]
        values = board_cells(target)
        values[board_cells(rows[0]).index(column)] = value
        return body.replace(target, '| ' + ' | '.join(values) + ' |\n', 1)

    for name in EXPLORE_TABLES:
        rejects(body.replace('## ' + name + '\n', '## 欠落\n'), 'explore_section')
    rejects(re.sub(r'^> .+\n', '', body, flags=re.M), 'explore_quote')
    flat = re.sub(r'^\| E[3567] \| E[14].*\n', '', body, flags=re.M)
    rejects(flat, 'explore_tree')
    few_kinds = body.replace('| E1 | 理論とモデル | 店舗の重み', '| E1 | データと推定 | 店舗の重み')
    rejects(few_kinds, 'explore_candidates')
    few_candidates = re.sub(r'^\| E1 \| 理論とモデル \| 店舗の重み.+\n', '', body, flags=re.M)
    rejects(few_candidates, 'explore_candidates')
    invalid = (
        ('区分', 0, '区分', '定型', 'explore_mode'),
        ('区分', 0, '根拠', '', 'explore_fields'),
        ('目的と判断', 0, '期限', '', 'explore_fields'),
        ('論点の木', 3, '親ID', 'E0', 'explore_tree'),
        ('論点の木', 3, '分け方の軸', '', 'explore_tree'),
        ('論点の木', 3, '何が決まるか', '', 'explore_leaf'),
        *(('優先順位', 0, field, '6', 'explore_scores') for field in SCORES),
        ('優先順位', 0, 'So what', '', 'explore_priority'),
        ('優先順位', 0, 'Why so', '', 'explore_priority'),
        ('最初の一手', 0, '予想', '', 'explore_fields'),
        ('最初の一手', 0, '論点ID', 'E4', 'explore_first'),
        ('結果ごとの分岐', 1, '次の一手', '', 'explore_branches'),
        ('実行と更新', 1, '木への影響件数', '', 'explore_round'),
        ('実行と更新', 1, '出所', '', 'explore_round'),
        ('実行と更新', 1, '判断への影響', '', 'explore_round'),
        ('実行と更新', 3, '幅を広げた理由', '', 'explore_widen'),
        ('論点の木への更新', 2, '論点ID', 'E1', 'explore_update'),
        ('論点の木への更新', 4, '内容', '5 5 5', 'explore_update'),
        ('止める条件', 0, '理由', '調査中', 'explore_stop'),
        ('定型への引き渡し', 0, '検査', '', 'explore_handoff'),
    )
    for section, row, column, value, expected in invalid:
        rejects(replace(section, row, column, value), expected)
    same_path = body.replace('| 理論とモデル | 記述と因果の根拠 | 店舗',
                             '| データと推定 | 観測店舗を固定するか入れ替えるか | 店舗')
    rejects(same_path, 'explore_widen')
    stalled = re.sub(r'^\| 4 \| .+\n', '', body, flags=re.M)
    rejects(stalled, 'explore_widen')
    print(f'PX1 record: the example passes and {len(EXPLORE_TABLES) + len(invalid) + 6} invalid fixtures fail')

    rubric = (root / 'skills/econ-review/references/review.md').read_text(encoding='utf-8')
    for identity in ('PX1-MECE', 'PX1-CANDIDATES'):
        examples = re.findall(rf'^- {identity} · 1\.[^\n]+ Pass: `[^`\n]+` Fail: `[^`\n]+`$',
                              rubric, re.M)
        assert len(examples) == 1, identity
    print('PX1 rubric: pass and fail examples for MECE and candidate distinctness')

    spec = importlib.util.spec_from_file_location('ers_conduct', root / 'hooks/conduct.py')
    conduct = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conduct)

    def example(name):
        return (root / f'runtime/{name}.md').read_text(encoding='utf-8').split('```markdown\n', 1)[1].split('\n```', 1)[0]

    routine = example('HANDOFF')
    exploring = re.sub(r'^定型：.+$', '探索：州間の前後差を本文でどう解釈するかを探る。', routine, flags=re.M)
    exploring = re.sub(r'(?s)## 論点と仮説\n.*?\n\n## 確定事項',
                       '## 論点と仮説\n- 論点：州間差は店舗の選び方でどう動くか。\n'
                       '- 決めること：本文で採る比較を決める。\n\n## 確定事項', exploring)
    command = '- `python3 harness/research_task.py explore exploration-record.md` が exit 0 で終わる。'
    exploring = exploring.replace('## 完了条件\n', '## 完了条件\n' + command + '\n')
    assert not conduct.lint_brief(exploring), conduct.lint_brief(exploring)
    for fixture, expected in (
        (exploring.replace('## 区分', '## 形式'), 'BRIEF_MODE'),
        (exploring.replace('探索：州間の前後差を本文でどう解釈するかを探る。', '探索：'), 'BRIEF_MODE'),
        (exploring.replace('決めること：', '手順：'), 'EXPLORATION_QUESTION'),
        (exploring.replace('決めること：', '仮説：'), 'EXPLORATION_QUESTION'),
        (exploring.replace(command, ''), 'EXPLORATION_CHECK'),
    ):
        assert expected in {row['code'] for row in conduct.lint_brief(fixture)}, expected
    report = example('REPORT')
    repository = root, 'round4', '3dd81fb', {}
    runs = {'5f0c2a91': {'start': 0, 'exit': 0, 'command': 'make check', 'cwd': str(root)}}
    assert not conduct.lint_report(report, root, repository=repository, runs=runs)
    def with_finding(finding):
        fixture, count = re.subn(r'(?s)(## 分かったこと\n).*?(?=\n## 実施)',
                                 lambda match: match[1] + finding + '\n', report)
        assert count == 1 and fixture != report
        return fixture

    effects = {
        '論点追加': '原票を照合すると集計単位が混在していたため、店舗単位で集計できるかを論点に加えます。',
        '順位変更': '原票を照合すると集計単位が混在していたため、店舗別集計の検証を第1位に繰り上げます。',
        '論点打切り': '原票8行を3表から全行再現したため、結合で行が落ちたという論点を打ち切ります。',
        '仮説支持': '共通店舗の差はすべて正だったため、差の符号が店舗の選び方で保たれるという仮説を支持します。',
        '仮説修正': '店舗を二つ除いた場合も差は正だったため、比較対象を二つの州から各一店舗を除く場合に広げます。',
        '仮説棄却': '原票8行を3表から再現したため、結合で行が落ちるという仮説を棄却します。',
    }
    for effect, finding in effects.items():
        fixture = with_finding(f'1件\n- L2（{effect}）：{finding}')
        problems = conduct.lint_report(fixture, root, repository=repository, runs=runs)
        assert not problems, (effect, problems)
    # Effect labels remain available to exploration reports; prose findings
    # and routine reports do not require them.
    unlabelled = with_finding('原票8行を3表から再現しました。結合による行の欠落はありません。')
    assert not conduct.lint_report(unlabelled, root, repository=repository, runs=runs)
    for finding, expected in (
        ('', 'FINDINGS_EMPTY'),
        ('2件\n- 原票8行を3表から再現しました。', 'FINDINGS_ITEMS'),
    ):
        problems = conduct.lint_report(with_finding(finding), root, repository=repository, runs=runs)
        assert expected in {row['code'] for row in problems}, problems
    print('PX1 conduct: exploratory briefs, six optional report effects, unlabelled findings and finding counts')


def check_board():
    body = BOARD_EXAMPLE.read_text(encoding='utf-8')
    validate_board(body)
    tables = board_tables(body)

    def render(omit_section='', omit_column=None, omit_value=None):
        parts = ['# 最低賃金と雇用', '## 目的\n\n- 州間の平均変化差を求める']
        for name, rows in tables.items():
            if name == omit_section:
                continue
            columns = [column for column in rows[0] if (name, column) != omit_column]
            values = [[row[column] if (name, index, column) != omit_value else '' for column in columns]
                      for index, row in enumerate(rows)]
            parts.append(f'## {name}\n\n' + '\n'.join(
                '| ' + ' | '.join(cells) + ' |' for cells in [columns, ['---'] * len(columns), *values]))
        return '\n\n'.join(parts)

    def rejects(fixture, expected):
        try:
            validate_board(fixture)
        except ValueError as error:
            if str(error).startswith(expected + ':'):
                return
            raise
        raise ValueError(f'{expected}: accepted a board with a missing field')

    for name, columns in BOARD_COLUMNS.items():
        rejects(render(omit_section=name), 'board_section')
        for column in columns:
            rejects(render(omit_column=(name, column)), 'board_columns')
    for name, index, fields, code in (
        ('サマリ', 0, BOARD_COLUMNS['サマリ'], 'board_summary'),
        ('観点', 0, ('観点', '目的'), 'board_perspective'),
        ('論点', 0, ('問い', '決める判断', '未解決性', '重要性', '解決可能性'), 'board_issue'),
        ('論点', 0, ('影響', '不確実性'), 'board_priority'),
        ('仮説', 0, ('論点ID', '判定条件'), 'board_hypothesis'),
        ('ストーリー', 1, ('検証状況', 'ワークプランID'), 'board_story'),
        ('ワークプラン', 0, BOARD_COLUMNS['ワークプラン'][1:], 'board_plan'),
        ('アイデア', 0, BOARD_COLUMNS['アイデア'][1:], 'board_idea'),
        ('ワークプラン', 0, ('優先順の理由',), 'board_priority_reason'),
        ('決定', 0, ('決定者', '日付'), 'board_decision'),
    ):
        for field in fields:
            rejects(render(omit_value=(name, index, field)), code)
    print('Project board: worked example and missing-field fixtures passed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('board_path', type=Path, nargs='?')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--answer', action='store_true', help='Validate a problem-setting answer with explore FILE')
    args = parser.parse_args()
    path = args.board_path or args.source
    try:
        if args.answer:
            if args.source != Path('explore') or args.board_path is None or args.check:
                parser.error('--answer requires explore FILE')
            validate_problem_setting_answer(path.read_text(encoding='utf-8'))
        elif args.source == Path('board') and args.check and args.board_path is None:
            check_board()
        elif args.source == Path('board') and args.board_path is not None and not args.check:
            validate_board(path.read_text(encoding='utf-8'), path)
        elif args.source == Path('explore') and args.check and args.board_path is None:
            check_exploration()
        elif args.source == Path('explore') and args.board_path is not None and not args.check:
            validate_exploration(path.read_text(encoding='utf-8'), path)
        elif args.source == Path('literature') and args.board_path is not None and not args.check:
            print(json.dumps(load_literature_contract(path), ensure_ascii=False, sort_keys=True))
        elif args.board_path is None and not args.check:
            validate_card(path.read_text(encoding='utf-8'))
        else:
            parser.error('Use CARD, board BOARD, explore FILE, literature CONTRACT, or board/explore with --check')
    except (OSError, ValueError) as error:
        parser.error(f'{path}: {error}')


if __name__ == '__main__':
    main()
