"""R12/R13/R15: economic claim candidates and annotation-backed meaning review."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import claim_record as claims
import revision_diff
import sentence_annotation as sentence


def aligned(old, new):
    # Stable IDs keep substantive edits paired even when wording changes greatly.
    def row(text):
        return dict(unit_id='s1', kind='sentence', raw_start=0, raw_end=len(text), text=text)
    return revision_diff.compare_revisions(old, new, old_units=[row(old)], new_units=[row(new)])


def subkinds(report):
    return {row['subkind'] for row in report['candidates']}


def check(old, new, **options):
    return claims.compare_revision_claims(aligned(old, new), **options)


def unit(uid, text, *, claims=('c1',), sources=('src1',)):
    return dict(unit_id=uid, kind='sentence', text=text, separator='', attributes={},
                claim_ids=list(claims), source_refs=list(sources))


def registered(body, state, claim_ids=None):
    value = sentence.current(state)
    cursor, rows = 0, []
    for uid in value['order']['p1']:
        row = value['units'][uid]
        start = body.index(row['text'], cursor)
        cursor = start + len(row['text'])
        rows.append(dict(unit_id=uid, text=row['text'], raw_start=start, raw_end=cursor,
                         replaces=row['replaces'], claim_ids=claim_ids or row['claim_ids']))
    return rows


class RoleAndPolarityTests(unittest.TestCase):
    def test_subject_object_and_embedded_reversal(self):
        for before, after in [
            ('企業が家計へ転嫁する。', '家計が企業へ転嫁する。'),
            ('政策が企業に家計価格を変更させる。', '企業が政策に家計価格を変更させる。'),
            ('Firms pass costs to households.', 'Households pass costs to firms.'),
        ]:
            with self.subTest(before=before):
                report = check(before, after)
                self.assertIn('role_reversal', subkinds(report))
                row = next(c for c in report['candidates'] if c['subkind'] == 'role_reversal')
                self.assertEqual(row['old_ids'], ['s1'])
                self.assertEqual(row['new_ids'], ['s1'])
                self.assertEqual(row['old'][0]['text'], before)
                self.assertEqual(row['new'][0]['raw_end'], len(after))
                self.assertLess(row['confidence'], 1)
                self.assertFalse(report['contradictions'])

    def test_word_order_alias_and_double_negative(self):
        for before, after, options in [
            ('企業が家計へ転嫁する。', '家計へ企業が転嫁する。', {}),
            ('上場会社が家計へ転嫁する。', '企業が家計へ転嫁する。', {'aliases': {'上場会社': '企業'}}),
            ('企業は増えないわけではない。', '企業は増える。', {}),
            ('Research assistantが推定した。', 'RAが推定した。', {'aliases': {'research assistant': 'RA'}}),
        ]:
            with self.subTest(before=before):
                self.assertFalse(subkinds(check(before, after, **options)) & {'actor', 'role_reversal', 'polarity', 'actor_ambiguous'})

    def test_negation_and_group_polarity(self):
        for before, after in [
            ('帰無仮説を棄却しない。', '帰無仮説を棄却する。'),
            ('処置群は増えない。対照群は増える。', '処置群は増える。対照群は増えない。'),
            ('短期は増えない。長期は増える。', '短期は増える。長期は増えない。'),
        ]:
            with self.subTest(before=before):
                self.assertIn('polarity', subkinds(check(before, after)))
        self.assertFalse(check('企業は増える。', '企業は増える。')['candidates'])

    def test_topic_polarity_migration_and_pure_reordering(self):
        for left, right in [('処置群', '対照群'), ('短期', '長期')]:
            old = f'{left}は増えない。{right}は増える。'
            changed = f'{left}は増える。{right}は増えない。'
            reordered = f'{right}は増える。{left}は増えない。'
            report = claims.compare_revision_claims(revision_diff.compare_revisions(old, changed))
            migration = next(c for c in report['candidates'] if c['subkind'] == 'polarity_migration')
            self.assertEqual(migration['before'], {left: 'negative', right: 'positive'})
            self.assertEqual(migration['after'], {left: 'positive', right: 'negative'})
            report = claims.compare_revision_claims(revision_diff.compare_revisions(old, reordered))
            self.assertNotIn('polarity_migration', subkinds(report))
            self.assertNotIn('polarity', subkinds(report))

    def test_topic_role_mapping_and_contrast(self):
        before = '短期では企業が家計へ転嫁する。長期では家計が企業へ転嫁する。'
        after = '短期では家計が企業へ転嫁する。長期では企業が家計へ転嫁する。'
        self.assertTrue(subkinds(check(before, after)) & {'role_reversal', 'topic_association'})
        report = check('効率ではなく公平。', '公平ではなく効率。')
        self.assertIn('contrast_reversal', subkinds(report))

    def test_question_origin_function_and_insertion(self):
        for before, after, expected in [
            ('識別できるか？', '識別できる。', 'function'),
            ('著者は増えると報告した。', '本稿では増える。', 'attribution'),
            ('理論は増加を予測する。', '推定結果は増加を示す。', 'function'),
            ('査読者へのお願いです。', '掲載を決定した。', 'function'),
            ('推定した。', 'RAが推定した。', 'actor'),
            ('増える。', '増えない。', 'actor_ambiguous'),
        ]:
            with self.subTest(before=before):
                self.assertIn(expected, subkinds(check(before, after)))

    def test_authority_scoped_reference_not_global_permission(self):
        brief = {'audience_context': {'author_role': {'value': 'RA', 'provenance': 'explicit', 'source_ref': 'brief'}}}
        old, new = 'RAが追加分析を提案した。', 'RAが追加分析を決定した。'
        self.assertIn('authority', subkinds(check(old, new, brief=brief)))
        refs = [{'source_id': 'minutes-v1', 'supports': 'decision', 'sentence_ids': ['s2']}]
        self.assertIn('authority', subkinds(check(old, new, brief=brief, decision_refs=refs)))
        refs[0]['sentence_ids'] = ['s1']
        self.assertNotIn('authority', subkinds(check(old, new, brief=brief, decision_refs=refs)))
        referee = {'audience_context': {'author_role': {'value': 'referee', 'provenance': 'explicit', 'source_ref': 'brief'}}}
        self.assertIn('authority', subkinds(check('著者の分析は未確認。', '未公開の分析を確認した。', brief=referee)))


class IdentificationAndModalityTests(unittest.TestCase):
    def test_marker_families(self):
        cases = [
            ('追加分析を検討する。', '追加分析に感謝する。', 'emotion'),
            ('効果の可能性がある。', '効果は確実である。', 'certainty'),
            ('効果を示唆する。', '効果がある。', 'certainty'),
            ('未推定の係数。', '推定済みの係数。', 'status'),
            ('分析を検討する。', '分析を約束する。', 'commitment'),
            ('推定を約束する。', '全標本の推定を約束する。', 'commitment'),
            ('内点解を保証する。', '全企業の解を保証する。', 'guarantee'),
            ('相関を確認した。', '因果効果を確認した。', 'evidence_kind'),
            ('政策実施後に観測した。', '政策が変化を引き起こした。', 'evidence_kind'),
            ('申請資格がある。', '実行可能である。', 'permission'),
            ('年齢および所得で割り付ける。', '年齢または所得で割り付ける。', 'choice'),
            ('割付けはいずれか一方。', '割付けは両方。', 'choice'),
            ('除外制約は必要条件。', '除外制約は十分条件。', 'obligation'),
            ('検定は義務。', '検定は任意。', 'obligation'),
            ('全企業が増える。', '一部企業が増える。', 'quantifier'),
            ('LATEは局所平均処置効果。', '全標本の平均処置効果。', 'quantifier'),
            ('中小企業での推定。', '企業での推定。', 'scope'),
        ]
        for before, after, expected in cases:
            with self.subTest(before=before, expected=expected):
                self.assertIn(expected, subkinds(check(before, after)))

    def test_identification_condition_removal_and_precision(self):
        for condition in ('平行トレンド', 'SUTVA', '排除制約', '内点解', '価格が一定', '外生性', '共通サポート', '外的妥当性'):
            with self.subTest(condition=condition):
                result = check(condition + 'を仮定すると、処置群は増える。', '処置群は増える。')
                self.assertIn('condition', subkinds(result))
                self.assertFalse(result['contradictions'])
        report = check('効果の可能性がある。標準誤差は0.2。', '効果は確実である。信頼区間は0.1から0.5。')
        self.assertTrue({'certainty', 'precision'} <= subkinds(report))

    def test_unmatched_condition_and_causal_assertion(self):
        report = claims.compare_revision_claims({
            'correspondence': [
                {'old': [], 'new': [dict(kind='sentence', text='政策が因果効果を引き起こした。', ids=['new'])],
                 'confidence': 0, 'relation': 'added'},
                {'old': [dict(kind='sentence', text='平行トレンドを仮定する。', ids=['old'])], 'new': [],
                 'confidence': 0, 'relation': 'removed'},
            ]})
        self.assertTrue({'condition', 'evidence_kind'} <= subkinds(report))
        self.assertFalse(report['contradictions'])

    def test_condition_relocation_requires_scope_review(self):
        old = '平行トレンドを仮定すると、処置群は増える。'
        new = '処置群は増える。\n\n平行トレンドを仮定する。'
        left = dict(unit_id='s1', text=old, raw_start=0, raw_end=len(old))
        a, b = new.split('\n\n')
        right = [dict(unit_id='s1', text=a, raw_start=0, raw_end=len(a)),
                 dict(unit_id='s2', text=b, raw_start=len(a)+2, raw_end=len(new))]
        result = claims.compare_revision_claims(revision_diff.compare_revisions(old, new, old_units=[left], new_units=right))
        loss = next(row for row in result['candidates'] if row['subkind'] == 'condition' and row['old'])
        self.assertEqual(loss['possible_relocation'], [{'condition': ['parallel_trends'], 'new_ids': ['s2']}])
        self.assertIn('condition_scope', subkinds(result))


class MeaningReviewTests(unittest.TestCase):
    def test_real_w2_split_retains_claim_source_identity_and_review(self):
        old = '平行トレンドを仮定すると、処置群は増える。'
        original = sentence.new_state(['p1'], units=[unit('old', old)], order={'p1': ['old']})
        a, b = '処置群は増える。', '平行トレンドを仮定する。'
        split = sentence.apply_change(original, {'op': 'replace', 'unit_ids': ['old'],
                    'units': [unit('new1', a), unit('new2', b)], 'reason': 'split to test condition scope'},
                    expected_sha256=sentence.state_hash(original))
        new = a + b
        report = revision_diff.compare_revisions(old, new, old_units=registered(old, original), new_units=registered(new, split))
        result = claims.review_revision_meaning(report, old_annotations=original, new_annotations=split)
        group = result['comparisons'][0]
        self.assertEqual(group['relation'], 'split')
        self.assertEqual(group['old_ids'], ['old'])
        self.assertEqual(group['new_ids'], ['new1', 'new2'])
        self.assertEqual(group['claim_ids'], [['c1'], ['c1']])
        self.assertTrue({'claim_ids', 'source_refs'}.isdisjoint(subkinds(result)))
        self.assertEqual(group['meaning']['population_conditions']['status'], 'ambiguous')
        self.assertIn('condition_scope', subkinds(result))
        json.dumps(result, ensure_ascii=False)

    def test_observed_author_claim_differs_from_adopted_not_inferred(self):
        old, new = '企業の雇用は減る。', '企業の雇用は増える。'
        adopted = {'c1': {'id': 'c1', 'polarity': 'negative', 'sources': [{'id': 'table-v1'}]}}
        def annotate(body, origin, polarity):
            return sentence.import_manuscript(body, reports=[dict(paragraph_id='p1', text=body,
                origin=origin, reporter='author', intent={'polarity': polarity, 'claim_ids': ['c1']},
                observed={'polarity': polarity})])
        before = annotate(old, 'author-stated', 'negative')
        for origin, count in [('inferred', 0), ('author-stated', 1)]:
            with self.subTest(origin=origin):
                after = annotate(new, origin, 'positive')
                diff = revision_diff.compare_revisions(old, new, old_units=registered(old, before, ['c1']),
                                                       new_units=registered(new, after, ['c1']))
                result = claims.review_revision_meaning(diff, old_annotations=before, new_annotations=after, adopted_claims=adopted)
                self.assertEqual(len(result['contradictions']), count)
                self.assertTrue(all(row['severity'] == 'review' for row in result['candidates']))
                if count:
                    self.assertEqual(result['contradictions'][0]['field'], 'polarity')
                    self.assertEqual(result['comparisons'][0]['meaning']['relation']['status'], 'changed')
                else:
                    self.assertEqual(result['comparisons'][0]['meaning']['relation']['status'], 'ambiguous')

    def test_unknown_original_pending_and_editor_questions_are_not_truncated(self):
        old, new = '処置群の係数は未推定。', '全企業で大幅な厚生改善を保証する。'
        result = check(old, new)
        self.assertIn('original_pending', {row['origin'] for row in result['unresolved']})
        self.assertIn('editor_unknown', {row['origin'] for row in result['unresolved']})
        self.assertGreaterEqual(len(result['unresolved']), 5)
        self.assertEqual([row['priority'] for row in result['unresolved']],
                         sorted(row['priority'] for row in result['unresolved']))
        self.assertFalse(result['contradictions'])

    def test_machine_only_zero_is_not_semantic_approval(self):
        diff = aligned('企業が家計へ転嫁する。', '家計へ企業が転嫁する。')
        result = claims.review_revision_meaning(diff)
        self.assertFalse(result['candidates'])
        checks = result['comparisons'][0]['meaning']
        self.assertEqual(checks['actor']['status'], 'ambiguous')
        self.assertEqual(checks['actor']['visual'], 'not-run')
        judgment = {'s1|s1|actor': {'status': 'preserved', 'method': 'author',
                                      'reviewer': 'PI', 'evidence': 'same economic roles'}}
        checks = claims.review_revision_meaning(diff, judgments=judgment)['comparisons'][0]['meaning']
        self.assertEqual(checks['actor']['status'], 'preserved')
        self.assertEqual(checks['actor']['author'], 'reviewed')
        self.assertEqual(checks['relation']['status'], 'ambiguous')


class RevisionGenrePreservationTests(unittest.TestCase):
    """R17: select the existing genre, then compare research-specific invariants."""

    def _compare(self, genre, old, new, *, old_path='draft.md', new_path='draft.md', **options):
        import genre_structures
        import revision_diff

        selection = genre_structures.resolve_template(genre, 'empirical')
        self.assertEqual(selection['genre'], genre)
        checks = genre_structures.check_applicability(
            genre, ['quantity_preservation', 'scientific_conditions', 'result_trace'],
            selection=selection)
        self.assertEqual(set(checks['applicable']),
                         {'quantity_preservation', 'scientific_conditions', 'result_trace'})
        return revision_diff.compare_revisions(
            old, new, genre=genre, old_path=old_path, new_path=new_path, **options)

    def _semantic_pair(self, genre, old, good, bad, kinds, *, brief=None):
        import claim_record

        def inspect(new):
            # Bind both sentences to the same existing W2 sentence ID.
            registered = dict(old_units=[dict(unit_id='s-revision', start=0, end=len(old),
                                               kind='sentence', text=old)],
                              new_units=[dict(unit_id='s-revision', start=0, end=len(new),
                                               kind='sentence', text=new)])
            report = self._compare(genre, old, new, **registered)
            result = claim_record.compare_revision_claims(report, brief=brief)
            return {candidate['subkind'] for candidate in result['candidates']}
        self.assertFalse(inspect(good) & set(kinds), 'the preservation example must not generate this drift')
        changed = inspect(bad)
        self.assertTrue(changed & set(kinds), f'{genre}: expected drift {kinds}, got {changed}')

    def _artifact_pair(self, genre, old, good, bad, *, selector, **options):
        clean = self._compare(genre, old, good, **options)
        changed = self._compare(genre, old, bad, **options)
        self.assertFalse([row for row in clean['candidates'] if selector(row)])
        self.assertTrue([row for row in changed['candidates'] if selector(row)])

    def test_paper_scientific_conditions_and_precision(self):
        self._semantic_pair(
            'paper',
            '平行トレンドを仮定すると、処置群の就業率への効果は2.6ポイントと推定される。',
            '平行トレンドを仮定すると、処置群の就業率への効果は2.6ポイントと推定される．',
            '処置群の就業率への効果は2.6ポイントと推定される。',
            {'condition'})
        self._artifact_pair(
            'paper',
            'LATE is 2.6 pp (SE 0.7 pp). The estimate is reported in [@study2020].',
            'LATE is 2.6 pp (SE 0.7 pp). The study reports the estimate in [@study2020].',
            'LATE is 2.6 pp (SE 0.4 pp). The estimate is reported in [@study2021].',
            selector=lambda row: row['kind'] in {'quantity', 'protected'})

    def test_slide_frame_and_designated_summary_preserved(self):
        import hashlib
        cases = [
            ('seminar', 'deck.tex',
             '\\begin{frame}{Summary}\nLATE among compliers is 2.6 pp.\n\\end{frame}\n',
             '\\begin{frame}{Summary}\nThe LATE among compliers is 2.6 pp.\n\\end{frame}\n',
             '\\begin{frame}{Conclusion}\nLATE among compliers is 2.6 pp.\n\\end{frame}\n',
             '\\begin{frame}{Summary}'),
            ('short_talk', 'deck.qmd',
             '## Summary\n\nLATE among compliers is 2.6 pp.\n',
             '## Summary\n\nThe LATE among compliers is 2.6 pp.\n',
             '## Conclusion\n\nLATE among compliers is 2.6 pp.\n', '## Summary'),
            ('reading_deck', 'deck.md',
             '---\nmarp: true\n---\n# Summary\n\nLATE among compliers is 2.6 pp.\n',
             '---\nmarp: true\n---\n# Summary\n\nThe LATE among compliers is 2.6 pp.\n',
             '---\nmarp: true\n---\n# Conclusion\n\nLATE among compliers is 2.6 pp.\n',
             '# Summary'),
        ]
        for genre, path, old, good, bad, fixed in cases:
            with self.subTest(genre=genre):
                contract = {'fixed': [{'id': 'summary-frame', 'text': fixed,
                                       'sha256': hashlib.sha256(fixed.encode()).hexdigest()}]}
                self._artifact_pair(
                    genre, old, good, bad, old_path=path, new_path=path, contract=contract,
                    selector=lambda row: row['subkind'] == 'fixed' and row['severity'] == 'block')

    def test_proposal_for_decision_and_cost(self):
        self._semantic_pair(
            'proposal', 'RAは政策案の採択を提案した。', 'RAは政策案の採択を提案した．',
            'RAは政策案の採択を決定した。', {'function', 'authority', 'status'})
        self._artifact_pair(
            'proposal', '事業期間は2年、政策費用は200万円である。', '事業期間は2年で、政策費用は200万円である。',
            '事業期間は3年、政策費用は100万円である。', selector=lambda row: row['kind'] == 'quantity')

    def test_meeting_proposal_is_not_adopted_decision(self):
        self._semantic_pair(
            'research_meeting', 'RAは追加推定を提案した。', 'RAは追加推定を提案した．',
            'RAは追加推定を決定した。', {'function', 'authority', 'status'})

    def test_replication_command_order_seed_and_version(self):
        old = 'Run the commands in sequence.\n\n```sh\npython prepare.py\npython estimate.py --seed 17 --version 2\n```\n'
        good = old.replace('Run the commands in sequence.', 'Run these commands in order.')
        bad = old.replace('python prepare.py\npython estimate.py --seed 17 --version 2',
                          'python estimate.py --seed 18 --version 3\npython prepare.py')
        self._artifact_pair('replication_readme', old, good, bad,
                            selector=lambda row: row['kind'] == 'protected' and row['subkind'] == 'code')

    def test_technical_explanation_protects_parameters_and_commands(self):
        old = 'Set `bandwidth=0.25` in the RD estimator. The equation is $y=\\alpha+\\beta D$.'
        good = 'For the RD estimator, set `bandwidth=0.25`. The equation is $y=\\alpha+\\beta D$.'
        bad = 'Set `bandwidth=0.5` in the RD estimator. The equation is $y=\\alpha-\\beta D$.'
        self._artifact_pair('reading_notes', old, good, bad,
                            selector=lambda row: row['kind'] == 'protected' and row['subkind'] in {'code', 'math'})

    def test_incident_observation_time_and_hypothesis(self):
        self._semantic_pair(
            'incident_report', '推定失敗の原因はメモリ不足かもしれない。', '推定失敗の原因はメモリ不足かもしれない．',
            '推定失敗の原因はメモリ不足である。', {'certainty', 'evidence_kind'})
        self._artifact_pair(
            'incident_report', '09:40に推定失敗を観測した。', '09:40に推定失敗を観測した．',
            '09:20に推定失敗を観測した。', selector=lambda row: row['kind'] == 'quantity')

    def test_institution_preserves_qualification_and_effective_date(self):
        self._semantic_pair(
            'institution_note', '申請は任意である。', '申請は任意である．',
            '申請は義務である。', {'obligation'})
        import hashlib

        old = '2024年4月1日施行。給付対象は小規模企業とする。'
        fixed = '2024年4月1日施行。'
        contract = {'fixed': [{'id': 'effective-date-clause', 'text': fixed,
                               'sha256': hashlib.sha256(fixed.encode()).hexdigest()}]}
        self._artifact_pair(
            'institution_note', old, '2024年4月1日施行。給付対象は小規模企業である。',
            '2024年4月1日公布。給付対象は小規模企業とする。',
            contract=contract, selector=lambda row: row['subkind'] == 'fixed' and row['severity'] == 'block')

    def test_coauthor_and_referee_status_and_addressee(self):
        self._semantic_pair(
            'referee_correspondence', '頑健性検定は未実施である。', '頑健性検定は未実施である．',
            '頑健性検定は実施済みである。', {'status'})
        self._artifact_pair(
            'coauthor_request',
            '田中先生\n\n頑健性検定を4月10日までにお願いします。\n',
            '田中先生\n\n頑健性検定を4月10日までにお願いいたします。\n',
            '山田先生\n\n頑健性検定を4月11日までにお願いします。\n',
            selector=lambda row: row['kind'] == 'protected' and row['subkind'] == 'contact')

    def test_correspondence_honorific_direction(self):
        brief = {'original_request': '共同著者宛の研究連絡の推敲', 'authority': '既稿の表現のみ',
                 'purpose': '追加推定の確認', 'reader': '田中先生',
                 'credited_author': 'RA', 'authorized_voice': 'RA本人',
                 'audience_context': {
                     'author_role': {'value': 'RA', 'provenance': 'explicit', 'source_ref': 'request'},
                     'recipient_role': {'value': '田中先生', 'provenance': 'explicit', 'source_ref': 'request'}}}
        self._semantic_pair(
            'coauthor_request', '私は推定表を拝見します。', '私は推定表を拝見します．',
            '私は推定表をご覧になります。', {'honorific_direction'}, brief=brief)
        self._semantic_pair(
            'coauthor_request', '先生が推定表をご覧になる。', '先生が推定表をご覧になる．',
            '先生が推定表を拝見する。', {'honorific_direction'}, brief=brief)
        self._semantic_pair(
            'coauthor_request', '田中先生\n頑健性検定をお願いします。',
            '田中先生\n頑健性検定をお願いいたします。',
            '山田先生\n頑健性検定をお願いします。', {'recipient_mismatch'}, brief=brief)

    def test_research_diary_does_not_generalize_observation(self):
        self._semantic_pair(
            'public_column', '一部の企業では賃金が上がった。', '一部の企業では賃金が上がった．',
            'すべての企業では賃金が上がった。', {'quantifier'})

if __name__ == '__main__':
    unittest.main()
