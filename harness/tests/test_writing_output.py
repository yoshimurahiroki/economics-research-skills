"""W6: version-bound final checks and reproducible economics manuscript output."""
import copy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import genre_structures as g
import paragraph as p
import sentence_annotation as s
from test_writing_requirements import Host
from test_writing_review import imported_run

FIXTURE = Path(__file__).with_name('fixtures') / 'writing-record-input.json'


def fixture_input():
    return json.loads(FIXTURE.read_text(encoding='utf-8'))


def active_units(run):
    return s.current(run.state['sentence_annotations'])['units']


def find_unit(run, text):
    return next(u for u in active_units(run).values() if u['text'].startswith(text))


def change_unit(run, unit, fields):
    return run.apply_unit_change(
        {'op': 'update', 'unit_id': unit['unit_id'], 'patch': fields,
         'reason': 'Author approved this synthetic manuscript revision.', 'authority': 'editor'},
        expected_sha256=s.state_hash(run.state['sentence_annotations']))


def final_item(checklist, check_id):
    return next(item for item in checklist['items'] if item['check_id'] == check_id)


def confirm(run, checklist, item, *, dispositions=None):
    if dispositions is None:
        dispositions = [{'candidate_id': c['candidate_id'], 'decision': 'confirmed',
                         'reason': 'The displayed claim matches the adopted estimate and population.'}
                        for c in item['candidates']]
    return run.confirm_final_check(item['check_id'], checklist=checklist, dispositions=dispositions,
                                  evidence='Inspected the cited result and the current displayed text.')


class FinalChecklistTests(unittest.TestCase):
    def test_genre_research_language_and_outlet_checks_compose(self):
        en = g.compose_checklist('paper', 'causal', 'en')
        ja = g.compose_checklist('paper', 'causal', 'ja')
        structural = g.compose_checklist('paper', 'structural', 'en')
        policy = g.compose_checklist('memo', 'general', 'en')
        for checks in (en, ja, structural, policy):
            ids = [r['check_id'] for r in checks]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertTrue({'common:structure', 'common:references', 'common:estimates'} <= set(ids))
            for row in checks:
                self.assertTrue(row['source'])
                self.assertIsInstance(row['required'], bool)
                self.assertIn(row['mode'], ('human', 'machine'))
                self.assertTrue(row['dependencies'])
        outlet = {'id': 'journal', 'checks': [{'id': 'limits', 'description': 'Check ten-page limit.',
                                                'dependencies': ['metadata'], 'selector': 'metadata'}]}
        task = {'id': 'replication', 'checks': [{'id': 'limits', 'description': 'Check estimation sample.'}]}
        combined = g.compose_checklist('paper', 'causal', 'en', outlet=outlet, task=task)
        self.assertTrue({'outlet:journal:limits', 'task:replication:limits'} <=
                        {r['check_id'] for r in combined})
        with self.assertRaises(ValueError):
            g.compose_checklist('paper', 'causal', 'en',
                                outlet={'id': 'journal', 'checks': [{'id': 'fake', 'description': 'Override.',
                                                                    'mode': 'machine'}]})
        key = lambda checks: {r['check_id'] for r in checks}
        self.assertNotEqual(key(en), key(ja))
        self.assertNotEqual(key(en), key(structural))
        self.assertNotEqual(key(en), key(policy))

    def test_adopted_template_and_outlet_constraints_are_retained(self):
        data = fixture_input()
        selection = g.resolve_template('paper', 'empirical')
        data['brief'] = g.bind_template(data['brief'], selection)
        run = p.ParagraphRun.create(**data)
        checklist = run.final_checklist(outlet='journal')
        self.assertEqual(checklist['configuration']['research_type'], 'empirical')
        self.assertEqual(checklist['configuration']['selection']['template_ref'], selection['template_ref'])
        self.assertTrue(any(item['source'].startswith('template:') for item in checklist['items']))
        self.assertTrue(any(item['description'] == 'Maximum 10 pages' for item in checklist['items']))
        self.assertTrue(any(item['description'] == 'page-limit' for item in checklist['items']))

    def test_candidate_coverage_zero_and_hash_invalidation(self):
        run = p.ParagraphRun.create(**fixture_input())
        outlet = 'journal'
        run.update_metadata({'title': 'Local treatment effects', 'authors': ['Author A', 'Author B']})
        checklist = run.final_checklist('paper', 'causal', 'en', outlet=outlet)
        estimates = final_item(checklist, 'common:estimates')
        self.assertEqual(estimates['mode'], 'human')
        self.assertTrue(estimates['candidates'])
        self.assertEqual(len({c['candidate_id'] for c in estimates['candidates']}), len(estimates['candidates']))
        prior = copy.deepcopy(run.state)
        for invalid in ([], [{'candidate_id': 'missing', 'decision': 'confirmed', 'reason': 'Reviewed.'}]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                confirm(run, checklist, estimates, dispositions=invalid)
            self.assertEqual(run.state, prior)
        confirm(run, checklist, estimates)
        now = run.final_checklist('paper', 'causal', 'en', outlet=outlet)
        metadata = final_item(now, 'outlet:journal:instructions')
        confirm(run, now, metadata)
        self.assertEqual(final_item(run.final_checklist('paper', 'causal', 'en', outlet=outlet),
                                    estimates['check_id'])['status'], 'pass')
        # Author order is metadata, not a change to an estimand or estimate.
        run.update_metadata({'title': 'Local treatment effects', 'authors': ['Author B', 'Author A']},
                            summary='Reorder authors', reason='The authors approved the order.')
        now = run.final_checklist('paper', 'causal', 'en', outlet=outlet)
        self.assertEqual(final_item(now, estimates['check_id'])['status'], 'pass')
        self.assertEqual(final_item(now, metadata['check_id'])['status'], 'stale')
        target = find_unit(run, 'The IV estimate is')
        change_unit(run, target, {'text': target['text'].replace('−0.12', '−0.13')})
        current = run.final_checklist('paper', 'causal', 'en', outlet=outlet)
        self.assertNotEqual(current['body_sha256'], checklist['body_sha256'])
        self.assertIn(final_item(current, estimates['check_id'])['status'], ('stale', 'pending'))
        with self.assertRaises(ValueError):
            confirm(run, checklist, estimates)
        # Explicit recognition of a genuinely empty candidate set.
        empty = imported_run()
        checks = empty.final_checklist('paper', 'causal', 'en')
        zero = next((row for row in checks['items'] if row['mode'] == 'human' and not row['candidates']), None)
        self.assertIsNotNone(zero, 'The checklist must represent zero-candidate checks.')
        confirm(empty, checks, zero, dispositions=[])
        self.assertIn(final_item(empty.final_checklist('paper', 'causal', 'en'),
                                 zero['check_id'])['status'], ('pass', 'not-applicable'))

    def test_machine_failure_cannot_be_overridden(self):
        data = fixture_input()
        data['original_paragraphs']['p1'] += '\n\nThe sample excludes minors.[^absent]'
        run = p.ParagraphRun.create(**data)
        checklist = run.final_checklist('paper', 'causal', 'en')
        item = final_item(checklist, 'common:footnotes')
        self.assertEqual((item['mode'], item['status']), ('machine', 'fail'))
        before = copy.deepcopy(run.state)
        with self.assertRaises(ValueError):
            confirm(run, checklist, item)
        self.assertEqual(run.state, before)
        self.assertEqual(final_item(run.final_checklist('paper', 'causal', 'en'),
                                    item['check_id'])['status'], 'fail')

    def test_release_and_revision_receipt_contract(self):
        run = imported_run()
        host = Host()
        run.write(host, host.observe)
        run.integrate_manuscript(host, host.observe)
        body = run.state['manuscript']['text']
        with self.assertRaises(ValueError):
            run.export_record('markdown', mode='release')
        checks = run.final_checklist('paper', 'causal', 'en')
        for item in checks['items']:
            if item['mode'] == 'human':
                # Re-read current checklist rather than reusing an old confirmation record.
                now = run.final_checklist('paper', 'causal', 'en')
                confirm(run, now, final_item(now, item['check_id']))
        release = run.export_record('markdown', mode='release')
        self.assertEqual(release['text'], body)
        self.assertFalse(release['report']['remaining'])
        self.assertTrue(release['report']['publication'])
        called = []
        def provider(digest):
            called.append(digest)
            return {'kind': 'revision-review', 'format_version': 1,
                    'input_sha256': digest, 'passed': True}
        packet = run.packet(revision_receipt_provider=provider, compact=False)
        self.assertEqual(called, [run.revision_input_sha256()])
        self.assertTrue(p.validate_packet(packet, body)['valid'])
        forged = copy.deepcopy(packet)
        forged['revision_receipt']['input_sha256'] = '0' * 64
        forged['packet_sha256'] = p.content_hash({k: v for k, v in forged.items() if k != 'packet_sha256'})
        self.assertFalse(p.validate_packet(forged, body)['valid'])
        for bad in ({'kind': 'wrong-kind'}, {'format_version': 99},
                    {'input_sha256': '0' * 64}, {'passed': False}, {'passed': 'true'}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                run.packet(revision_receipt_provider=lambda digest: {**provider(digest), **bad})


    def test_receipt_stales_on_metadata_and_design_even_without_body_edit(self):
        run = imported_run()
        host = Host()
        run.write(host, host.observe)
        run.integrate_manuscript(host, host.observe)
        body = run.state['manuscript']['text']
        initial = run.revision_input_sha256()
        receipt = {'kind': 'revision-review', 'format_version': 1,
                   'input_sha256': initial, 'passed': True}
        run.packet(revision_receipt_provider=lambda _: receipt)
        run.update_metadata({'title': 'Local treatment effects'})
        metadata_input = run.revision_input_sha256()
        self.assertNotEqual(initial, metadata_input)
        with self.assertRaisesRegex(ValueError, 'receipt input version'):
            run.packet(revision_receipt_provider=lambda _: receipt)
        receipt['input_sha256'] = metadata_input
        run.packet(revision_receipt_provider=lambda _: receipt)
        spec = copy.deepcopy(run.state['paragraphs']['p1']['spec'])
        spec['logical_structure']['opening'] = 'Introduce the identified comparison.'
        run.update_specification(spec)
        run.write(host, host.observe)
        run.integrate_manuscript(host, host.observe)
        self.assertEqual(run.state['manuscript']['text'], body)
        self.assertNotEqual(run.revision_input_sha256(), metadata_input)
        with self.assertRaisesRegex(ValueError, 'receipt input version'):
            run.packet(revision_receipt_provider=lambda _: receipt)


class StructureTests(unittest.TestCase):
    def test_tex_math_labels_and_code_not_false_positives(self):
        tex = r'''\section{Identification}
The IV estimate applies to compliers (\ref{eq:late}).
\begin{align}
  \beta_{IV}&=\frac{\operatorname{Cov}(Y,Z)}{\operatorname{Cov}(D,Z)}\label{eq:late}\\
  s^2&=0.0016
\end{align}
The significance level is 5\%.
\begin{verbatim}
\label{eq:late} % source code; not a second label
\end{verbatim}
A change in the estimate does not extend the population.\footnote{The instrument changes eligibility.}
'''
        self.assertEqual(g.inspect_output(tex, 'latex'), [])
        for invalid, code in (
            (tex + '\n\\label{eq:late}', 'duplicate-label'),
            (tex + '\n\\ref{eq:absent}', 'missing-label'),
            (tex + '\n\\begin{equation} x=1\\end{align}', 'environment-boundary'),
            (tex + '\n\\footnote{A note.\\footnote{Nested note.}}', 'nested-footnote'),
        ):
            with self.subTest(code=code):
                self.assertIn(code, {row['code'] for row in g.inspect_output(invalid, 'latex')})
        md = 'Table @tbl-iv reports the estimate.[^sample]\n\n[^sample]: Eligibility was predetermined.'
        self.assertIn('missing-label', {r['code'] for r in g.inspect_output(md, 'quarto')})
        self.assertIn('unclosed-comment', {r['code'] for r in g.inspect_output('<!-- Private note', 'markdown')})
        self.assertIn('missing-footnote', {r['code'] for r in g.inspect_output('The estimate is local.[^missing]', 'markdown')})
        self.assertEqual(g.inspect_output('The estimate is local.\n\n```r\n# [^ghost] {#fake}\n```', 'markdown'), [])


class RecordOutputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.state = self.directory / 'record.json'

    def cli(self, *args, code=0):
        proc = subprocess.run([sys.executable, str(Path(p.__file__)), *map(str, args)], cwd=Path(p.__file__).parents[1],
                              text=True, capture_output=True)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        return proc

    def create(self):
        self.cli('create', '--input', FIXTURE, '--state', self.state)
        return p.ParagraphRun.load(self.state, resume=False)

    def check(self, state=None, *, code=0):
        proc = self.cli('record', 'check', '--state', state or self.state, code=code)
        return json.loads(proc.stdout)

    def export(self, fmt, *, mode='preview', revision=None, target=None, extra=(), code=0):
        out = target or self.directory / ('manuscript.' + fmt)
        report = self.directory / ('report-' + fmt + '.json')
        args = ['record', 'export', '--state', self.state, '--output', out, '--format', fmt,
                '--mode', mode, '--report', report, *extra]
        if revision is not None:
            args += ['--revision', revision]
        self.cli(*args, code=code)
        return out, report

    def attach_result(self, run):
        table = next(u for u in active_units(run).values() if u['kind'] == 'table')
        change_unit(run, table, {'attributes': {**table['attributes'], 'exhibit_id': 'tbl-iv',
                                               'saved_result_id': 'synthetic-iv'}, 'source_refs': ['s1'],
                                 'claim_ids': ['n1']})

    def revise(self, run):
        target = find_unit(run, 'The clustered standard error')
        cid = 'precision-wording'
        run.record_comment(run.review_target('unit', target['unit_id']), comment_id=cid,
                           reviewer_id='referee', original='PRIVATE REFEREE TEXT: replace is with equals.',
                           diagnostic_id='precision-wording')
        def action(kind, **kwargs):
            return run.review_comment(cid, kind, actor_id='editor',
                                      expected_sha256=run.comment_status(cid)['latest_sha256'],
                                      reason='Use an unambiguous verb while preserving the standard error.',
                                      authority='Author approved this correction', **kwargs)
        action('propose', proposal={'replacement': 'The clustered standard error equals 0.04.'})
        accepted = action('accept')
        edit = run.apply_revision(cid, expected_sha256=accepted['sha256'], packet=run.editing_packet(),
                                  reason='Use an unambiguous verb while preserving the standard error.',
                                  authority='Author approved this correction')
        row = active_units(run)[target['unit_id']]
        run.record_recheck(edit['sha256'], reviewer_id='referee',
                           reason='The value and uncertainty remain the saved result.',
                           evidence=[{'unit_id': row['unit_id'], 'generation': row['generation'], 'quote': row['text']}])
        self.assertEqual(run.comment_status(cid)['status'], 'accepted')
        pending = find_unit(run, 'The IV estimand follows')
        run.record_comment(run.review_target('unit', pending['unit_id']), comment_id='pending',
                           reviewer_id='referee', original='PRIVATE PENDING REFEREE TEXT', diagnostic_id='citation')
        return cid

    def test_cli_rebuild_media_private_and_historical_revisions(self):
        run = self.create()
        self.assertTrue(self.check()['valid'])
        rebuilt = self.directory / 'rebuilt.json'
        self.cli('create', '--input', FIXTURE, '--state', rebuilt)
        self.assertEqual(self.state.read_bytes(), rebuilt.read_bytes())
        self.attach_result(run)
        approved = self.revise(run)
        run.save(self.state)
        self.assertTrue(self.check()['valid'])
        source_bytes = self.state.read_bytes()
        for fmt in ('markdown', 'quarto', 'latex', 'jsonl'):
            with self.subTest(format=fmt):
                out, report_path = self.export(fmt)
                original, saved_report = out.read_bytes(), report_path.read_bytes()
                self.export(fmt)
                self.assertEqual(out.read_bytes(), original)
                self.assertEqual(report_path.read_bytes(), saved_report)
                report = json.loads(saved_report)
                self.assertTrue(report['remaining'])
                self.assertEqual(report['output_sha256'], p.sha(original))
                body = original.decode()
                self.assertNotIn('NOT-FOR-RELEASE', body)
                self.assertNotIn('PRIVATE REFEREE TEXT', body)
                self.assertNotIn('INLINE-PRIVATE-NOTE', body)
                self.assertNotIn('NOT-FOR-RELEASE', saved_report.decode())
                self.assertNotIn('Unconfirmed robustness check', body)
                self.assertIn('−0.12', body)
                self.assertIn('0.04', body)
                self.assertIn('angrist1996', body)
                self.assertIn('eq:profit', body)
                self.assertIn('equals 0.04', body)
                for span in report['spans']:
                    self.assertEqual(body[span['start']:span['end']],
                                     original[span['byte_start']:span['byte_end']].decode())
                ref_text = json.dumps(report['references'], ensure_ascii=False)
                self.assertIn('synthetic-iv', ref_text)
                self.assertIn('tbl-iv', ref_text)
                self.assertIn('s1', ref_text)
                if fmt == 'latex':
                    self.assertIn(r'\begin{equation}', body)
                    self.assertIn(r'\label{eq-late}', body)
                    self.assertIn(r'\cite{angrist1996}', body)
                    self.assertIn('Eligibility is determined before treatment.', body)
                    self.assertIn('coef <- -0.12', body)
                elif fmt != 'jsonl':
                    equation = next(u for u in active_units(run).values()
                                    if u['kind'] == 'display-math' and u['attributes']['label'] == 'eq:profit')
                    mapped = next(s for s in report['spans'] if s['unit_id'] == equation['unit_id'])
                    self.assertEqual(mapped['source_span'], equation['source_span'])
                    self.assertEqual(body[mapped['start']:mapped['end']], equation['text'])
                    self.assertIn('$$', body)
                    self.assertIn('[@angrist1996]', body)
                    self.assertIn('[^sample]', body)
                else:
                    rows = [json.loads(line) for line in body.splitlines()]
                    self.assertEqual(len({r['unit_id'] for r in rows}), len(rows))
                    self.assertTrue(any(r['kind'] == 'display-math' for r in rows))
        private, reviewer = self.directory / 'researcher.json', self.directory / 'referee.json'
        public, _ = self.export('markdown', extra=('--private-output', private, '--reviewer-output', reviewer,
                                                    '--reviewer-comment-id', approved))
        self.assertIn('NOT-FOR-RELEASE', private.read_text())
        self.assertIn('INLINE-PRIVATE-NOTE', private.read_text())
        self.assertIn('reader_gain', private.read_text())
        self.assertIn('precision-wording', private.read_text())
        self.assertIn('unambiguous verb', reviewer.read_text())
        self.assertNotIn('PRIVATE REFEREE TEXT', reviewer.read_text())
        self.assertNotIn('PRIVATE PENDING REFEREE TEXT', reviewer.read_text())
        self.assertNotIn('NOT-FOR-RELEASE', public.read_text())
        with self.assertRaises(ValueError):
            run.export_record('markdown', reviewer_comment_ids=['pending'])
        old, _ = self.export('markdown', revision=1)
        self.assertIn('The clustered standard error is 0.04.', old.read_text())
        self.assertNotIn('equals 0.04.', old.read_text())
        self.assertEqual(source_bytes, self.state.read_bytes(), 'Read-only check/export must not append resume events.')


    def test_native_latex_and_reverse_conversion_preserve_formulas_notes_and_code(self):
        data = fixture_input()
        data['import_options'] = {'path': 'synthetic.tex'}
        data['original_paragraphs']['p1'] = r"""\section{Identification}\label{sec-identification}
The IV estimate is −0.12 for compliers in 2018–2020; see \ref{eq-late} and \cite{angrist1996}.\footnote{Eligibility is fixed before treatment.}
\begin{equation}
\beta_{IV}=\frac{\operatorname{Cov}(Y,Z)}{\operatorname{Cov}(D,Z)}\label{eq-late}
\end{equation}
% PRIVATE-TEX-NOTE
The raw macro \texttt{iv.coef} identifies the saved result.
\begin{verbatim}
% public example code
x <- -0.12
\end{verbatim}
"""
        data['original_paragraphs']['p2'] = 'The clustered standard error is 0.04.'
        run = p.ParagraphRun.create(**data)
        native = run.export_record('latex', include_private=True)
        expected = '\n\n'.join(data['original_paragraphs'][pid] for pid in ('p1', 'p2'))
        self.assertEqual(native['text'], expected.replace('% PRIVATE-TEX-NOTE\n', ''))
        self.assertIn('PRIVATE-TEX-NOTE', native['private'])
        self.assertNotIn('PRIVATE-TEX-NOTE', json.dumps(native['report']))
        self.assertFalse(g.inspect_output(native['text'], 'latex'))
        for fmt in ('markdown', 'quarto'):
            with self.subTest(fmt=fmt):
                reverse = run.export_record(fmt)
                text = reverse['text']
                self.assertIn(r'\label{eq-late}', text)
                self.assertIn('@eq-late', text)
                self.assertIn('[@angrist1996]', text)
                self.assertIn('Eligibility is fixed before treatment.', text)
                self.assertIn(r'\texttt{iv.coef}', text)
                self.assertIn('% public example code\nx <- -0.12', text)
                self.assertNotIn('PRIVATE-TEX-NOTE', text)
                self.assertFalse(g.inspect_output(text, fmt))
                self.assertIn('[^tex-inline-1]', text)
                self.assertIn('[^tex-inline-1]: Eligibility is fixed before treatment.', text)
        # In mixed Markdown, a code example's literal comment syntax is data;
        # an editorial HTML comment outside code is not.
        data = fixture_input()
        data['original_paragraphs']['p1'] += (
            '\n\nA literal code token `<!-- example syntax -->` is shown for replication. '
            '<!-- PRIVATE-EDITOR-TEXT -->')
        run = p.ParagraphRun.create(**data)
        code = next(row for row in active_units(run).values() if row['kind'] == 'code')
        change_unit(run, code, {'attributes': {**code['attributes'], 'visibility': 'private'}})
        public = run.export_record('markdown', include_private=True)
        self.assertIn('`<!-- example syntax -->`', public['text'])
        self.assertNotIn('PRIVATE-EDITOR-TEXT', public['text'])
        self.assertNotIn('exact saved result', public['text'])
        self.assertIn('PRIVATE-EDITOR-TEXT', public['private'])
        self.assertIn('exact saved result', public['private'])

    def test_current_corruption_and_failed_export_leave_old_artifact(self):
        run = self.create()
        out, report = self.export('quarto')
        original, saved_report = out.read_bytes(), report.read_bytes()
        # Corruption is detected even if wrapper and history hashes are recomputed.
        broken = json.loads(self.state.read_text())
        history = broken['state']['sentence_annotations']['history'][-1]
        uid = find_unit(run, 'The IV estimate is')['unit_id']
        history['value']['units'][uid]['source_refs'] = ['unknown-source']
        history['sha256'] = s.digest({k: v for k, v in history.items() if k != 'sha256'})
        broken['sha256'] = p.content_hash(broken['state'])
        self.state.write_bytes(p.canonical(broken))
        result = self.check(code=1)
        self.assertFalse(result['valid'])
        self.assertTrue(any(row['severity'] == 'error' for row in result['findings']))
        for row in result['findings']:
            self.assertTrue({'path', 'unit_id', 'generation', 'rule_id', 'severity', 'format_version'} <= set(row))
        self.export('quarto', code=1)
        self.assertEqual(out.read_bytes(), original)
        self.assertEqual(report.read_bytes(), saved_report)

    def test_invalid_structure_and_write_error_preserve_old_output(self):
        run = self.create()
        out, report = self.export('markdown')
        original, old_report = out.read_bytes(), report.read_bytes()
        # Explicit missing note reference is structurally invalid before publication.
        note = find_unit(run, 'The instrument shifts eligibility.')
        change_unit(run, note, {'text': note['text'].replace('[^sample]', '[^absent]'),
                                'attributes': {'footnote_refs': ['absent']}})
        run.save(self.state)
        self.export('markdown', code=1)
        self.assertEqual(out.read_bytes(), original)
        self.assertEqual(report.read_bytes(), old_report)
        # Failure to replace the target on a valid record also retains the existing artifact.
        path = self.directory / 'fresh.json'
        self.cli('create', '--input', FIXTURE, '--state', path)
        real_replace = p.os.replace
        replacements = []
        def fail_body(source, destination):
            replacements.append(str(destination))
            if Path(destination) == out:
                raise OSError('simulated atomic replacement error')
            return real_replace(source, destination)
        with patch.object(p.os, 'replace', side_effect=fail_body), redirect_stdout(io.StringIO()) as captured:
            code = p.main(['record', 'export', '--state', str(path), '--format', 'markdown',
                           '--output', str(out), '--report', str(report)])
        self.assertEqual(code, 2, captured.getvalue())
        self.assertIn(str(out), replacements)
        self.assertEqual(replacements.count(str(report)), 2, 'The report was replaced then restored.')
        self.assertEqual(out.read_bytes(), original)
        self.assertEqual(report.read_bytes(), old_report)

    def test_old_schema_migration_preserves_original_and_cli_input_errors(self):
        self.create()
        old = json.loads(self.state.read_text())
        old['state']['schema_version'] = 0
        old['sha256'] = p.content_hash(old['state'])
        self.state.write_bytes(p.canonical(old))
        original = self.state.read_bytes()
        proc = subprocess.run([sys.executable, str(Path(p.__file__)), 'record', 'check', '--state', str(self.state)],
                              text=True, capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result['format_version'], 0)
        self.assertTrue(any(row['severity'] == 'warning' for row in result['findings']))
        new = self.directory / 'migrated.json'
        self.cli('record', 'migrate', '--state', self.state, '--output', new)
        self.assertTrue(self.check(new)['valid'])
        self.assertEqual(self.state.read_bytes(), original)
        self.assertEqual(p.ParagraphRun.load(new, resume=False).state['original_paragraphs'],
                         old['state']['original_paragraphs'])
        self.cli('record', 'check', '--state', self.directory / 'absent.json', code=2)


if __name__ == '__main__':
    unittest.main()
