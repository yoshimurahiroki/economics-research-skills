"""R1: economic manuscript visibility, stable coordinates and review."""
from hashlib import sha256
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from harness import local_checks, slop


POLICY = {'version': '3.0', 'allowlist': [], 'rules': [
    {'id': 'en-probe', 'language': 'en', 'pattern': r'\bdelve\b', 'action': 'flag'},
]}


def has_rule(hit, rule_id):
    """A finding on a span lists every rule that matched it in its breakdown."""
    return rule_id == hit['rule_id'] or any(row['rule_id'] == rule_id for row in hit.get('breakdown', ()))


class AcademicSourceViewTests(unittest.TestCase):
    def test_layout_hash_and_round_trip(self):
        raw = '\ufeff# 推定結果\r\n平均**処置効果**を ATT と記す。 cafe\u0301 &amp; firms.\r\n'
        data = raw.encode('utf-8')
        view = slop.source_view(data, '推定.md', POLICY, genre='paper')
        self.assertEqual(view.raw_sha256, sha256(data).hexdigest())
        self.assertEqual(view.source, raw[1:].replace('\r\n', '\n'))
        self.assertIn('平均処置効果を ATT と記す。 cafe\u0301 & firms.', view.display)
        left = view.display.index('処置効果')
        start, end = view.original_span(left, left + len('処置効果'))
        self.assertEqual(raw[start:end], '処置効果')
        point = view.source.index('処置効果')
        place = view.location(point, point + len('処置効果'))
        self.assertEqual((place['line'], place['column'], place['section'], place['block_kind']),
                         (2, 5, '推定結果', 'body'))
        self.assertEqual((place['raw_start'], place['raw_end']), (start, end))
        self.assertEqual(view.normalized_span(start, end), (point, point + len('処置効果')))
        entity = view.display.index('&')
        self.assertEqual(raw[slice(*view.original_span(entity, entity + 1))], '&amp;')
        newline = view.source.index('\n')
        self.assertEqual(raw[slice(*view.mapping[newline])], '\r\n')
        self.assertEqual(view.metrics['bold']['count'], len('処置効果'))

    def test_markdown_qmd_prose_and_metadata(self):
        source = ('---\ntitle: Quarterly prices\n---\n# Estimates\n'
                  'The **estimated LATE** is reported for [eligible firms](https://example.org/(panel)) '
                  'and [the sample][src]. The coefficient is $\\beta$. '
                  '<span title="delve">Standard errors</span> are clustered [@Angrist1994].[^n]\n\n'
                  '> Sample excludes firms with fewer than 5 employees.\n\n'
                  '- Report the ITT.\n- Report the ATT.\n\n'
                  'Term | Estimate\n--- | ---\nATT | 2.6 pp\n\n'
                  '[^n]: Survey weights are fixed.\n    Alternative standard errors are reported.\n\n'
                  '[src]:\n  https://example.org/source\n  "Study of firms"\n\n'
                  'DOI: 10.1016/j.jeconom.2024.01.001\n'
                  '```{r}\n#| echo: false\ncoef <- 2.6\n```\n')
        view = slop.source_view(source, '推定.qmd', POLICY, genre='report')
        self.assertEqual(view.metrics['document_kind'], 'qmd')
        self.assertEqual(view.metrics['genre'], 'report')
        self.assertIn('eligible firms', view.display)
        self.assertIn('the sample', view.display)
        self.assertIn('Standard errors', view.display)
        for invisible in ('https:', 'delve', 'Angrist1994', '10.1016', 'coef <-', 'title:', '\\beta'):
            self.assertNotIn(invisible, view.display)
        for kind in ('frontmatter', 'heading', 'body', 'quote', 'list', 'table', 'footnote', 'reference', 'code'):
            self.assertIn(kind, view.metrics['by_kind'])
        self.assertEqual(view.metrics['bold']['count'], len('estimatedLATE'))
        self.assertEqual(view.metrics['list_lines']['count'], 2)
        self.assertGreater(view.metrics['quote_chars'], 0)
        self.assertGreater(view.metrics['table_chars'], 0)
        self.assertEqual(view.metrics['by_kind']['code']['visible_chars'], 0)
        for reason in ('doi', 'link_metadata', 'html_tag', 'citation', 'footnote', 'table', 'fence'):
            self.assertIn(reason, view.metrics['excluded'])
        for name in ('https://example.org/(panel)', 'Survey weights', 'ATT | 2.6 pp', 'coef <- 2.6'):
            left = source.index(name)
            self.assertTrue(any(start <= left < end for start, end in view.protected_spans), name)
        position = view.display.index('eligible firms')
        self.assertEqual(source[slice(*view.original_span(position, position + len('eligible firms')))], 'eligible firms')
        self.assertEqual(view.location(source.index('ATT |'), source.index('ATT |') + 3)['block_kind'], 'table')

    def test_tex_sections_formula_label_and_footnotes(self):
        source = ('\\section[Short]{Estimation results}\n'
                  'The \\textbf{local average} effect is estimated. '
                  '\\label{sec:late} \\citep{Angrist1994} \\footnote{The sample excludes minors.}\n'
                  'The coefficient \\(\\beta=2.6\\) is positive. % researcher note\n'
                  '\\begin{equation}\n\\beta=2.6\n\\end{equation}\n'
                  '\\begin{tabular}{lr}\nCoefficient & 2.6 \\\\\n\\end{tabular}\n')
        view = slop.source_view(source, '論文.tex', POLICY)
        self.assertIn('Estimation results', view.display)
        self.assertIn('The local average effect is estimated.', view.display)
        self.assertIn('Coefficient', view.display)
        for hidden in ('Short', 'sec:late', 'Angrist1994', 'minors', 'researcher note', '\\beta', 'tabular'):
            self.assertNotIn(hidden, view.display)
        for fragment in ('\\label{sec:late}', '\\citep{Angrist1994}', '\\footnote{The sample excludes minors.}', '\\(\\beta=2.6\\)'):
            left = source.index(fragment)
            self.assertTrue(any(start <= left and left + len(fragment) <= end for start, end in view.protected_spans), fragment)
        self.assertEqual(view.metrics['by_kind']['equation']['visible_chars'], 0)
        position = view.display.index('local average')
        self.assertEqual(source[slice(*view.original_span(position, position + len('local average')))], 'local average')
        point = source.index('coefficient')
        self.assertEqual(view.location(point, point + 11)['section'], 'Estimation results')
        nested = slop.source_view(r'The \textbf{local \citep{Angrist1994} average} was $10.', 'draft.tex', POLICY)
        self.assertIn('local  average was $10.', nested.display)
        self.assertNotIn('Angrist1994', nested.display)
        self.assertEqual(nested.metrics['bold']['count'], len('localaverage'))
        footnote = slop.source_view('[^n]: Robust.\n', 'draft.md', POLICY)
        self.assertEqual(footnote.display, 'Robust.\n')
        self.assertEqual(footnote.metrics['body_chars'], 0)

    def test_old_detector_and_shared_inspection(self):
        # The old lexical adapter retains the original offsets; its raw-scan criteria
        # have not been expanded by academic table or footnote classification.
        source = ('---\ntitle: delve\n---\n```python\n# delve\n```\n'
                  '> delve\n`delve` $delve$ \\[delve\\] \\begin{equation}delve\\end{equation}\n'
                  '「delve」 \\textbf[delve]{delve}\nhttps://example.org/delve\n'
                  'We delve into demand.\n')
        view = slop.source_view(source, 'draft.md', POLICY)
        for left, right in slop.protected_spans(source, POLICY):
            self.assertTrue(any(start <= left and right <= end for start, end in view.protected_spans))
        found = [(rule['id'], slop.match_span(rule, match)) for rule, match in slop.prose_matches(source, POLICY)]
        self.assertEqual(found, [('en-probe', (source.rindex('delve'), source.rindex('delve') + 5))])
        academic = [(rule['id'], slop.match_span(rule, match))
                    for rule, match in slop.prose_matches(view.source, POLICY, spans=view.protected_spans)]
        self.assertEqual(academic, found)
        # Conservative display inspection catches split markup but retains original
        # source coordinates; the precomputed academic view is reused.
        raw = '\ufeffThe estimate de**lv**e is positive.\r\n$delve$\r\n'.encode('utf-8')
        view = slop.source_view(raw, 'draft.md', POLICY)
        hits = local_checks.scan({'draft.md': raw}, POLICY, inspect=True, source_views={'draft.md': view})
        self.assertEqual(len(hits), 1)
        hit = hits[0]
        self.assertEqual(hit['view'], 'visible')
        self.assertEqual(view.raw[hit['start']:hit['end']], 'de**lv**e')
        self.assertEqual(view.location(*view.normalized_span(hit['start'], hit['end']))['line'], 1)
        legacy_hits = local_checks.scan({'draft.md': raw}, POLICY, inspect=True)
        self.assertEqual(hits, legacy_hits)


class ReadonlyReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'work').mkdir()
        (self.root / 'data').mkdir()
        (self.root / 'private-config').mkdir()

    def cli(self, *args, raw=b'', command='--review'):
        # Run the real parser and reporting path in process to reuse language models.
        output, error = io.StringIO(), io.StringIO()
        argv = [command, '--root', str(self.root), *map(str, args)]
        with patch.object(sys, 'stdin', io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8')):
            with redirect_stdout(output), redirect_stderr(error):
                try:
                    code = slop.main(argv) or 0
                except SystemExit as exc:
                    code = exc.code
        return code, output.getvalue(), error.getvalue()

    def test_file_stdin_utf8_and_original_coordinates(self):
        body = '\ufeff# 推定結果\r\nThe crucial estimate is 2.6 pp. The cru**cial** result uses IV.\r\n'
        raw = body.encode('utf-8')
        path = self.root / 'work/推定結果.qmd'
        path.write_bytes(raw)
        stamp = path.stat().st_mtime_ns
        args = ('--format', 'json', '--genre', 'paper', '--profile', 'specialist')
        code, out, err = self.cli(*args, path)
        self.assertEqual(code, 0, err)
        result = json.loads(out)
        self.assertEqual(result['format_version'], '1.0')
        self.assertEqual(result['mode'], 'read-only')
        self.assertEqual(result['input_sha256'], sha256(raw).hexdigest())
        self.assertEqual(result['rule_version'], '3.0')
        self.assertEqual(len(result['rule_sha256']), 64)
        self.assertEqual(result['genre'], 'paper')
        self.assertEqual(result['profile'], 'specialist')
        self.assertIn('scientific-validity', result['checks']['not_run'])
        hits = [hit for hit in result['candidates'] if has_rule(hit, 'en-crucial')]
        self.assertEqual(len(hits), 2)
        self.assertEqual([(hit['line'], hit['column'], hit['basis']) for hit in hits],
                         [(2, 5, 'source'), (2, 37, 'visible')])
        for hit in hits:
            self.assertEqual(body[hit['raw_start']:hit['raw_end']], hit['original_text'])
            self.assertEqual(hit['section'], '推定結果')
            self.assertTrue(hit['reason'])
        code, stdin, err = self.cli(*args, '--stdin-suffix', '.qmd', '-', raw=raw, command='review')
        self.assertEqual(code, 0, err)
        other = json.loads(stdin)
        self.assertEqual(other['candidates'], result['candidates'])
        self.assertEqual(other['metrics'], result['metrics'])
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), (raw, stamp))
        code, readable, err = self.cli('--format', 'text', path)
        self.assertEqual(code, 0, err)
        self.assertIn('en-crucial', readable)
        self.assertIn('Not run:', readable)
        # Exercise actual stdout encoding, not just the in-process parser.
        completed = subprocess.run([sys.executable, str(Path(slop.__file__).resolve()), '--review',
                                    '--root', str(self.root), '--format', 'json', '-'],
                                   input=raw, capture_output=True)
        self.assertEqual(completed.returncode, 0, completed.stderr.decode('utf-8'))
        self.assertEqual(json.loads(completed.stdout)['input_sha256'], sha256(raw).hexdigest())

    def test_candidate_selected_exit_and_legacy_cli(self):
        path = self.root / 'work/result.md'
        path.write_bytes(b'The crucial estimate is 2.6 pp.\n')
        code, out, err = self.cli('--fail-on', 'flag', '--format', 'json', path)
        self.assertEqual(code, 1, err)
        self.assertGreater(json.loads(out)['counts']['flag'], 0)
        self.assertEqual(self.cli('--fail-on', 'none', path)[0], 0)
        lexicon = self.root / 'private-config/project-lexicon.json'
        lexicon.write_text(json.dumps({'version': 'policy-v1', 'entries': [{
            'id': 'late', 'action': 'definition', 'term': 'LATE', 'kind': 'estimand',
            'positive': 'The target estimand is LATE.', 'negative': 'The target estimand is ATT.',
            'reason': 'Identify the local population.', 'readers': ['general'],
        }]}), encoding='utf-8')
        path.write_bytes(b'The target estimand is LATE.\n')
        code, out, err = self.cli('--profile', 'general', '--fail-on', 'flag', '--format', 'json', path)
        self.assertEqual(code, 0, err)
        report = json.loads(out)
        self.assertEqual(report['lexicon']['version'], 'policy-v1')
        self.assertEqual(report['counts']['review'], 1)
        self.assertEqual(report['candidates'][0]['rule_id'], 'project-term-late')
        self.assertEqual(self.cli('--profile', 'general', '--fail-on', 'review', path)[0], 1)
        self.assertEqual(self.cli('--profile', 'specialist', '--fail-on', 'review', path)[0], 0)
        lexicon.write_text('{"version":"broken","entries":[{}]}', encoding='utf-8')
        code, out, _ = self.cli('--format', 'json', path)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)['lexicon']['diagnostics'][0]['severity'], 'error')
        with redirect_stdout(io.StringIO()) as output:
            self.assertIsNone(slop.main(['count', str(path)]))
        self.assertIn('by_rule', json.loads(output.getvalue()))
        path.write_text('In summary, the price is 20 USD.\n', encoding='utf-8')
        with redirect_stdout(io.StringIO()):
            self.assertEqual(slop.main(['fix', str(path)]), 0)
        self.assertEqual(path.read_text(), 'The price is 20 USD.\n')

    def test_invalid_utf8_paths_and_explicit_library(self):
        self.assertEqual(self.cli('-', raw=b'\xff')[0], 2)
        self.assertEqual(self.cli('-', raw=b'bad\x00text')[0], 2)
        self.assertEqual(self.cli('-', '-', raw=b'estimates')[0], 2)
        self.assertEqual(self.cli('C:estimate.md')[0], 2)
        secret = self.root / 'private-config/credentials.md'
        secret.write_text('confidential', encoding='utf-8')
        (self.root / 'work/alias.md').symlink_to(secret)
        loop = self.root / 'work/loop.md'
        loop.symlink_to(loop)
        hidden = self.root / 'work/.settings'
        hidden.mkdir()
        (hidden / 'draft.md').write_text('confidential', encoding='utf-8')
        for path in (secret, self.root / 'work/alias.md', hidden / 'draft.md', loop):
            code, out, err = self.cli('--format', 'json', path)
            self.assertEqual(code, 2, err)
            self.assertFalse(out)
            self.assertNotIn('confidential', err)
        self.assertEqual(self.cli('--library', self.root / 'private-config', secret)[0], 2)
        with tempfile.TemporaryDirectory() as folder:
            library = Path(folder)
            draft = library / 'review.md'
            draft.write_text('The price is 20 USD.\n', encoding='utf-8')
            (self.root / 'work/outside.md').symlink_to(draft)
            self.assertEqual(self.cli(draft)[0], 2)
            self.assertEqual(self.cli(self.root / 'work/outside.md')[0], 2)
            self.assertEqual(self.cli('--library', library, draft)[0], 0)
        self.assertEqual(self.cli('--format', 'json', 'work/missing.md')[0], 2)

    def test_project_allowance_and_display_only_consultation(self):
        lexicon = self.root / 'private-config/project-lexicon.json'
        lexicon.write_text(json.dumps({'version': 'v1', 'entries': [
            {'id': 'label', 'action': 'allow', 'term': 'crucial', 'rule': 'en-crucial',
             'positive': 'The crucial measure is recorded.', 'negative': 'The elasticity is recorded.',
             'reason': 'Preserve the source label.'},
            {'id': 'late', 'action': 'definition', 'term': 'LATE', 'kind': 'estimand',
             'positive': 'LATE is the target.', 'negative': 'ATT is the target.',
             'reason': 'The reader needs the local population.'},
        ]}), encoding='utf-8')
        raw = b'# Estimates\nThe cru**cial** estimate is not 2.6 pp. L**AT**E is the target.\n'
        code, out, err = self.cli('--format', 'json', '--profile', 'general', '-', raw=raw)
        self.assertEqual(code, 0, err)
        report = json.loads(out)
        self.assertNotIn('en-crucial', {hit['rule_id'] for hit in report['candidates']})
        self.assertTrue(any(hit['rule_id'] == 'en-crucial' and hit['reason'] == 'project-allow'
                            for hit in report['excluded']['whitelist']))
        self.assertTrue(any(has_rule(hit, 'en-affirmative-predicate') for hit in report['candidates']))
        definition = next(hit for hit in report['candidates'] if hit['rule_id'] == 'project-term-late')
        self.assertEqual(definition['original_text'], 'L**AT**E')
        self.assertEqual(raw.decode()[definition['raw_start']:definition['raw_end']], 'L**AT**E')
        self.assertEqual(definition['section'], 'Estimates')
        self.assertFalse(definition['applied'])

    def test_long_manuscript_cold_and_warm_identical(self):
        policy = {'version': '3.0', 'allowlist': [], 'rules': [
            {'id': 'en-probe', 'language': 'en', 'pattern': r'\bcrucial\b', 'action': 'flag'},
            {'id': 'en-review-probe', 'language': 'en', 'pattern': r'\bplacebo\b', 'action': 'review'},
        ]}
        raw = ('# Identification\n\n' + ('The crucial estimate is 2.6 pp. The placebo test uses pre-trends.\n'
                                           'The coefficient is $crucial$.\n\n') * 400).encode('utf-8')
        project = slop.resolve(self.root)
        re.purge()
        slop.local_checks_module.cache_clear()
        start = time.perf_counter()
        cold = slop.review_report(raw, 'paper.md', project, policy=policy)
        cold_time = time.perf_counter() - start
        start = time.perf_counter()
        warm = slop.review_report(raw, 'paper.md', project, policy=policy)
        warm_time = time.perf_counter() - start
        self.assertEqual(cold, warm)
        self.assertEqual(cold['candidate_count'], 800)
        self.assertEqual(len({hit['candidate_id'] for hit in cold['candidates']}), 800)
        self.assertEqual(cold['counts'], {'flag': 400, 'review': 400})
        print(f'Long manuscript {len(raw)} bytes / 800 candidates: cold {cold_time:.3f}s, warm {warm_time:.3f}s',
              file=sys.stderr)
