"""R5: task-scoped manuscript registration, receipts and submission checks."""
import base64
import copy
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HARNESS = Path(__file__).resolve().parents[1]
ERS = HARNESS.parent
sys.path.insert(0, str(HARNESS))
import codex_hooks as host
import paragraph as p
import state as s
from test_writing_requirements import create_run
from test_writing_review import imported_run

NOW = datetime(2026, 11, 26, 3, 0, tzinfo=timezone.utc)
OLD = '処置群の推定効果は2.6ポイントです。\r\n標準誤差は0.4ポイントです。\r\n'.encode('utf-8')
NEW = '処置群の推定効果は2.6ポイント、標準誤差は0.4ポイントです。\r\n'.encode('utf-8')
SOURCE = 'The difference-in-differences estimate for treated firms is 2.6 percentage points (SE 0.4).'
REWRITE = {'revision:claims', 'revision:quantities', 'revision:meaning', 'revision:evidence'}
COMPOSE = {'revision:evidence'}
TASK_ID = 'reform-review'
ORIGINAL = 'papers/制度 改正.md'
DRAFT = 'papers/改稿 版.md'
MATERIAL = 'data/adopted-estimates.md'
SUBMISSION = 'journal://revision-2026-11-26'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class RevisionFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='ers-revision-fixture ')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        self.write('.gitignore', '/work/\n/.agents/\n')
        self.write(ORIGINAL, OLD)
        self.write(DRAFT, NEW)
        self.write(MATERIAL, SOURCE)
        self.write('AGENTS.md', 'Check the estimand before editing.\n')
        self.write('data/reading-extract.md', SOURCE)
        self.store = self.root / '.agents/state/team.json'
        self.task = self.make_task()

    def write(self, path, content):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content.encode('utf-8') if isinstance(content, str) else content)
        return file

    def make_task(self, *, task_id=TASK_ID, draft=DRAFT,
                  checks=(), original=ORIGINAL, scope=('papers', 'work/submission'), draft_kind='file'):
        args = ['--root', str(self.root), 'add', task_id, '--owner', 'editor',
                '--operation-kind', 'modify', '--authority', 'Revise the approved economics manuscript.',
                '--next', 'Review the adopted estimate and precision.', '--required-output', json.dumps({'kind': draft_kind, 'role': 'revised-paper', 'target': draft}),
                '--external-target', SUBMISSION, '--read-dependency', MATERIAL, '--input', original]
        for path in scope:
            args.extend(('--scope', path))
        for check in checks:
            args.extend(('--required-check', check))
        with redirect_stdout(io.StringIO()) as stream:
            s.main(args)
        data = json.loads(self.store.read_text(encoding='utf-8'))
        self.assertIn(task_id, data['tasks'], stream.getvalue())
        return data['tasks'][task_id]

    def register(self, **kwargs):
        args = dict(original=ORIGINAL, draft=DRAFT, sources=[MATERIAL],
                    submission_target=SUBMISSION, submission_kind='markdown', now=NOW)
        args.update(kwargs)
        return s.register_revision(self.root, self.task, **args)

    def original_run(self, *, docid='reform-paper', path=ORIGINAL, task_id=TASK_ID, runid='reform-v1'):
        return p.register_document(self.root, path, create_run(run_id=runid),
                                   document_id=docid, task_id=task_id)

    def record(self, registration, *, checks=None, result='passed', at=None, output=DRAFT, now=None, link=True):
        """Exercise the normal task receipt's output/input/context version contract."""
        at = at or NOW + timedelta(seconds=1)
        if output.startswith('message://'):
            self.task['outputs'][output] = {'kind': 'message', 'value': NEW.decode(), 'version': s.content_hash(NEW.decode())}
        else:
            self.task['outputs'][output] = {'kind': 'file', 'version': s.digest(self.root / output)}
        keys = []
        for check in (checks if checks is not None else registration['required_checks']):
            key = f'{check}-{len(self.task["check_receipts"])}'
            self.task['check_receipts'][key] = {
                'operation': check, 'result': result, 'reviewer': 'research-reviewer',
                'at': at.isoformat(), 'sequence': len(self.task['check_receipts']) + 1,
                'output_ids': [output], 'input_ids': None,
                'versions': s.versions(self.task, [output]), 'evidence': {MATERIAL: s.digest(self.root / MATERIAL)},
            }
            keys.append(key)
        if not link:
            return keys
        return s.record_revision_check(self.root, self.task, registration['registration_id'],
                                       receipt_keys=keys, now=now or at)

    def status(self, row=None, **kwargs):
        return s.revision_status(self.root, self.task, registration_id=row['registration_id'] if row else None,
                                 **{'now': NOW + timedelta(seconds=2), **kwargs})

    def files(self):
        return {str(path.relative_to(self.root)): path.read_bytes()
                for path in self.root.rglob('*') if path.is_file() and '.git' not in path.relative_to(self.root).parts}


class RevisionRegistrationTests(RevisionFixture):
    def test_explicit_original_wins_and_role_separation(self):
        result = s.resolve_revision_target(self.root, self.task, original=ORIGINAL,
                                           previous_body='The reform increased employment for all workers.',
                                           draft=DRAFT, sources=[MATERIAL])
        self.assertEqual(result['status'], 'resolved')
        self.assertEqual(result['mode'], 'rewrite')
        self.assertEqual(result['original'], ORIGINAL)
        self.assertEqual(result['draft'], DRAFT)
        registered = self.register()
        self.assertEqual(registered['status'], 'registered')
        self.assertEqual(set(registered['required_checks']), REWRITE)
        self.assertEqual((self.root / ORIGINAL).read_bytes(), OLD)
        self.assertEqual((self.root / DRAFT).read_bytes(), NEW)

    def test_single_candidate_excludes_instructions_and_source_roles(self):
        (self.root / DRAFT).unlink()
        for path in ('papers/AGENTS.md', 'papers/README.md', 'papers/excerpts.md', 'papers/sources.md'):
            self.write(path, SOURCE)
        target = s.resolve_revision_target(self.root, self.task, draft=DRAFT)
        self.assertEqual(target['status'], 'resolved')
        self.assertEqual(target['original'], ORIGINAL)
        with self.assertRaises(ValueError):
            s.resolve_revision_target(self.root, self.task, original=ORIGINAL, sources=[ORIGINAL], draft=DRAFT)
        with self.assertRaises(ValueError):
            s.resolve_revision_target(self.root, self.task, original=ORIGINAL, sources=[MATERIAL], draft=MATERIAL)

    def test_previous_body_and_compose_are_distinct(self):
        previous = s.resolve_revision_target(self.root, self.task, previous_body=OLD.decode('utf-8'),
                                             draft=DRAFT, sources=[MATERIAL])
        self.assertEqual(previous['status'], 'resolved')
        self.assertEqual(previous['mode'], 'rewrite')
        compose = self.register(original=None)
        self.assertEqual(compose['status'], 'registered')
        self.assertEqual(compose['mode'], 'compose')
        self.assertEqual(set(compose['required_checks']), COMPOSE)
        self.assertIsNone(s.resolve_revision_target(self.root, self.task, sources=[MATERIAL],
                                                    draft=DRAFT)['original'])

    def test_existing_document_id_and_snapshot_are_reused(self):
        entry = self.original_run()
        registered = self.register(document_id=entry['document_id'])
        self.assertEqual(registered['status'], 'registered')
        saved = p.open_document(self.root, entry['document_id'])
        snapshot = saved.manuscript_snapshot(entry['revision'])
        self.assertEqual(base64.b64decode(snapshot['value']['original_bytes']), OLD)
        self.assertEqual(len(p.list_documents(self.root)), 1)
        self.assertEqual(saved.document_identity(entry['revision'])['document_id'], entry['document_id'])
        self.assertEqual(saved.document_identity(entry['revision'])['run_id'], entry['run_id'])

    def test_multiple_document_candidates_report_ambiguity(self):
        entry = self.original_run()
        twin = 'papers/same-body.md'
        self.write(twin, OLD)
        another = self.original_run(docid='reform-paper-2', path=twin, runid='reform-v2')
        self.assertEqual(entry['manuscript_sha256'], another['manuscript_sha256'])
        result = s.resolve_revision_target(self.root, self.task, draft=DRAFT)
        self.assertEqual(result['status'], 'ambiguous')
        self.assertGreaterEqual(len(result['candidates']), 2)
        chosen = s.resolve_revision_target(self.root, self.task, draft=DRAFT, document_id=entry['document_id'])
        self.assertEqual(chosen['status'], 'resolved')
        self.assertEqual(chosen['document_id'], entry['document_id'])

    def test_root_and_task_cannot_be_confused_with_same_manuscript(self):
        self.original_run(task_id='unrelated-policy-task')
        result = s.resolve_revision_target(self.root, self.task, draft=DRAFT)
        self.assertNotEqual(result['status'], 'resolved')
        self.assertNotEqual(s.revision_status(self.root, self.task)['status'], 'passed')
        with tempfile.TemporaryDirectory() as separate:
            other = Path(separate)
            (other / 'papers').mkdir()
            (other / ORIGINAL).write_bytes(OLD)
            self.assertNotEqual(s.revision_status(other, self.task)['status'], 'passed')

    def test_unadopted_material_cannot_be_reclassified_as_a_source(self):
        missing = self.register(sources=['data/reading-extract.md'])
        self.assertEqual(missing['status'], 'missing')
        self.assertEqual(missing.get('reason'), 'source-not-current-adopted-input')
        self.assertEqual(self.status()['status'], 'no-op')

    def test_registration_and_explicit_end_no_longer_checks(self):
        registered = self.register()
        self.assertEqual(self.status(registered)['status'], 'unchecked')
        ended = s.end_revision(self.task, registration_id=registered['registration_id'])
        self.assertEqual(ended['status'], 'ended')
        self.assertEqual(self.status()['status'], 'no-op')
        self.assertIn(registered['registration_id'], self.task['revision_registrations'])
        self.assertEqual((self.root / ORIGINAL).read_bytes(), OLD)

    def test_no_preserve_does_not_persist_private_text_or_registry(self):
        before = self.files()
        task_before = copy.deepcopy(self.task)
        report = self.register(preserve=False)
        self.assertEqual(report['status'], 'not_recorded')
        self.assertFalse(report['verifiable'])
        self.assertEqual(report['diagnostics']['checks'], 'diagnostic-only')
        self.assertEqual(self.files(), before)
        self.assertEqual(self.task, task_before)
        self.assertEqual(self.status()['status'], 'no-op')

    def test_transient_stdin_original_draft_and_material_never_persist(self):
        task_before = copy.deepcopy(self.task)
        before = self.files()
        proposed = '処置群の推定効果は3.1ポイントです。'
        request = {'action': 'start', 'preserve': False, 'draft': DRAFT,
                   'previous_body': OLD.decode(), 'draft_body': proposed,
                   'source_bodies': [SOURCE]}
        report = host.revision_event('Revision', self.root, self.task, {'revision': request}, now=NOW)
        self.assertEqual(report['status'], 'not_recorded')
        self.assertEqual(report['mode'], 'rewrite')
        self.assertEqual(report['diagnostics']['draft_hashes']['bytes_sha256'], sha(proposed.encode()))
        self.assertGreater(report['diagnostics']['candidate_count'], 0)
        request.pop('previous_body')
        report = host.revision_event('Revision', self.root, self.task, {'revision': request}, now=NOW)
        self.assertEqual(report['mode'], 'compose')
        self.assertEqual(report['diagnostics']['source_count'], 1)
        self.assertFalse(report['verifiable'])
        self.assertEqual(report['diagnostics']['quantity_without_source_match_count'], 1)
        self.assertNotIn(proposed, json.dumps(report, ensure_ascii=False))
        self.assertEqual(self.task, task_before)
        self.assertEqual(self.files(), before)
        self.assertEqual(self.status()['status'], 'no-op')
        report = host.revision_event('Revision', self.root, self.task,
                                     {'revision': {**request, 'preserve': True}}, now=NOW)
        self.assertEqual(report['status'], 'error')
        self.assertEqual(self.files(), before)
        # The real UTF-8 JSON stdin entry also returns observations without
        # creating a session record or modifying the existing task store.
        command = [sys.executable, str(ERS / 'hooks/check.py'), 'revision',
                   '--root', str(self.root), '--session', 'transient']
        env = {**os.environ, 'PLUGIN_DATA': str(self.root / 'plugin data')}
        run = subprocess.run(command, cwd=self.root, env=env, capture_output=True,
                             input=json.dumps({**request, 'task_id': TASK_ID}, ensure_ascii=False).encode('utf-8'))
        self.assertEqual(run.returncode, 0, run.stderr.decode('utf-8', errors='replace'))
        result = json.loads(run.stdout.decode('utf-8'))
        self.assertEqual(result['status'], 'not_recorded')
        self.assertEqual(result['diagnostics']['draft_hashes']['bytes_sha256'], sha(proposed.encode()))
        self.assertEqual(self.files(), before)

    def test_unwritable_private_store_does_not_fallback(self):
        # This is reproducible even when the test runner has superuser privileges.
        self.write('work', 'The private directory cannot be opened as a directory.')
        before = self.files()
        result = self.register()
        self.assertEqual(result['status'], 'not_writable')
        self.assertEqual(self.files(), before)
        self.assertEqual(self.status()['status'], 'no-op')
        self.assertNotIn(OLD.decode(), json.dumps(result, ensure_ascii=False))

    def test_unapproved_draft_and_private_paths_are_rejected(self):
        self.write('other-project/paper.md', OLD)
        for draft in ('../outside.md', 'other-project/paper.md', 'work/writing/index.json'):
            with self.subTest(draft=draft):
                try:
                    result = self.register(draft=draft)
                except (OSError, ValueError):
                    continue
                self.assertNotEqual(result['status'], 'registered')
        self.assertEqual(self.status()['status'], 'no-op')

    def test_invalid_utf8_never_registers(self):
        self.write(ORIGINAL, b'\xff\xfe\x00')
        try:
            report = self.register()
        except (UnicodeError, ValueError):
            pass
        else:
            self.assertNotEqual(report['status'], 'registered')
        self.assertEqual(self.status()['status'], 'no-op')


class RevisionReceiptTests(RevisionFixture):
    def test_current_receipts_and_changed_draft(self):
        registered = self.register(max_runs=3)
        initial = self.status(registered)
        self.assertEqual(initial['status'], 'unchecked')
        self.assertEqual(set(initial['missing']), REWRITE)
        self.record(registered)
        current = self.status(registered)
        self.assertEqual(current['status'], 'passed')
        self.assertFalse(current['missing'])
        self.assertFalse(current['stale'])
        self.write(DRAFT, 'The reform increased employment for all firms by 2.6%.')
        changed = self.status(registered)
        self.assertEqual(changed['status'], 'stale')
        self.assertTrue(changed['resume'])
        self.record(registered, at=NOW + timedelta(seconds=3))
        self.assertEqual(self.status(registered, now=NOW + timedelta(seconds=4))['status'], 'passed')

    def test_receipts_are_scoped_and_old_receipts_cannot_be_reused(self):
        registered = self.register()
        self.record(registered, checks=['revision:evidence'], at=NOW - timedelta(minutes=5), now=NOW)
        self.assertNotEqual(self.status(registered)['status'], 'passed')
        self.record(registered, checks=['revision:claims'])
        result = self.status(registered)
        self.assertIn('revision:quantities', result['missing'])
        self.assertNotEqual(result['status'], 'passed')
        another = 'papers/another-draft.md'
        self.write(another, NEW)
        try:
            self.record(registered, checks=['revision:quantities'], output=another)
        except (ValueError, KeyError):
            pass
        self.assertNotEqual(self.status(registered)['status'], 'passed')

    def test_future_receipt_cannot_be_registered_in_the_past(self):
        registered = self.register()
        future = self.record(registered, at=NOW + timedelta(seconds=15),
                             now=NOW + timedelta(seconds=1))
        self.assertNotEqual(future['status'], 'passed')
        self.assertIn('revision:evidence', self.status(registered)['missing'])
        self.assertNotEqual(self.status(registered, now=NOW + timedelta(seconds=16))['status'], 'passed')

    def test_original_and_adopted_source_updates_invalidate_checks(self):
        for path, changed in ((ORIGINAL, b'Original series changed.'), (MATERIAL, 'The standard error was 0.6.')):
            with self.subTest(path=path):
                original = (self.root / path).read_bytes()
                registered = self.register()
                self.record(registered)
                self.assertEqual(self.status(registered)['status'], 'passed')
                self.write(path, changed)
                stale = self.status(registered)
                self.assertEqual(stale['status'], 'stale')
                self.assertTrue(stale['resume'])
                self.write(path, original)
                s.end_revision(self.task, registered['registration_id'])

    def test_in_place_edit_retains_immutable_original(self):
        self.task = self.make_task(task_id='in-place', draft=ORIGINAL)
        registered = self.register(draft=ORIGINAL, run=create_run(run_id='rewrite-in-place'))
        self.write(ORIGINAL, NEW)
        self.record(registered, output=ORIGINAL)
        self.assertEqual(self.status(registered)['status'], 'passed')
        docs = p.list_documents(self.root)
        self.assertEqual(len(docs), 1)
        run = p.open_document(self.root, docs[0]['document_id'])
        self.assertEqual(base64.b64decode(run.manuscript_snapshot(1)['value']['original_bytes']), OLD)

    def test_failed_latest_receipt_is_not_overridden_by_older_success(self):
        registered = self.register()
        self.record(registered)
        self.record(registered, checks=['revision:meaning'], result='failed',
                    at=NOW + timedelta(seconds=2))
        current = self.status(registered, now=NOW + timedelta(seconds=3))
        self.assertEqual(current['status'], 'failed')
        self.assertIn('revision:meaning', current['failed'])

    def test_new_unlinked_negative_receipt_cannot_leave_old_pass_current(self):
        registered = self.register()
        self.record(registered)
        self.assertEqual(self.status(registered)['status'], 'passed')
        new_keys = self.record(registered, checks=['revision:evidence'], result='failed',
                               at=NOW + timedelta(seconds=2), link=False)
        result = self.status(registered, now=NOW + timedelta(seconds=3))
        self.assertEqual(result['status'], 'stale')
        key = next(key for key, row in self.task['check_receipts'].items()
                   if row['operation'] == 'revision:evidence' and row['result'] == 'passed')
        reused = s.record_revision_check(self.root, self.task, registered['registration_id'],
                                         receipt_keys=[key], now=NOW + timedelta(seconds=3))
        self.assertNotEqual(reused['status'], 'passed')
        self.assertEqual(s.record_revision_check(self.root, self.task, registered['registration_id'],
                                                receipt_keys=new_keys, now=NOW + timedelta(seconds=4))['status'], 'exhausted')

    def test_attempt_budget_and_deadline_do_not_imply_success(self):
        registered = self.register(max_runs=1, max_stops=1, ttl_seconds=10)
        self.record(registered, checks=['revision:evidence'], result='failed')
        report = self.status(registered, stop=True)
        self.assertNotEqual(report['status'], 'passed')
        exhausted = self.status(registered, stop=True, now=NOW + timedelta(seconds=3))
        self.assertEqual(exhausted['status'], 'exhausted')
        self.assertTrue(exhausted['resume'])
        expired = self.status(registered, now=NOW + timedelta(seconds=11))
        self.assertNotEqual(expired['status'], 'passed')
        self.assertIn(expired['status'], ('expired', 'exhausted'))

    def test_ambiguous_active_registrations_and_explicit_selection(self):
        first = self.register()
        twin = 'papers/previous-round.md'
        twin_draft = 'papers/second-round.md'
        self.write(twin, OLD)
        self.write(twin_draft, NEW)
        second = self.register(original=twin, draft=twin_draft, run=create_run(run_id='second'),
                               now=NOW + timedelta(seconds=1))
        self.assertNotEqual(first['registration_id'], second['registration_id'])
        self.assertEqual(self.status()['status'], 'ambiguous')
        self.assertEqual(self.status(first)['registration_id'], first['registration_id'])
        self.assertEqual(self.status(second)['registration_id'], second['registration_id'])
        self.assertEqual(self.status(draft_sha256=sha(NEW))['status'], 'ambiguous')
        self.assertEqual(self.status(draft_sha256=sha(NEW), since=NOW + timedelta(seconds=1))['registration_id'],
                         second['registration_id'])
        self.assertEqual(self.status(run_id='second', original=twin)['registration_id'], second['registration_id'])
        self.assertEqual(self.status(run_id='second', original=ORIGINAL)['status'], 'no-op')
        self.assertEqual(self.status(document_id=first['document_id'])['registration_id'], first['registration_id'])


class FrozenSubmissionTests(RevisionFixture):
    def freeze(self, row, **kwargs):
        target = 'work/submission/査読返答.md'
        return s.freeze_revision(self.root, self.task, row['registration_id'],
                                 **{'submission_kind': 'markdown', 'destination': target,
                                    'now': NOW + timedelta(seconds=2), **kwargs})

    def compare(self, row, body, **kwargs):
        return s.compare_revision_payload(self.root, self.task,
                                          **{'registration_id': row['registration_id'],
                                             'submission_target': SUBMISSION, 'payload': body,
                                             'now': NOW + timedelta(seconds=2), **kwargs})

    def test_freeze_exact_bytes_manifest_and_submission_no_authority_change(self):
        row = self.register()
        self.record(row)
        authority = copy.deepcopy(self.task['external_targets'])
        result = self.freeze(row)
        self.assertEqual(result['status'], 'frozen', result)
        output = self.root / 'work/submission/査読返答.md'
        self.assertEqual(output.read_bytes(), NEW)
        if os.name != 'nt':
            self.assertFalse(output.stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
        self.assertEqual(self.task['external_targets'], authority)
        self.assertEqual(self.compare(row, NEW)['status'], 'matched')
        self.assertEqual(self.compare(row, NEW.replace(b'\r\n', b'\n'))['status'], 'mismatch')
        self.assertEqual(self.compare(row, 'A new unverified estimate.')['status'], 'mismatch')
        self.assertEqual(self.compare(row, NEW, submission_target='journal://unrelated')['status'], 'no-op')
        manifest = self.root / result['manifest_path']
        manifest_data = json.loads(manifest.read_text(encoding='utf-8'))
        self.assertIn(sha(NEW), json.dumps(manifest_data))
        self.assertIn('markdown', json.dumps(manifest_data))
        self.assertTrue(all(check in json.dumps(manifest_data) for check in REWRITE))
        self.assertNotIn(NEW.decode(), json.dumps(manifest_data, ensure_ascii=False))
        if os.name != 'nt':
            self.assertFalse(manifest.stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))

    def test_bound_writing_version_preserves_existing_receipt_contract(self):
        original = self.original_run()
        reference = p.document_catalog_reference(self.root, original['document_id'])
        s.bind_paragraph_state(self.root, self.task, reference['path'])
        registered = self.register(document_id=original['document_id'])
        self.record(registered)
        self.assertEqual(self.status(registered)['status'], 'passed')
        old_bytes = (self.root / reference['path']).read_bytes()
        premature = self.freeze(registered)
        self.assertEqual(premature['status'], 'stale')
        self.assertEqual((self.root / reference['path']).read_bytes(), old_bytes)
        run = p.open_document(self.root, original['document_id'])
        advanced = p.register_document(self.root, DRAFT, run, task_id=TASK_ID,
                                       document_id=original['document_id'], expected=original,
                                       summary='Adopt the revised DiD estimate wording',
                                       reason='Maintain the estimand and sampling precision.')
        self.assertEqual(advanced['revision'], 2)
        s.bind_paragraph_state(self.root, self.task, reference['path'])
        self.record(registered, at=NOW + timedelta(seconds=2))
        before = (self.root / reference['path']).read_bytes()
        self.assertEqual(self.freeze(registered)['status'], 'frozen')
        self.assertEqual((self.root / reference['path']).read_bytes(), before)
        self.assertEqual(self.compare(registered, NEW)['status'], 'matched')

    def test_previous_body_registration_and_message_draft_are_versioned(self):
        self.task = self.make_task(task_id='message-review', draft='message://final', draft_kind='message')
        row = self.register(original=None, previous_body=OLD.decode(), draft='message://final')
        self.assertEqual(row['status'], 'registered', row)
        stored = self.task['revision_registrations'][row['registration_id']]
        original_run = p.ParagraphRun.load(self.root / stored['paragraph_state'], resume=False)
        self.assertEqual(base64.b64decode(original_run.manuscript_snapshot(1)['value']['original_bytes']), OLD)
        self.record(row, output='message://final')
        self.assertEqual(self.status(row)['status'], 'passed')
        frozen = self.freeze(row)
        self.assertEqual(frozen['status'], 'frozen', frozen)
        self.assertEqual((self.root / frozen['path']).read_bytes(), NEW)
        self.assertEqual(self.compare(row, NEW)['status'], 'matched')

    def test_w6_output_report_reproduces_checked_manuscript_version(self):
        run = imported_run()
        report = run.export_record('markdown')
        self.write(DRAFT, report['text'])
        row = self.register(run=run)
        self.record(row)
        forged = dict(report['report'], output_sha256='0' * 64)
        self.assertNotEqual(self.freeze(row, output_report=forged)['status'], 'frozen')
        frozen = self.freeze(row, output_report=report['report'])
        self.assertEqual(frozen['status'], 'frozen', frozen)
        manifest = json.loads((self.root / frozen['manifest_path']).read_text(encoding='utf-8'))
        self.assertEqual(manifest['writing_output']['output_sha256'], sha(report['text'].encode()))
        self.assertEqual(manifest['document_id'], row['document_id'])
        self.assertFalse(manifest['scientific_approval'])
        self.assertFalse(manifest['submission_authorized'])
        self.assertEqual((self.root / frozen['path']).read_bytes(), report['text'].encode())

    def test_freeze_rejects_unchecked_and_stale_draft(self):
        row = self.register()
        for prepare in (lambda: None, lambda: (self.record(row), self.write(DRAFT, 'Updated estimate is 3.1.'))):
            with self.subTest(prepare=prepare):
                prepare()
                try:
                    report = self.freeze(row)
                except (ValueError, OSError):
                    pass
                else:
                    self.assertNotEqual(report['status'], 'frozen')
                self.assertFalse((self.root / 'work/submission/査読返答.md').exists())
        self.assertNotEqual(self.compare(row, NEW)['status'], 'matched')

    def test_frozen_original_draft_edit_and_tampering_do_not_match(self):
        row = self.register()
        self.record(row)
        self.assertEqual(self.freeze(row)['status'], 'frozen')
        self.write(DRAFT, NEW + b'New policy interpretation.')
        self.assertNotEqual(self.compare(row, NEW)['status'], 'matched')
        self.write(DRAFT, NEW)
        output = self.root / 'work/submission/査読返答.md'
        output.chmod(stat.S_IRUSR | stat.S_IWUSR)
        output.write_bytes(NEW + b'An unverified extension.')
        self.assertNotEqual(self.compare(row, NEW)['status'], 'matched')


class RevisionHostTests(RevisionFixture):
    def event(self, event, **payload):
        return host.revision_event(event, self.root, self.task, payload, now=NOW)

    def test_nonregistered_and_ordinary_prompt_are_no_op(self):
        initial = self.files()
        original = copy.deepcopy(self.task)
        for event, payload in (
                ('UserPromptSubmit', {'prompt': 'Summarize the revision of the tax statute.'}),
                ('Stop', {'last_assistant_message': 'The estimates are saved.'}),
                ('PreToolUse', {'tool_name': 'github', 'tool_input': {'body': NEW.decode()}}),
                ('UserPromptSubmit', {'prompt': 'Explain the econ-writing revise operation.'})):
            with self.subTest(event=event, payload=payload):
                self.assertEqual(self.event(event, **payload), {})
        self.assertEqual(self.files(), initial)
        self.assertEqual(self.task, original)

    def test_explicit_operation_prompt_and_stop_end(self):
        self.original_run()
        result = self.event('UserPromptSubmit', prompt=f'econ-writing revise "{ORIGINAL}"')
        self.assertEqual(result['status'], 'registered')
        stop = self.event('Stop')
        self.assertEqual(stop['status'], 'unchecked')
        self.assertTrue(stop['resume'])
        self.assertEqual(self.event('UserPromptSubmit', revision={'action': 'end',
                                                                 'registration_id': result['registration_id']})['status'], 'ended')
        self.assertEqual(self.event('Stop'), {})

    def test_structured_registration_and_payload_target_scope(self):
        report = self.event('UserPromptSubmit', revision={'action': 'start', 'task_id': TASK_ID,
                            'original': ORIGINAL, 'draft': DRAFT, 'sources': [MATERIAL],
                            'submission_target': SUBMISSION, 'submission_kind': 'markdown'})
        self.assertEqual(report['status'], 'registered')
        self.record(report, at=NOW)
        frozen = self.event('Revision', revision={'action': 'freeze', 'registration_id': report['registration_id'],
                                                  'submission_kind': 'markdown', 'destination': 'work/submission/final.md'})
        self.assertEqual(frozen['status'], 'frozen', frozen)
        unrelated = self.event('PreToolUse', revision={'action':'submit', 'submission_target':'journal://another',
                                                      'payload': NEW.decode()}, tool_input={'body': NEW.decode()})
        self.assertIn(unrelated, ({}, {'status':'no-op'}))
        matched = self.event('PreToolUse', revision={'action':'submit','submission_target': SUBMISSION,
                                                     'payload':NEW.decode()}, tool_input={'body': NEW.decode()})
        self.assertEqual(matched['status'], 'matched')
        mismatch = self.event('PreToolUse', revision={'action':'submit','submission_target': SUBMISSION,
                                                     'payload':NEW.decode()}, tool_input={'body': 'An unapproved causal conclusion.'})
        self.assertEqual(mismatch['status'], 'mismatch')
        unknown = self.event('PreToolUse', revision={'action': 'submit', 'submission_target': SUBMISSION,
                                                    'payload': NEW.decode()}, tool_input={'other': 'not body'})
        self.assertEqual(unknown['status'], 'unverified')
        # The proposed command is inspected, never executed.
        gh = self.event('PreToolUse', revision={'action': 'submit', 'submission_target': SUBMISSION},
                        tool_input={'command': "gh pr create --body-file 'work/submission/final.md'"})
        self.assertEqual(gh['status'], 'matched')
        compound = self.event('PreToolUse', revision={'action': 'submit', 'submission_target': SUBMISSION},
                              tool_input={'command': "gh pr create --body-file 'work/submission/final.md'; gh pr list"})
        self.assertEqual(compound['status'], 'unverified')

    def test_previous_body_and_compose_from_host(self):
        previous = self.event('UserPromptSubmit', revision={'action': 'start', 'task_id': TASK_ID, 'draft': DRAFT,
                                                            'preserve': False}, previous_body=OLD.decode())
        self.assertEqual(previous['status'], 'not_recorded')
        self.assertEqual(previous['mode'], 'rewrite')
        compose = self.event('UserPromptSubmit', revision={'action': 'start', 'task_id': TASK_ID, 'draft': DRAFT,
                                                           'preserve': False, 'sources': [MATERIAL]},
                             previous_body=OLD.decode())
        self.assertEqual(compose['status'], 'not_recorded')
        self.assertEqual(compose['mode'], 'compose')
        self.assertEqual(self.event('Stop'), {})

    def test_legacy_hook_responses_are_advisory_and_do_not_grant_submission(self):
        spec = importlib.util.spec_from_file_location('revision_check_hook', ERS / 'hooks/check.py')
        check = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(check)
        session = {'active_task': 'host-legacy-task', 'project': str(self.root)}
        request = {'revision': {'action': 'start', 'task_id': TASK_ID, 'original': ORIGINAL, 'draft': DRAFT,
                                'sources': [MATERIAL]}}
        result = check.revision_hook('UserPromptSubmit', self.root, session, request)
        self.assertEqual(result['status'], 'registered')
        self.assertEqual(session['revision_task_id'], TASK_ID)
        stored = json.loads(self.store.read_text(encoding='utf-8'))['tasks'][TASK_ID]
        self.assertIn(result['registration_id'], stored['revision_registrations'])
        stop = check.revision_hook('Stop', self.root, session, {})
        self.assertEqual(stop['status'], 'unchecked')
        advisory = check.revision_response('Stop', {}, stop)
        self.assertNotEqual(advisory.get('decision'), 'block')
        self.assertEqual(advisory['revision'], stop)
        prior = {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                        'permissionDecisionReason': 'No submission authority'}}
        unchanged = check.revision_response('PreToolUse', copy.deepcopy(prior), {'status': 'matched'})
        self.assertEqual(unchanged['hookSpecificOutput'], prior['hookSpecificOutput'])
        denied = check.revision_response('PreToolUse', {}, {'status': 'mismatch'})
        self.assertEqual(denied['hookSpecificOutput']['permissionDecision'], 'deny')
        self.assertEqual(check.revision_hook('UserPromptSubmit', self.root, session,
                                            {'revision': {'action': 'end', 'registration_id': result['registration_id']}})['status'],
                         'ended')
        self.assertEqual(check.revision_hook('Stop', self.root, session, {}), {})
        unrelated = {'active_task': 'other-host-task', 'project': str(self.root)}
        self.assertEqual(check.revision_hook('Stop', self.root, unrelated, {}), {})

    def test_native_prompt_registration_metadata_and_cli_lifecycle(self):
        spec = importlib.util.spec_from_file_location('revision_prompt_hook', ERS / 'hooks/check.py')
        check = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(check)
        metadata = {'task_id': TASK_ID, 'draft': DRAFT, 'sources': [MATERIAL]}
        prompt = f'econ-writing revise "{ORIGINAL}"\nrevision: ' + json.dumps(metadata, ensure_ascii=False)
        parsed = check.revision_prompt_payload({'prompt': prompt})
        self.assertEqual(parsed['revision']['action'], 'start')
        self.assertEqual(parsed['revision']['original'], ORIGINAL)
        for key, value in metadata.items():
            self.assertEqual(parsed['revision'][key], value)
        ordinary = {'prompt': 'Discuss IV precision.\nrevision: ' + json.dumps(metadata)}
        self.assertEqual(check.revision_prompt_payload(ordinary), ordinary)

        env = {**os.environ, 'PLUGIN_DATA': str(self.root / 'plugin data'), 'PYTHONIOENCODING': 'utf-8'}
        def command(request):
            process = subprocess.run([sys.executable, str(ERS / 'hooks/check.py'), 'revision',
                                      '--root', str(self.root), '--session', 'japanese-review'],
                                     input=json.dumps(request, ensure_ascii=False).encode('utf-8'),
                                     cwd=self.root, env=env, capture_output=True)
            self.assertEqual(process.returncode, 0, process.stderr.decode('utf-8', errors='replace'))
            return json.loads(process.stdout.decode('utf-8'))
        registered = command(parsed['revision'])
        self.assertEqual(registered['status'], 'registered', registered)
        self.assertEqual(command({'action': 'status'})['status'], 'unchecked')
        self.assertEqual(command({'action': 'end'})['status'], 'ended')
        self.assertEqual(command({'action': 'status'})['status'], 'no-op')

    def test_hook_error_is_redacted(self):
        confidential = 'Confidential unpublished estimate of firm entry: 0.004.'
        with patch.object(host, 'sibling', side_effect=OSError(confidential)):
            report = self.event('UserPromptSubmit', revision={'action':'start','task_id':TASK_ID,
                                                               'original':ORIGINAL,'draft':DRAFT})
        self.assertIn(report.get('status'), ('error', 'skip'))
        self.assertNotIn(confidential, json.dumps(report, ensure_ascii=False))
        self.assertNotIn(NEW.decode(), json.dumps(report, ensure_ascii=False))

    def test_existing_python_entry_preserves_utf8_payload(self):
        """Use the configured Python 3 hook forms; Windows launcher is tested when installed."""
        config = json.loads((ERS / 'hooks/hooks.json').read_text(encoding='utf-8'))
        entry = config['hooks']['PreToolUse'][0]['hooks'][0]
        self.assertTrue(entry['command'].startswith('python3 '))
        self.assertTrue(entry['commandWindows'].startswith('py -3 '))
        env = {**os.environ, 'PLUGIN_ROOT': str(ERS), 'PLUGIN_DATA': str(self.root / 'plugin data'),
               'ERS_HARNESS_ROLE': 'coordinator', 'PYTHONIOENCODING': 'utf-8'}
        calls = [[sys.executable, str(ERS / 'hooks/check.py'), 'PreToolUse']]
        # Execute the same runpy entry on platforms without the Windows launcher.
        windows_code = entry['commandWindows'].split(' -c ', 1)[1].strip('"')
        launcher = shutil.which('py')
        calls.append(([launcher, '-3'] if launcher else [sys.executable]) + ['-c', windows_code])
        payload = {'cwd': str(self.root), 'session_id': 'fixture', 'tool_name': 'Read',
                   'tool_input': {'path': ORIGINAL, 'comment': NEW.decode()}}
        for argv in calls:
            with self.subTest(argv=argv[:2]):
                proc = subprocess.run(argv, input=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
                                      cwd=self.root, env=env, capture_output=True)
                self.assertEqual(proc.returncode, 0, proc.stderr.decode('utf-8', errors='replace'))
                self.assertEqual(json.loads(proc.stdout.decode('utf-8')), {})


if __name__ == '__main__':
    unittest.main()
