"""Worksheet finish checks accept what the worksheet form asks for (runtime/WORKSHEET.md)."""
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'hooks'))
spec = importlib.util.spec_from_file_location('finish_check', ROOT / 'hooks/check.py')
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

DOTTED = 'models-causal.marginal-quantile-and-counterfactual-distribution-effects'


def worksheet(recorded):
    return ('## 1. Situation and stakes\nFacts and magnitudes: [user] X\n'
            f'## 3. Model\nKnowledge units: {recorded}\n'
            f'## 4. Estimand and identification\nEstimand: QTE [knowledge: {DOTTED}]\n')


class FinishEvidence(unittest.TestCase):
    def problems(self, text):
        return [p for p in check.finish_evidence_problems(check.sections(text), text) if 'Knowledge units' in p]

    def test_dotted_knowledge_id_recorded_whole_passes(self):
        self.assertEqual(self.problems(worksheet(f'[knowledge: {DOTTED}]')), [])

    def test_template_tag_legend_cites_no_unit(self):
        # bind-worksheet --create copies runtime/WORKSHEET.md, whose tag legend writes [knowledge: ID].
        legend = 'Use compact entries and source tags: [user], [knowledge: ID], [data: path].\n'
        self.assertEqual(self.problems(legend + worksheet(f'[knowledge: {DOTTED}]')), [])
        template = (ROOT / 'runtime/WORKSHEET.md').read_text(encoding='utf-8')
        self.assertEqual(self.problems(template + worksheet(f'[knowledge: {DOTTED}]')), [])

    def test_unrecorded_or_suffix_differing_id_is_returned_whole(self):
        for recorded in ('[knowledge: models-causal.other-unit]', f'[knowledge: {DOTTED}-x]'):
            with self.subTest(recorded=recorded):
                found = self.problems(worksheet(recorded))
                self.assertEqual(len(found), 1)
                self.assertIn(DOTTED, found[0])


class RepairOutput(unittest.TestCase):
    def test_long_repair_list_goes_to_a_paged_file(self):
        import json, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            worksheet = Path(tmp) / 'topic.md'
            passages = [{'file': 'report.md', 'line': i, 'rule': 'r', 'text': 'x' * 80} for i in range(200)]
            result = check.spill_passages({'code': 'PROSE_REPAIR', 'worksheet': str(worksheet), 'marked_passages': passages})
            self.assertEqual(result['marked_passage_count'], 200)
            self.assertEqual(result['marked_passages_by_file'], {'report.md': 200})
            self.assertEqual(len(result['marked_passages']), 5)
            saved = Path(result['marked_passages_file']).read_text().splitlines()
            self.assertEqual([json.loads(line)['line'] for line in saved], list(range(200)))
            self.assertLess(len(json.dumps(result)), check.SPILL_CHARS)

    def test_short_result_is_returned_whole(self):
        result = {'code': 'REQUIRED_FIELDS', 'worksheet': '/p/work/t.md', 'marked_passages': []}
        self.assertEqual(check.spill_passages(result), result)

    def test_deep_worksheet_resolves_to_the_project_root(self):
        self.assertEqual(check.project_root(Path('/p/work/a/b/worksheet.md')), Path('/p'))
        self.assertEqual(check.project_root(Path('/p/work/topic.md')), Path('/p'))
        self.assertEqual(check.project_root(Path('/p/work/a/w.md'), {'project': '/q'}), Path('/q'))


def run_registry(root, *args):
    import subprocess
    done = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / 'project_registry.py'), '--root', str(root), *args],
                          capture_output=True, text=True)
    return done.returncode, done.stdout, done.stderr


class AnalysisContractGate(unittest.TestCase):
    def test_contract_mismatch_blocks_finish_with_the_check_command(self):
        import json, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            check.finish_analysis_contract(root, root / 'work/t.md', 's')  # no contract: nothing to check
            (root / 'registry').mkdir()
            (root / 'registry/analyses.json').write_text(json.dumps({'analyses': [{'id': 'M1', 'role': 'main',
                                                                                  'status': 'adopted'}]}))
            with self.assertRaises(check.FinishError) as raised:
                check.finish_analysis_contract(root, root / 'work/t.md', 's')
            result = raised.exception.result
            self.assertEqual(result['code'], 'ANALYSIS_CONTRACT')
            self.assertTrue(any('fill claim' in m for m in result['missing_fields']))
            self.assertIn('project_registry.py', result['check_command'])

    def test_runner_results_without_a_contract_block_finish(self):
        import json, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'results').mkdir()
            (root / 'results/notes.json').write_text(json.dumps({'method': 'x'}))
            (root / 'results/gone.json').symlink_to(root / 'missing.json')
            check.finish_analysis_contract(root, root / 'work/t.md', 's')  # no runner provenance: nothing to check
            (root / 'results/main.json').write_text(json.dumps({'method': 'staggered_did',
                                                                 'provenance': {'spec_sha256': 'abc'}}))
            with self.assertRaises(check.FinishError) as raised:
                check.finish_analysis_contract(root, root / 'work/t.md', 's')
            self.assertEqual(raised.exception.result['code'], 'ANALYSIS_CONTRACT')
            self.assertTrue(any('results/main.json' in m for m in raised.exception.result['missing_fields']))
            rc, out, _ = run_registry(root, 'check')
            self.assertEqual(rc, 1)
            self.assertIn('estimates need an analysis contract', out)

    def test_a_hand_written_estimation_script_needs_the_contract(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'work/p').mkdir(parents=True)
            (root / 'work/p/plot.R').write_text('library(ggplot2)\nggplot(d, aes(x, y))\n')
            check.finish_analysis_contract(root, root / 'work/p/t.md', 's')  # no estimator call
            (root / 'work/p/estimate.R').write_text('library(fixest)\nm <- feols(y ~ x | id, data = d)\n')
            with self.assertRaises(check.FinishError) as raised:
                check.finish_analysis_contract(root, root / 'work/p/t.md', 's')
            self.assertTrue(any('first estimate.R' in m for m in raised.exception.result['missing_fields']))

    def test_a_topic_folder_answers_for_its_own_runner_results(self):
        import json, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'work/a').mkdir(parents=True)
            (root / 'work/b').mkdir(parents=True)
            (root / 'work/b/r.json').write_text(json.dumps({'method': 'staggered_did', 'provenance': {'spec_sha256': 'abc'}}))
            check.finish_analysis_contract(root, root / 'work/t.md', 's')  # topic b's result leaves a root worksheet alone
            check.finish_analysis_contract(root, root / 'work/a/t.md', 's')  # and topic a
            with self.assertRaises(check.FinishError) as raised:
                check.finish_analysis_contract(root, root / 'work/b/t.md', 's')
            self.assertIn(str(root / 'work/b'), raised.exception.result['check_command'])
            self.assertTrue(any(str(root / 'work/b/registry/analyses.json') in m for m in raised.exception.result['missing_fields']))
            (root / 'registry').mkdir()
            (root / 'registry/analyses.json').write_text(json.dumps({'analyses': []}))  # a root contract answers for root results only
            with self.assertRaises(check.FinishError):
                check.finish_analysis_contract(root, root / 'work/b/t.md', 's')
            rc, out, _ = run_registry(root / 'work/b', 'check')
            self.assertEqual(rc, 1)
            self.assertIn('r.json', out)


if __name__ == '__main__':
    unittest.main()
