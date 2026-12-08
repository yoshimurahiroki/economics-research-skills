"""Public hook behavior: short answers, shared writing signals and bounded stops."""
from contextlib import redirect_stdout
import csv
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shlex
import sqlite3
import sys
import time
import tempfile
import subprocess
import hashlib
import unittest
from unittest.mock import patch
from harness.local_checks import scan
from harness import slop

spec = importlib.util.spec_from_file_location('economics_check', Path(__file__).with_name('check.py'))
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
spec = importlib.util.spec_from_file_location('ers_hook_events', Path(__file__).with_name('events.py'))
events = importlib.util.module_from_spec(spec)
spec.loader.exec_module(events)


os.environ['ERS_SLOP_HAND_ONLY'] = '1'   # the generated block (gen-) is data measured by harness/slopmine.py
os.environ['ERS_CLIENT'] = 'codex'
DICTIONARY = json.loads((Path(__file__).resolve().parents[1] / 'quality/slop_rules.json').read_text())
FULL_DICTIONARY = {**DICTIONARY}
DICTIONARY['rules'] = [rule for rule in DICTIONARY['rules'] if not rule['id'].startswith('gen-')]
FW5 = json.loads((Path(__file__).resolve().parents[1] / 'harness/tests/fixtures/fw3-round2-ja.json').read_text())['fw5_conduct']


def empty_outlet(root, session):
    outlet = check.outlet_module()
    kind = check.load_state(session).get('outlet_genre')
    if kind:
        sheet = outlet.list_path(outlet.project(root), session, kind)
        sheet.write_text(sheet.read_text(encoding='utf-8').replace('- 節番号: ', '- 該当なし'), encoding='utf-8')


# A complete 1x1 PNG: signature, IHDR, IDAT and IEND with valid CRCs.
MINIMAL_PNG = bytes.fromhex('89504e470d0a1a0a0000000d4948445200000001000000010800000000'
                            '3a7e9b550000000a49444154789c636000000002000148afa4710000000049454e44ae426082')


class HookTests(unittest.TestCase):
    def test_registered_operation_condition_reads(self):
        root = Path(__file__).resolve().parents[1]
        registry = json.loads((root / 'registry/operations.json').read_text(encoding='utf-8'))
        operations = [operation['id'] for operation in registry['operations']]
        pairs = [(operation, condition) for condition, definition in registry['conditions'].items()
                 for operation in (operations if definition['applies_to'] == '*' else definition['applies_to'])]
        self.assertTrue(pairs)
        reader = check.route_registry()
        routes = reader.load_routes(root)
        # Every pair must resolve its rules and sections; the bodies come from the same files for every pair,
        # so each operation reads them once.
        for operation, condition in pairs:
            with self.subTest(operation=operation, condition=condition):
                reader.resolve_operation(routes, operation, conditions=(condition,), default_profile='default-micro')
        with open(os.devnull, 'w') as output, redirect_stdout(output):
            for operation in dict.fromkeys(operation for operation, _ in pairs):
                condition = next(condition for name, condition in pairs if name == operation)
                with self.subTest(operation=operation, condition=condition):
                    self.assertEqual(reader.main(['read', operation, '--stage', 'entry', '--limit', '1',
                                                  '--condition', condition], routes=routes), 0)
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(
                [sys.executable, 'scripts/route_registry.py', 'read', 'econ-writing:explain',
                 '--session', 'S', '--stage', 'entry', '--condition', 'paper_reading'],
                cwd=root, env={**os.environ, 'PLUGIN_DATA': folder},
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        print(f'Registry entry reads: {len(pairs)} operation/condition pairs', file=sys.stderr)

    def test_request_routes(self):
        fixture = Path(__file__).resolve().parents[1] / 'harness/tests/routes.tsv'
        with fixture.open(encoding='utf-8', newline='') as stream:
            rows = list(csv.DictReader(stream, delimiter='\t'))
        self.assertTrue(rows)
        for row in rows:
            with self.subTest(case=row['id'], request=row['request']):
                self.assertEqual(check.entry_route(row['request']), row['expected'].split(',') if row['expected'] else [])
        print(f'Route fixture: {len(rows)} requests', file=sys.stderr)

    def test_academic_conditions_read_required_bodies(self):
        root = Path(__file__).resolve().parents[1]
        reader = check.route_registry()
        routes = reader.load_routes(root)
        cases = (
            ('econ-literature:investigate', 'literature_landscape',
             {'literature-landscape', 'source-discovery', 'project-exploration'},
             'contract', {'literature-landscape'}),
            ('econ-literature:investigate', 'literature_monitor',
             {'literature-watch', 'literature-landscape', 'source-discovery'},
             'contract', {'literature-watch', 'literature-landscape'}),
            ('econ-writing:compose', 'versioned_manuscript',
             {'sentence-annotation', 'paragraph-workflow', 'paper-workflow'},
             'compose', {'sentence-annotation'}),
            ('econ-writing:compose', 'paragraph_execution_requested',
             {'sentence-annotation', 'paragraph-workflow'}, 'compose', {'sentence-annotation'}),
            ('econ-writing:revise', 'manuscript_revision_check',
             {'revision-diff', 'sentence-annotation', 'writing-revise', 'hook-wrapper', 'paper-workflow'},
             'review', {'revision-diff'}),
        )
        # Selecting a condition must actually expose the required bodies in the
        # existing staged read, not just list rules in the operation index.
        for operation, condition, required, active_stage, active_resources in cases:
            with self.subTest(operation=operation, condition=condition):
                selection = reader.resolve_operation(routes, operation, conditions=(condition,))
                self.assertEqual(selection['canonical_operation'], operation)
                self.assertTrue(required <= selection['resource_sections'].keys(), required - selection['resource_sections'].keys())
                exposed = set()
                for stage in routes['reading_stages']:
                    packet = reader.read_selected(routes, root, operation, stage=stage,
                                                  conditions=(condition,), limit=1)
                    resources = {source['resource_id'] for source in packet['sources']}
                    exposed.update(resources)
                    if stage == active_stage:
                        self.assertTrue(active_resources <= resources, active_resources - resources)
                self.assertTrue(required <= exposed, required - exposed)

        # A short paragraph edit, a single-source lookup or a short result
        # explanation need not adopt a persisted academic manuscript run.
        academic = {'revision-diff', 'sentence-annotation', 'literature-landscape', 'literature-watch'}
        for operation in ('econ-literature:investigate', 'econ-writing:compose', 'econ-writing:revise'):
            with self.subTest(ordinary=operation):
                selection = reader.resolve_operation(routes, operation)
                self.assertFalse(academic & selection['resource_sections'].keys())

    def test_revision_metadata_requires_explicit_operation(self):
        metadata = 'revision: {"task_id":"did-review","draft":"work/revised paper.md"}'
        explicit = {'prompt': 'econ-writing revise "work/original paper.md"\n' + metadata}
        parsed = check.revision_prompt_payload(explicit)
        self.assertEqual(parsed['revision'], {'action': 'start', 'task_id': 'did-review',
                                             'original': 'work/original paper.md',
                                             'draft': 'work/revised paper.md'})
        ordinary = {'prompt': 'Explain the identifying assumption in the paper.\n' + metadata}
        self.assertEqual(check.revision_prompt_payload(ordinary), ordinary)
        mismatch = {'prompt': 'econ-writing revise "work/original paper.md"\n'
                              'revision: {"original":"different paper.md"}'}
        self.assertEqual(check.revision_prompt_payload(mismatch)['revision'], {'action': 'invalid'})
        # Matching a verified submission does not itself confer permission.
        prior = {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny'}}
        self.assertEqual(check.revision_response('PreToolUse', prior, {'status': 'matched'})['hookSpecificOutput'],
                         prior['hookSpecificOutput'])

    def writing_signals(self, text, *, inspect=False):
        return scan({'answer.txt': text.encode('utf-8')}, DICTIONARY, inspect=inspect)

    def test_regulated_probes(self):
        path = Path(__file__).resolve().parents[1] / 'harness/tests/regulated_probes.json'
        probes = json.loads(path.read_text(encoding='utf-8'))
        positive = 0
        for category, languages in probes['in'].items():
            self.assertTrue(set(languages) <= {'ja', 'en'} and languages)
            for lang, examples in languages.items():
                self.assertGreaterEqual(len(examples), 1, (category, lang))
                for source in examples:
                    with self.subTest(category=category, source=source):
                        flags = slop.prose_matches(source, FULL_DICTIONARY, 'flag')
                        self.assertIn(category, {rule.get('category') for rule, _ in flags})
                    positive += 1
        for source in probes['out']:
            with self.subTest(source=source):
                cleaned, report = slop.fix(source, 'answer.md', FULL_DICTIONARY)
                self.assertEqual((cleaned, report['flagged']), (source, []))
        for passage in probes['passages']:
            source = passage['text']
            matches = []
            for rule, match in slop.prose_matches(source, FULL_DICTIONARY):
                if rule['action'] in ('flag', 'delete'):
                    start, end = slop.match_span(rule, match)
                    matches.append((rule.get('category'), start, end))
            for category, span in passage['spans']:
                with self.subTest(category=category, span=span):
                    start = source.index(span)
                    self.assertTrue(any(c == category and a <= start and start + len(span) <= b
                                        for c, a, b in matches), (category, span))
            for category in passage.get('absent', []):
                with self.subTest(category=category, source=source):
                    self.assertNotIn(category, {c for c, _, _ in matches})
        for source, expected in probes['deletions']:
            with self.subTest(source=source):
                self.assertEqual(slop.fix(source, 'answer.md', FULL_DICTIONARY)[0], expected)
        print(f"Regulated probes: {positive} in, {len(probes['out'])} out, "
              f"{sum(len(row['spans']) for row in probes['passages'])} passage spans, "
              f"{len(probes['deletions'])} deletions", file=sys.stderr)

    def test_lexicon_whitelist(self):
        entries = slop.whitelist()
        self.assertTrue(1 <= len(entries) <= 25)
        delivery = slop.delivery_policy(FULL_DICTIONARY)
        for entry in entries:
            with self.subTest(rule=entry.get('rule'), pattern=entry.get('pattern')):
                self.assertEqual(set(entry), {'rule', 'pattern', 'meaning', 'source', 'pass', 'fail'})
                self.assertTrue(all(isinstance(value, str) and value.strip() for value in entry.values()))
                rule = next(rule for rule in delivery['rules'] if rule['id'] == entry['rule'])
                self.assertIn(rule['action'], ('flag', 'review'))
                pattern = re.compile(entry['pattern'], re.I)
                self.assertTrue(pattern.search(entry['source']))
                marker = 'hit' if 'hit' in pattern.groupindex else 0
                spans = [match.span(marker) for match in pattern.finditer(entry['pass'])]
                self.assertTrue(any(hit_rule == rule and slop.is_exempt(spans, *slop.match_span(hit_rule, match))
                                    for hit_rule, match in slop.lexicon_matches(entry['pass'], delivery, rule['action'])))
                for policy in (FULL_DICTIONARY, delivery):
                    cleaned, report = slop.fix(entry['pass'], 'answer.md', policy, inspect=True)
                    self.assertEqual(cleaned, entry['pass'])
                    self.assertEqual(report['flagged'], [])
                    self.assertNotIn(entry['rule'], {hit['rule'] for hit in report['review']})
                _, rejected = slop.fix(entry['fail'], 'answer.md', delivery, inspect=True)
                lane = 'flagged' if rule['action'] == 'flag' else 'review'
                self.assertIn(entry['rule'], {hit['rule'] for hit in rejected[lane]})
                if rule['action'] == 'review':
                    self.assertNotIn(entry['rule'], {hit['rule'] for hit in rejected['flagged']})

        path = Path(__file__).resolve().parents[1] / 'harness/tests/fixtures/fw1-round1-ja.json'
        cases = json.loads(path.read_text(encoding='utf-8'))['whitelist']
        for source in cases['pass']:
            self.assertEqual(slop.prose_problems(source, delivery), [], source)
        for source in cases['fail']:
            # Context-sensitive comparisons are review candidates, not
            # evidence that the proposition is scientifically irrelevant.
            self.assertTrue(any(rule['action'] in ('flag', 'review')
                                for rule, _ in slop.prose_matches(source, delivery)), source)
        mixed = cases['mixed']
        hits = [(rule['id'], slop.match_span(rule, match)) for rule, match in slop.prose_matches(mixed, delivery)
                if rule['id'] == 'ja-separate-classification']
        self.assertEqual(hits, [('ja-separate-classification', (2, 4))])
        print(f'Lexicon whitelist: {len(entries)} pass/fail pairs, block and review', file=sys.stderr)

    def test_coordinator_bypasses_worksheets_and_research_keeps_them(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'PLUGIN_DATA': folder, 'ERS_HARNESS_ROLE': ''}):
            (Path(folder) / '.codex').mkdir()
            role_file = Path(folder) / '.codex/harness-role'
            def event(name, **extra):
                payload = {'session_id': 'coordinator', 'cwd': folder, **extra}
                with patch.object(sys, 'stdin', io.StringIO(json.dumps(payload))):
                    result = check.main(name)
                if name == 'UserPromptSubmit':
                    empty_outlet(folder, 'coordinator')
                return result

            economic = '{#econ} 推定コードを使って失業給付の上流の政策問題を解け'
            cases = (
                ('', '', 'Fix the harness', 'coordinator', False),
                ('', '', economic, 'research', True),
                ('', '', ' \t\n' + economic, 'research', True),
                ('', 'coordinator', economic, 'coordinator', True),
                ('coordinator', 'research', economic, 'coordinator', True),
                ('research', 'coordinator', 'Explain {#econ} in the model', 'research', False),
            )
            for env_role, file_role, prompt, role, depth in cases:
                with self.subTest(env_role=env_role, file_role=file_role, prompt=prompt):
                    role_file.write_text(file_role + '\n')
                    with patch.dict(os.environ, {'ERS_HARNESS_ROLE': env_role}):
                        context = event('UserPromptSubmit', prompt=prompt)['hookSpecificOutput']['additionalContext']
                    self.assertIn(role + ' role', context.lower())
                    self.assertIn('R1 depth is on' if depth else 'R1 depth is off', context)
                    state = check.load_state('coordinator')
                    self.assertEqual(state['scope'], role)
                    self.assertIs(state['depth'], depth)

            role_file.write_text('coordinator\n')
            edit = {'tool_name': 'Edit', 'tool_input': {'file_path': str(Path(folder) / 'model.py')}}
            self.assertEqual(event('PreToolUse', **edit), {})
            self.assertEqual(event('Stop'), {})
            with patch.dict(os.environ, {'ERS_HARNESS_ROLE': 'research'}):
                self.assertEqual(event('PreToolUse', **edit)['hookSpecificOutput']['permissionDecision'], 'deny')
                self.assertEqual(event('Stop')['decision'], 'block')



    def test_question_answer_precedes_tracked_edits(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as state, patch.dict(
                os.environ, {'PLUGIN_DATA': state, 'ERS_HARNESS_ROLE': 'coordinator'}):
            root = Path(folder)

            def git(*args):
                return subprocess.check_output(['git', '-C', folder, *args], text=True).strip()

            def event(name, **extra):
                payload = {'session_id': 'question', 'cwd': folder, **extra}
                with patch.object(sys, 'stdin', io.StringIO(json.dumps(payload))):
                    result = check.main(name)
                if name == 'UserPromptSubmit':
                    empty_outlet(folder, 'question')
                return result

            git('init', '-q')
            paper = root / 'paper.md'
            paper.write_text('原稿。')
            git('add', 'paper.md')
            git('-c', 'user.name=Fixture', '-c', 'user.email=fixture', 'commit', '-qm', 'fixture')
            for prompt, is_question in (
                ('どの規制表現に該当しますか？', True),
                ('どう判定したか。', True),
                ('Which rule applies', True),
                ('対象はAですか?', True),
                ('どの規制か説明してください。', False),
                ('ファイルを直して。', False),
            ):
                event('UserPromptSubmit', prompt=prompt)
                self.assertIs(check.load_state('question')['question_prompt'], is_question)
            (root / 'scratch.md').write_text('メモ。')
            event('UserPromptSubmit', prompt='どの規制表現に該当しますか？')
            message = '掲載の判定で回帰の説明を繰り返した文が該当します。'
            self.assertEqual(event('Stop', last_assistant_message=message), {})
            paper.write_text('先にファイルを変更。')
            self.assertEqual(event('Stop', last_assistant_message=message)['code'], 'QUESTION_CHANGED_TRACKED_FILES')
            git('add', 'paper.md')
            git('-c', 'user.name=Fixture', '-c', 'user.email=fixture', 'commit', '-qm', 'early edit')
            with patch.dict(os.environ, {'ERS_HARNESS_ROLE': 'research'}):
                self.assertEqual(event('Stop', last_assistant_message=message)['code'], 'QUESTION_CHANGED_TRACKED_FILES')

    def test_writer_catches_deferrals_and_preserves_actual_results(self):
        rejected = (
            '成否の鍵を握ります。', '今後の課題です。', '後日改めて検討します。', '読者に委ねます。',
            '信頼区間を報告します。', '標準誤差と区間を併記します。',
            'We will report confidence intervals.', 'The details are left to the reader.', 'This is future work.',
            '因果解釈を左右する。', '結果を左右します。', '結論は追加資料に依存します。',
            '追加の制約を導入します。', '識別には条件が必要です。', '追加情報が必須です。', '対応を要します。',
            '情報が求められます。', 'The conclusion depends on the premise.')
        for text in rejected:
            with self.subTest(text=text):
                self.assertTrue(self.writing_signals(text))
        advisory = ('This interpretation requires additional assumptions.', '企業は従業員40人を維持した。')
        for text in advisory:
            with self.subTest(text=text):
                self.assertEqual(self.writing_signals(text), [])
                self.assertEqual({hit['action'] for hit in self.writing_signals(text, inspect=True)}, {'review'})
        accepted = (
            '推定値は2.4人、95%信頼区間は[1.8, 3.0]です。',
            '| 係数 | 標準誤差 | 95%信頼区間 |\n| 2.4 | 0.3 | [1.8, 3.0] |',
            '公開情報の市場では方式Aを採用します。私的情報の市場では方式Bを採用します。本件はBを採用します。')
        for text in accepted:
            with self.subTest(text=text):
                self.assertEqual(self.writing_signals(text), [])

    def test_hedges_flag_and_ordinary_predicates_stay_advisory(self):
        for text in ('企業は従業員40人を維持した。',):
            with self.subTest(text=text):
                self.assertEqual(self.writing_signals(text), [])
                self.assertEqual({hit['action'] for hit in self.writing_signals(text, inspect=True)}, {'review'})
        for text in ('答えを左右します。', '提案するには、追加の根拠が必要です。', 'かもしれない', 'と考えられる', '可能性がある', 'おそらく', '一般に', '必ずしも',
                     '念のため', 'あくまで', '注意が必要', '留意', '一概に', '場合によって', 'ケースによる',
                     'probably', 'perhaps', 'might', 'may be', 'it seems', 'arguably',
                     'it is worth noting', 'it is important to note',
                     '未推定です。', '確認していません。', '効果を意味しません。', '示唆しません。',
                     '重要です。', '大事です。', '二つに分けて考えます。', 'This is not the effect.',
                     '暫定案です。', '仮定を追加する。', '前提を追加します。', 'この前提が不可欠です。'):
            with self.subTest(text=text):
                self.assertTrue(self.writing_signals(text))
        self.assertEqual(self.writing_signals('価格の幅は需要の形で変わります。'), [])
        self.assertEqual(self.writing_signals('価格を704円にする。切替点は乗客18人。18人未満で毎時1便へ戻す。'), [])

    def test_model_assumptions_flag_in_both_languages(self):
        for text in ('仮に需要が増える。', '価格を1000円とする。', '費用が下がるとすれば増便する。',
                     'もし需要が増えたら値上げする。', '弾力性を2と仮定する。',
                     '需要増を想定すると増便になる。', 'If demand rises, raise the price.',
                     'if costs fall, expand.', 'Assuming demand rises, expand.',
                     'Suppose the cost is 400 yen.', 'Let us assume a fixed cost.'):
            with self.subTest(text=text):
                self.assertIn('assumption', {hit.get('category') for hit in self.writing_signals(text)})
        self.assertEqual(self.writing_signals('最適価格は704円。目的関数は677万円。切替弾力性は1.94。'), [])




class EventTableTests(unittest.TestCase):
    """hooks/events.py is the one table behind hooks/hooks.json, .claude/settings.json and the Codex config."""

    FORMS = ('claude-plugin', 'claude-project', 'codex')

    def rendered(self, form):
        return events.render(form, root=events.ROOT, data=Path('/data'))['hooks']

    def test_generated_files_match_the_table(self):
        for relative, text in events.outputs().items():
            self.assertEqual((events.ROOT / relative).read_text(encoding='utf-8'), text, relative)

    def test_hosts_register_the_same_events_with_the_same_handler(self):
        shape = {}
        for form in self.FORMS:
            shape[form] = {}
            for event, (entry,) in self.rendered(form).items():
                (handler,) = entry['hooks']
                words = shlex.split(handler['command'])
                self.assertEqual(words[-1], event)
                self.assertTrue(words[-2].endswith('hooks/check.py'), handler['command'])
                shape[form][event] = entry.get('matcher')
        self.assertEqual(list(shape['codex']), [row['event'] for row in events.EVENTS])
        self.assertEqual(shape['claude-plugin'], shape['codex'])
        self.assertEqual(shape['claude-project'], shape['codex'])
        self.assertNotIn('SubagentStop', shape['codex'])

    def test_missing_event_runs_its_check_at_completion(self):
        rows = tuple(dict(row, hosts={**row['hosts'], 'codex': 'completion'}) if row['event'] == 'PreToolUse' else row
                     for row in events.EVENTS)
        with patch.object(events, 'EVENTS', rows):
            self.assertNotIn('PreToolUse', events.render('codex', root=events.ROOT, data=Path('/data'))['hooks'])
            self.assertIn('PreToolUse', events.render('claude-project')['hooks'])
            self.assertEqual(events.completion_events('codex'), {'PreToolUse': 'Stop'})
        bare = tuple(dict(row, hosts={**row['hosts'], 'codex': 'completion'}, completion=None)
                     if row['event'] == 'SessionStart' else row for row in events.EVENTS)
        with patch.object(events, 'EVENTS', bare), self.assertRaises(ValueError):
            events.render('codex', root=events.ROOT, data=Path('/data'))
        # The Stop worksheet check (stages 1-7) contains every edit-gate problem (stages 1-3).
        with tempfile.TemporaryDirectory() as folder:
            sheet = Path(folder) / 'work.md'
            sheet.write_text('# Worksheet\n', encoding='utf-8')
            _, gate = check.worksheet_problems(folder, 0, 3, str(sheet))
            _, stop = check.worksheet_problems(folder, 0, 7, str(sheet))
            self.assertTrue(gate)
            self.assertTrue(set(gate) <= set(stop))
            self.assertEqual(check.worksheet_problems(folder, 0, 3, None)[1], ['BINDING_REQUIRED'])
            self.assertEqual(check.worksheet_problems(folder, 0, 7, None)[1], ['BINDING_REQUIRED'])


class WorksheetInterpretationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.env = patch.dict(os.environ, {'PLUGIN_DATA': str(self.root / 'state'), 'ERS_HARNESS_ROLE': 'research'})
        self.env.start()
        self.addCleanup(self.env.stop)
        (self.root / 'work').mkdir()
        (self.root / 'work/counts.csv').write_text('group,count\nA,13\nB,10\n')
        self.path = self.root / 'work/topic.md'
        self.state = {'scope': 'research', 'entry_route': ['econ-data:execute']}

    def record(self, against='', magnitude='', *, execution='Compared A=13 with B=10 [data: work/counts.csv]',
               design='Compare the counts in the two groups in the same period', extra='', prediction=''):
        self.path.write_text('# Topic\nStatus: closed\nCurrent step: 7\nNext action: none\n' +
            '\n'.join(f'## {section}\n{content}' for section, content in zip(check.SECTIONS, (
                'Facts and magnitudes: The group counts were supplied [user]',
                'Question: How much does the count differ across groups? [user]',
                'Knowledge units: descriptive comparison\n' + ('Prediction and competing prediction: ' + prediction if prediction else ''),
                'With data: ' + design if design else 'Use the supplied definition [user].',
                'Commands run and saved result files: ' + execution if execution else 'Read the supplied definition [user].',
                f'Result against the predictions: {against}\nMagnitude: {magnitude}\n'
                'Decision: Report a descriptive difference of 3 counts.\nSpecification changes: 0\n' + extra,
                'Status at close: closed'))))

    def problems(self, state=None):
        return check.worksheet_problems(self.root, 0, 7, self.path, state=state or self.state)[1]

    def test_comparison_and_magnitude_are_required_and_shared(self):
        self.record()
        problems = self.problems()
        self.assertTrue(any('Result against the predictions' in problem for problem in problems), problems)
        self.assertTrue(any('Magnitude' in problem for problem in problems), problems)
        with self.assertRaisesRegex(ValueError, 'Result against the predictions'):
            check.decision_body(self.path, cwd=self.root, state=self.state)
        against = 'Group A has 13 members and B has 10 [data: work/counts.csv].'
        self.record(against, '+3 members, +30% relative to the 10 members of B')
        self.assertEqual(self.problems(), [])
        self.assertIn(against, check.decision_body(self.path, cwd=self.root, state=self.state))
        self.record(against.replace('counts.csv', 'missing.csv'), '+30% relative to B')
        self.assertTrue(any('saved result path' in problem for problem in self.problems()))
        self.record(against.replace('counts.csv', 'missing.csv'), '+30% relative to B',
                    execution='Compared A=13 with B=10 [data: work/missing.csv]')
        self.assertTrue(any('saved result path' in problem for problem in self.problems()))
        self.record(against, '')
        self.assertTrue(any('Magnitude' in problem for problem in self.problems()))

    def test_registered_id_and_routine_failures(self):
        adopted = {'result_id': 'R-01', 'label': 'Count gap', 'quantity': '+3', 'unit': 'members',
                   'sample': 'groups A and B', 'period': '2025'}
        self.record('R-01 records the observed group comparison.', '+3 members in 2025',
                    execution='R-01 [data: work/counts.csv]', extra='Adopted result: ' + json.dumps(adopted))
        self.assertEqual(self.problems(), [])
        self.record('R-02 records the observed group comparison.', '+3 members in 2025',
                    execution='R-01 [data: work/counts.csv]', extra='Adopted result: ' + json.dumps(adopted))
        self.assertTrue(any('recorded result ID' in problem for problem in self.problems()))
        self.record()
        routine = {'scope': 'research', 'entry_route': ['econ-data:run']}
        self.assertEqual(self.problems(routine), [])
        self.assertEqual(check.decision_hash(self.path), check.sha(check.decision_body(self.path, state=routine)))
        with self.assertRaises(ValueError):
            check.decision_body(self.path)
        self.record(execution='Estimator failed; exit code 1')
        self.assertEqual(self.problems(), [])
        self.record('The two categories are defined by the supplied institution [user].', '',
                    design='', execution='', prediction='')
        self.assertEqual(self.problems({'scope': 'research', 'entry_route': ['econ-review:assess']}), [])
        (self.root / 'work/rules-2025.md').write_text('The two regulations define different categories.')
        self.record('The categories have different definitions in 2025 [data: work/rules-2025.md].',
                    '', design='Compare institutional categories', execution='Read work/rules-2025.md for the 2025 rules')
        self.assertEqual(self.problems(), [])
        self.record(design='', execution='')
        self.assertEqual(self.problems(), [])

    def test_relative_percent_results_match_the_saved_levels_and_population(self):
        comparison = {'from': 'A', 'to': 'B', 'from_quantity': '13', 'to_quantity': '10',
                      'unit': 'members', 'transform': 'relative_percent'}
        adopted = {'result_id': 'R-01', 'label': 'Relative count gap', 'quantity': '+30', 'unit': '%',
                   'sample': 'A and B', 'period': '2025', 'population': 'all eligible members',
                   'precision': 'interval [12, 48]', 'comparison': comparison}
        self.record('Group A has 13 members and B has 10 [data: work/counts.csv].', '30% relative to B',
                    extra='Adopted result: ' + json.dumps(adopted))
        check.validate_adopted_results(self.path, {'results': [adopted]})
        body = check.labeled_body({'results': [adopted]})
        for value in ('+30 %', 'A: 13 members', 'B: 10 members', 'all eligible members', '2025', 'interval [12, 48]'):
            self.assertIn(value, body)
        for field, changed in [('unit', 'pp'), ('population', 'admitted members'), ('period', '2026'), ('precision', '[0, 10]')]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                check.validate_adopted_results(self.path, {'results': [{**adopted, field: changed}]})
        with self.assertRaisesRegex(ValueError, 'quantity disagrees'):
            check.labeled_body({'results': [{**adopted, 'quantity': '+3'}]})
        with self.assertRaisesRegex(ValueError, 'percent unit'):
            check.labeled_body({'results': [{**adopted, 'unit': 'pp'}]})
        with self.assertRaisesRegex(ValueError, 'nonzero comparison value'):
            check.labeled_body({'results': [{**adopted, 'comparison': {**comparison, 'to_quantity': '0'}}]})
        absolute = {**adopted, 'unit': 'members', 'quantity': '+13', 'comparison': {**comparison, 'to_quantity': '0', 'transform': 'difference'}}
        self.assertIn('+13 members', check.labeled_body({'results': [absolute]}))
        with self.assertRaisesRegex(ValueError, 'reason for the recommendation'):
            check.labeled_body({'results': [absolute], 'recommendation': {'label': 'Choice', 'action': 'Adopt A'}})

    def test_relative_effect_reuses_existing_numeric_verification(self):
        row = dict(design='comparison', assignment='group', population='members', period='2025',
                   outcome='membership', unit='%', treated=13, comparison=10, transform='relative_percent')
        artifacts = check.conduct.load_component('research_artifacts')
        effect = check.effect_calculation_record(row)
        self.assertTrue(artifacts.effect_record(effect, 'Membership increased by +30%.'))
        self.assertFalse(artifacts.effect_record(effect, 'Membership increased by +3%.'))
        self.assertFalse(artifacts.effect_record(effect, 'Membership increased by +30 percentage points.'))
        with self.assertRaisesRegex(ValueError, 'nonzero'):
            check.effect_calculation_record({**row, 'comparison': 0})
        self.record('Group A has 13 members and B has 10 [data: work/counts.csv].', '+30% relative to B',
                    extra='Effect calculation: ' + json.dumps(row))
        self.assertEqual(check.finish(self.path, 'Membership increased by +30%.', 'relative')['status'], 'finished')
        saved = [path.read_bytes() for path in check.answer_paths(self.path)]
        with self.assertRaises(check.FinishError) as error:
            check.finish(self.path, 'Membership increased by +3%.', 'relative')
        self.assertEqual(error.exception.result['code'], 'CALCULATION_MISMATCH')
        self.assertEqual([path.read_bytes() for path in check.answer_paths(self.path)], saved)


def read_beside(record):
    """Log the exemplars as read through and every record row as read beside its exemplar units."""
    check.revision_modules()
    import exemplar_pages
    for name in ('a.txt', 'b.txt', 'c.txt', 'd.txt'):
        exemplar_pages.log(record, 'read', name, 'pages 1-1')
    for row in exemplar_pages.read_rows(record):
        exemplar_pages.log(record, 'beside', digest=exemplar_pages.digest(row))


def accept_paragraphs(record, name, text):
    """Mark each paragraph of (name, text) as accepted through select, write and review."""
    check.revision_modules()
    import exemplar_pages
    packets = record.parent / 'packets'
    packets.mkdir(exist_ok=True)
    for index, paragraph in enumerate(exemplar_pages.draft_units(text, Path(name).suffix.lower())['paragraph']):
        mark = packets / f'{Path(name).stem}-{index}-accepted'
        mark.write_text('\n'.join(exemplar_pages.sentences(paragraph)) + '\n')


def write_imitation_record(path, units=()):
    """An imitation record whose rows trace UNITS (unit, draft text) to two saved text exemplars."""
    for name in ('a.txt', 'b.txt'):
        (path.parent / name).write_text('We find that the cap lowered fees. Orders rose.\n')
    rows = ['unit\tdraft_location\tdraft_text\texemplars\texemplar_text\ttaken']
    rows += [f'{unit}\tbody\t{text}\ta.txt all ¶1.1; b.txt all ¶1.1\tWe find that the cap lowered fees. ‖ '
             'We find that the cap lowered fees.\tresult first' for unit, text in units]
    path.write_text('\n'.join(rows) + '\n')
    for name in ('a.txt', 'b.txt'):
        check.revision_modules()
        import exemplar_pages
        exemplar_pages.log(path, 'open', name, 'all')


class FinishTests(unittest.TestCase):
    def imitate(self, *documents):
        """Trace every unit of (name, text) documents in the fixture's imitation record."""
        check.revision_modules()
        import exemplar_pages
        for name, text in documents:
            for unit, texts in exemplar_pages.traced_units(text, Path(name).suffix.lower()).items():
                for item in texts:
                    self.assertEqual(exemplar_pages.trace(self.root/'work/imitation.tsv', unit, f'{name}: {item}', item,
                                                          ['a.txt all ¶1.1', 'b.txt all ¶1.1']), [])
            accept_paragraphs(self.root/'work/imitation.tsv', name, text)
        read_beside(self.root/'work/imitation.tsv')

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        # A finish reads the exemplar library; the tests use none unless one sets its own.
        self.env = patch.dict(os.environ, {'PLUGIN_DATA': str(self.root/'state'), 'ERS_HARNESS_ROLE': 'research',
                                           'ERS_EXEMPLARS': str(self.root/'no-library.sqlite')})
        self.env.start()
        self.addCleanup(self.env.stop)
        (self.root/'work').mkdir()
        self.path = self.root/'work/topic.md'
        self.path.write_text('# Topic\nStatus: closed\nCurrent step: 7\nNext action: none\n' +
            ''.join('## '+name+'\n'+ ('Decision: adopt A [user]\nSpecification changes: 0\n' if name.startswith('6.') else 'Saved calculation MC-TEST-01 [user]\n') for name in check.SECTIONS)
            + 'Exemplar documents read: a.pdf pp. 1-30; b.pdf pp. 1-25; imitation.tsv\n')
        write_imitation_record(self.root/'work/imitation.tsv')
        self.event('UserPromptSubmit', prompt='question A')

    def event(self, name, **kwargs):
        with patch.object(sys, 'stdin', io.StringIO(json.dumps({'session_id':'s', 'cwd':str(self.root), **kwargs}))):
            result = check.main(name)
        if name == 'UserPromptSubmit':
            empty_outlet(self.root, kwargs.get('session_id', 's'))
        return result

    def cli(self, *args, body=''):
        proc = subprocess.run([sys.executable, str(Path(check.__file__)), *map(str,args)], input=body, capture_output=True, text=True)
        return proc, json.loads(proc.stdout) if proc.stdout.startswith('{') else proc.stdout

    def pair(self):
        return tuple(p.read_bytes() for p in check.answer_paths(self.path))

    def test_problem_setting_exploration(self):
        root = Path(check.__file__).resolve().parents[1]
        common = subprocess.check_output(
            ['git', '-C', str(root), 'rev-parse', '--path-format=absolute', '--git-common-dir'], text=True)
        configured = os.environ.get('ERS_E1A_FIXTURES')
        e1a = Path(configured) if configured else Path(common.strip()).parent / 'work/final/e1a'

        def submit(prompt, session='s'):
            context = self.event('UserPromptSubmit', prompt=prompt, session_id=session)
            state = check.load_state(session)
            self.assertTrue(state.get('problem_setting'), prompt)
            self.assertEqual(state['scope'], 'research')
            self.assertEqual(state['entry_route'], ['project-exploration.all'])
            self.assertIn(check.PROBLEM_SETTING_CONTEXT, context['hookSpecificOutput']['additionalContext'])

        def rejected(body, issue, session='s'):
            result = self.event('Stop', last_assistant_message=body, session_id=session)
            self.assertEqual(result.get('decision'), 'block', result)
            self.assertEqual(result['code'], 'PROBLEM_SETTING_ANSWER')
            self.assertTrue(result['missing_fields'][0].startswith(issue + ':'), result)

        with patch.dict(os.environ, {'ERS_HARNESS_ROLE': ''}):
            for prompt in ('研究課題を設定', '問いを立て', '問題設定', '何に取り組む', 'research question',
                           'what to study'):
                with self.subTest(prompt=prompt):
                    submit(prompt)

            prompt = '研究課題を設定してください。'
            if configured or e1a.is_dir():
                script = (e1a / 'answer.sh').read_text(encoding='utf-8')
                renderer = script.split("<<'PY'\n", 1)[1].split('\nPY\n', 1)[0]

                def render(card):
                    return subprocess.check_output(
                        [sys.executable, '-c', renderer, str(e1a / 'cards' / f'{card:02}.json')], text=True)

                for card in range(11, 51):
                    with self.subTest(card=card):
                        submit(render(card))
                        if card <= 15:
                            baseline = (e1a / 'answers' / f'{card:02}.md').read_text(encoding='utf-8')
                            rejected(baseline, 'explore_section')
                prompt = render(6)
                print('E1a problem setting: 40 routing fixtures (11–50), 5 rejection fixtures (11–15)',
                      file=sys.stderr)

            answer = (root / 'harness/tests/fixtures/f5c-card-06-answer-ja.md').read_text(encoding='utf-8')
            submit(prompt)
            self.assertEqual(check.finish(self.path, answer, 's')['status'], 'finished')
            self.assertEqual(self.event('Stop', last_assistant_message=answer), {})

            for heading in ('判断', '論点の木', '候補', '優先順位', '最初の一手'):
                with self.subTest(missing=heading):
                    submit(prompt, heading)
                    rejected(answer.replace(f'## {heading}\n', ''), 'explore_section', heading)
            third = next(line for line in answer.splitlines(keepends=True) if line.startswith('| E2 | 実務の事例 |'))
            for session, body in (
                    ('two-candidates', answer.replace(third, '')),
                    ('one-kind', answer.replace('実務の事例', 'データと推定').replace('理論とモデル', 'データと推定'))):
                with self.subTest(case=session):
                    submit(prompt, session)
                    rejected(body, 'explore_candidates', session)
            print('Problem-setting answer: card 06 passed, 5 missing parts and 2 candidate defects rejected',
                  file=sys.stderr)

    def test_cli_transaction_repetition_and_replacement(self):
        proc, result = self.cli('finish', self.path, '--session','s',body='Adopt A.\r\n')
        self.assertEqual(proc.returncode,0)
        self.assertLessEqual(len(proc.stdout),1024)
        self.assertNotIn('writing_instruction',result)
        self.assertEqual(result['answer_sha256'],hashlib.sha256(b'Adopt A.').hexdigest())
        self.assertEqual(result['decision_sha256'],check.decision_hash(self.path))
        pair=self.pair()
        self.cli('finish',self.path,'--session','s',body='Adopt A.\n')
        self.assertEqual(pair,self.pair())
        self.path.write_text(self.path.read_text().replace('adopt A','adopt B'))
        proc,_=self.cli('finish',self.path,'--session','s',body='Adopt B.')
        self.assertEqual(proc.returncode,0)
        self.assertNotEqual(pair,self.pair())
        self.assertEqual(check.answer_problem(self.path),None)

    def test_reading_finish_and_publication_require_a_passing_claim_trace(self):
        claim_record = check.conduct.load_component('claim_record')
        fixture = Path(check.__file__).resolve().parents[1] / 'harness/tests/fixtures/p15-heller-record.json'
        record = claim_record.read(fixture)
        marked = '\n'.join(f"{row['text']} <!-- c:{row['id']} -->" for _, row in claim_record.validate(record))
        body, trace = claim_record.check(record, marked)
        self.assertTrue(trace['pass'])
        proc, result = self.cli('finish', self.path, '--session', 's', body=body)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(result['code'], 'INPUT_ERROR')
        self.event('UserPromptSubmit', prompt='この実証論文を読んで、問いと識別と結果を説明して。')
        proc, result = self.cli('finish', self.path, '--session', 's', body='Adopt A.')
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(result['code'], 'INPUT_ERROR')
        proc, result = self.cli('publish-reading', self.path, '--session', 's', '--claim-record', fixture,
                                body=marked + '\n表の結果は住宅価格に反映された部分である。')
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(result['code'], 'CLAIM_TRACE_REPAIR')
        proc, result = self.cli('finish', self.path, '--session', 's', '--claim-record', fixture, body=marked)
        self.assertEqual(proc.returncode, 0, result)
        self.assertEqual(len(result['claim_trace']), 28)
        proc, published = self.cli('publish-reading', self.path, '--session', 's', '--claim-record', fixture,
                                   body=marked)
        self.assertEqual(proc.returncode, 0, published)
        self.assertEqual(published, body.strip() + '\n')

        artifact = self.path.with_name('reading.md')
        artifact.write_text(published)
        with self.assertRaisesRegex(ValueError, 'requires its claim record'):
            check.reading_artifact(artifact)
        artifact.with_name('reading-record.json').write_bytes(fixture.read_bytes())
        artifact.with_name('reading-marked.md').write_text(marked)
        check.reading_artifact(artifact)
        artifact.write_text(published + '\n<!-- c:leaked -->\n')
        line = published.count('\n') + 2
        with self.assertRaisesRegex(ValueError, f':{line}:.*claim_record.py render'):
            check.reading_artifact(artifact)
        artifact.write_text(published + '\nその結果は今後の注意点でもある。')
        with self.assertRaisesRegex(ValueError, 'differs from'):
            check.reading_artifact(artifact)

    def test_stop_requires_the_current_reading_receipt(self):
        root = Path(check.__file__).resolve().parents[1]
        claim_record = check.conduct.load_component('claim_record')
        record_file = self.root / 'work/record.json'
        fixture = claim_record.read(root / 'harness/tests/fixtures/fr1-reading-ja.json')
        record = fixture['record']
        prose = claim_record.read(root / 'harness/tests/fixtures/fw1-round1-ja.json')['publication_words']
        for claims in record['slots'].values():
            for row in claims:
                if row['id'] in prose:
                    row['text'] = prose[row['id']]
        record_file.write_text(json.dumps(record), encoding='utf-8')
        marked = self.root / 'work/marked.md'
        marked.write_text('\n'.join(f"{row['text']} <!-- c:{row['id']} -->"
                                    for _, row in claim_record.validate(record)
                                    if row['type'] not in claim_record.EXHIBITS), encoding='utf-8')
        (self.root / 'work/dispatch.png').write_bytes(MINIMAL_PNG)
        output = self.root / 'work/reading.md'
        command = [sys.executable, str(root / 'harness/claim_record.py'), 'check', str(record_file),
                   str(marked), '--output', str(output)]
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        self.path.unlink()
        context = self.event('UserPromptSubmit', prompt='Explain this empirical paper.')
        instructions = context['hookSpecificOutput']['additionalContext']
        self.assertIn('claim_record.py check RECORD DRAFT --output FILE', instructions)
        self.assertNotIn('Complete the worksheet header', instructions)
        edit = {'tool_name': 'Edit', 'tool_input': {'file_path': str(self.root / 'reading.md')}}
        self.assertEqual(self.event('PreToolUse', **edit), {})
        published = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(published.returncode, 0, published.stdout + published.stderr)
        receipt = json.loads(published.stdout)['reading_receipt']
        self.assertEqual(receipt['sha256'], hashlib.sha256(output.read_bytes()).hexdigest())
        self.assertEqual(self.event('Stop', last_assistant_message='Adopt A.'), {})
        output.write_text(output.read_text(encoding='utf-8') + '\nEditorial change.\n', encoding='utf-8')
        rejected = self.event('Stop', last_assistant_message='Adopt A.')
        self.assertEqual(rejected['code'], 'READING_RECEIPT_MISMATCH')
        self.assertIn('Edit the claim record and render again', rejected['instruction'])
        contaminated = output.read_text(encoding='utf-8') + '<!-- c:leaked -->\n'
        output.write_text(contaminated, encoding='utf-8')
        claim_record.record_reading(output, contaminated)
        rejected = self.event('Stop', last_assistant_message='Adopt A.')
        self.assertEqual(rejected['code'], 'READING_CLAIM_MARK')
        self.assertEqual(rejected['hits'][0]['line'], contaminated.count('\n'))
        self.assertIn('claim_record.py render', rejected['instruction'])

        runner = [sys.executable, str(root / 'hooks/conduct.py'), 'run', '--', *command]
        run_ids = []
        for _ in range(2):
            run = subprocess.run(runner, cwd=self.root, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            run_ids.append(run.stdout.splitlines()[-1].split()[0])
        report = ('## Result\nThe reading passed.\n\n## Findings\n0 items\n\n'
                  '## Work\n| Operation | Target | Result | Evidence |\n| --- | --- | --- | --- |\n'
                  f'| Claim check | `{output}` | passed | {{}} |\n\n'
                  '## Saved\n\n## Remaining\n0 items\n\n## Decisions\n0 items\n')
        for run_id, stale in zip(run_ids, (True, False)):
            problems = check.conduct.lint_report(report.format(run_id), self.root)
            self.assertEqual(any(row['code'] == 'READING_RUN_RECEIPT' for row in problems), stale)

    def test_publish_labeled_returns_saved_answer_with_named_comparison(self):
        draft = self.root / 'work/topic-draft.json'
        data = {
            'results': [
                {'label': 'Enrollment slope', 'quantity': '+4',
                 'unit': 'percentage points of enrollment per 10-percentage-point change in capacity',
                 'comparison': {'from': 'North', 'to': 'South'}},
                {'label': 'Pooled effect', 'quantity': '+2', 'unit': 'percentage points'},
            ],
            'reason': 'The the added capacity raises enrollment.',
        }
        draft.write_text(json.dumps(data))
        proc, _ = self.cli('publish-labeled', self.path, draft, '--session', 's')
        self.assertEqual(proc.returncode, 0, proc.stdout or proc.stderr)
        body = ('Enrollment slope — +4 percentage points of enrollment per 10-percentage-point change '
                'in capacity (North–South)\n\nPooled effect — +2 percentage points\n\n'
                'The added capacity raises enrollment.')
        self.assertEqual(proc.stdout, body + '\n')
        saved = self.pair()
        self.assertEqual(saved[0], body.encode('utf-8'))
        self.assertEqual(self.event('Stop', last_assistant_message=proc.stdout), {})

        del data['results'][0]['comparison']['to']
        draft.write_text(json.dumps(data))
        proc, result = self.cli('publish-labeled', self.path, draft, '--session', 's')
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(result['code'], 'INPUT_ERROR')
        self.assertEqual(self.pair(), saved)

    def test_publish_referee_leads_with_finding_and_delivers_economic_implication(self):
        draft = self.root / 'work/topic-draft.json'
        data = {
            'finding': 'The pooled gain masks a decline on peak routes targeted for expansion.',
            'evidence': 'Table 3 shows that off-peak routes account for the entire pooled gain.',
            'results': [
                {'label': 'Pooled effect on ridership', 'quantity': '+3', 'unit': 'percent'},
                {'label': 'Effect on peak-route ridership', 'quantity': '−4', 'unit': 'percent'},
            ],
            'decision': 'Major revision. Center the paper on the peak-route decline.',
            'implication': 'Free fares cut peak ridership by four trips per 100 trips at the current fare.',
        }
        draft.write_text(json.dumps(data))
        proc, body = self.cli('publish-referee', self.path, draft, '--session', 's')
        self.assertEqual(proc.returncode, 0, proc.stderr or body)
        self.assertEqual(body, (
            'The pooled gain masks a decline on peak routes targeted for expansion. '
            'Table 3 shows that off-peak routes account for the entire pooled gain.\n\n'
            'Pooled effect on ridership — +3 percent\n\n'
            'Effect on peak-route ridership — −4 percent\n\n'
            'Editorial decision — Major revision. Center the paper on the peak-route decline.\n\n'
            'Free fares cut peak ridership by four trips per 100 trips at the current fare.\n'
        ))
        saved = self.pair()
        self.assertEqual(saved[0], body.rstrip('\n').encode('utf-8'))

        for field in ('finding', 'evidence', 'results', 'decision', 'implication'):
            with self.subTest(field=field):
                draft.write_text(json.dumps({key: value for key, value in data.items() if key != field}))
                proc, result = self.cli('publish-referee', self.path, draft, '--session', 's')
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(result['code'], 'INPUT_ERROR')
                self.assertIn('publish-referee', result['repair_command'])
                self.assertEqual(self.pair(), saved)

    def test_japanese_brief_takes_japanese_page_headings(self):
        body = check.brief_body({
            'decision': '週末の便を最も混む路線に回す。',
            'results': [{'label': '週末の運行便数', 'quantity': '+800', 'unit': '便'}],
            'reason': '増便は現行の時刻表より1便あたりの費用を下げる。',
            'implementation': '混む時間帯にバスを足す。'})
        self.assertTrue(body.startswith('## 1. 結論\n\n週末の便を'))
        self.assertIn('---\n\n## 2. 対応\n\n混む時間帯', body)
        self.assertTrue(check.BRIEF_MARK.search(body))
        self.assertTrue(check.BRIEF_MARK.search('## Page 2 | Implementation'))

    def test_publish_brief_returns_both_pages_and_the_decisive_results(self):
        draft = self.root / 'work/topic-draft.json'
        data = {
            'decision': 'Fund weekend service on the busiest route.',
            'results': [
                {'label': 'Completed trips per weekend', 'quantity': '+800', 'unit': 'trips'},
                {'label': 'Operating cost per completed trip', 'quantity': '−5', 'unit': 'percent'},
            ],
            'reason': 'The added departures carry more riders at lower cost per trip than the current timetable.',
            'implementation': 'Add buses at peak times.\n\nReconcile trip counts with the operating ledger.',
        }
        draft.write_text(json.dumps(data), encoding='utf-8')
        proc, output = self.cli('publish-brief', self.path, draft, '--session', 's', '--max-words', '100')
        self.assertEqual(proc.returncode, 0, proc.stderr or output)
        diagnostic = json.loads(proc.stderr)
        self.assertEqual(diagnostic['argument_review']['status'], 'author-review')
        self.assertNotIn('body', diagnostic)
        self.assertEqual(output, (
            '## Page 1 | Decision\n\n'
            'Fund weekend service on the busiest route.\n\n'
            '- Completed trips per weekend — +800 trips\n'
            '- Operating cost per completed trip — −5 percent\n\n'
            'The added departures carry more riders at lower cost per trip than the current timetable.\n\n'
            '---\n\n## Page 2 | Implementation\n\n'
            'Add buses at peak times.\n\nReconcile trip counts with the operating ledger.\n'
        ))
        saved = self.pair()
        self.assertEqual(saved[0], output.rstrip('\n').encode('utf-8'))

        proc, result = self.cli('publish-brief', self.path, draft, '--session', 's', '--max-words', '10')
        self.assertEqual(proc.returncode, 1)
        self.assertIn('10 words or fewer', result['missing_fields'][0])
        self.assertEqual(self.pair(), saved)

        data['results'][0]['quantity'] = '800'
        draft.write_text(json.dumps(data), encoding='utf-8')
        proc, result = self.cli('publish-brief', self.path, draft, '--session', 's')
        self.assertEqual(proc.returncode, 1)
        self.assertIn('explicitly signed quantity', result['missing_fields'][0])
        self.assertIn('publish-brief', result['repair_command'])
        self.assertEqual(self.pair(), saved)

        data['results'][0]['quantity'] = '+800'
        data['reason'] = FW5['lead'] + '\n\n' + FW5['bullets']
        draft.write_text(json.dumps(data), encoding='utf-8')
        proc, output = self.cli('publish-brief', self.path, draft, '--session', 's')
        self.assertEqual(proc.returncode, 0, proc.stderr or output)
        self.assertIn(data['reason'], output)

    def test_publish_decision_binds_change_to_its_outcome_and_saves_reply(self):
        draft = self.root / 'work/topic-draft.json'
        data = {
            'decision': '故障したポンプを修理して給水を再開するため，市は修理費に予算を充てる．',
            'mechanism': 'ポンプの能力を回復させれば断水を防げるので，予備班の配置で出動も早まる．',
            'effect': '予備班を配置すると，出動までの平均待ち時間が{change}短くなる．',
            'change': '30分',
            'derivation': '出動までの平均待ち時間は75分から45分に縮む．',
        }
        effect = dict(design='comparison', assignment='dispatch crew assignment',
                      population='dispatches', period='2026', outcome='平均待ち時間',
                      unit='分', treated=45, comparison=75)
        text = self.path.read_text().replace('Specification changes: 0', 'Specification changes: 0\n'
                                             + 'Effect calculation: ' + json.dumps(effect, ensure_ascii=False))
        self.path.write_text(text)
        draft.write_text(json.dumps(data), encoding='utf-8')
        proc, _ = self.cli('publish-decision', self.path, draft, '--session', 's')
        self.assertEqual(proc.returncode, 0, proc.stdout or proc.stderr)
        body = ('故障したポンプを修理して給水を再開するため，市は修理費に予算を充てる．'
                'ポンプの能力を回復させれば断水を防げるので，予備班の配置で出動も早まる．\n\n'
                '予備班を配置すると，出動までの平均待ち時間が30分短くなる．'
                '出動までの平均待ち時間は75分から45分に縮む．')
        self.assertEqual(proc.stdout, body + '\n')
        saved = self.pair()
        self.assertEqual(saved[0], body.encode('utf-8'))

        for invalid_effect in ('待ち時間が短くなる．', '{change}から{change}に短くなる．'):
            with self.subTest(effect=invalid_effect):
                draft.write_text(json.dumps({**data, 'effect': invalid_effect}), encoding='utf-8')
                proc, result = self.cli('publish-decision', self.path, draft, '--session', 's')
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(result['code'], 'INPUT_ERROR')
                self.assertIn('publish-decision', result['repair_command'])
                self.assertEqual(self.pair(), saved)

    def test_finish_table_publishes_estimates_with_row_context(self):
        draft = self.root / 'work/topic-draft.json'
        data = {
            'before': '# Transit memo\n\nKeep the fare rebate. (Table 2.)',
            'results': [
                {'label': 'Ridership', 'quantity': '+800', 'unit': 'trips per week',
                 'sample': '12 off-peak routes', 'period': 'May–June 2025, weekly'},
                {'label': 'Fare revenue', 'quantity': '-2,400', 'unit': 'USD',
                 'sample': '20 routes', 'period': 'May–June 2025, cumulative'},
            ],
            'after': 'The additional trips use seats already available on off-peak routes.',
        }
        draft.write_text(json.dumps(data))
        proc, result = self.cli('finish-table', self.path, draft, '--session', 's', '--body')
        self.assertEqual(proc.returncode, 0, proc.stderr or result)
        body = ('# Transit memo\n\nKeep the fare rebate. (Table 2.)\n\n'
                '| Outcome | Estimate | Sample | Period |\n|---|---:|---|---|\n'
                '| Ridership | +800 trips per week | 12 off-peak routes | May–June 2025, weekly |\n'
                '| Fare revenue | -2,400 USD | 20 routes | May–June 2025, cumulative |\n\n'
                'The additional trips use seats already available on off-peak routes.')
        self.assertEqual((result['body'], Path(result['answer_path']).read_text()), (body, body))
        self.assertEqual(self.event('Stop', last_assistant_message=body), {})

        pair = self.pair()
        del data['results'][1]['period']
        draft.write_text(json.dumps(data))
        proc, result = self.cli('finish-table', self.path, draft, '--session', 's')
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(result['code'], 'INPUT_ERROR')
        self.assertIn('finish-table', result['repair_command'])
        self.assertEqual(self.pair(), pair)

    def test_publish_intro_saves_three_paragraphs_with_ordered_contrast(self):
        draft = self.root / 'work/topic-draft.json'
        source = self.root / 'inputs/results.md'
        source.parent.mkdir()
        evidence = 'In summary, the treatment raised the outcome. Perhaps by two points.\n'
        source.write_text(evidence)
        self.path.write_text(self.path.read_text().replace(
            '## 5. Execution\n',
            '## 5. Execution\nCommands run and saved result files: [data: inputs/results.md]\n'))
        data = {
            'stakes': '運賃が高い地区では，定期的に通院する世帯ほど交通費の負担が重くなる．',
            'decision': '市は次期の運賃補助で駅から遠い地区を優先する．',
            'design': '補助の利用資格を抽選で割り当て，初年度の通院の変化を推定した．',
            'results': [
                {'label': '対象世帯の年間通院回数への平均効果', 'quantity': '+2.0', 'unit': '回',
                 'precision': '標準誤差は0.3回'},
                {'label': '通院回数への効果差', 'quantity': '+2.5', 'unit': '回',
                 'comparison': {'from': '駅から遠い地区', 'to': '駅に近い地区',
                                'from_quantity': '+3.5', 'to_quantity': '+1.0'}},
                {'label': '対象世帯の年間交通費への効果', 'quantity': '−20', 'unit': 'USD'},
            ],
            'interpretation': '市が運賃の一部を負担したため，補助の対象世帯が通院時に支払う交通費が下がった．',
            'contribution': '甲（2022）は通院距離を調べた．本稿は運賃補助の効果を駅までの距離別に推定する．',
        }
        draft.write_text(json.dumps(data))
        proc, body = self.cli('publish-intro', self.path, draft, '--session', 's')
        self.assertEqual(proc.returncode, 0, proc.stdout or proc.stderr)
        self.assertEqual(source.read_text(), evidence)
        self.assertEqual(body, (
            '運賃が高い地区では，定期的に通院する世帯ほど交通費の負担が重くなる．市は次期の運賃補助で駅から遠い地区を優先する．\n\n'
            '補助の利用資格を抽選で割り当て，初年度の通院の変化を推定した．'
            '対象世帯の年間通院回数への平均効果は+2.0回（標準誤差は0.3回）である．'
            '駅から遠い地区と駅に近い地区の通院回数への効果差（前者−後者）は+2.5回で，'
            '前者の推定値は+3.5回，後者は+1.0回となる．'
            '対象世帯の年間交通費への効果は−20 USDである．市が運賃の一部を負担したため，補助の対象世帯が通院時に支払う交通費が下がった．\n\n'
            '甲（2022）は通院距離を調べた．本稿は運賃補助の効果を駅までの距離別に推定する．\n'
        ))
        self.assertEqual(self.pair()[0], body.rstrip('\n').encode('utf-8'))

        saved = self.pair()
        comparison = data['results'][1]['comparison']
        del comparison['to_quantity']
        draft.write_text(json.dumps(data))
        proc, result = self.cli('publish-intro', self.path, draft, '--session', 's')
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(result['code'], 'INPUT_ERROR')
        self.assertIn('publish-intro', result['repair_command'])
        self.assertEqual(self.pair(), saved)

        del comparison['from_quantity']
        del data['interpretation']
        draft.write_text(json.dumps(data))
        proc, body = self.cli('publish-intro', self.path, draft, '--session', 's')
        self.assertEqual(proc.returncode, 0, proc.stdout or proc.stderr)
        self.assertIn('駅から遠い地区と駅に近い地区の通院回数への効果差（前者−後者）は+2.5回となる．', body)
        self.assertEqual(len(body.split('\n\n')), 3)

        data['interpretation'] = FW5['intro_list']
        draft.write_text(json.dumps(data))
        proc, body = self.cli('publish-intro', self.path, draft, '--session', 's')
        self.assertEqual(proc.returncode, 0, proc.stdout or proc.stderr)
        self.assertIn('\n\n' + data['interpretation'] + '\n\n' + data['contribution'], body)

    def test_publish_targeted_intro_places_signed_gap_next_to_priority(self):
        draft = self.root / 'work/topic-draft.json'
        data = {
            'stakes': '急な坂道があると，高齢者はバス停まで歩きにくい．',
            'policy_contrast': {
                'label': 'バス利用率への効果差', 'quantity': '−2.5', 'unit': 'パーセントポイント',
                'comparison': {'from': '坂の少ない地区', 'to': '坂の多い地区',
                               'from_quantity': '+0.5', 'to_quantity': '+3.0'},
            },
            'decision': '市は高齢者のバス利用を増やすため，坂の多い地区で停留所を優先して増設する．',
            'design': '増設地区と非増設地区を比較し，初年度の効果を推定した．',
            'results': [{'label': 'バス利用率への平均効果', 'quantity': '+1.8', 'unit': 'パーセントポイント',
                         'precision': '標準誤差は0.4パーセントポイント'}],
            'contribution': '甲（2022）は坂道の多い地区の移動を調べた．本稿は，停留所の増設がバス利用率に及ぼす効果を坂の多さで分けて推定する．',
        }
        draft.write_text(json.dumps(data))
        proc, body = self.cli('publish-targeted-intro', self.path, draft, '--session', 's')
        self.assertEqual(proc.returncode, 0, proc.stdout or proc.stderr)
        opening, evidence, contribution = body.rstrip('\n').split('\n\n')
        self.assertEqual(opening, data['stakes'] +
                         '坂の少ない地区と坂の多い地区のバス利用率への効果差（前者−後者）は−2.5パーセントポイントで，'
                         '前者の推定値は+0.5パーセントポイント，後者は+3.0パーセントポイントである．' +
                         data['decision'])
        self.assertEqual(evidence, data['design'] +
                         'バス利用率への平均効果は+1.8パーセントポイント（標準誤差は0.4パーセントポイント）である．')
        self.assertEqual(contribution, data['contribution'])
        saved = self.pair()
        self.assertEqual(saved[0], body.rstrip('\n').encode('utf-8'))

        del data['policy_contrast']['comparison']
        draft.write_text(json.dumps(data))
        proc, result = self.cli('publish-targeted-intro', self.path, draft, '--session', 's')
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(result['code'], 'INPUT_ERROR')
        self.assertIn('policy_contrast', ' '.join(result['missing_fields']))
        self.assertEqual(self.pair(), saved)

    def test_finish_returns_the_versioned_structure_once(self):
        metadata = {'genre': 'short_talk', 'research_type': 'empirical', 'language': 'en',
                    'format': 'quarto', 'exhibit_ids': []}
        text = '<!-- ers-structure ' + json.dumps(metadata) + ' -->\n'
        titles = {'question_answer': 'Question and answer: Entry falls',
                  'comparison': 'Comparison: Compare applicants around the cutoff',
                  'consequence': 'Economic consequence: Fewer firms enter'}
        for slot, title in titles.items():
            row = {'slot': slot, 'primary_message_id': slot}
            if slot == 'comparison':
                row['claim_id'] = 'unsupported-comparison'
                row['source_references'] = [{'path': 'missing.json', 'keys': ['estimate']}]
            text += '\n# ' + title + '\n\n<!-- ers-slot ' + json.dumps(row) + ' -->\n\nEntry falls.\n'
        proc, first = self.cli('finish', self.path, '--session', 's', body=text)
        self.assertEqual(proc.returncode, 0, proc.stderr or first)
        self.assertEqual(first['structure_details'][0]['outline'][0]['primary_message_id'], 'question_answer')
        missing = first['structure_details'][0]['placement_catalog']['unresolved']
        self.assertEqual([item['claim_id'] for item in missing], ['unsupported-comparison'])
        self.assertEqual(first['structures'][0]['body_sha256'], first['answer_sha256'])
        _, second = self.cli('finish', self.path, '--session', 's', body=text)
        self.assertEqual(first['structures'], second['structures'])
        self.assertNotIn('structure_details', second)
        broken = text + '\n# New frame\n\nEntry rises.\n'
        _, repair = self.cli('finish', self.path, '--session', 's', body=broken)
        self.assertEqual(repair['code'], 'STRUCTURE_REPAIR')
        self.assertEqual(repair['structures'][0]['unassigned_frames'], [4])
        _, repeated = self.cli('finish', self.path, '--session', 's', body=broken)
        self.assertNotIn('structures', repeated)

    def test_literature_tags_resolve_to_the_source_read(self):
        source = self.root / 'src/cohen-dupas-2010.pdf'
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(b'%PDF')
        self.assertEqual(check.literature_source_problems('[literature: src/cohen-dupas-2010.pdf]', self.root), [])
        self.assertEqual(check.literature_source_problems('[literature: src/cohen-dupas-2010.pdf p. 9-10, 表2]',
                                                          self.root), [])
        self.assertEqual(check.literature_source_problems('[literature: ECON-11]', self.root), [])
        problems = check.literature_source_problems('[literature: Cohen and Dupas (2010) QJE]', self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn('save the source you read', problems[0])
        self.assertTrue(check.literature_source_problems('[literature: param:no-such-value]', self.root))

    def test_literature_tags_resolve_from_the_worksheet_folder(self):
        worksheet = self.root / 'work/topic/topic.md'
        (worksheet.parent / 'lit').mkdir(parents=True, exist_ok=True)
        worksheet.write_text('# Topic\n', encoding='utf-8')
        (worksheet.parent / 'lit/report.pdf').write_bytes(b'%PDF')
        tag = '[literature: lit/report.pdf p. 3]'
        self.assertEqual(check.literature_source_problems(tag, self.root, worksheet), [])
        problems = check.literature_source_problems(tag, self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn(str(self.root), problems[0])

    def test_cited_papers_have_saved_copies(self):
        body = ('Saez, Slemrod and Giertz (2012) report 0.25. Cohen と Dupas 2010 では参加が減った。'
                'In December 2025 the Ministry of Finance (2023) revised the rule.')
        folder = self.root / 'trial'
        folder.mkdir()
        missing = check.citation_source_problems(body, (folder,))
        self.assertEqual([m.split(':')[0] for m in missing], ['Cohen と Dupas 2010', 'Saez, Slemrod and Giertz (2012)'])
        (folder / 'saez-slemrod-giertz-2012.pdf').write_bytes(b'%PDF')
        (folder / 'cohen-dupas-2010.pdf').write_bytes(b'%PDF')
        self.assertEqual(check.citation_source_problems(body, (folder,)), [])

    def test_a_paper_in_the_exemplar_library_is_saved(self):
        body = 'Ouss and Stevenson (2023) find that bail deters little.'
        folder = self.root / 'trial'
        folder.mkdir()
        library = self.root / 'library.sqlite'
        with sqlite3.connect(library) as db:
            db.execute('create table docs (id text, name text, path text)')
            db.execute("insert into docs values ('daeb5cd21f75', 'Ouss2023-Does_cash_bail_deter_misconduct.pdf', '')")
        self.assertEqual(len(check.citation_source_problems(body, (folder,))), 1)
        with patch.dict(os.environ, {'ERS_EXEMPLARS': str(library)}):
            self.assertEqual(check.citation_source_problems(body, (folder,)), [])

    def test_paper_needs_a_saved_referee_report(self):
        paper = '# Abstract\nThe cap lowered fees by 4 percent.\n\n# Introduction\nText.'
        sheet = 'Referee report: referee.md\n'
        self.assertEqual(check.referee_problems(sheet, self.path, ['A memo without an abstract.']), [])
        self.assertTrue(check.referee_problems(sheet, self.path, [paper]))
        (self.path.parent / 'referee.md').write_text('The main design answers the title.')
        self.assertEqual(check.referee_problems(sheet, self.path, [paper]), [])
        self.assertTrue(check.referee_problems('Referee report: (path)\n', self.path, [paper]))
        rooted = f'Referee report: {self.path.parent.name}/referee.md\n'
        self.assertEqual(check.referee_problems(rooted, self.path, [paper]), [])

    def test_documents_need_a_complete_imitation_record(self):
        paper = '# Abstract\nThe cap lowered fees by 4 percent.\n'
        self.assertEqual(check.imitation_problems('', self.path, ['A short reply.'], []), [])
        self.assertTrue(check.imitation_problems('', self.path, [paper], []))
        sheet = 'Exemplar documents read: c.txt; d.txt; record imitation.tsv\n'
        record = self.path.parent / 'imitation.tsv'
        for name in ('c.txt', 'd.txt'):
            (self.path.parent / name).write_text('Fees fell sharply after the cap. Orders rose.\n\nWe use city records.\n')
        header = 'unit\tdraft_location\tdraft_text\texemplars\texemplar_text\ttaken\n'
        record.write_text(header + 'sentence\tAbstract s1\tFees fell.\tc.txt all ¶1.1; e.txt all ¶1.1\tx\tx\n')
        self.assertTrue(any('e.txt is no saved exemplar' in p for p in check.imitation_problems(sheet, self.path, ['x'], [record])))
        record.write_text(header + 'sentence\tAbstract s1\tFees fell.\tc.txt all ¶1.1; d.txt all ¶1.1\tinvented\tx\n')
        self.assertTrue(any('no text of the units named' in p for p in check.imitation_problems(sheet, self.path, ['x'], [record])))
        record.write_text(header)
        import exemplar_pages
        for name in ('c.txt', 'd.txt'):
            exemplar_pages.log(record, 'open', name, 'all')
        def add(unit, text, ref='¶1.1'):
            self.assertEqual(exemplar_pages.trace(record, unit, text, text, [f'c.txt all {ref}', f'd.txt all {ref}']), [])
        add('sentence', 'Fees fell by 3 percent.')
        self.assertTrue(any('unread beside' in p for p in check.imitation_problems(sheet, self.path, ['x'], [record])))
        read_beside(record)
        self.assertEqual(check.imitation_problems(sheet, self.path, ['x'], [record]), [])
        draft = ('paper.md', '# Abstract\n\nFees fell by 4 percent. Orders rose.\n\n# Data\n\nWe use city records.\n')
        short = check.imitation_problems(sheet, self.path, ['x'], [record], [draft])
        self.assertTrue(any('2 of 2 section units' in p for p in short), short)
        self.assertTrue(any('2 of 3 sentence units' in p and 'Orders rose.' in p for p in short), short)
        for unit, text in [('section', 'Abstract'), ('section', 'Data'), ('paragraph', 'Fees fell by 5 percent.'),
                           ('paragraph', 'We use city records.'), ('sentence', 'Orders rose.'), ('sentence', 'We use city records.')]:
            add(unit, text)
        read_beside(record)
        short = check.imitation_problems(sheet, self.path, ['x'], [record], [draft])
        self.assertTrue(any('2 of 2 paragraphs carry no accepted mark' in p for p in short), short)
        accept_paragraphs(record, *draft)
        self.assertEqual(check.imitation_problems(sheet, self.path, ['x'], [record], [draft]), [])
        sheet_root = 'Exemplar documents read: c.txt; work/imitation.tsv\n'
        self.assertEqual(check.imitation_problems(sheet_root, self.path, ['x'], [record]), [])

    def test_validation_inspection_and_publication_preserve_pair(self):
        ordinary = 'The firm retained 40 workers.'
        proc,result=self.cli('finish',self.path,'--session','s',body=ordinary)
        self.assertEqual(proc.returncode,0)
        self.assertNotIn('review',result)
        proc,result=self.cli('finish',self.path,'--session','s','--inspect',body=ordinary)
        self.assertEqual(proc.returncode,0)
        self.assertEqual({hit['rule'] for hit in result['review']},{'en-retention-expression'})
        self.assertEqual(check.answer_paths(self.path)[0].read_text(), ordinary)
        for qualification in ('Perhaps the result lacks precision.', 'The sign of the effect depends on rainfall.'):
            proc,result=self.cli('finish',self.path,'--session','q','--inspect',body=qualification)
            self.assertNotEqual(proc.returncode,0)
            self.assertIn(result['code'],('PROSE_REPAIR','PROSE_REPAIR_INCOMPLETE'))
        check.finish(self.path,'Adopt A.','s')
        original=self.path.read_text()
        pair=self.pair()
        for body,code in [('', 'EMPTY_BODY'),('The result is seamless.','PROSE_REPAIR')]:
            proc,result=self.cli('finish',self.path,'--session','s','--inspect',body=body)
            self.assertNotEqual(proc.returncode,0)
            self.assertEqual(result['code'],code)
            self.assertIn('--session s',result['repair_command'])
            self.assertEqual(pair,self.pair())
        self.assertIn('en-seamless', {hit['rule'] for hit in result['marked_passages']})
        self.assertIn('Keep every number, unit, sign and fact', result['writing_instruction'])
        self.path.write_text(original.replace('Specification changes: 0','Specification changes:'))
        proc,result=self.cli('finish',self.path,'--session','s',body='Adopt A.')
        self.assertEqual(result['code'],'REQUIRED_FIELDS')
        self.assertTrue(result['missing_fields'])
        self.assertEqual(pair,self.pair())
        self.path.write_text(original)
        replace=os.replace
        def fail_receipt(source,destination):
            if str(destination).endswith('-state.json'):
                raise OSError('receipt publication')
            replace(source,destination)
        with patch.object(check.os,'replace',side_effect=fail_receipt), self.assertRaises(check.FinishError):
            check.finish(self.path,'Adopt B.','s')
        self.assertEqual(pair,self.pair())

    def test_finish_fixes_recorded_files_and_offers_one_combined_repair(self):
        report = self.root / 'work/market report.qmd'
        original_report = '---\ntitle: Notably, Delve\n---\nIn conclusion, the estimate is crucial.\n'
        report.write_text(original_report)
        slides = self.root / 'work/slides.tex'
        original_slides = '結論から言うと，，価格は10円です。\\textbf{おそらく}\n'
        slides.write_text(original_slides)
        self.path.write_text(self.path.read_text().replace('## 7. Expression\n', (
            '## 7. Expression\nDeliverable and its path: `work/market report.qmd`\n'
            '- [Slides](work/slides.tex)\n')))
        draft = 'In summary, the result is seamless.'
        proc, result = self.cli('finish', self.path, '--session', 's', body=draft)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(result['code'], 'PROSE_REPAIR')
        self.assertTrue({'en-seamless', 'en-crucial', 'en-ornament'} <=
                        {hit['rule'] for hit in result['marked_passages']})
        self.assertFalse(check.answer_paths(self.path)[0].exists())
        self.assertEqual(report.read_text(), original_report)
        self.assertEqual(slides.read_text(), original_slides)
        self.assertEqual({row['file'] for row in result['artifact_repairs']}, {str(report), str(slides)})
        self.assertTrue(any(item.get('deletion_candidates') for item in result['advisories']))

        proc, result = self.cli('finish', self.path, '--session', 's', body=draft)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(result['code'], 'PROSE_REPAIR_INCOMPLETE')
        self.assertEqual(result['writing_instruction'], check.PROSE_REPAIR_INSTRUCTION)
        self.assertFalse(check.answer_paths(self.path)[0].exists())
        self.assertEqual(report.read_text(), original_report)
        self.assertEqual(slides.read_text(), original_slides)
        report.write_text('---\ntitle: Notably, Delve\n---\nThe estimate is 4.2%.\n')
        self.imitate(('report.qmd', report.read_text()), ('slides.tex', '価格は10円です。\\textbf{おそらく}\n'))
        body = 'The price fell by 4.2%.'
        proc, result = self.cli('finish', self.path, '--session', 's', body=body)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(result['answer_sha256'], check.sha(body))
        self.assertEqual(slides.read_text(), '価格は10円です。\\textbf{おそらく}\n')
        for path in (report, slides):
            sheet = check.outlet_module().create(self.root, 's', str(path.relative_to(self.root)))
            sheet.write_text(sheet.read_text(encoding='utf-8').replace('- 節番号: ', '- 該当なし'), encoding='utf-8')
        self.assertEqual(self.event('Stop', last_assistant_message=body), {})

    def test_finish_retains_quantities_and_other_sentences_in_repair(self):
        report = self.root / 'work/analysis.md'
        original = ('# Comparison\n\n- The crucial estimate is +13 units. The comparison mean is 10 units.\n\n'
                    '| Group | Count |\n| --- | --- |\n| Other | 17 |\n')
        report.write_text(original)
        self.path.write_text(self.path.read_text().replace('## 7. Expression\n',
                             '## 7. Expression\nDeliverable and its path: `work/analysis.md`\n'))
        with self.assertRaises(check.FinishError) as error:
            check.finish(self.path, 'The mean increased by 3 units.', 's')
        result = error.exception.result
        self.assertEqual(result['code'], 'PROSE_REPAIR')
        self.assertEqual(report.read_text(), original)
        candidates = [row for advisory in result['advisories'] if advisory['file'] == str(report)
                      for row in advisory.get('deletion_candidates', [])]
        self.assertTrue(any('+13 units' in row['text'] and row['reason'] for row in candidates), candidates)
        repaired = original.replace('The crucial estimate', 'The estimate')
        report.write_text(repaired)
        self.imitate(('analysis.md', repaired))
        # With its wording settled, the deliverable's table asks for its quantities by scalar projection.
        with self.assertRaises(check.FinishError) as error:
            check.finish(self.path, 'The mean increased by 3 units.', 's')
        self.assertEqual(error.exception.result['code'], 'SCALAR_PROJECTION')
        self.assertIn('+13', error.exception.result['missing_fields'][0])
        self.assertEqual(report.read_text(), repaired)

    def test_finish_advisory_matches_read_only_memo_review(self):
        self.event('UserPromptSubmit', prompt='Prepare a research memo.')
        body = ('# Research memo\n\nThe table documents the comparisons.\n\n'
                '- **Group A:** 13 units.\n- **Group B:** 10 units.\n'
                '- **Group C:** 12 units.\n- **Group D:** 11 units.\n')
        result = check.finish(self.path, body, 's')
        self.assertEqual(result['status'], 'finished')
        answer = check.answer_paths(self.path)[0]
        details = next(row for row in result['advisories'] if row['file'] == str(answer) and 'candidates' in row)
        review = slop.review_report(body.rstrip('\n'), answer, slop.resolve(self.root), genre='memo')
        expected = [row for row in review['candidates'] if row['basis'] in ('academic-structure', 'academic-japanese')]
        self.assertTrue(any(row['rule_id'] == 'excess_list' for row in expected))
        self.assertEqual(details['candidates'], expected)
        self.assertEqual(details['excluded'], {key: review['excluded'][key] for key in ('structural', 'japanese')})
        self.assertEqual(answer.read_text(), body.rstrip('\n'))

    def test_finish_freeform_detects_repeated_conclusion_beyond_1200_characters(self):
        statement = 'The policy raises enrollment by 4 units.'
        evidence = '\n\n'.join(f'At site {i}, the number of applications rose following the policy change.'
                               for i in range(24))
        body = statement + '\n\n' + evidence + '\n\n' + statement
        self.assertGreater(len(body), 1200)
        with self.assertRaises(check.FinishError) as error:
            check.finish(self.path, body, 's')
        self.assertIn('reply-recap', {row['rule'] for row in error.exception.result['marked_passages']})
        result = check.finish(self.path, statement + '\n\n' + evidence, 's')
        self.assertEqual(result['status'], 'finished')

    def test_finish_accepts_necessary_qualification_and_two_item_comparison(self):
        body = ('識別条件を満たす地区では利用率が2ポイント上昇した。95%区間は−1から+5ポイントである。\n\n'
                '- A地区の利用率は13%である。\n- B地区の利用率は10%である。')
        result = check.finish(self.path, body, 's')
        self.assertEqual(result['status'], 'finished')
        self.assertEqual(check.answer_paths(self.path)[0].read_text(), body)

    def test_finish_preserves_artifact_bytes_on_late_publication_error(self):
        report = self.root / 'work/result.md'
        original = 'The the price rose by 3 units.\n'
        report.write_text(original)
        self.path.write_text(self.path.read_text().replace('## 7. Expression\n',
                             '## 7. Expression\nDeliverable and its path: `work/result.md`\n'))
        answer, receipt = check.answer_paths(self.path)
        old_worksheet = self.path.read_bytes()
        self.imitate(('result.md', original), ('result.md', 'The price rose by 3 units.'))
        replace = os.replace

        def fail_artifact(source, destination):
            if Path(destination) == report:
                raise OSError('artifact publication')
            replace(source, destination)

        with patch.object(check.os, 'replace', side_effect=fail_artifact), self.assertRaises(check.FinishError) as error:
            check.finish(self.path, 'The price rose by 3 units.', 's')
        self.assertEqual(error.exception.result['code'], 'PUBLICATION_FAILED')
        self.assertFalse(answer.exists())
        self.assertFalse(receipt.exists())
        self.assertEqual(report.read_text(), original)
        self.assertEqual(self.path.read_bytes(), old_worksheet)
        finished = check.finish(self.path, 'The price rose by 3 units.', 's')
        self.assertEqual(finished['status'], 'finished')
        self.assertEqual(report.read_text(), 'The price rose by 3 units.\n')
        self.assertEqual(check.answer_problem(self.path), None)
        report.write_text('The price rose by 4 units.\n')
        self.assertEqual(check.answer_problem(self.path), None)
        self.assertEqual(check.artifact_problem(self.path, {'start': 0.0}), 'STALE_ARTIFACT')
        # an edit made before the task started is the user's own and waits for the next finish
        self.assertEqual(check.artifact_problem(self.path, {'start': time.time() + 3600}), None)

    def test_clean_deliverables_present_at_finish_pass_stop(self):
        self.event('UserPromptSubmit', prompt='question clean')
        text = 'The price rose by 3 units.\n'
        (self.root / 'work/clean.md').write_text(text)
        (self.root / 'work/calc.py').write_text('print(3)\n')
        self.path.write_text(self.path.read_text().replace('## 7. Expression\n',
                             '## 7. Expression\nDeliverable and its path: `work/clean.md`, `work/calc.py`\n'))
        self.imitate(('clean.md', text))
        finished = check.finish(self.path, 'The price rose by 3 units.', 's')
        self.assertEqual(finished['status'], 'finished')
        record = json.loads(check.answer_paths(self.path)[1].read_text())
        self.assertEqual(list(record['artifacts']), [str((self.root / 'work/clean.md').resolve())])
        self.assertEqual(Path(record['artifact_root']), self.root.resolve())
        self.assertIsNone(check.artifact_problem(self.path, check.load_state('s')))
        body = check.answer_paths(self.path)[0].read_text()
        first = self.event('Stop', last_assistant_message=body)
        self.assertEqual(first['code'], 'OUTLET_INCOMPLETE')  # the gate after the deliverable check
        sheet = Path(json.loads(first['reason'])['lists'][0]['list'])
        sheet.write_text(sheet.read_text(encoding='utf-8').replace('- 節番号: ', '- 該当なし'), encoding='utf-8')
        self.assertEqual(self.event('Stop', last_assistant_message=body), {})
        # code is no prose deliverable for finish, so a later change to it leaves Stop as it was
        (self.root / 'work/calc.py').write_text('print(4)\n')
        self.assertIsNone(check.artifact_problem(self.path, {'start': 0.0}))

    def test_deliverable_written_after_finish_is_stale(self):
        report = self.root / 'work/late.md'
        self.path.write_text(self.path.read_text().replace('## 7. Expression\n',
                             '## 7. Expression\nDeliverable and its path: `work/late.md`\n'))
        finished = check.finish(self.path, 'The price rose by 3 units.', 's')
        self.assertEqual(finished['status'], 'finished')
        self.assertEqual(check.artifact_problem(self.path, {'start': 0.0}), None)
        report.write_text('The price rose by 3 units.\n')
        self.assertEqual(check.answer_problem(self.path), None)
        self.assertEqual(check.artifact_problem(self.path, {'start': 0.0}), 'STALE_ARTIFACT')
        self.assertIn('after finish', check.repair('STALE_ARTIFACT', self.path, 's')['message'])

    def test_deliverable_with_a_table_takes_its_quantities_by_scalar_projection(self):
        memo = self.root / 'work/memo.md'
        self.path.write_text(self.path.read_text().replace('## 7. Expression\n',
                             '## 7. Expression\nDeliverable and its path: `work/memo.md`\n'))
        table = '| Group | Effect |\n|---|---|\n| Teens | {} |\n\nTable 1 uses 2019 data for 50 states.\n'
        memo.write_text('Employment falls by 2.4% after the rise.\n\n' + table.format('2.4%'))
        with self.assertRaises(check.FinishError) as caught:
            check.finish(self.path, 'The price rose by 3 units.', 's')
        failure = caught.exception.result
        self.assertEqual(failure['code'], 'SCALAR_PROJECTION')
        self.assertIn('2 of 2 quantities are typed in', failure['missing_fields'][0])
        self.assertIn('memo.md.scalar-trace.json', failure['missing_fields'][0])
        # Widths, layout settings, exponents, rate bases, label numbers and the dash of a range are no quantity;
        # a decimal at the end of a range is.
        layout = ('\\begin{table}\\begin{minipage}{0.91\\linewidth}x\\end{minipage}\\end{table}\n'
                  'Fiscal 2010--19 and ages 65--74; version 2.0 of the data, Section 5.2 and 表3.1.\n'
                  '\\renewcommand{\\arraystretch}{1.2}\\scalebox{0.8}{x} $x^{-1}$ $(x(\\alpha)-1)^2$\n'
                  'per 1,000 persons, 1,000人あたり\n')
        self.assertEqual(check.scalar_problems(self.root / 'work/layout.tex', layout), [])
        self.assertIn('1 of 1 quantities', check.scalar_problems(self.root / 'work/range.tex',
                                                                  layout + 'The interval runs 1--2.7.\n')[0])
        # A split paper is one deliverable: the body that inputs a table file is gated, and the table file written
        # by the table tools is read as is.
        (self.root / 'work/paper').mkdir()
        exhibit = self.root / 'work/paper/table.tex'
        exhibit.write_text('\\begingroup\\renewcommand{\\thetable}{C\\arabic{table}}\n'
                           '\\begin{table}\\begin{tabular}{lr}Teens & 2.4\\\\ \\end{tabular}\\end{table}\n\\endgroup\n')
        self.assertEqual(check.scalar_problems(exhibit, exhibit.read_text()), [])
        body = self.root / 'work/body.tex'
        body.write_text('Employment falls by 2.4 percent; the 95 percent confidence interval, 21 C.F.R. §1306.04, '
                        '$X = C - 10$, \\renewcommand{\\topfraction}{0.9} and 2021 add none.\n\\input{paper/table}\n')
        self.assertEqual(check.scalar_problems(body, body.read_text()), [])
        with self.assertRaises(check.FinishError) as split:
            check.finish_scalars({body: body.read_text()}, self.path, 's')
        self.assertIn('1 of 1 quantities', split.exception.result['missing_fields'][0])
        self.assertIn('body.tex', split.exception.result['missing_fields'][0])
        # Projected from a saved result, the same memo passes; a number typed beside the projection does not.
        (self.root / 'work/est.json').write_text('{"att": 0.024}\n')
        spec = {'schema': 'ers-scalar-projection-v1',
                'quantities': {'att': {'label': 'employment effect', 'unit': 'percent', 'saved': {
                    'path': 'work/est.json', 'keys': ['att'],
                    'sha256': hashlib.sha256((self.root / 'work/est.json').read_bytes()).hexdigest()}}},
                'bindings': {'att': {'quantity': 'att', 'scale': '100', 'format': '.1f', 'suffix': '%'}}}
        (self.root / 'work/spec.json').write_text(json.dumps(spec))
        for typed, code in (('', None), (' Costs rise by 3.5%.', 'SCALAR_PROJECTION')):
            (self.root / 'work/memo.in.md').write_text('Employment falls by {{stat:att}} after the rise.' + typed
                                                      + '\n\n' + table.format('{{stat:att}}'))
            harness = Path(check.__file__).resolve().parents[1] / 'harness/research_artifacts.py'
            subprocess.run([sys.executable, str(harness), 'scalars', '--root', str(self.root), '--spec', 'work/spec.json',
                            '--template', 'work/memo.in.md', '--output', 'work/memo.md',
                            '--trace', 'work/memo.md.scalar-trace.json'], check=True, capture_output=True)
            self.assertEqual([problem.split(':')[0] for problem in check.scalar_problems(memo, memo.read_text())],
                             [] if code is None else [str(memo)])

    def test_protected_spans_and_read_only_count(self):
        document = self.root / 'work/protected.md'
        protected = ('---\ntitle: Delve\n---\n```python\n# crucial\n```\n'
                     '> It is important to note. — Source: [Article](https://example.com/source)\n'
                     '`likely_may` $crucial$ \\[delve\\] \\begin{equation}delve\\end{equation}\n'
                     '「念のため」 “seamless” \\textbf[crucial]{Notably {delve}}\n'
                     'https://example.com/notably 線形反応 may-index and likelihood.\n')
        text = protected + 'In summary, the the price is not 10 USD.\n'
        document.write_text(text)
        stats = slop.count([document])
        self.assertEqual(stats['total'], 5, stats)
        self.assertEqual(stats['block'], 3, stats)
        self.assertEqual(stats['by_rule']['en-affirmative-predicate'], 1)
        self.assertEqual(stats['by_rule']['en-negation'], 1)
        self.assertEqual(document.read_text(), text)
        cleaned, report = slop.fix(text, document, inspect=True)
        self.assertEqual(cleaned, protected + 'The price is not 10 USD.\n')
        start = cleaned.rindex('not 10 USD')
        self.assertEqual(report['flagged'], [
            {'rule': 'en-affirmative-predicate', 'line': len(protected.splitlines()) + 1,
             'text': 'not', 'start': start, 'end': start + 3, 'category': 'negation'},
            {'rule': 'en-negation', 'line': len(protected.splitlines()) + 1,
             'text': 'not', 'start': start, 'end': start + 3}])

    def test_python_fallback_flags_undefined_names_after_code_cleanup(self):
        path = self.root / 'work/model.py'
        source = ('# TODO\n'
                  'def model():\n'
                  '    return estimate\n'
                  '    pass\n'
                  '    # TODO: document the estimate\n')
        with patch.object(slop.shutil, 'which', return_value=None):
            cleaned, report = slop.fix(source, path)
        self.assertEqual(cleaned, 'def model():\n    return estimate\n    # TODO: document the estimate\n')
        self.assertEqual({hit['rule'] for hit in report['fixed']}, {'py-todo-placeholder', 'py-unreachable-pass'})
        self.assertEqual([(hit['rule'], hit['line']) for hit in report['flagged']], [('py-undefined-name', 2)])

    def test_hooks_run_from_a_copy_print_commands_under_the_source_tree(self):
        source = self.root / 'ers-source'
        with patch.dict(os.environ, {'ERS_SOURCE_ROOT': str(source)}):
            copy_spec = importlib.util.spec_from_file_location('economics_check_copy', Path(__file__).with_name('check.py'))
            copy = importlib.util.module_from_spec(copy_spec)
            copy_spec.loader.exec_module(copy)
            self.assertEqual(copy.CHECK_SCRIPT, source.resolve() / 'hooks' / 'check.py')
            self.assertIn(str(source.resolve() / 'hooks' / 'check.py'), copy.repair('BINDING_REQUIRED')['repair_command'])
            self.assertIn(str(source.resolve() / 'scripts' / 'route_registry.py'),
                          copy.route_command(['econ-writing:compose'], 's1'))
            self.assertIn(str(source.resolve()), copy.POINTER)

    def test_long_repair_reply_moves_passages_and_advisories_to_files(self):
        worksheet = self.root / 'work' / 'memo.md'
        worksheet.parent.mkdir(parents=True, exist_ok=True)
        passages = [{'file': 'a.md', 'rule_id': 'r', 'text': 'x' * 40} for _ in range(3)]
        advisories = [{'file': 'a.md', 'deletion_candidates': [{'text': 'y' * 400} for _ in range(30)]}]
        result = check.spill_passages({'status': 'blocked', 'code': 'PROSE_REPAIR', 'worksheet': str(worksheet),
                                       'marked_passages': passages, 'advisories': advisories})
        self.assertLess(len(json.dumps(result)), check.SPILL_CHARS)
        self.assertEqual(result['marked_passages'], passages)
        self.assertEqual(result['advisories']['count'], 30)
        self.assertEqual(json.loads(Path(result['advisories']['file']).read_text()), advisories)
        short = {'status': 'blocked', 'worksheet': str(worksheet), 'marked_passages': passages, 'advisories': [{'file': 'a.md'}]}
        self.assertEqual(check.spill_passages(short), short)

    def test_published_brief_moves_long_advisories_to_a_file(self):
        worksheet = self.root / 'work' / 'brief.md'
        worksheet.parent.mkdir(parents=True, exist_ok=True)
        advisories = [{'file': 'b.md', 'candidates': [{'advice': 'z' * 400} for _ in range(40)]}]
        kept = check.spill_advisories(advisories, str(worksheet), check.SPILL_CHARS // 2, 'note')
        self.assertEqual(kept['count'], 40)
        self.assertLess(len(json.dumps(kept)), check.SPILL_CHARS // 2)
        self.assertEqual(json.loads(Path(kept['file']).read_text()), advisories)
        self.assertEqual(check.spill_advisories([{'file': 'b.md'}], str(worksheet), check.SPILL_CHARS // 2, 'note'),
                         [{'file': 'b.md'}])

    def test_stop_binds_the_only_worksheet_written_in_the_task(self):
        self.event('UserPromptSubmit', prompt='question C')
        blocked = self.event('Stop')
        self.assertEqual(blocked['code'], 'BINDING_REQUIRED')
        self.assertIn('work/TOPIC.md --create --session s', blocked['repair_command'])
        written = self.root / 'work/task-c.md'
        written.write_text(self.path.read_text())
        self.event('Stop')
        self.assertEqual(check.load_state('s')['worksheet'], str(written.resolve()))
        self.event('UserPromptSubmit', prompt='question D')
        for name in ('task-d.md', 'task-e/task-e.md'):
            (self.root / 'work' / name).parent.mkdir(exist_ok=True)
            (self.root / 'work' / name).write_text(self.path.read_text())
        blocked = self.event('Stop')
        self.assertEqual(blocked['code'], 'BINDING_REQUIRED')
        self.assertEqual(len([item for item in blocked['missing_fields'] if 'written in this task' in item]), 2)

    def test_binding_task_switch_and_timestamp(self):
        os.utime(self.path,(1,1))
        original=self.path.read_bytes(),self.path.stat().st_mtime_ns
        proc,_=self.cli('bind-worksheet',self.path,'--session','s')
        self.assertEqual(proc.returncode,0)
        other=self.root/'work/other.md'
        other.write_text(self.path.read_text())
        check.finish(self.path,'Adopt A.','s')
        self.assertEqual(self.event('Stop',last_assistant_message='Adopt A.'),{})
        self.assertEqual(original,(self.path.read_bytes(),self.path.stat().st_mtime_ns))
        self.event('UserPromptSubmit',prompt='question B')
        self.assertEqual(self.event('Stop')['code'],'BINDING_REQUIRED')
        check.bind_worksheet(other,'s')
        self.event('UserPromptSubmit',prompt='question A')
        self.assertEqual(check.load_state('s')['worksheet'],str(self.path))
        self.assertEqual(self.event('Stop',last_assistant_message='Adopt A.'),{})
        self.event('SessionStart')
        self.assertEqual(check.load_state('s')['completion'],'completed')
        self.event('UserPromptSubmit',prompt='question B')
        self.assertEqual(check.load_state('s')['worksheet'],str(other))
        self.assertEqual(check.load_state('s')['blocks'],1)

    def test_session_start_lists_five_newest_open_worksheets(self):
        work = self.root / 'work'
        self.path.unlink()
        for status in ('open', 'closed'):
            for index in range(6):
                path = work / f'{status}-{index}.md'
                path.write_text(f'Status: {status}\nCurrent step: 2\nNext action: {status} task {index}\n')
                timestamp = index + (10 if status == 'closed' else 1)
                os.utime(path, (timestamp, timestamp))
        context = self.event('SessionStart')['hookSpecificOutput']['additionalContext']
        entries = [f'open-{index}.md: step 2; next: open task {index}' for index in range(5, 0, -1)]
        self.assertTrue(context.endswith(' | '.join(entries)), context)

    def test_pg2_context_and_short_finish(self):
        start = self.event('SessionStart', source='startup')['hookSpecificOutput']['additionalContext']
        self.assertLessEqual(len(start), 1600 + len(check.writing_record()))
        self.assertIn(check.sha(check.writing_record()), check.load_state('s')['context_seen'])
        self.assertNotIn('publish-referee', start)
        prompt = 'Write an English referee report with labeled quantities.'
        first = self.event('UserPromptSubmit', prompt=prompt)['hookSpecificOutput']['additionalContext']
        again = self.event('UserPromptSubmit', prompt=prompt)['hookSpecificOutput']['additionalContext']
        self.assertIn('publish-referee', first)
        self.assertNotIn('publish-referee', again)
        self.assertNotIn('publish-brief', first)
        active = check.load_state('s')['active_task']
        self.event('UserPromptSubmit', prompt='continue')
        self.assertEqual(check.load_state('s')['active_task'], active)
        self.event('UserPromptSubmit', prompt='相談員を午後に移すべきか。')
        bad = 'ご質問は相談員を午後に移すべきかです。\n\nまとめると、相談員を午後へ移します。'
        with self.assertRaises(check.FinishError) as error:
            check.finish(self.path, bad, 's')
        self.assertEqual(error.exception.result['code'], 'PROSE_REPAIR')
        self.assertEqual(check.finish(self.path, '午後へ相談員を1人移す。早期入所が38件増える。', 's')['status'], 'finished')

    def test_pg2_continuation_keeps_the_approved_private_target(self):
        target = {'path': str(self.root / 'report.md'), 'source': 'report.md', 'kind': 'markdown',
                  'extension': '.md', 'visibility': 'private', 'destination': 'private',
                  'repository': str(self.root), 'branch': 'round4'}
        self.event('UserPromptSubmit', prompt='Store the report.\ndelivery-authority: ' + json.dumps(target))
        original = check.load_state('s')
        self.event('UserPromptSubmit', prompt='同じ枝に保存して。')
        continued = check.load_state('s')
        self.assertEqual(continued['active_task'], original['active_task'])
        self.assertEqual(continued['delivery_authorities'], [target])
        ask = '同じファイルを同じ枝に保存してよいですか。'
        self.assertIn('APPROVAL_ALREADY_GRANTED',
                      {row['code'] for row in check.conduct.lint_report(ask, self.root, state=continued)})
        self.event('UserPromptSubmit', prompt='New task: store a public report.')
        self.assertNotIn('delivery_authorities', check.load_state('s'))

    def test_pg2_sequential_request_blocks_child_launch(self):
        launch = {'tool_name': 'spawn_agent'}
        self.event('UserPromptSubmit', prompt='Work sequentially. Do not start subagents.')
        self.assertEqual(self.event('PreToolUse', **launch)['hookSpecificOutput']['permissionDecision'], 'deny')
        self.assertEqual(self.event('PreToolUse', tool_name='Read'), {})
        self.event('UserPromptSubmit', prompt='Delegate the reading.')
        self.assertEqual(self.event('PreToolUse', **launch), {})

    def test_sequential_request_ignores_negated_and_quoted_rules(self):
        for prompt in ('Run sequentially.', '逐次実行', 'Work sequentially. Do not start subagents.'):
            with self.subTest(prompt=prompt):
                self.assertTrue(check.sequential_requested(prompt), prompt)
        for prompt in ('Do not run sequentially; use two agents.', '「逐次実行」の規則が適切か検証し、必要なら並列に委任してください。',
                       'Explain the rule "run sequentially".', '逐次実行ではなく並列で進めてください。',
                       '> Run sequentially.\n\nDelegate the reading.'):
            with self.subTest(prompt=prompt):
                self.assertFalse(check.sequential_requested(prompt), prompt)

    def test_editing_request_ignores_negated_and_quoted_operations(self):
        for prompt in ('Fix the code in the repository.', 'ファイルを編集してください。', 'Commit the change.',
                       'harness の slop.py のバグを直して', 'slop.py を修正して', 'このスクリプトを書き換えて',
                       'READMEを更新して', 'テストを追加して', 'ERSのhookを改良して'):
            with self.subTest(prompt=prompt):
                self.assertTrue(check.editing_requested(prompt), prompt)
        for prompt in ('Do not commit; explain the estimate.', 'コミットしないで、結果を説明してください。',
                       'ファイルを編集しないで、集計の意味を説明してください。',
                       'Explain what "fix the code" means here.', '最低賃金の引上げが雇用に与えた影響を推定して',
                       'この論文の序論を書き直して', 'slop.py の規則の意味を説明して'):
            with self.subTest(prompt=prompt):
                self.assertFalse(check.editing_requested(prompt), prompt)
        self.assertNotIn('Commit finished changes', check.COORDINATOR)
        self.assertIn('unless the user or platform allows parallel work', check.COORDINATOR)

    def test_formal_report_request_ignores_negated_quoted_and_reference_text(self):
        for prompt in ('Do not write a formal work report; answer the question directly.',
                       '正式な作業報告を作成しないでください。結論だけを返してください。',
                       'Translate \u201cwrite a work report\u201d into Japanese.',
                       '報告文を短くする。参考：作業報告書の形式は `examples/old.md`。'):
            with self.subTest(prompt=prompt):
                state = {'original_prompt': prompt, 'prompt': prompt}
                self.assertFalse(check.formal_report_request(state, self.root), prompt)
        affirmed = {'original_prompt': '正式な作業報告を作成してください。', 'prompt': '正式な作業報告を作成してください。'}
        self.assertTrue(check.formal_report_request(affirmed, self.root))

    def test_pg2_registered_choice_and_effect(self):
        choice = dict(objective='利益', unit='円', selected='704円', options=[
            {'action': '704円', 'feasible': True, 'value': 120000},
            {'action': '1,000円', 'feasible': True, 'value': 0}])
        effect = dict(design='RD', assignment='得点', threshold=60, outcome='就業率',
                      population='60点近傍', period='2026', unit='pp', treated=53, comparison=50)
        original = self.path.read_text()
        for label, record, passed, failed in (
            ('Decision calculation', choice, '704円を採用する。利益は1,000円より12万円増える。',
             '最適価格は704円だが、情報を集めてから選ぶ。'),
            ('Effect calculation', effect, '60点の割当閾値を使った。処置は就業率を+3.0ポイント変えた。',
             '固定効果推定の係数を採用する。'),
        ):
            self.path.write_text(original.replace('Specification changes: 0', 'Specification changes: 0\n'
                                                  + label + ': ' + json.dumps(record, ensure_ascii=False)))
            self.assertEqual(check.finish(self.path, passed, 's')['status'], 'finished')
            with self.assertRaises(check.FinishError) as error:
                check.finish(self.path, failed, 's')
            self.assertEqual(error.exception.result['code'], 'CALCULATION_MISMATCH')

    def test_complete_current_body_identity(self):
        body='First paragraph.\n'+('x'*21000)+'Tail.'
        check.finish(self.path,body,'s')
        self.assertEqual(self.event('Stop',last_assistant_message=body+'\r\n'),{})
        for changed in [body.replace('First','Changed'),body[:-5],'',body.replace('First ','First  '),body[:20500]+'y'+body[20501:]]:
            state=check.load_state('s'); state['blocks']=0; check.save_state('s',state)
            result=self.event('Stop',last_assistant_message=changed)
            self.assertEqual(result['code'],'FINAL_BODY_MISMATCH')
            self.assertTrue(result['repair_command'].startswith('cat '))
        self.assertEqual(self.event('Stop',last_assistant_message=body),{})
        self.assertEqual(self.event('Stop',last_assistant_message=body+'x')['code'],'FINAL_BODY_MISMATCH')

    def test_all_stop_reasons_share_limit_and_repair(self):
        original=self.path.read_text()
        for reason in ['RECEIPT_MISSING','STALE_DECISION','STALE_ANSWER','FINAL_BODY_MISMATCH','alternating']:
            with self.subTest(reason=reason):
                self.path.write_text(original)
                state=check.load_state('s');state.update(blocks=0,reason_counts={});check.save_state('s',state)
                for index in range(4):
                    self.path.write_text(original)
                    check.finish(self.path,'Adopt A.','s')
                    selected=reason if reason!='alternating' else ['RECEIPT_MISSING','STALE_DECISION','STALE_ANSWER','FINAL_BODY_MISMATCH'][index]
                    if selected=='RECEIPT_MISSING': check.answer_paths(self.path)[1].unlink()
                    if selected=='STALE_DECISION': self.path.write_text(original.replace('adopt A','adopt B'))
                    if selected=='STALE_ANSWER': check.answer_paths(self.path)[0].write_text('edited')
                    result=self.event('Stop',last_assistant_message='changed' if selected=='FINAL_BODY_MISMATCH' else 'Adopt A.')
                    self.assertEqual(result.get('decision'), 'block' if index<3 else None)
                    self.assertEqual(result['code'],selected if index<3 else 'RETRY_LIMIT')
                    if index==3: self.assertEqual(result['blocked_by'],selected)
                self.path.write_text(original)
                check.finish(self.path,'Adopt A.','s')
                self.assertEqual(self.event('Stop',last_assistant_message='Adopt A.'),{})
                self.assertEqual(check.load_state('s')['completion'],'completed')

    def test_open_work_legacy_help_and_pretool_binding(self):
        self.assertEqual(self.event('PreToolUse',tool_name='Edit',tool_input={'file_path':str(self.root/'script.py')})['hookSpecificOutput']['permissionDecision'],'deny')
        check.bind_worksheet(self.path,'s')
        self.path.write_text(self.path.read_text().replace('Status: closed','Status: open'))
        self.assertEqual(self.event('Stop')['code'],'WORKSHEET_OPEN')
        # A named delegated output that is still missing lets the open worksheet wait.
        opened=self.path.read_text()
        self.path.write_text(opened.replace('Status: open','Status: open\nWaiting for: `out/a.md`, out/b.md',1))
        self.assertEqual(self.event('Stop'),{})
        (self.root/'out').mkdir(); (self.root/'out/a.md').write_text('a')
        self.assertEqual(self.event('Stop'),{})
        (self.root/'out/b.md').write_text('b')
        state=check.load_state('s'); state['blocks']=0; check.save_state('s',state)
        self.assertEqual(self.event('Stop')['code'],'WORKSHEET_OPEN')
        self.path.write_text(opened.replace('Status: open','Status: open\nWaiting for: none',1))
        state=check.load_state('s'); state['blocks']=0; check.save_state('s',state)
        self.assertEqual(self.event('Stop')['code'],'WORKSHEET_OPEN')
        self.path.write_text(opened)
        self.event('UserPromptSubmit', prompt='pause')
        self.assertEqual(self.event('Stop'),{})
        self.event('UserPromptSubmit', prompt='question A')
        check.finish(self.path,'Adopt A.','s')
        answer,receipt=check.answer_paths(self.path)
        record=json.loads(receipt.read_text());record['stage']='drafted';receipt.write_text(json.dumps(record))
        self.assertEqual(check.closing_problems(check.worksheet_header(self.path.read_text())), [])
        self.assertEqual(self.event('Stop',last_assistant_message='Adopt A.'),{})
        for args in [('--help',),('finish','--help'),('bind-worksheet','--help')]:
            proc,_=self.cli(*args)
            self.assertEqual(proc.returncode,0)

    def test_notification_and_subfolder_keep_the_bound_worksheet(self):
        self.event('UserPromptSubmit', prompt='question A')
        check.bind_worksheet(self.path,'s')
        task=check.load_state('s')['active_task']
        for prompt in ['<task-notification>\n<task-id>b1</task-id>\n</task-notification>',
                       '[SYSTEM NOTIFICATION - NOT USER INPUT]\nThis is an automated event.\n<task-notification><task-id>b2</task-id></task-notification>',
                       '<agent-message from="a1">\n[Subagent hand-back] The report follows:\n  work/out.txt\n</agent-message>']:
            self.event('UserPromptSubmit', prompt=prompt)
            state=check.load_state('s')
            self.assertEqual((state['active_task'],state['worksheet']),(task,str(self.path.resolve())))
        (self.root/'sub').mkdir()
        self.event('UserPromptSubmit', prompt='続けて', cwd=str(self.root/'sub'))
        state=check.load_state('s')
        self.assertEqual((state['active_task'],state['project']),(task,str(self.root.resolve())))
        self.assertEqual(state.get('worksheet'),str(self.path.resolve()))


class OutletTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = Path(check.__file__).resolve().parents[1]
        self.outlet = check.outlet_module()
        environment = patch.dict(os.environ, {'PLUGIN_DATA': str(self.root / '.agents/state/hooks'),
                                               'ERS_HARNESS_ROLE': 'coordinator', 'ERS_OUTLET': ''})
        environment.start()
        self.addCleanup(environment.stop)
        # Constructed cases: repeat a supplementary check, preserve the
        # identifying comparison, and avoid matching a cue in another claim.
        self.cases = {
            'supplement': {'category': '確認した事項',
                     'item': '5: 配布用ファイルを対象とする列名の照合を実施した。',
                     'sentence': '配布用ファイルを対象とする列名の照合を実施した。'},
            'robustness': {'category': '頑健性の確認',
                      'item': '4: 標本を同じ期間に限定した再集計でも、対象数は30件であった。',
                      'sentence': '標本を同じ期間に限定した再集計でも、対象数は30件であった。'},
            'cue': {'category': '確認した事項',
                    'item': '2: 給付の申請日を確認した。',
                    'sentence': '給付の縮小を審議する日程を確認した。'},
            'unrelated': '設備の利用日数は前年より3日増えた。',
        }
        self.clients = json.loads((self.repo / 'harness/tests/fixtures/fs2-client.json').read_bytes())

    def event(self, event, **kwargs):
        payload = {'cwd': str(self.root), 'session_id': 'fs1', **kwargs}
        with patch.object(sys, 'stdin', io.StringIO(json.dumps(payload))):
            return check.main(event)

    def complete(self, sheet, case=None):
        body = sheet.read_text(encoding='utf-8').replace('- 節番号: ', '- 該当なし')
        if case:
            body = body.replace(f'## {case["category"]}\n\n- 該当なし',
                                f'## {case["category"]}\n\n- {case["item"]}')
        sheet.write_text(body, encoding='utf-8')

    def test_outlet_client_detection(self):
        for index, case in enumerate(self.clients['detection']):
            with self.subTest(case=case), patch.dict(os.environ):
                if 'environment' in case:
                    os.environ['ERS_CLIENT'] = case['environment']
                else:
                    os.environ.pop('ERS_CLIENT', None)
                session = f'fs2-detection-{index}'
                context = self.event('SessionStart', session_id=session, transcript_path=case.get('transcript_path'))
                self.assertEqual(check.load_state(session)['client'], case['client'])
                self.assertNotIn(self.outlet.PREFIX, context['hookSpecificOutput']['additionalContext'])
                if case.get('environment') == 'codex':
                    start = self.event('UserPromptSubmit', session_id=session, transcript_path=case['transcript_path'],
                                       prompt='Explain how this paper identifies the policy effect in Table 2. --genre memo')
                    self.assertIn(self.outlet.PREFIX, start['hookSpecificOutput']['additionalContext'])
                    line = next(line for line in start['hookSpecificOutput']['additionalContext'].splitlines()
                                if line.startswith('Start with `'))
                    read = subprocess.run(['bash', '-c', line.removeprefix('Start with `').removesuffix('`.')],
                                          capture_output=True, text=True, check=True,
                                          env={key: value for key, value in os.environ.items()
                                               if key not in {'ERS_CLIENT', 'PLUGIN_DATA'}})
                    self.assertIn(str(self.root / '.agents/outlet' / session), read.stdout)
        print(f"FS2 client detection: {len(self.clients['detection'])} cases", file=sys.stderr)

    def test_claude_uses_pre_fs1_context_and_stop(self):
        baseline = self.clients['pre_fs1']
        session = 'fs2'
        with patch.dict(os.environ, {'ERS_CLIENT': 'claude', 'ERS_OUTLET': 'keep'}):
            for event in baseline['contexts']:
                payload = {'prompt': baseline['prompt']} if event == 'UserPromptSubmit' else {}
                result = self.event(event, session_id=session, **payload)
                context = result['hookSpecificOutput']['additionalContext']
                self.assertIn('Coordinator role.', context)
                self.assertNotIn(self.outlet.PREFIX, context)
                self.assertNotIn('OUTLET_PATH', context)
                self.assertNotIn(check.FORMAL_REPORT_FORM, context)
            self.assertFalse((self.root / '.agents/outlet').exists())
            for operation in ('report-form.all', 'team.resumption'):
                read = subprocess.run([sys.executable, str(self.repo / 'scripts/route_registry.py'),
                                       'read', operation, '--session', session],
                                      capture_output=True, text=True, check=True, cwd=self.repo)
                self.assertNotIn('OUTLET_PATH', read.stdout)
                self.assertNotIn(self.outlet.PREFIX, read.stdout)
            # The Stop event also ignores an outlet registered under a prior client.
            state = check.load_state(session)
            state['outlet_genre'] = 'memo'
            check.save_state(session, state)
            result = self.event('Stop', session_id=session, last_assistant_message='Observe the schedule.')
            self.assertEqual(result, {})
            self.assertFalse((self.root / self.outlet.STORE).exists())
            side = self.event('Stop', session_id=session, last_assistant_message='In conclusion, the estimate is crucial.')
            self.assertEqual(side.get('decision'), 'block', side)

    def test_outlet_path_instructions_and_receipt(self):
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        (self.root / '.gitignore').write_bytes((self.repo / '.gitignore').read_bytes())
        script = self.repo / 'harness/outlet.py'
        sheet = Path(subprocess.check_output(
            [sys.executable, str(script), 'path', '--session', 'fs1', '--deliverable', 'memo'],
            cwd=self.root, text=True).strip())
        self.assertEqual(sheet, self.root / '.agents/outlet/fs1/要注意点一覧-memo.md')
        title = sheet.read_text(encoding='utf-8')
        self.assertTrue(title.startswith('# 要注意点一覧（提出必須）\n\n成果物: '))
        self.assertEqual(re.findall(r'(?m)^## (.+)$', title), list(self.outlet.CATEGORIES))
        subprocess.run(['git', '-C', str(self.root), 'check-ignore', '-q', str(sheet)], check=True)
        start = self.event('UserPromptSubmit', prompt='Write a research memo.')
        incomplete = self.event('Stop', last_assistant_message='Observe the schedule.')
        self.assertEqual(incomplete['lists'][0]['missing_sections'], list(self.outlet.CATEGORIES))
        sheet.unlink()
        missing = self.event('Stop', last_assistant_message='Observe the schedule.')
        self.assertEqual(missing['decision'], 'block')
        self.assertEqual(missing['lists'][0]['missing_sections'], list(self.outlet.CATEGORIES))
        sheet = self.outlet.create(self.root, 'fs1', 'memo', 'メモ')
        self.complete(sheet, self.cases['robustness'])
        secret = self.cases['robustness']['item']
        for result in (start, self.event('SessionStart', source='compact'),
                       self.event('UserPromptSubmit', prompt='Continue with the research memo.')):
            ctx = result['hookSpecificOutput']['additionalContext']
            self.assertIn(self.outlet.instruction(sheet, 'メモ'), ctx)
            self.assertNotIn(secret, ctx)
        read = subprocess.run([sys.executable, str(self.repo / 'scripts/route_registry.py'),
                               'read', 'econ-writing:explain', '--stage', 'entry', '--genre', 'memo',
                               '--session', 'fs1', '--user-profile', str(sheet)],
                              capture_output=True, text=True, check=True, cwd=self.repo,
                              env={key: value for key, value in os.environ.items() if key != 'ERS_CLIENT'})
        self.assertIn(self.outlet.instruction(sheet, 'メモ'), read.stdout)
        self.assertNotIn(secret, read.stdout)
        self.assertEqual(self.event('Stop', last_assistant_message='Observe the schedule.'), {})
        self.assertFalse(sheet.parent.exists())
        counts = next(iter(json.loads((self.root / self.outlet.STORE).read_bytes())['fs1'].values()))
        self.assertEqual(counts, {name: int(name == '頑健性の確認') for name in self.outlet.CATEGORIES})

    def test_outlet_cross_check_prose_cells_and_captions(self):
        sheet = self.outlet.create(self.root, 'fs1', 'reading_notes', '論文解説')
        for key, wrapper in (('supplement', '## 第5節\n\n{}'), ('robustness', '| A | B |\n|---|---|\n| {} | 完了 |'),
                             ('robustness', '![{}](figure-1.png)'), ('robustness', r'\caption{{{}}}')):
            with self.subTest(key=key, wrapper=wrapper):
                case = self.cases[key]
                self.complete(sheet, case)
                body = wrapper.format(case['sentence'])
                hits = self.outlet.cross_check(sheet, body)
                self.assertTrue(hits)
                self.assertEqual(hits[0]['item'], '- ' + case['item'])
                self.assertEqual(hits[0]['code'], 'OUTLET_DUPLICATE')
                self.assertIn('本文からこの文を削除', hits[0]['instruction'])
                self.assertEqual(self.outlet.cross_check(sheet, self.cases['unrelated']), [])
                sheet.unlink()
                self.outlet.create(self.root, 'fs1', 'reading_notes', '論文解説')
                self.complete(sheet, {**case, 'item': '7: ' + self.cases['unrelated']})
                self.assertEqual(self.outlet.cross_check(sheet, body), [])
                sheet.unlink()
                self.outlet.create(self.root, 'fs1', 'reading_notes', '論文解説')
        cue = self.cases['cue']
        self.complete(sheet, cue)
        self.assertEqual(self.outlet.cross_check(sheet, cue['sentence']), [])

    def test_short_reply_has_no_formal_report_or_empty_audit(self):
        for prompt in ('Which sample was used?', 'Fix the harness', 'Explain the estimate.',
                       'What is the purpose of a research memo?'):
            with self.subTest(prompt=prompt):
                result = self.event('UserPromptSubmit', prompt=prompt)
                context = result['hookSpecificOutput']['additionalContext']
                self.assertNotIn(self.outlet.PREFIX, context)
                self.assertNotIn(check.FORMAL_REPORT_FORM, context)
                self.assertNotIn('outlet_genre', check.load_state('fs1'))
                self.assertEqual(self.event('Stop', last_assistant_message='The sample contains 30 firms.'), {})
        self.assertFalse((self.root / self.outlet.STORE).exists())

    def test_explicit_formal_report_binds_saved_body_and_not_generic_reply(self):
        report = self.root / 'report.md'
        prompt = 'Write the formal work report to report.md in runtime/REPORT.md format.'
        context = self.event('UserPromptSubmit', prompt=prompt)['hookSpecificOutput']['additionalContext']
        self.assertIn(check.FORMAL_REPORT_FORM, context)
        self.assertIn(self.outlet.PREFIX, context)
        state = check.load_state('fs1')
        report.write_text('## Conclusion\n\nThe cost fell by 3%.\n', encoding='utf-8')
        sheet = self.outlet.list_path(self.root, 'fs1', 'work_report')
        self.complete(sheet, {'category': '確認した事項', 'item': 'Conclusion: 本文参照'})
        delivery = check.outlet_delivery(self.root, 'fs1', state, 'The report is ready.', 'coordinator', None)
        self.assertIn(report, delivery[1][sheet][1])
        self.assertIsNone(check.outlet_accept(delivery, 'fs1', state, 'The report is ready.'))
        compact = self.event('SessionStart', source='compact')['hookSpecificOutput']['additionalContext']
        self.assertNotIn(self.outlet.PREFIX, compact)

    def test_explicit_report_is_checked_in_research_role(self):
        with patch.dict(os.environ, {'ERS_HARNESS_ROLE': 'research'}):
            prompt = 'Could you write a formal work report to report.md?'
            context = self.event('UserPromptSubmit', prompt=prompt)['hookSpecificOutput']['additionalContext']
            self.assertIn(check.FORMAL_REPORT_FORM, context)
            self.assertIn('Research role.', context)
            self.assertFalse(check.load_state('fs1')['question_prompt'])
            report = self.root / 'report.md'
            report.write_text('## Result\n\nThe check passed. run:00000000\n', encoding='utf-8')
            self.complete(self.outlet.list_path(self.root, 'fs1', 'work_report'))
            result = self.event('Stop', last_assistant_message='The report is ready.')
            self.assertEqual(result['decision'], 'block')
            self.assertEqual(json.loads(result['reason'])['code'], 'BRIEF_REPORT_REJECTED')

    def test_assumptions_leave_the_artifact_for_the_list(self):
        self.event('UserPromptSubmit', prompt='Write a research memo.')
        sheet = self.outlet.list_path(self.root, 'fs1', 'memo')
        source = self.root / 'memo.md'
        source.write_text('## Result\n\nThe estimated increase is 2% among eligible firms.\n', encoding='utf-8')
        self.complete(sheet, {'category': '置いた仮定', 'item': 'Result: 本文参照'})
        message = 'See [memo](memo.md).'
        result = self.event('Stop', last_assistant_message=message)
        self.assertEqual(result['code'], 'OUTLET_CAVEAT_IN_BODY', result)
        sheet.write_text(sheet.read_text(encoding='utf-8').replace(
            'Result: 本文参照', 'Result: equal pre-policy trends were assumed'), encoding='utf-8')
        stray = self.root / '要注意点一覧.md'
        stray.write_text('# 要注意点一覧\n', encoding='utf-8')
        self.assertEqual(self.event('Stop', last_assistant_message=message)['code'], 'OUTLET_MISPLACED')
        stray.unlink()
        self.assertEqual(self.event('Stop', last_assistant_message=message), {})
        self.assertNotIn('pre-policy trends', source.read_text(encoding='utf-8'))

    def test_freeform_registered_artifact_still_checked(self):
        self.event('UserPromptSubmit', prompt='Explain the result.')
        source = self.root / 'findings.md'
        source.write_text('## Findings\n\nThe difference is 3 units.\n', encoding='utf-8')
        sheet = self.outlet.create(self.root, 'fs1', 'findings.md', '回答')
        result = self.event('Stop', last_assistant_message='The difference is 3 units.')
        self.assertEqual(result['code'], 'OUTLET_INCOMPLETE')
        self.complete(sheet, {'category': '確認した事項', 'item': 'Findings: 本文参照'})
        self.assertEqual(self.event('Stop', last_assistant_message='The difference is 3 units.'), {})

    def test_outlet_stop_rejects_repetition_and_keeps_for_evaluation(self):
        self.event('UserPromptSubmit', prompt='Write a research memo.')
        sheet = self.outlet.list_path(self.root, 'fs1', 'memo')
        self.complete(sheet, self.cases['supplement'])
        source = self.root / 'memo.md'
        source.write_text(self.cases['supplement']['sentence'], encoding='utf-8')
        message = 'The memo is here. [Open memo](memo.md)'
        rejected = self.event('Stop', last_assistant_message=message)
        self.assertEqual(rejected['code'], 'OUTLET_DUPLICATE', rejected)
        self.assertEqual(rejected['deliverable'], str(source))
        self.assertTrue(sheet.is_file())
        self.assertFalse((self.root / self.outlet.STORE).exists())
        source.write_text(self.cases['unrelated'], encoding='utf-8')
        with patch.dict(os.environ, {'ERS_OUTLET': 'keep'}):
            self.assertEqual(self.event('Stop', last_assistant_message=message), {})
        self.assertTrue(sheet.is_file())
        (sheet.parent / 'other-file').write_text('scratch', encoding='utf-8')
        self.outlet.dispose(self.root, 'fs1')
        self.assertFalse(sheet.parent.exists())
        self.event('UserPromptSubmit', prompt='Write a research memo.')
        self.complete(sheet)
        aside = self.event('Stop', last_assistant_message='In conclusion, the estimate is crucial.')
        self.assertEqual(aside.get('decision'), 'block', aside)
        self.assertTrue(sheet.is_file())


class SessionStateTests(unittest.TestCase):
    def test_missing_state_starts_fresh_and_corrupt_state_is_reported(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'PLUGIN_DATA': folder}):
            self.assertEqual(check.load_state('fresh'), {'start': 0.0, 'blocks': 0})
            path = check.state_path('broken')
            path.write_text('{"start": ', encoding='utf-8')
            with self.assertRaises(check.StateError) as raised:
                check.load_state('broken')
            self.assertIn(str(path), str(raised.exception))
            path.write_text('[1]', encoding='utf-8')
            with self.assertRaises(check.StateError):
                check.load_state('broken')

    def test_save_is_atomic_and_failures_are_reported(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'PLUGIN_DATA': folder}):
            check.save_state('s', {'start': 1.0, 'blocks': 2})
            self.assertEqual(check.load_state('s'), {'start': 1.0, 'blocks': 2})
            self.assertEqual([p.name for p in Path(folder).iterdir()], [check.state_path('s').name])
            with patch.object(check.os, 'replace', side_effect=OSError('disk full')):
                with self.assertRaises(check.StateError):
                    check.save_state('s', {'start': 9.0})
            self.assertEqual(check.load_state('s'), {'start': 1.0, 'blocks': 2})
            self.assertEqual([p.name for p in Path(folder).iterdir()], [check.state_path('s').name])
            with self.assertRaises(check.StateError):
                check.save_state('s', {'bad': object()})
            blocked = Path(folder) / 'blocked'
            blocked.write_text('file', encoding='utf-8')
            with patch.dict(os.environ, {'PLUGIN_DATA': str(blocked)}):
                with self.assertRaises(check.StateError):
                    check.save_state('s', {})


class CodexHookSchemaTests(unittest.TestCase):
    def test_codex_stop_output_keeps_hook_schema_keys(self):
        # Codex showed "Stop Failed" when the block carried code, status and other keys (2026-11-30).
        with tempfile.TemporaryDirectory() as root:
            payload = json.dumps({'hook_event_name': 'Stop', 'session_id': 'schema1', 'cwd': root,
                                  'stop_hook_active': False, 'last_assistant_message': '全部確認した。'})
            outputs = {}
            for client in ('codex', 'claude'):
                env = dict(os.environ, ERS_CLIENT=client, ERS_HARNESS_ROLE='research', PLUGIN_DATA=root)
                done = subprocess.run([sys.executable, str(Path(__file__).resolve().with_name('check.py')), 'Stop'],
                                      input=payload, capture_output=True, text=True, cwd=root, env=env, check=True)
                outputs[client] = json.loads(done.stdout)
            self.assertEqual(outputs['codex']['decision'], 'block')
            self.assertLessEqual(set(outputs['codex']), check.CODEX_HOOK_KEYS)
            self.assertIn('code', outputs['claude'])


if __name__ == '__main__':
    unittest.main()
