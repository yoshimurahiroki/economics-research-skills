"""R6 integration: actual economics manuscript checks, immutable review projection."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'harness'))
spec = importlib.util.spec_from_file_location('revision_check', ROOT / 'hooks/check.py')
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

OLD = 'Treated households in 2024: welfare +2.6 pp.'
NEW = 'All households in 2024: welfare +3.6 pp.'
CONTRACT = {'results': [{'id': 'welfare', 'labels': 'welfare', 'unit': 'pp',
                         'population': 'Treated households', 'period': '2024'}]}
SOURCE = 'Table 2: the treatment effect on welfare is +2.6 pp with standard error 0.4 pp.'
METADATA = {'table': {'version': 'table-2024-v1', 'origin': 'research-record',
                      'role': 'evidence', 'retrieved_at': '2026-11-26',
                      'locator': {'kind': 'line', 'value': 1}}}


class RevisionReviewTests(unittest.TestCase):
    def setUp(self):
        # Use the same hand rules as existing hook tests. Most contract probes
        # exercise the real detector bodies in-process; CLI and deadline probes
        # additionally exercise the production subprocess boundary.
        env = patch.dict(os.environ, {'ERS_SLOP_HAND_ONLY': '1'})
        env.start()
        self.addCleanup(env.stop)
        self.real_execute = check.revision_execute
        runner = patch.object(check, 'revision_execute', side_effect=self.direct_detector)
        runner.start()
        self.addCleanup(runner.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        (self.root / 'work').mkdir()
        (self.root / 'data').mkdir()
        self.write('work/original.md', OLD)
        self.write('work/draft.md', NEW)
        self.write('data/table.md', SOURCE)
        self.request = {'original': 'work/original.md', 'draft': 'work/draft.md',
                        'genre': 'paper', 'profile': 'specialist'}

    @staticmethod
    def direct_detector(name, payload, remaining):
        import time
        started = time.monotonic()
        result = check.revision_detector(name, payload)
        partial = (name == 'evidence' and payload.get('evidence_contract') is None
                   or name.startswith('lint-') and any(r.get('severity') == 'error'
                       for r in result['diagnostics'] + result['lexicon']['diagnostics']))
        return ('partial' if partial else 'executed', result,
                'incomplete-detector-coverage' if partial else None, time.monotonic() - started)

    def write(self, name, value):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(value.encode('utf-8') if isinstance(value, str) else
                      json.dumps(value, ensure_ascii=False).encode('utf-8') if isinstance(value, dict) else value)
        return p

    def cli(self, *args, request=None):
        p = subprocess.run([sys.executable, str(ROOT / 'hooks/check.py'), 'revise-check',
                            '--root', str(self.root), *args],
                           input=json.dumps(request or {}).encode(), capture_output=True)
        return p.returncode, json.loads(p.stdout)

    def run_review(self, **options):
        return check.revise_check(self.root, {**self.request, **options})

    def test_integrated_detectors_called_once_and_registered_contradiction(self):
        with patch.object(check, 'revision_execute', wraps=check.revision_execute) as execute:
            report = self.run_review(contract=CONTRACT, sources={'table': 'data/table.md'},
                                     options={'source_metadata': METADATA})
        self.assertEqual([c.args[0] for c in execute.call_args_list], list(check.REVISION_CHECKS))
        self.assertEqual(report['format'], 'ers-revision-review-v1')
        self.assertEqual(set(report['coverage'].values()), {'executed'})
        self.assertFalse(report['legacy_pass'])
        self.assertFalse(report['machine_pass'])
        self.assertFalse(report['scientific_approval'])
        self.assertEqual(report['next_operation'], 'revise')
        diff = report['checks']['difference']['result']
        from revision_diff import apply_hunks
        self.assertEqual(apply_hunks(OLD, diff['hunks']), NEW)
        self.assertTrue(diff['metrics']['delta'])
        self.assertTrue(report['checks']['meaning']['result']['comparisons'])
        ev = report['checks']['evidence']['result']
        self.assertEqual(ev['source_manifest']['sources'][0]['source_id'], 'table')
        self.assertTrue(ev['findings'])
        idx = report['candidate_index']
        self.assertEqual([r['priority'] for r in idx], sorted(r['priority'] for r in idx))
        self.assertTrue(any(row['classification'] == 'block' and row['hunk_ids'] for row in idx))
        for row in idx:
            self.assertEqual(row['report_id'], report['report_id'])
            self.assertEqual(row['version_sha256'], report['version_sha256'])
            self.assertIn(row['check'], check.REVISION_CHECKS)
        self.assertEqual({r['hunk_id'] for r in report['changes']}, {h['id'] for h in diff['hunks']})
        self.assertEqual(check.revision_review_exit(report), 1)

    def test_rule_counts_same_selection_and_no_automatic_edit(self):
        old = 'It is crucial to report the standard error of the IV estimate.'
        new = 'Report the standard error of the IV estimate.'
        self.write('work/original.md', old)
        self.write('work/draft.md', new)
        report = self.run_review()
        left, right = (report['checks'][k]['result'] for k in ('lint-original', 'lint-draft'))
        self.assertEqual((left['genre'], left['profile']), (right['genre'], right['profile']))
        self.assertEqual(report['rule_counts']['G1-en-ornamentation-forms'], {'before': 1, 'after': 0})
        self.assertEqual((self.root / 'work/original.md').read_text(), old)
        self.assertEqual((self.root / 'work/draft.md').read_text(), new)
        self.assertEqual(report['coverage']['evidence'], 'skipped')
        self.assertEqual(report['adjudication']['meaning_approval'], 'not-established')

    def test_complete_hunks_and_claim_links(self):
        old = 'The IV estimate applies to compliers.\n\n$Y=\\beta X$.\n\nPolicy eligibility begins in 2024.'
        new = 'The IV estimate applies to all firms.\n\n$Y=\\gamma X$.\n\nPolicy eligibility begins in 2025.'
        self.write('work/original.md', old)
        self.write('work/draft.md', new)
        options = {}
        for side, body in [('old', old), ('new', new)]:
            options[side + '_units'] = [{'id':'estimand', 'start':0, 'end':body.index('\n'),
                                         'claim_ids':['LATE']}]
        report = self.run_review(options=options)
        diff = report['checks']['difference']['result']
        from revision_diff import apply_hunks
        self.assertEqual(apply_hunks(old, diff['hunks']), new)
        self.assertEqual(len(report['changes']), len(diff['hunks']))
        self.assertIn('LATE', report['changes'][0]['claim_ids'])
        self.assertTrue(any('LATE' in row['claim_ids']['old'] for row in report['candidate_index']))

    def test_cli_file_request_replay_stale_input_and_unrelated_file(self):
        self.write('work/draft.md', OLD)
        self.write('work/request.json', {**self.request, 'contract': CONTRACT})
        status, report = self.cli('--request', 'work/request.json', '--output', 'work/review.json')
        self.assertEqual(status, 0, report.get('coverage'))
        self.assertTrue(report['machine_pass'])
        self.assertEqual(report['checks']['difference']['result']['status'], 'no_change')
        self.write('work/unrelated.md', 'A different paper uses regression discontinuity.')
        self.assertEqual(check.revision_current(self.root, report), [])
        status, replay = self.cli('--replay', 'work/review.json')
        self.assertEqual(status, 0, replay)
        self.assertEqual(replay['status'], 'matched')
        self.write('work/draft.md', NEW)
        status, replay = self.cli('--replay', 'work/review.json')
        self.assertEqual(status, 2)
        self.assertEqual(replay['status'], 'stale')
        self.assertTrue(any('draft.md' in k for k in replay['differences']))

    def test_lexicon_dependency_and_replay_json_path(self):
        self.write('work/draft.md', OLD)
        report = self.run_review()
        with patch.object(check, 'revise_check', return_value=copy.deepcopy(report)) as replay:
            replay.return_value['checks']['meaning']['result']['comparisons'][0]['moved'] = True
            result = check.revision_replay(self.root, report)
        self.assertEqual(result['status'], 'different')
        self.assertIn('$.checks.meaning.result.comparisons[0].moved', result['differences'])
        self.write('private-config/project-lexicon.json', {'version':'research-v1','entries':[]})
        stale = check.revision_current(self.root, report)
        self.assertEqual(set(stale), {'$.tool_dependencies.lint-original.project-lexicon',
                                      '$.tool_dependencies.lint-draft.project-lexicon'})
        altered = copy.deepcopy(report)
        altered['machine_pass'] = False
        self.assertEqual(check.revision_current(self.root, altered), ['$.report_sha256'])
        altered['report_sha256'] = check.revision_hash({k: v for k, v in altered.items() if k != 'report_sha256'})
        self.assertEqual(check.revision_current(self.root, altered), ['$.machine_pass'])
        altered = copy.deepcopy(report)
        altered['checks']['meaning']['status'] = 'approved'
        altered['coverage']['meaning'] = 'approved'
        altered['report_sha256'] = check.revision_hash({k: v for k, v in altered.items() if k != 'report_sha256'})
        self.assertEqual(check.revision_current(self.root, altered), ['$.checks.meaning'])

    def test_inline_nonretention_and_source_observation_is_partial(self):
        request = {'original': {'body': OLD}, 'draft': {'body': NEW},
                   'sources': {'table': {'body': SOURCE}}, 'preserve': False}
        paths = sorted(p.relative_to(self.root) for p in self.root.rglob('*'))
        status, report = self.cli(request=request)
        self.assertEqual(status, 2)
        self.assertFalse(report['preserved'])
        self.assertIsNone(report['request'])
        self.assertEqual(report['coverage']['evidence'], 'partial')
        self.assertEqual(report['checks']['evidence']['result']['source_count'], 1)
        self.assertFalse(report['machine_pass'])
        self.assertEqual(paths, sorted(p.relative_to(self.root) for p in self.root.rglob('*')))
        with self.assertRaises(ValueError):
            check.revision_save(self.root, 'work/nonretained.json', report)
        self.assertFalse((self.root / 'work/nonretained.json').exists())

    def test_input_admission_and_cli_errors(self):
        hidden = self.write('work/.private.md', 'Private reviewer notes.')
        outside = self.write('private-config/secret.md', 'Private reviewer notes.')
        link = self.root / 'work/link.md'
        link.symlink_to(outside)
        for path in (str(hidden), str(outside), str(link), 'work/../private-config/secret.md',
                     'C:\\private\\paper.md'):
            with self.subTest(path=path), self.assertRaises((OSError, ValueError)):
                self.run_review(original=path)
        for request in ({'draft': 'work/draft.md'},
                        {**self.request, 'timeout': 0},
                        {**self.request, 'original': {'path':'work/original.md','sha256':'0'*64}},
                        {**self.request,'contract':{'fixed':[{'path':str(outside),'sha256':check.sha(outside.read_text())}]}}):
            status, result = self.cli(request=request)
            self.assertEqual(status, 2)
            self.assertEqual(result['status'], 'error')
        status, result = self.cli(request={**self.request, 'original': {'body':'bad\x00text'}})
        self.assertEqual(status, 2)

    def test_total_timeout_preserves_completed_results(self):
        execute = check.revision_execute
        calls = []
        def first_then_timeout(name, payload, remaining):
            calls.append((name, remaining))
            if name == 'lint-original':
                return execute(name, payload, remaining)
            return 'timeout', None, 'total-deadline', remaining
        with patch.object(check, 'revision_execute', side_effect=first_then_timeout):
            report = self.run_review(timeout=45)
        self.assertEqual(report['coverage']['lint-original'], 'executed')
        self.assertEqual(report['coverage']['lint-draft'], 'timeout')
        self.assertFalse(report['machine_pass'])
        self.assertIsNone(next(iter(report['rule_counts'].values()))['after'] if report['rule_counts'] else None)
        self.assertGreater(calls[0][1], calls[1][1])
        expired = self.run_review(timeout=.001)
        # The real process cannot finish within a millisecond.
        state, result, reason, _ = self.real_execute('lint-original', {}, .001)
        self.assertEqual((state, result, reason), ('timeout', None, 'total-deadline'))
        self.assertEqual(expired['execution_status'], 'partial')
        self.assertIn('timeout', expired['coverage'].values())
        self.assertEqual(check.revision_review_exit(expired), 2)

    def test_detector_error_and_dependency_skip_are_distinct(self):
        original = check.revision_execute
        def fail_difference(name, payload, remaining):
            if name == 'difference':
                return 'error', None, 'detector-failed', 0
            return original(name, payload, remaining)
        with patch.object(check, 'revision_execute', side_effect=fail_difference):
            report = self.run_review(sources={'table':'data/table.md'})
        self.assertEqual(report['coverage']['difference'], 'error')
        self.assertEqual(report['coverage']['meaning'], 'skipped')
        self.assertEqual(report['checks']['evidence']['reason'], 'difference-not-executed')
        self.assertEqual(report['execution_status'], 'partial')
        self.assertFalse(report['scientific_approval'])

    def test_attempts_count_distinct_versions_and_limits(self):
        report = self.run_review(max_attempts=1)
        check.revision_save(self.root, 'work/first.json', report)
        same = self.run_review(max_attempts=1, previous='work/first.json')
        self.assertEqual((same['attempt'], same['iterations']), (2, 0))
        self.assertEqual(same['run_id'], report['run_id'])
        self.write('work/draft.md', OLD)
        changed = self.run_review(max_attempts=1, previous='work/first.json')
        self.assertEqual((changed['attempt'], changed['iterations']), (2, 1))
        self.assertTrue(changed['iteration_limit_reached'])
        self.assertEqual(changed['next_operation'], 'author-review')
        self.assertFalse(changed['scientific_approval'])
        expired = self.run_review(deadline='2000-01-01T00:00:00+00:00')
        self.assertTrue(expired['deadline_reached'])
        self.assertEqual(expired['next_operation'], 'author-review')

    def test_w6_provider_and_versioned_author_comment(self):
        from test_writing_review import imported_run, sentence_units
        from test_writing_requirements import Host
        run = imported_run()
        host = Host()
        run.write(host, host.observe)
        run.integrate_manuscript(host, host.observe)
        body = run.state['manuscript']['text']
        self.write('work/original.md', body)
        self.write('work/draft.md', body)
        run.save(self.root / 'work/run.json')
        report = self.run_review(paragraph_state='work/run.json')
        self.assertTrue(report['machine_pass'])
        provider = check.revision_receipt_provider(self.root, report)
        self.assertTrue(provider(run.revision_input_sha256())['passed'])
        self.assertFalse(provider('0'*64)['passed'])
        # A W6 media conversion is reviewed against its own exact output bytes,
        # while the provider remains bound to the adopted integrated manuscript.
        from genre_structures import render_units
        rows, fmt = run._record_rows(public=True)
        tex = render_units(rows, 'latex', source_format=fmt)['text']
        self.write('work/draft.tex', tex)
        media = self.run_review(draft='work/draft.tex', paragraph_state='work/run.json')
        self.assertEqual(media['inputs']['paragraph_output']['format'], 'latex')
        self.assertTrue(check.revision_receipt_provider(self.root, media)(run.revision_input_sha256())['passed'])
        # W19 permits a comment on a versioned external candidate. Use a native
        # lint candidate reference if available; otherwise a real diff candidate.
        self.assertTrue(run.state.get('sentence_annotations'))
        import paragraph
        run = paragraph.ParagraphRun.load(self.root / 'work/run.json', resume=False)
        run.update_metadata({'title':'Local treatment effects in an IV design'})
        # Use the original checkpoint identity for the versioned update.
        run._loaded_path = self.root / 'work/run.json'
        run.save(self.root / 'work/run.json')
        self.assertFalse(provider(run.revision_input_sha256())['passed'])

    def test_w19_kept_native_candidate_and_stale_comment_projection(self):
        from test_writing_review import imported_run, sentence_units
        run = imported_run()
        unit = sentence_units(run, 'p1')[0]
        target = run.review_target('unit', unit['unit_id'])
        # R6's native candidate ID is the identical ref used by W19.
        candidate = {'candidate_id': 'native-lint-id', 'check': 'lint-draft',
                     'rule': 'project-term-late', 'text': 'LATE',
                     'locations': {'old': [], 'new': [{'line': 1}]}}
        record = run.record_comment(target, comment_id='retain-late', reviewer_id='reviewer',
                                    original='The local average treatment effect is the estimand.',
                                    diagnostic_id=candidate['candidate_id'])
        decision = run.review_comment('retain-late', 'reject', actor_id=run.state['author_id'],
                             expected_sha256=record['sha256'], reason='LATE is the defined IV estimand.',
                             authority='author', evidence=[{'unit_id':unit['unit_id'],
                                 'generation':unit['generation'], 'quote':unit['text']}])
        report = {'candidate_index':[candidate, {**candidate, 'check':'lint-original'}]}
        projection = check.revision_adjudication(run, report)
        self.assertEqual(projection['kept_candidates'][0]['decision_sha256'], decision['sha256'])
        self.assertEqual(projection['kept_candidates'][0]['reason'], 'LATE is the defined IV estimand.')
        self.assertEqual(projection['kept_candidates'][0]['evidence'][0]['unit_id'], unit['unit_id'])
        run.review_comment('retain-late', 'reopen', actor_id=run.state['author_id'],
                           expected_sha256=decision['sha256'], reason='Review the population again.',
                           authority='author')
        projection = check.revision_adjudication(run, report)
        self.assertEqual(projection['kept_candidates'], [])
        self.assertEqual(projection['comments'][0]['status'], 'reopened')
        self.assertFalse((self.root / 'private-config/project-lexicon.json').exists())

    def test_registered_r5_snapshot_is_reused_without_new_state(self):
        from datetime import datetime, timezone
        from test_revision_registration import RevisionFixture, ORIGINAL, DRAFT, MATERIAL
        import state
        fixture = RevisionFixture()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        registration = fixture.register(now=datetime.now(timezone.utc), ttl_seconds=600,
                                        draft=ORIGINAL)
        # R5 stores the original snapshot before an in-place draft edit.
        self.assertEqual(registration['status'], 'registered', registration)
        data = json.loads(fixture.store.read_text())
        data['tasks'][fixture.task['task_id']] = fixture.task
        state.save(fixture.store, data)
        original_bytes = (fixture.root / ORIGINAL).read_bytes()
        (fixture.root / ORIGINAL).write_bytes(original_bytes.replace(b'2.6', b'3.6'))
        before = fixture.files()
        request = {'registration': {'task_id':fixture.task['task_id'],
                      'registration_id':registration['registration_id']},
                   'libraries': ['papers'], 'sources': {'table':MATERIAL}}
        report = check.revise_check(fixture.root, request)
        self.assertEqual(report['run_id'], registration['identity']['run_id'])
        self.assertEqual(report['inputs']['original']['snapshot_sha256'], registration['identity']['revision_sha256'])
        self.assertTrue(report['preserved'])
        self.assertEqual(report['registration']['registration_id'], registration['registration_id'])
        self.assertEqual(fixture.files(), before)
        self.assertEqual(check.revision_current(fixture.root, report), [])
        self.assertFalse(report['scientific_approval'])

    def test_old_finish_and_explicit_finish_share_registered_check(self):
        # Use the existing worksheet format and finish state; unrelated finish
        # produces exactly the old receipt, the explicit option links its sidecar.
        import io
        worksheet = self.write('work/topic.md', '# Topic\nStatus: closed\nCurrent step: 7\nNext action: none\n' +
            ''.join('## '+name+'\n'+ ('Decision: adopt A [user]\nSpecification changes: 0\n'
             if name.startswith('6.') else 'Saved calculation MC-TEST-01 [user]\n') for name in check.SECTIONS))
        self.write('work/draft.md', OLD)
        self.write('work/contract.json', CONTRACT)
        worksheet.write_text(worksheet.read_text() + 'Revision evidence: ' +
                             json.dumps({'original':'work/original.md','contract':'work/contract.json'})+'\n')
        env = {'PLUGIN_DATA':str(self.root/'state'), 'ERS_HARNESS_ROLE':'research'}
        with patch.dict(os.environ, env), patch.object(sys, 'stdin', io.StringIO(json.dumps(
                {'session_id':'r6','cwd':str(self.root),'prompt':'Report the estimate.'}))):
            check.main('UserPromptSubmit')
            passed = check.finish(worksheet, OLD, 'r6')
            self.assertNotIn('revision_review', passed)
            with self.assertRaises(check.FinishError) as exc:
                check.finish(worksheet, NEW, 'r6')
            self.assertEqual(exc.exception.result['code'], 'REVISION_MISMATCH')
            explicit = check.finish(worksheet, OLD, 'r6',
                       revision_request={**self.request, 'contract':'work/contract.json'},
                       revision_output='work/review.json')
            self.assertTrue(explicit['revision_review']['machine_pass'])
            self.assertIsNone(check.answer_problem(worksheet))
            self.write('work/draft.md', NEW)
            self.assertEqual(check.answer_problem(worksheet), 'STALE_REVISION_REVIEW')
            with self.assertRaises(check.FinishError) as exc:
                check.finish(worksheet, NEW, 'r6',
                             revision_request={**self.request,'contract':'work/contract.json'})
            self.assertEqual(exc.exception.result['code'], 'REVISION_MISMATCH')


if __name__ == '__main__':
    unittest.main()
