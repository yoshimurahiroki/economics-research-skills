"""W7: compatible writing records and verified, selective coauthor bundles."""
import copy
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import jsonschema
from referencing import Registry, Resource

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import paragraph as p
import reproduction as r
import sentence_annotation as s
from test_writing_output import fixture_input, find_unit, change_unit
from test_writing_review import annotate_run


ROOT = Path(p.__file__).resolve().parents[1]
WORKFLOW = ROOT / 'skills/econ-writing/references/paper-workflow.md'


def documented_example(name):
    pattern = r'<!-- W7-EXAMPLE: ' + re.escape(name) + r' -->\s*```json\n(.*?)\n```'
    matches = re.findall(pattern, WORKFLOW.read_text(encoding='utf-8'), re.S)
    if len(matches) != 1:
        raise AssertionError('Expected one documented JSON example: ' + name)
    return json.loads(matches[0])


def schema_validator(name):
    schema = json.loads(Path(p.__file__).with_suffix('.schema.json').read_text(encoding='utf-8'))
    jsonschema.Draft202012Validator.check_schema(schema)
    argument = json.loads(Path(p.__file__).with_name('argument.schema.json').read_text(encoding='utf-8'))
    registry = Registry().with_resource(argument['$id'], Resource.from_contents(argument))
    return jsonschema.Draft202012Validator({**schema, '$ref': '#/$defs/' + name}, registry=registry)


class WritingRecordCompatibilityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.sender = self.project('sender')
        self.receiver = self.project('receiver')
        self.package = self.directory / 'shared'
        self.config = documented_example('bundle-config')

    def project(self, name):
        root = self.directory / name
        # Isolated fixture only: replicate W1's ignored-work registration rule.
        subprocess.run(['git', 'init', '-q', str(root)], check=True)
        (root / '.gitignore').write_text('/work/\n', encoding='utf-8')
        (root / 'work').mkdir()
        return root

    def cli(self, script, *args, code=0, cwd=None):
        proc = subprocess.run([sys.executable, str(ROOT / 'harness' / script), *map(str, args)],
                              cwd=cwd or self.sender, text=True, capture_output=True)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        return proc

    def register(self, *, with_refs=False, private_source=False, comment=False, root=None):
        root = root or self.sender
        data = fixture_input()
        if private_source:
            data['sources']['s2']['visibility'] = 'private'
        run = p.ParagraphRun.create(**data)
        if with_refs:
            for prefix, claim, source in (('The IV estimate is', 'n1', 's1'),
                                           ('The clustered standard error', 'n2', 's2')):
                row = find_unit(run, prefix)
                change_unit(run, row, {'claim_ids': [claim], 'source_refs': [source]})
        if comment:
            row = find_unit(run, 'The IV estimate is')
            run.record_comment(run.review_target('unit', row['unit_id']), comment_id='private-referee',
                               reviewer_id='referee', original='PRIVATE REFEREE: inspect the unpublished sample.',
                               diagnostic_id='sample-restriction')
        revision = len(run.state['sentence_annotations']['history'])
        rows, fmt = run._record_rows(revision, public=False)
        raw = p._genre_io().render_units(rows, fmt, source_format=fmt)['text'].encode()
        (root / 'work/original-paper.qmd').write_bytes(raw)
        p.register_document(root, 'work/original-paper.qmd', run, document_id=self.config['document_id'],
                            task_id='iv-reform')
        self.config['unit_revision'] = revision
        return p.open_document(root, self.config['document_id'], resume=False)

    def checkpoint(self, root=None):
        return (root or self.sender) / p.document_catalog_reference(
            root or self.sender, self.config['document_id'])['path']

    def build(self):
        r.build_writing_bundle(self.sender, self.config, self.package)
        return json.loads((self.package / 'writing.json').read_text(encoding='utf-8'))

    def attachment(self):
        relative = 'work/saved-iv.csv'
        raw = b'estimand,estimate,standard_error\nLATE,-0.12,0.04\n'
        (self.sender / relative).write_bytes(raw)
        return {'id': 'saved-iv.csv', 'kind': 'table', 'source_id': 's1',
                'path': relative, 'sha256': p.sha(raw)}

    def test_share_and_receive_selected_version_and_permissions(self):
        run = self.register(with_refs=True, private_source=True, comment=True)
        self.config.update(paragraph_ids=['p1'], allow_sources=['s1'],
                           attachments=[self.attachment()], reuse='cited-reference')
        state_path = self.checkpoint()
        original = state_path.read_bytes()
        record = self.build()
        schema_validator('WritingBundleRecord').validate(record)
        body = (self.package / 'manuscript.qmd').read_text(encoding='utf-8')
        p.validate_writing_bundle_record(record, body)
        duplicate = copy.deepcopy(record)
        duplicate['units'].append(copy.deepcopy(duplicate['units'][0]))
        with self.assertRaises(ValueError):
            p.validate_writing_bundle_record(duplicate, body)
        unapproved = copy.deepcopy(record)
        unapproved['units'][0]['source_refs'] = [{'source_id': 's2',
                                                'source_sha256': run.state['sources']['s2']['sha256']}]
        with self.assertRaises(ValueError):
            p.validate_writing_bundle_record(unapproved, body)
        self.assertEqual(record['document_id'], self.config['document_id'])
        self.assertEqual(record['revision_sha256'], run.document_identity(1)['revision_sha256'])
        self.assertEqual(record['unit_revision_sha256'], s.state_hash(run.state['sentence_annotations']))
        self.assertEqual(record['body_sha256'], p.sha(body))
        self.assertEqual(record['sources'], {'s1': run.state['sources']['s1']['sha256']})
        self.assertEqual({row['paragraph_id'] for row in record['units']}, {'p1'})
        self.assertIn({'source_id': 's1', 'source_sha256': run.state['sources']['s1']['sha256']},
                      [ref for row in record['units'] for ref in row['source_refs']])
        self.assertIn('The IV estimate is −0.12 for compliers', body)
        self.assertIn('| LATE | −0.12 | 0.04 |', body)
        self.assertNotIn('Structural interpretation', body)
        self.assertEqual(record['source_origin'], 'shared')
        self.assertEqual(record['reviewer_responses'], [])
        # Author approval of a paragraph body does not approve its source
        # originals. Unselected evidence links are omitted from the unit record.
        whole, _ = run.writing_bundle_record(**{k: v for k, v in {**self.config,
            'paragraph_ids': ['p1', 'p2']}.items() if k not in ('document_id', 'attachments')})
        self.assertEqual(set(whole['sources']), {'s1'})
        self.assertTrue(any(row['paragraph_id'] == 'p2' for row in whole['units']))
        self.assertNotIn('s2', {ref['source_id'] for row in whole['units']
                                for ref in row['source_refs']})
        inventory = r.verify(self.package)
        self.assertEqual(inventory['kind'], 'writing')
        self.assertEqual(inventory['files'], r.package_inventory(self.package)['files'])
        self.assertEqual(inventory['executables'], [])
        attachments = json.loads((self.package / 'attachments.json').read_text(encoding='utf-8'))
        self.assertEqual(attachments[0]['path'], 'attachments/saved-iv.csv')
        self.assertEqual((self.package / attachments[0]['path']).read_bytes(),
                         (self.sender / self.config['attachments'][0]['path']).read_bytes())
        for path in self.package.rglob('*'):
            if path.is_file():
                raw = path.read_bytes()
                for excluded in ('PRIVATE REFEREE', 'NOT-FOR-RELEASE', 'INLINE-PRIVATE-NOTE',
                                 'Unconfirmed robustness check', str(self.sender), 'work/saved-iv.csv'):
                    self.assertNotIn(excluded.encode(), raw, path.name)
        self.assertEqual(state_path.read_bytes(), original)
        # Receiving is isolated and the received projection is not an own-author
        # run or a personal correction example, even with citation permission.
        before = list(p.list_documents(self.receiver))
        result = r.restore(self.package, root=self.receiver)
        received = self.receiver / 'work/writing-received' / record['document_id']
        receipt_bytes = (received / 'receipt.json').read_bytes()
        receipt = json.loads(receipt_bytes)
        schema_validator('WritingBundleReceipt').validate(receipt)
        self.assertEqual(receipt['source_origin'], 'received')
        self.assertEqual(receipt['author_id'], self.config['author_id'])
        self.assertEqual(receipt['reuse'], 'cited-reference')
        self.assertEqual(receipt['inventory_sha256'], p.sha((self.package / 'inventory.json').read_bytes()))
        self.assertEqual(result['verification'], 'verified')
        self.assertEqual(r.verify(received / 'bundle'), inventory)
        self.assertEqual((received / 'bundle/writing.json').read_bytes(),
                         (self.package / 'writing.json').read_bytes())
        self.assertEqual(p.list_documents(self.receiver), before)
        received_before = (received / 'bundle/writing.json').read_bytes()
        attempted = p.ParagraphRun.create(**fixture_input())
        (self.receiver / 'work/local-paper.qmd').write_text(body, encoding='utf-8')
        with self.assertRaises(p.ParagraphError):
            p.register_document(self.receiver, 'work/local-paper.qmd', attempted,
                                document_id=record['document_id'], task_id='another-study')
        self.assertEqual(p.list_documents(self.receiver), before)
        self.assertEqual((received / 'bundle/writing.json').read_bytes(), received_before)
        with self.assertRaises(p.ParagraphError):
            p.ParagraphRun.load(received / 'bundle/writing.json', resume=False)
        with self.assertRaises((ValueError, OSError)):
            r.restore(self.package, root=self.receiver)
        self.assertEqual((received / 'receipt.json').read_bytes(), receipt_bytes)
        self.assertEqual(r.verify_received_writing_bundle(received), receipt)
        (received / 'receipt.json').write_bytes(p.canonical({**receipt, 'reuse': 'review-only'}))
        with self.assertRaises(ValueError):
            r.verify_received_writing_bundle(received)
        (received / 'receipt.json').write_bytes(receipt_bytes)
        self.assertEqual(r.verify_received_writing_bundle(received), receipt)

    def test_historical_selection_and_explicit_referee_responses(self):
        run = self.register(comment=True)
        # Review comments stay internal by default; a current accepted
        # response can be shared only with an explicit ID and target scope.
        status = run.comment_status('private-referee')
        run.review_comment('private-referee', 'accept', actor_id='editor',
                           expected_sha256=status['latest_sha256'],
                           reason='The stated complier population is the approved sample.',
                           authority='Author approved the response.')
        run.save(self.checkpoint())
        cfg = {**self.config, 'reviewer_comment_ids': ['private-referee']}
        response, body = run.writing_bundle_record(**{k: v for k, v in cfg.items()
                                                    if k not in ('document_id', 'attachments')})
        self.assertEqual(len(response['reviewer_responses']), 1)
        self.assertEqual(response['reviewer_responses'][0]['reason'],
                         'The stated complier population is the approved sample.')
        self.assertNotIn('PRIVATE REFEREE', json.dumps(response))
        self.assertNotIn('unpublished sample', body)
        with self.assertRaises(ValueError):
            run.writing_bundle_record(**{k: v for k, v in {**cfg, 'paragraph_ids': ['p2'],
                'allow_sources': ['s2']}.items() if k not in ('document_id', 'attachments')})
        run = p.open_document(self.sender, self.config['document_id'], resume=False)
        unit = find_unit(run, 'The clustered standard error')
        change_unit(run, unit, {'text': 'The clustered standard error equals 0.04.'})
        next_revision = len(run.state['sentence_annotations']['history'])
        rows, fmt = run._record_rows(next_revision, public=False)
        new_text = p._genre_io().render_units(rows, fmt, source_format=fmt)['text']
        (self.sender / 'work/original-paper.qmd').write_text(new_text, encoding='utf-8')
        previous = p.list_documents(self.sender)[0]
        p.register_document(self.sender, 'work/original-paper.qmd', run,
                            document_id=self.config['document_id'], task_id='iv-reform', expected=previous,
                            summary='Clarify precision wording.', reason='Retain the same reported standard error.')
        # The old combination remains shareable, but mixing the new unit
        # text with the old registered raw manuscript version is refused.
        old = self.build()
        self.assertEqual(old['revision'], 1)
        self.assertIn('The clustered standard error is 0.04.', (self.package / 'manuscript.qmd').read_text())
        fresh_target = self.directory / 'fresh'
        with self.assertRaises(ValueError):
            r.build_writing_bundle(self.sender, {**self.config, 'unit_revision': next_revision}, fresh_target)
        self.assertFalse(fresh_target.exists())
        r.build_writing_bundle(self.sender, {**self.config, 'revision': 2,
                                             'unit_revision': next_revision}, fresh_target)
        self.assertIn('The clustered standard error equals 0.04.', (fresh_target / 'manuscript.qmd').read_text())

    def test_declared_scope_and_sources_are_required(self):
        self.register(private_source=True)
        self.config['allow_sources'] = ['s1']
        attachment = self.attachment()
        base = copy.deepcopy(self.config)
        cases = [
            {'document_id': 'absent-document'}, {'revision': 2}, {'unit_revision': 2},
            {'paragraph_ids': ['unknown-paragraph']}, {'paragraph_ids': ['p1', 'p1']},
            {'allow_sources': ['not-approved']}, {'allow_sources': ['s2']},
            {'allow_sources': ['s1', 's1']}, {'author_id': 'Different researcher'},
            {'authority': ''}, {'reuse': 'personal-example'},
            {'attachments': [{**attachment, 'source_id': 's2'}]},
            {'attachments': [{**attachment, 'sha256': '0' * 64}]},
            {'attachments': [attachment, attachment]},
            {'attachments': [{**attachment, 'path': str(self.directory / 'outside.csv')}]},
        ]
        checkpoint = self.checkpoint()
        cases.append({'attachments': [{**attachment, 'path': checkpoint.relative_to(self.sender).as_posix(),
                                      'sha256': p.sha(checkpoint.read_bytes())}]})
        outside = self.directory / 'outside.csv'
        outside.write_text('LATE,-0.12\n', encoding='utf-8')
        for override in cases:
            with self.subTest(override=override), self.assertRaises((ValueError, OSError)):
                r.build_writing_bundle(self.sender, {**base, **override}, self.package)
            self.assertFalse(self.package.exists(), override)
        # A work-area reference must be the reviewed regular file, not a link.
        link = self.sender / 'work/linked-result.csv'
        link.symlink_to(outside)
        with self.assertRaises((ValueError, OSError)):
            r.build_writing_bundle(self.sender, {**base, 'attachments': [
                {**attachment, 'path': 'work/linked-result.csv', 'sha256': p.sha(outside.read_bytes())}]}, self.package)
        self.assertFalse(self.package.exists())

    def test_corruption_limits_and_existing_document_are_rejected(self):
        self.register()
        self.build()
        # An existing registered document of the same identity is never replaced.
        self.register(root=self.receiver)
        existing = self.checkpoint(self.receiver)
        old = existing.read_bytes()
        with self.assertRaises((ValueError, OSError)):
            r.restore(self.package, root=self.receiver)
        self.assertEqual(existing.read_bytes(), old)
        other = self.project('another-recipient')
        dest = other / 'work/writing-received' / self.config['document_id']
        for name, limit in (('WRITING_MAX_FILES', 1), ('WRITING_MAX_FILE', 10),
                            ('WRITING_MAX_TOTAL', 10)):
            with self.subTest(limit=name), patch.object(r, name, limit), self.assertRaises((ValueError, OSError)):
                r.verify(self.package)
            self.assertFalse(dest.exists())
        # A changed economic estimate must fail the saved inventory.
        manuscript = self.package / 'manuscript.qmd'
        original = manuscript.read_bytes()
        manuscript.write_bytes(original.replace('−0.12'.encode(), '+0.12'.encode(), 1))
        with self.assertRaises((ValueError, OSError)):
            r.verify(self.package)
        with self.assertRaises((ValueError, OSError)):
            r.restore(self.package, root=other)
        self.assertFalse(dest.exists())
        manuscript.write_bytes(original)
        self.assertTrue(r.verify(self.package))
        link = self.package / 'unexpected-link'
        link.symlink_to(manuscript)
        with self.assertRaises((ValueError, OSError)):
            r.verify(self.package)
        link.unlink()
        self.assertTrue(r.verify(self.package))

    def test_legacy_reproduction_inventory_is_still_supported(self):
        package = self.directory / 'replication'
        result = package / 'project/result.csv'
        result.parent.mkdir(parents=True)
        result.write_bytes(b'estimand,value\nLATE,-0.12\n')
        inventory = r.package_inventory(package)
        path = package / 'inventory.json'
        path.write_bytes(r.dump(inventory))
        self.assertEqual(r.verify(package), inventory)
        old = {'files': inventory['files']}
        path.write_bytes(r.dump(old))
        self.assertEqual(r.verify(package), old)
        self.assertEqual(result.read_bytes(), b'estimand,value\nLATE,-0.12\n')

    def test_documented_annotation_and_checklist_resolve_requirement_design_evidence(self):
        run = p.ParagraphRun.create(**fixture_input())
        example = documented_example('annotation')
        target = find_unit(run, example.pop('text'))
        predecessor = find_unit(run, example.pop('predecessor_text').split('. ')[-1])
        pid = example.pop('paragraph_id')
        binding = run.contract_binding(pid)
        annotate_run(run, pid, target['unit_id'], predecessor=predecessor['unit_id'], **example)
        active = s.current(run.state['sentence_annotations'])
        schema_validator('SentenceAnnotations').validate(run.state['sentence_annotations'])
        annotation = active['units'][target['unit_id']]['annotation']
        self.assertEqual(annotation['paragraph_ref']['blueprint_sha256'], binding['blueprint_sha256'])
        self.assertEqual(annotation['requirements_refs'], [{'requirement_id': 'estimate',
                          'requirements_sha256': binding['requirement_sha256']}])
        coverage = p.requirement_coverage(run.state['blueprint'])
        self.assertEqual(coverage['requirement_paragraph_ids']['estimate'], [pid])
        self.assertEqual(coverage['missing_content_requirements'], [])
        self.assertEqual(run.state['paragraphs'][pid]['spec']['required_content'][0]['source_id'], 's1')
        self.assertIn('n1', annotation['argument_node_ids'])
        self.assertIn('s1', annotation['source_refs'])
        self.assertEqual(s.validate_annotation_context(active, run.state['blueprint'], run.state['sources'],
                        unit_ids=[target['unit_id']], bindings={pid: binding}), [target['unit_id']])
        checked = documented_example('checklist')
        expected = checked.pop('check_ids')
        actual = {item['check_id']: item for item in run.final_checklist(**checked)['items']}
        self.assertTrue(set(expected) <= set(actual))
        self.assertEqual(actual['common:estimates']['mode'], 'human')
        memo = run.final_checklist('memo', 'general', 'ja')
        memo_ids = {item['check_id'] for item in memo['items']}
        self.assertTrue({'genre:memo:policy_comparison', 'genre:memo:incidence', 'language:ja:prose'} <= memo_ids)
        self.assertNotIn('language:en:prose', memo_ids)
        self.assertNotIn('genre:paper:argument', memo_ids)
        before = copy.deepcopy(run.state)
        for override in ({'roles': ['unsupported-role']}, {'requirements': ['absent-requirement']},
                         {'claims': ['absent-node']}, {'sources': ['absent-source']}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                annotate_run(run, pid, target['unit_id'], predecessor=predecessor['unit_id'],
                             **{**example, **override})
            self.assertEqual(run.state, before)
        current = self.directory / 'annotated.json'
        run.save(current)
        schema_validator('WritingCheckpoint').validate(json.loads(current.read_bytes()))
        self.assertTrue(p.check_record(current)['valid'])
        self.assertEqual(p.ParagraphRun.load(current, resume=False).state, run.state)

    def test_legacy_checkpoint_migrate_preserves_original_bytes_and_reference_integrity(self):
        run = self.register()
        current = self.checkpoint()
        legacy = self.sender / 'work/old-record.json'
        old = json.loads(current.read_text(encoding='utf-8'))
        old['state']['schema_version'] = 0
        old['sha256'] = p.content_hash(old['state'])
        # Deliberately noncanonical historical serialization.
        raw = (json.dumps(old, ensure_ascii=False, indent=2) + '\n').encode()
        legacy.write_bytes(raw)
        result = json.loads(self.cli('paragraph.py', 'record', 'check', '--state', legacy).stdout)
        self.assertTrue(result['valid'])
        self.assertEqual(result['format_version'], 0)
        self.assertTrue(any(f['rule_id'] == 'historical-schema' for f in result['findings']))
        output = self.sender / 'work/migrated.json'
        result = json.loads(self.cli('paragraph.py', 'record', 'migrate', '--state', legacy,
                                    '--output', output).stdout)
        self.assertEqual(result['original_sha256'], p.sha(raw))
        self.assertEqual(result['output_sha256'], p.sha(output.read_bytes()))
        self.assertEqual(legacy.read_bytes(), raw)
        self.assertEqual(p.ParagraphRun.load(output, resume=False).state, run.state)
        validator = schema_validator('WritingCheckpoint')
        validator.validate(json.loads(output.read_bytes()))
        with self.assertRaises(jsonschema.ValidationError):
            validator.validate(json.loads(raw))
        report = json.loads(self.cli('paragraph.py', 'record', 'check', '--state', output).stdout)
        self.assertTrue(report['valid'])
        self.assertEqual(report['format_version'], 1)
        prior = output.read_bytes()
        self.cli('paragraph.py', 'record', 'migrate', '--state', legacy, '--output', output, code=1)
        self.assertEqual(output.read_bytes(), prior)
        self.cli('paragraph.py', 'record', 'migrate', '--state', legacy, '--output', legacy, code=1)
        self.assertEqual(legacy.read_bytes(), raw)
        unsupported = self.directory / 'unknown-schema.json'
        old['state']['schema_version'] = 999
        old['sha256'] = p.content_hash(old['state'])
        unsupported.write_bytes(p.canonical(old))
        self.cli('paragraph.py', 'record', 'check', '--state', unsupported, code=2)
        # Changing an admitted source in the legacy record, despite retaining
        # the original checkpoint envelope shape, cannot pass integrity checks.
        old['state']['schema_version'] = 0
        old['state']['sources']['s1']['text'] = 'The IV estimate is +0.12 for all residents.'
        old['sha256'] = p.content_hash(old['state'])
        unsupported.write_bytes(p.canonical(old))
        self.cli('paragraph.py', 'record', 'check', '--state', unsupported, code=1)
        self.assertFalse(p.check_record(unsupported)['valid'])

    def test_documented_cli_commands_build_verify_restore_migrate_and_export_match(self):
        self.register()
        self.project('sender/work/receiver')
        config = self.sender / 'work/shared-config.json'
        config.write_bytes(p.canonical(self.config))
        old = json.loads(self.checkpoint().read_bytes())
        old['state']['schema_version'] = 0
        old['sha256'] = p.content_hash(old['state'])
        legacy = self.sender / 'work/legacy.json'
        legacy.write_bytes(p.canonical(old))
        raw = legacy.read_bytes()
        original = (self.sender / 'work/original-paper.qmd').read_bytes()
        for name, expected_count in (('records', 5), ('bundle', 3)):
            pattern = r'<!-- W7-CLI: ' + name + r' -->\s*```sh\n(.*?)\n```'
            matches = re.findall(pattern, WORKFLOW.read_text(encoding='utf-8'), re.S)
            self.assertEqual(len(matches), 1, name)
            commands = matches[0].replace('\\\n', '').splitlines()
            self.assertEqual(len(commands), expected_count, name)
            for command in commands:
                argv = shlex.split(command)
                self.assertEqual(argv[0], 'python3')
                self.assertIn(argv[1], ('harness/paragraph.py', 'harness/reproduction.py'))
                self.cli(Path(argv[1]).name, *argv[2:])
        package = self.sender / 'work/share'
        received = self.sender / 'work/receiver/work/writing-received' / self.config['document_id']
        self.assertEqual(r.verify(package), r.verify(received / 'bundle'))
        receipt = r.verify_received_writing_bundle(received)
        self.assertEqual(receipt['source_origin'], 'received')
        self.assertEqual(receipt['reuse'], 'review-only')
        self.assertEqual((self.sender / 'work/paper.qmd').read_bytes(),
                         (package / 'manuscript.qmd').read_bytes())
        self.assertEqual(legacy.read_bytes(), raw)
        self.assertEqual((self.sender / 'work/original-paper.qmd').read_bytes(), original)
        migrated = self.sender / 'work/migrated.json'
        self.assertTrue(p.check_record(migrated)['valid'])
        self.cli('reproduction.py', 'restore', package, '--root', self.sender / 'work/receiver', code=1)


if __name__ == '__main__':
    unittest.main()
