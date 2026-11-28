"""R07: compare fixed economic documents, not purported human quality scores."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from harness import native_baseline as baseline, slop, slopmine

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = Path(__file__).with_name('fixtures') / 'academic-benchmark.json'
METAPHOR = 'ja-academic-metaphor-verb'
TRANSLATED = 'ja-academic-translated-term'


def corpus():
    return json.loads(FIXTURE.read_text(encoding='utf-8'))


def policies():
    current = deepcopy(slop.dictionary())
    # Local control with the new academic rules withheld. The actual old
    # version can be supplied as a separate policy snapshot in the CLI.
    old = deepcopy(current)
    old['rules'] = [rule for rule in old['rules'] if not rule.get('academic_context')
                    and rule.get('kind') != 'structural']
    old['japanese_prose'].pop('academic_review', None)
    return old, current


class AcademicBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = corpus()
        cls.old, cls.new = policies()
        cls.result = slopmine.benchmark(cls.corpus, cls.old, cls.new)
        cls.documents = {row['id']: row for row in cls.result['documents']}
        cls.standalone = next(group for group in cls.result['summary']
                              if group['variant'] == 'standalone' and group['split'] == 'heldout')

    def test_same_documents_candidates_and_denominators(self):
        self.assertEqual(len(self.documents), len(self.corpus['records']))
        for group in self.result['summary']:
            rows = [r for r in self.documents.values() if
                    (r['source_kind'], r['split'], r['variant']) ==
                    (group['source_kind'], group['split'], group['variant'])]
            for name, result in group['detectors'].items():
                self.assertEqual(result['documents'], len(rows))
                self.assertEqual(result['visible_chars'], sum(r['denominator']['visible_chars'] for r in rows))
                self.assertEqual(result['candidates'], sum(len(loc) for row in rows for loc in row['detectors'][name].values()))
                for row in rows:
                    for locations in row['detectors'][name].values():
                        self.assertTrue(all(0 <= a < b for a, b in locations))
        self.assertEqual(self.result['corpus_sha256'], baseline.json_digest(self.corpus))
        self.assertEqual(self.result['policies']['old']['version'], self.old['version'])
        self.assertNotEqual(self.result['policies']['old']['sha256'], self.result['policies']['new']['sha256'])

    def test_contextual_precision_recall_and_failures(self):
        scores = self.standalone['detectors']
        for rid in (METAPHOR, TRANSLATED):
            naive, old, new = (scores[name]['per_rule'][rid] for name in ('regex', 'old', 'new'))
            self.assertEqual((naive['tp'], naive['fp'], naive['fn'], naive['tn']), (1, 1, 0, 0))
            self.assertEqual((naive['precision'], naive['recall']), (.5, 1))
            self.assertEqual((old['tp'], old['fp'], old['fn'], old['tn']), (0, 0, 1, 1))
            self.assertIsNone(old['precision'])
            self.assertEqual(old['recall'], 0)
            self.assertEqual((new['tp'], new['fp'], new['fn'], new['tn']), (1, 0, 0, 1))
            self.assertEqual((new['precision'], new['recall']), (1, 1))
        self.assertIn({'id': 'theory-vague', 'rule_id': METAPHOR, 'error': 'fn', 'locations': []}, scores['old']['mistakes'])
        # The fixture also includes a missed R8 candidate in a long sentence.
        raw = next(g for g in self.result['summary'] if g['variant'] == 'raw')
        self.assertEqual(raw['detectors']['new']['mistakes'], [
            {'id': 'empirical-raw', 'rule_id': 'ja-pause-comma', 'error': 'fn', 'locations': []}])
        fp = next(r for r in scores['regex']['mistakes'] if r['id'] == 'theory-specific')
        self.assertEqual(fp['error'], 'fp')
        self.assertTrue(fp['locations'])

    def test_only_labeled_document_rules_are_scored(self):
        group = next(g for g in self.result['summary'] if g['split'] == 'train')
        for metrics in group['detectors'].values():
            self.assertIsNone(metrics['labeled_scores'])
            self.assertTrue(all('precision' not in rule for rule in metrics['per_rule'].values()))
        self.assertEqual(self.standalone['detectors']['new']['labeled_scores']['labeled_document_rules'], 10)
        self.assertNotIn('quality_score', self.standalone)
        self.assertTrue(all(g['source_kind'] == 'constructed' for g in self.result['summary']))
        self.assertEqual(self.result['native_reference']['source_kind'], 'human')
        self.assertFalse(self.result['native_reference']['comparable_to_benchmark'])

    def test_meaning_changes_are_separate_from_readability(self):
        changes = {r['revised']: r for r in self.result['revisions']}
        self.assertTrue(changes['empirical-old']['quantity_candidates'])
        self.assertTrue(changes['empirical-old']['citation_and_protection_candidates'])
        # Removing a comma can trigger a scope candidate in the existing
        # quantity inspector. This is an observed false alarm, not a changed value.
        self.assertTrue(all(set(hit['fields']) <= {'scope'} for hit in changes['empirical-new']['quantity_candidates']))
        self.assertEqual(changes['empirical-new']['citation_and_protection_candidates'], [])
        self.assertTrue(changes['empirical-new']['meaning_checks'])
        self.assertEqual(changes['empirical-new']['assessment'], 'human judgment required')
        annotations = self.documents['empirical-old']['annotations']
        self.assertEqual(annotations['meaning']['status'], 'changed')
        self.assertEqual(annotations['sentence_readability']['status'], 'improved')
        self.assertEqual(annotations['document_readability']['status'], 'worse')
        self.assertIsNone(annotations['necessity'])
        self.assertIsNotNone(self.documents['empirical-new']['annotations']['sufficiency'])
        self.assertNotIn('text', json.dumps(changes, ensure_ascii=False).split('"'))

    def test_claim_change_is_not_overridden_by_zero_style_candidates(self):
        raw = {'id': 'a', 'text': 'The subsidy increased employment by 2.6 percentage points.', 'genre': 'paper'}
        revised = {'id': 'b', 'text': 'The subsidy decreased employment by 2.6 percentage points.',
                   'genre': 'paper', 'variant': 'new'}
        report = slopmine.revision_observations(raw, revised)
        self.assertTrue(report['claim_candidates'])
        self.assertEqual(report['assessment'], 'human judgment required')

    def test_reproducible_private_result(self):
        repeated = slopmine.benchmark(self.corpus, self.old, self.new)
        # Another stage-6 package may edit genre_structures.py concurrently.
        self.assertEqual({k: v for k, v in self.result.items() if k != 'engine_sha256'},
                         {k: v for k, v in repeated.items() if k != 'engine_sha256'})
        serialized = json.dumps(self.result, ensure_ascii=False)
        self.assertNotIn(self.corpus['records'][0]['text'], serialized)
        self.assertEqual(self.result['visibility'], 'private')
        self.assertIn('slop.py', self.result['engine_sha256'])
        with tempfile.TemporaryDirectory() as folder:
            dst = Path(folder) / 'result.json'
            slopmine._save_benchmark(dst, self.result)
            self.assertEqual(json.loads(dst.read_text()), self.result)
            with self.assertRaises(FileExistsError):
                slopmine._save_benchmark(dst, {})
        with self.assertRaises(ValueError):
            slopmine._save_benchmark(ROOT / 'quality/native_baseline.json', {})

    def test_human_provenance_and_disjoint_results(self):
        # Synthetic input simulates an authorized human record solely to test
        # the classification path; it is not a human performance observation.
        a, b = deepcopy(self.corpus['records'][3:5])
        b.update(source_kind='human', generation=None, source={'citation': 'mock source', 'version': '1'})
        sample = {'version': 'mock-classification', 'regex': self.corpus['regex'], 'records': [a, b]}
        with self.assertRaises(ValueError):
            baseline.validate_corpus(sample)
        b['source'].update(author='mock author', permission='mock allowed excerpt', permission_confirmed=True)
        result = slopmine.benchmark(sample, self.old, self.new)
        self.assertEqual({g['source_kind'] for g in result['summary']}, {'constructed', 'human'})
        self.assertTrue(all(g['detectors']['new']['documents'] == 1 for g in result['summary']))

    def test_invalid_labels_and_split_are_rejected(self):
        item = deepcopy(self.corpus['records'][3])
        sample = {'version': 'v', 'records': [item]}
        item['labels'][METAPHOR] = 1
        with self.assertRaises(ValueError):
            baseline.validate_corpus(sample)
        item['labels'][METAPHOR] = True
        duplicate = deepcopy(item)
        duplicate.update(id='duplicate', split='train')
        sample['records'].append(duplicate)
        with self.assertRaises(ValueError):
            baseline.validate_corpus(sample)
        # Full unit overlap matters even when the entire document differs.
        item['text'] = '補助政策の変化を家計単位で確認した。'
        duplicate['text'] = item['text'] + '追加の説明である。'
        with self.assertRaises(ValueError):
            baseline.validate_corpus(sample)
        sample['records'].pop()
        item['annotations'] = {'necessity': {'status': 'necessary'}}
        with self.assertRaises(ValueError):
            baseline.validate_corpus(sample)

    def test_matched_generation_uses_fixed_model_settings_seed(self):
        plan = baseline.comparison_plan(version='v1', model='mock-model', model_version='mock-2026-01',
                                        prompt_version='prompts-v1', settings={'temperature': 0}, seed=19,
                                        instructions={arm: 'condition-' + arm for arm in baseline.ARMS},
                                        regex={METAPHOR: '効く'})
        self.assertEqual(len(plan['cells']), 24)
        calls = []
        def fake(prompt, **settings):
            calls.append((prompt, settings))
            return f'Employment estimate {len(calls)} percentage points.'
        generated = baseline.generate_comparison(plan, fake)
        self.assertEqual(len(calls), 96)
        self.assertEqual(len(generated['records']), 96)
        self.assertEqual(len({json.dumps(settings, sort_keys=True) for _, settings in calls}), 1)
        for start in range(0, len(calls), 4):
            raw = generated['records'][start]['text']
            self.assertIn(raw, calls[start + 2][0])
            self.assertIn(raw, calls[start + 3][0])
            self.assertNotIn(raw, calls[start + 1][0])
        self.assertEqual(generated['records'][0]['generation']['seed'], 19)
        generated['records'][1]['generation']['model_version'] = 'different'
        with self.assertRaises(ValueError):
            baseline.validate_corpus(generated)

    def test_holdout_exact_normalized_hash_only(self):
        text = '補助金の受給期間を家計の申告記録で確認した。'
        sample = corpus()
        sample['records'] = [dict(sample['records'][3], text=text, id='heldout-1')]
        index = baseline.holdout_hashes(sample)
        self.assertTrue(index)
        self.assertTrue(all(len(row['sha256']) == 64 for row in index))
        self.assertNotIn(text, json.dumps(index, ensure_ascii=False))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            md = root / 'instructions.md'
            md.write_text('| **補助金の受給期間**を家計の申告記録で確認した！ | example |', encoding='utf-8')
            js = root / 'candidate.json'
            js.write_text(json.dumps({'example': text}), encoding='utf-8')
            py = root / 'example.py'
            py.write_text('SAMPLE = ' + repr(text), encoding='utf-8')
            other = root / 'different.md'
            other.write_text('補助金の受給期間を企業の申告記録で確認した。', encoding='utf-8')
            overlaps = baseline.publication_overlaps(index, [md, js, py, other])
            self.assertEqual({Path(row['path']).name for row in overlaps}, {md.name, js.name, py.name})
            self.assertTrue(all(row['id'] == 'heldout-1' and set(row) == {'path', 'location', 'id'} for row in overlaps))
            self.assertNotIn(text, json.dumps(overlaps, ensure_ascii=False))
            self.assertEqual(baseline.publication_overlaps(index, [other]), [])
            with self.assertRaises(ValueError):
                baseline.publication_overlaps([{'id': 'h', 'sha256': '1234'}], [other])

    def test_mining_reference_excludes_holdout(self):
        docs = [('train-id', 'policy', 'train', {'ja': 'training'}),
                ('heldout-id', 'theory', 'heldout', {'ja': 'private'})]
        with patch.object(slopmine, 'ai_documents', return_value=docs), \
                patch.object(slopmine, 'mine_language', return_value=[{'id': 'gen-ja-demo'}]) as miner:
            result = slopmine.ai_corpus_reference(self.new)
        self.assertEqual(result['documents_by_split'], {'train': 1, 'heldout': 1})
        self.assertFalse(result['applied'])
        self.assertTrue(miner.call_args_list)
        self.assertTrue(all(call.args[1] == docs[:1] for call in miner.call_args_list))
        self.assertNotIn('private', json.dumps(result))

    def test_existing_proposal_engine_uses_constructed_examples(self):
        rows = [r for r in self.corpus['records'] if r['id'] in ('theory-vague', 'reading-vague', 'referee-vague')]
        docs = [(r['id'], r['topic'], 'train', {'ja': r['text']}) for r in rows]
        with tempfile.TemporaryDirectory() as folder, patch.object(slopmine, 'CACHE', Path(folder)), \
                patch.object(slopmine, 'ai_documents', return_value=docs), \
                patch.object(slopmine, 'propose', wraps=slopmine.propose) as propose:
            result = slopmine.ai_corpus_reference(self.new)
        self.assertTrue(propose.called)
        self.assertEqual(result['documents_by_split'], {'train': 3})
        self.assertFalse(result['applied'])

    def test_cli_guard_exit_and_no_leak(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            text = 'The first stage requires a fixed instrument definition.'
            index = root / 'hashes.json'
            index.write_text(json.dumps([{'id': 'h1', 'sha256': baseline.normalized_hash(text)}]))
            path = root / 'public.md'
            path.write_text(text)
            args = [sys.executable, str(ROOT / 'harness/slopmine.py'), 'guard', str(index), str(path)]
            result = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertNotIn(text, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)['overlaps'][0]['id'], 'h1')
            path.write_text('The outcome measure is the wage rate.')
            result = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), {'overlaps': []})


if __name__ == '__main__':
    unittest.main()
