"""R08/R10: complete economic manuscript differences and protected material."""
from contextlib import redirect_stderr, redirect_stdout
from difflib import SequenceMatcher
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import revision_diff as diff
import slop


def compare(old, new, **options):
    return diff.compare_revisions(old, new, **options)


def apply_unified(original, patch_text):
    """Independent zero-context unified diff replay, including missing-newline markers."""
    if not patch_text:
        return original
    lines = patch_text.splitlines(keepends=True)
    if lines[:2] != ['--- old\n', '+++ new\n']:
        raise ValueError('unified headers')
    source = original.splitlines(keepends=True)
    output, cursor, index = [], 0, 2
    while index < len(lines):
        match = re.fullmatch(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@\n', lines[index])
        if not match:
            raise ValueError('unified hunk header')
        start = int(match[1])
        old_count = int(match[2] or 1)
        new_count = int(match[4] or 1)
        if old_count:
            start -= 1
        output.extend(source[cursor:start])
        cursor = start
        index += 1
        counts = {'-': 0, '+': 0}
        while index < len(lines) and not lines[index].startswith('@@ '):
            side, value = lines[index][0], lines[index][1:]
            index += 1
            if index < len(lines) and lines[index] == '\\ No newline at end of file\n':
                value = value[:-1]
                index += 1
            counts[side] += 1
            if side == '-':
                if source[cursor] != value:
                    raise ValueError('patch context differs')
                cursor += 1
            elif side == '+':
                output.append(value)
        if counts != {'-': old_count, '+': new_count}:
            raise ValueError('incorrect hunk length')
    return ''.join(output + source[cursor:])


def protected(report, subkind):
    return [c for c in report['candidates']
            if c['kind'] == 'protected' and c['subkind'] == subkind]


def binding(text, needle, key, **metadata):
    start = text.index(needle)
    return dict(unit_id=key, raw_start=start, raw_end=start+len(needle),
                text=needle, **metadata)


class RevisionDiffTests(unittest.TestCase):
    def assert_lossless(self, old, new, hunks):
        self.assertEqual(diff.apply_hunks(old, hunks), new)
        self.assertEqual(diff.apply_hunks(new, hunks, reverse=True), old)
        # An independent unindexed reference includes every line opcode.
        a, b = old.splitlines(keepends=True), new.splitlines(keepends=True)
        expected = [(op, [i+1, j+1], [k+1, l+1])
                    for op, i, j, k, l in SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
                    if op != 'equal']
        self.assertEqual([(h['op'], h['old']['line_range'], h['new']['line_range']) for h in hunks], expected)
        for h in hunks:
            for side, body in [('old', old), ('new', new)]:
                place = h[side]
                self.assertEqual(body[place['raw_start']:place['raw_end']], place['text'])
                self.assertEqual(''.join(c[side] for c in h['characters']), place['text'])
                cursor = place['raw_start']
                for c in h['characters']:
                    self.assertEqual(c[side+'_start'], cursor)
                    self.assertEqual(c[side], body[cursor:c[side+'_end']])
                    cursor = c[side+'_end']
                self.assertEqual(cursor, place['raw_end'])
            left, right = h['old']['text'], h['new']['text']
            expected_chars = [(op, left[i:j], right[k:l]) for op, i, j, k, l in
                              SequenceMatcher(None, left, right, autojunk=False).get_opcodes()]
            self.assertEqual([(c['op'], c['old'], c['new']) for c in h['characters']], expected_chars)

    def test_full_hunks_crlf_bom_whitespace_table_code_no_final_newline(self):
        old = ('\ufeff# 推定結果\r\n\r\n利益は増加した。  \r\n\r\n'
               '| 係数 | 推定値 |\r\n|---|---|\r\n| ATT | 0.25 |\r\n\r\n'
               '```{r}\r\natt <- 0.25\r\n```\r\n\r\n標準誤差を報告する。')
        new = ('# 推定結果\n\n雇用は増加した。\n'
               '| 係数 | 推定値 |\n|---|---|\n| ATT | 0.35 |\n\n'
               '```{r}\natt <- 0.35\n```\n\n標準誤差を報告する。\n')
        result = compare(old.encode('utf-8'), new.encode('utf-8'), old_path='old.qmd', new_path='new.qmd')
        self.assertEqual(result['inputs']['old'], sha256(old.encode()).hexdigest())
        self.assertEqual(result['inputs']['new'], sha256(new.encode()).hexdigest())
        hunks = json.loads(json.dumps(result['hunks'], ensure_ascii=False))
        self.assert_lossless(old, new, hunks)
        self.assertEqual(apply_unified(old, result['unified_diff']), new)
        self.assertIn('No newline at end of file', result['unified_diff'])
        self.assertTrue(any('ATT' in h['old']['text'] and '0.35' in h['new']['text'] for h in hunks))
        self.assertTrue(any('att <-' in h['old']['text'] for h in hunks))
        with self.assertRaises(ValueError):
            diff.apply_hunks(old.replace('利益', '需要'), hunks)

    def test_disjoint_hunks_location_and_word_delta(self):
        old = '# Design\nEmployment declines.\n\n# Results\nThe estimator uses prices.\n\nWages rise.\n'
        new = '# Design\nEmployment rises.\n\n# Results\nThe estimator uses wages.\n\nWages rise.\n'
        result = compare(old, new)
        hunks = result['hunks']
        self.assert_lossless(old, new, hunks)
        self.assertEqual(apply_unified(old, result['unified_diff']), new)
        self.assertEqual(len(hunks), 2)
        self.assertEqual([h['old']['section'] for h in hunks], ['Design', 'Results'])
        self.assertEqual([h['new']['block_kind'] for h in hunks], ['body', 'body'])
        self.assertIn('decline', hunks[0]['removed_words'])
        self.assertIn('rise', hunks[0]['added_words'])
        self.assertIn('price', hunks[1]['removed_words'])
        self.assertIn('wage', hunks[1]['added_words'])
        human = diff.format_report(result)
        self.assertIn('old [Design; body]', human)
        self.assertIn('new [Results; body]', human)
        self.assertRegex(human, r'(?m)^  (?:replace|insert|delete) .+ -> .+$')

    def test_change_status_not_semantic_equivalence(self):
        body = '# Design\nEmployment rises.\n'
        unchanged = compare(body, body)
        self.assertEqual(unchanged['status'], 'no_change')
        self.assertEqual(unchanged['hunks'], [])
        self.assertEqual(unchanged['execution_status'], 'ok')
        layout = compare(body, body+'\n')
        self.assertEqual(layout['status'], 'changed_no_candidate')
        self.assertEqual(layout['candidate_count'], 0)
        self.assert_lossless(body, body+'\n', layout['hunks'])
        self.assertEqual(apply_unified(body, layout['unified_diff']), body+'\n')
        deleted = compare(body, '# Design\n')
        self.assertEqual(deleted['status'], 'changed')
        self.assertTrue(any(c['subkind']=='sentence_removed' for c in deleted['candidates']))
        self.assertTrue(deleted['format_version'])
        self.assertEqual(apply_unified(body, deleted['unified_diff']), '# Design\n')

    def test_stable_ids_precede_text_similarity_and_claim_markers(self):
        old = 'Employment rises. <!-- c:employment -->\nWages are fixed. <!-- c:wage -->\n'
        new = 'Employment rises. <!-- c:wage -->\nWages are fixed. <!-- c:employment -->\n'
        pairs = compare(old, new)['correspondence']
        marked = [p for p in pairs if p['basis']=='stable_id']
        self.assertEqual(len(marked), 2)
        self.assertTrue(all(p['moved'] for p in marked))
        self.assertTrue(all(p['old'][0]['ids']==p['new'][0]['ids'] for p in marked))
        a, b = 'Exports decline.', 'Imports increase.'
        pair = compare(a, b, old_units=[binding(a, a, 'u1', generation=1)],
                       new_units=[binding(b,b,'u1', generation=2)])['correspondence'][0]
        self.assertEqual(pair['basis'], 'stable_id')
        self.assertEqual(pair['confidence'], 1.0)
        self.assertEqual(pair['new'][0]['generation'], 2)
        with self.assertRaises(ValueError):
            compare(a, b, old_units=[dict(binding(a,a,'u1'), text='wrong version')])

    def test_stable_predecessor_split_merge_and_required_claim_id_loss(self):
        single = 'The treatment lowered prices and increased employment.'
        split = 'The treatment lowered prices. Employment increased.'
        merged = 'Prices fell; employment rose after the treatment.'
        def row(whole, text, uid, **details):
            start = whole.index(text)
            return dict(unit_id=uid, source_span={'start':start, 'end':start+len(text)},
                        text=text, generation=1, **details)
        base = [row(single, single, 's0', claim_ids=['price','employment'])]
        children = [row(split, 'The treatment lowered prices.', 's1', replaces=['s0'], claim_ids=['price']),
                    row(split, 'Employment increased.', 's2', replaces=['s0'], claim_ids=['employment'])]
        successor = [row(merged, merged, 's3', replaces=['s1','s2'], claim_ids=['price','employment'])]
        for old, new, before, after, relation in [(single,split,base,children,'split'), (split,merged,children,successor,'merged')]:
            result = compare(old,new,old_units=before,new_units=after,required_ids=['price','employment'])
            self.assertEqual(len(result['correspondence']), 1)
            pair = result['correspondence'][0]
            self.assertEqual(pair['basis'], 'stable_id')
            self.assertEqual(pair['relation'], relation)
            self.assertFalse(any(c['subkind']=='required_claim_removed' for c in result['candidates']))
        retained = [row(single,single,'s0',claim_ids=['price'])]
        lost = compare(single,single,old_units=base,new_units=retained,required_ids=['employment'])
        hit = next(c for c in lost['candidates'] if c['subkind']=='required_claim_removed')
        self.assertEqual(hit['missing_ids'],['employment'])
        self.assertEqual(hit['severity'],'review')
        self.assertEqual(lost['hunks'],[])

    def test_unregistered_sentence_split_merge_and_move(self):
        single = 'Employment rises after the reform, while wages remain stable.'
        split = 'Employment rises after the reform. Wages remain stable.'
        for old, new, relation in [(single, split, 'split'), (split, single, 'merged')]:
            pairs = compare(old, new)['correspondence']
            self.assertEqual([p['relation'] for p in pairs], [relation])
            self.assertGreaterEqual(pairs[0]['confidence'], .78)
            self.assertEqual(pairs[0]['basis'], 'combined_display')
        old = '# Design\nEmployment rises. Wages remain stable.\n'
        new = '# Design\nWages remain stable. Employment rises.\n'
        pairs = [p for p in compare(old,new)['correspondence'] if p['relation']=='moved']
        self.assertEqual(len(pairs), 2)
        self.assertTrue(all(p['old'][0]['text']==p['new'][0]['text'] for p in pairs))

    def test_deleted_condition_and_summary_distinguish_required_claim(self):
        old = 'The estimate applies only to compliers. The standard error is clustered.'
        new = 'The standard error is clustered.'
        result = compare(old, new)
        condition = next(c for c in result['candidates'] if c['subkind']=='condition_removed')
        self.assertEqual(condition['severity'], 'review')
        self.assertEqual(condition['old']['text'], 'The estimate applies only to compliers.')
        self.assertTrue(condition['hunk_ids'])
        summary = compare(old, new, summary=True)
        self.assertTrue(any(c['subkind']=='condition_removed' and c['intended_summary']
                            and c['severity']=='info' for c in summary['candidates']))
        required = compare(old, new, summary=True, required_ids=['late'],
                           old_units=[binding(old, 'The estimate applies only to compliers.', 'late')])
        self.assertTrue(any(c['subkind']=='required_claim_removed' and c['severity']=='review'
                            for c in required['candidates']))

    def test_structure_heading_levels_and_lists(self):
        old = '# Results\n## Baseline\n- Report the ATT.\n- Report standard errors.\n\nThe sample excludes entrants.\n'
        new = '# Results\n### Baseline\nReport the ATT and standard errors.\n\n\nThe sample excludes entrants.\n'
        result = compare(old,new)
        structures = result['structure']
        self.assertEqual(structures['old']['list_items'], 2)
        self.assertEqual(structures['new']['list_items'], 0)
        self.assertEqual([h['level'] for h in structures['old']['headings']], [1,2])
        self.assertEqual([h['level'] for h in structures['new']['headings']], [1,3])
        self.assertEqual(structures['new']['headings'][1]['section'], 'Results / Baseline')
        self.assertEqual([h['parent_index'] for h in structures['old']['headings']], [None,0])
        self.assertEqual([h['parent_index'] for h in structures['new']['headings']], [None,0])
        self.assertEqual(result['structure_delta']['list_items'], -2)
        self.assertTrue(any(c['subkind']=='heading_level' for c in result['candidates']))

    def test_exact_matcher_long_repeating_sequences_and_ties(self):
        # A longest repeated block has several equal-length candidates. The
        # chosen match must follow SequenceMatcher's earliest-old/earliest-new rule.
        block_a = 'ab' * 280
        block_b = 'cd' * 280
        cases = [(block_a + 'X' + block_b, block_b + 'Y' + block_a),
                 (block_a + 'X' + block_a, 'Z' + block_a + 'Y' + block_a),
                 ('i' + 'abac' * 270 + 'j', 'a' + 'abac' * 235 + 'b' + 'abac' * 35)]
        for left, right in cases:
            self.assertGreater(len(left)*len(right), 1_000_000)
            with self.subTest(length=(len(left),len(right))):
                exact = diff.ExactMatcher(None,left,right,autojunk=False)
                reference = SequenceMatcher(None,left,right,autojunk=False)
                self.assertEqual(exact.find_longest_match(), reference.find_longest_match())
                self.assertEqual(exact.get_opcodes(),reference.get_opcodes())

    def test_full_hunks_long_crlf_to_lf_reference_equivalence(self):
        old = '# Appendix\r\n' + ('Employment is measured annually.\r\n\r\n' * 40)
        new = old.replace('\r\n','\n').replace('Employment', 'Wages', 1)
        views = [slop.source_view(text,'appendix.md') for text in (old,new)]
        self.assertGreater(len(old)*len(new), 1_000_000)
        indexed = diff.full_hunks(*views,indexed=True)
        reference = diff.full_hunks(*views,indexed=False)
        self.assertEqual(indexed,reference)
        self.assertEqual(diff.apply_hunks(old,indexed),new)
        self.assertEqual(apply_unified(old,diff.unified_patch(indexed)),new)

    def test_long_appendix_indexed_and_reference_identical(self):
        sections = ['## Cohort '+str(n)+'\nEmployment is measured annually.\n\nEmployment is measured annually.\n'
                    + f'The sample identifies cohort {n}.\n\n' for n in range(120)]
        old = '# Appendix\n\n' + ''.join(sections)
        new = '# Appendix\n\n' + ''.join(sections[:40] + sections[80:] + sections[40:80])
        new = new.replace('The sample identifies cohort 72.', 'The sample excludes cohort 72.')
        reference = compare(old, new, indexed=False)
        indexed = compare(old, new, indexed=True)
        self.assertEqual(indexed, reference)
        self.assert_lossless(old, new, indexed['hunks'])
        self.assertTrue(any(p['moved'] for p in indexed['correspondence']))

    def test_opt_in_style_candidates_link_to_revision_hunks(self):
        old = 'Review the identification argument. Report the clustered standard error.'
        new = 'Please review the identification argument. Report the clustered standard error.'
        plain = compare(old,new)
        self.assertNotIn('metrics',plain)
        detailed = compare(old,new,genre='mail',profile='academic')
        hit = next(c for c in detailed['candidates'] if c['kind']=='style' and c['subkind']=='honorific_change')
        self.assertTrue(hit['hunk_ids'])
        self.assertTrue(hit['range_refs'])
        self.assertEqual(detailed['metrics']['genre'],'mail')
        self.assertEqual(detailed['metrics']['profile'],'academic')
        self.assertEqual(diff.apply_hunks(old,detailed['hunks']),new)

    def test_cli_status_and_explicit_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = [Path(tmp)/name for name in ('元原稿.md','改稿.md')]
            a.write_text('The estimate applies only to compliers.\n', encoding='utf-8')
            b.write_text('', encoding='utf-8')
            def run(*args):
                with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
                    code = diff.main([str(a),str(b),*args])
                    return code, out.getvalue(), err.getvalue()
            code, out, _ = run('--json')
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)['status'], 'changed')
            self.assertEqual(run('--fail-on', 'review')[0], 1)
            self.assertEqual(run('--fail-on', 'block')[0], 0)
            with patch.object(diff,'compare_revisions', side_effect=RuntimeError('fixture')):
                code, _, err = run()
                self.assertEqual(code, 3)
                self.assertEqual(json.loads(err)['execution_status'], 'execution_error')
            b.write_bytes(b'\xff')
            code, _, err = run()
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(err)['execution_status'], 'input_error')
            self.assertEqual(a.read_bytes(), b'The estimate applies only to compliers.\n')
            self.assertEqual(b.read_bytes(), b'\xff')


class ProtectedRevisionTests(unittest.TestCase):
    def test_protected_math_code_url_doi_and_quote(self):
        old = ('# Estimates\nThe coefficient is $\\beta$. See https://example.org/panel.\n'
               'The regression runs with `cluster(firm)`. DOI: 10.1234/panel.1\n'
               'The statute says 「対象企業に限る」。\n')
        new = ('# Estimates\nThe coefficient is $\\gamma$. See https://example.org/census.\n'
               'The regression runs with `cluster(region)`. DOI: 10.1234/panel.2\n'
               'The statute says 「全企業に適用する」。\n')
        report = compare(old,new)
        for kind in ('math','code','url','doi','quote'):
            hits = protected(report, kind)
            self.assertTrue(hits, kind)
            for hit in hits:
                self.assertTrue(hit['basis'])
                self.assertTrue(hit['hunk_ids'], hit['subkind'])
                self.assertTrue(hit['range_refs'])
                self.assertNotEqual(hit['severity'], 'block')
                for side, body in [('old', old),('new',new)]:
                    if hit.get(side):
                        start, end = hit[side]['raw_start'], hit[side]['raw_end']
                        self.assertTrue(0 <= start < end <= len(body))

    def test_canonical_citation_format_and_source_version_change(self):
        old = 'The identification argument follows [@angrist1994].\n'
        new = 'The identification argument follows (Angrist 1994).\n'
        meta = {'source_id':'angrist-paper','page':'42','version_sha256':'a'*64,'translated':False}
        old_citations = {'[@angrist1994]':meta}
        new_citations = {'(Angrist 1994)':meta}
        same = compare(old,new,old_citations=old_citations,new_citations=new_citations)
        self.assertEqual(protected(same,'citation'),[])
        self.assertFalse(any(c['kind']=='quantity' for c in same['candidates']))
        changed = compare(old,new,old_citations=old_citations,
                          new_citations={'(Angrist 1994)':dict(meta,source_id='different-study')})
        self.assertTrue(protected(changed,'citation'))
        changed_version = compare(old,new,old_citations=old_citations,
                                  new_citations={'(Angrist 1994)':dict(meta,version_sha256='b'*64)})
        self.assertTrue(protected(changed_version,'citation'))

    def test_quote_page_and_translation_metadata_are_evidence_changes(self):
        old = 'The statute specifies 「対象企業に限る」。\n'
        meta = dict(source_id='statute', page='4', version_sha256='a'*64, translated=False)
        revised = compare(old, old, old_citations={'「対象企業に限る」':meta},
                          new_citations={'「対象企業に限る」':dict(meta, page='7', translated=True)})
        hits = protected(revised, 'quote')
        self.assertTrue(hits)
        self.assertEqual(hits[0]['old']['source']['page'], '4')
        self.assertTrue(hits[0]['new']['source']['translated'])
        self.assertEqual(revised['hunks'], [])

    def test_contact_change_mask_and_declared_anonymization(self):
        old = 'Dear Editor A,\nCorresponding author: A. Economist\nEmail: economist@example.org\nAffiliation: Example University\nORCID: 0000-0002-1234-5678\n'
        new = 'Dear Editor B,\nCorresponding author: B. Economist\nEmail: coauthor@example.org\nAffiliation: Example Institute\nORCID: 0000-0002-1234-5679\n'
        report = compare(old,new)
        hits = protected(report,'contact')
        self.assertTrue(hits)
        candidate_text = json.dumps(hits, ensure_ascii=False)
        human = diff.format_report(report)
        for secret in ('economist@example.org','coauthor@example.org','A. Economist','B. Economist',
                       'Example University','Example Institute','0000-0002-1234-5678', '0000-0002-1234-5679', 'Editor A', 'Editor B'):
            self.assertNotIn(secret,candidate_text)
            self.assertNotIn(secret,human)
        self.assertIn('[masked]',human)
        self.assertRegex(human,r'(?m)^  (?:replace|insert|delete) .+ -> .+$')
        self.assertEqual(diff.apply_hunks(old,report['hunks']),new)
        blinded = compare(old,'# Author information removed for blind review\n',anonymized=True)
        self.assertTrue(any(c.get('intentional') and c['severity'] in ('info','information')
                            for c in protected(blinded,'contact')))

    def test_bold_boundary_candidate_not_a_rewrite(self):
        old = 'The estimated **ATT** is positive.\n'
        new = 'The estimated **ATT is positive.\n'
        report = compare(old,new)
        hits = protected(report,'bold_boundary')
        self.assertTrue(hits)
        self.assertTrue(all(c['hunk_ids'] for c in hits))
        self.assertEqual(diff.apply_hunks(old,report['hunks']),new)
        self.assertFalse(any(c['severity']=='block' for c in hits))


if __name__ == '__main__':
    unittest.main()
