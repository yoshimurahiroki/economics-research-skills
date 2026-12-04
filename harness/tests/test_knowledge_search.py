"""P03: full-text knowledge search on the authored collection and exported runtime."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'skills/econ-knowledge/scripts/knowledge.py'
SPEC = importlib.util.spec_from_file_location('knowledge', SCRIPT)
knowledge = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(knowledge)


class KnowledgeSearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Generate the current snapshot in memory; exercises both the canonical
        # generation and the actual exported Reader without modifying source files.
        files = knowledge.generate(knowledge.BASE)
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.base = Path(temporary.name)
        for name, data in files.items():
            path = cls.base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (cls.base / 'runtime.json').write_text(json.dumps({
            'projection_version': knowledge.PROJECTION_VERSION,
            'manifest_sha256': knowledge.sha(files['manifest.json'])}), encoding='utf-8')
        cls.reader = knowledge.Reader(cls.base)

    def test_exact_subsection_and_plan(self):
        query = 'city-hinterland migration with a finite utility elasticity'
        result = self.reader.search(None, query, 6)
        first = result['candidates'][0]
        self.assertEqual(result['body_index']['files'], len(self.reader.manifest['units']))
        self.assertEqual(result['bytes'], result['body_index']['bytes'] + sum(row['bytes'] for row in result['files']))
        self.assertEqual(first['id'], 'SPATIAL-02')
        section = first['matched_section']
        self.assertEqual(section['heading'].lower(), query)
        self.assertIn('MC-qse-imperfect-mobility', section['contract_ids'])
        body = (self.base / section['path']).read_bytes()
        self.assertEqual(knowledge.sha(body), section['sha256'])
        lines = body.decode().splitlines()
        self.assertIn(query, lines[section['start_line'] - 1].lower())
        self.assertIn(section['snippet'], lines[section['snippet_line'] - 1])
        self.assertIn('MC-qse-imperfect-mobility', '\n'.join(lines[section['start_line'] - 1:section['end_line']]))
        plan = self.reader.plan(first['plan']['selected_ids'])
        self.assertEqual(first['plan']['required_ids'], plan['required_ids'])
        self.assertIn('MC-qse-imperfect-mobility', first['plan']['contract_ids'])

    def test_question_examples_and_cross_field_results(self):
        cases = {
            'buyer diversion ratio': {'DEMAND-03'},
            'equilibrium physician referral network': {'HEALTH-03', 'CASE-02'},
            'opioid supply restriction prescription substitution': {'HEALTH-03', 'CASE-02'},
            'confounded baseline trends': {'CAUSAL-04', 'CAUSAL-03'},
            '刑事執行 医師 処方': {'HEALTH-03', 'CASE-02'},
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                rows = self.reader.search(None, query, 6)['candidates']
                self.assertTrue(expected <= {row['id'] for row in rows})
                self.assertLessEqual(len(rows), 6)
                if query.startswith('equilibrium'):
                    self.assertTrue(any(row['id'].startswith('NET-') for row in rows))
                    self.assertTrue(any(row.get('related_from') for row in rows))
                if query.startswith('confounded'):
                    self.assertTrue(rows[0]['id'].startswith('CAUSAL-'))
        self.assertEqual(len(self.reader._search_sections), len(self.reader.manifest['units']))

    def test_domain_and_selection(self):
        domain = self.reader.metadata('DEMAND-03')['domain']
        result = self.reader.search(domain, 'buyer diversion ratio', 6)
        self.assertIn('DEMAND-03', [row['id'] for row in result['candidates']])
        self.assertTrue(all(row['domain'] == domain for row in result['candidates']))
        selection = self.base / 'selection.json'
        closure = self.reader.units(['DEMAND-03'])['closure_ids']
        selection.write_text(json.dumps({'spec_version': self.reader.spec_version,
            'manifest_sha256': self.reader.digests['manifest.json'],
            'selected_ids': ['DEMAND-03'], 'closure_ids': closure}), encoding='utf-8')
        try:
            projected = knowledge.Reader(self.base)
            result = projected.search(None, 'buyer diversion ratio', 6)
            self.assertTrue(result['candidates'])
            self.assertTrue({row['id'] for row in result['candidates']} <= set(closure))
            self.assertEqual(set(projected._search_sections), set(closure))
        finally:
            selection.unlink()

    def test_external_body_and_missing_projection(self):
        value = knowledge.external_record({'provider': 'example', 'knowledge_id': 'case',
            'version': '1', 'title': 'Example', 'domain': 'example', 'locator': 'source.md',
            'body': '## Special economic mechanism\nQuasirho choice elasticity.',
            'applicability': ['Example'], 'retrieval': {'tool': 'fixture', 'arguments': {}}})
        external = {'external:example:case': {'value': value, 'reference': {}, 'saved_reference': {}}}
        reader = knowledge.Reader(self.base, external)
        result = reader.search('example', 'quasirho choice elasticity', 6)
        first = result['candidates'][0]
        self.assertEqual(first['id'], 'external:example:case')
        self.assertEqual(first['matched_section']['sha256'], value['body_sha256'])
        # Existing metadata remains available when an exported unit body is missing.
        unit = self.base / reader.manifest['units']['DEMAND-03']['path']
        body = unit.read_bytes()
        unit.unlink()
        try:
            result = knowledge.Reader(self.base).search(None, 'buyer diversion ratio', 6)
            self.assertIn('DEMAND-03', result['body_unavailable_ids'])
            self.assertTrue(result['candidates'])
        finally:
            unit.write_bytes(body)

    def test_metadata_fast_path_and_cli(self):
        reader = knowledge.Reader(self.base)
        result = reader.search(None, 'SPATIAL-02', 6)
        self.assertEqual(result['search_mode'], 'metadata')
        self.assertEqual(result['candidates'][0]['id'], 'SPATIAL-02')
        self.assertFalse(reader._search_sections)
        command = [sys.executable, str(SCRIPT), '--base', str(self.base), 'search',
                   '--query', 'buyer diversion ratio', '--query', 'SPATIAL-02', '--metadata-only']
        result = json.loads(subprocess.check_output(command, text=True, cwd=ROOT))
        self.assertEqual([row['search_mode'] for row in result['searches']], ['metadata', 'metadata'])
        self.assertFalse(any(row['path'].startswith('units/') for row in result['files']))

    def test_one_synonym_source_serves_both_languages(self):
        lexicon = self.reader.semantic('lexicon.json')
        self.assertFalse(hasattr(knowledge, 'ALIASES'))
        self.assertIn(['staggered', '段階導入'], lexicon['synonyms'])
        # A pair that one concept already carries is not stored a second time.
        self.assertNotIn(['demand', '需要'], lexicon['synonyms'])
        for query in ('money demand', '貨幣需要'):
            with self.subTest(query=query):
                self.assertEqual(self.reader.search(None, query, 6)['candidates'][0]['id'], 'MONETARY-07')

    def test_plan_names_only_the_contracts_of_the_chosen_ids(self):
        plan = self.reader.plan(['DEMAND-03'])
        self.assertEqual([row['id'] for row in plan['contracts']], ['MC-pyblp-bertrand'])
        self.assertIn('MC-business-allocation', plan['prerequisite_contract_ids'])
        by_contract = self.reader.plan(['MC-pyblp-bertrand'])
        self.assertEqual([row['id'] for row in by_contract['contracts']], ['MC-pyblp-bertrand'])

    def test_focus_reads_the_named_body_and_lists_prerequisites(self):
        result = self.reader.units(['DEMAND-03'], only=['DEMAND-03'])
        self.assertEqual([row['id'] for row in result['units']], ['DEMAND-03'])
        self.assertEqual(result['prerequisite_ids'][-1], 'DEMAND-02')
        self.assertEqual(result['closure_ids'][-1], 'DEMAND-03')
        command = [sys.executable, str(SCRIPT), '--base', str(self.base), 'plan', 'DEMAND-03', '--read', '--focus']
        view = json.loads(subprocess.check_output(command, text=True, cwd=ROOT))
        self.assertEqual([row['id'] for row in view['units']], ['DEMAND-03'])
        self.assertEqual([row['id'] for row in view['contracts']], ['MC-pyblp-bertrand'])
        self.assertTrue(all(row['type'] in knowledge.PREMISE_RELATIONS for row in view['eligible_relations']))

    def test_contracts_state_a_method_once_and_label_value_kinds(self):
        contracts = {row['id']: row for row in self.reader.semantic('model-contracts.json')['contracts']}
        authored = {row['id']: row for row in json.loads((knowledge.SOURCE_BASE / 'catalog.json').read_text())['model_contracts']}
        collapsed = [key for key, row in authored.items() if 'defined_in' in row]
        self.assertGreaterEqual(len(collapsed), 40)
        for key in collapsed:
            for field in knowledge.CONTRACT_DEFINITION_FIELDS:
                locators = [{k: v for k, v in row.items() if k in ('unit', 'anchor')} for row in contracts[key][field]]
                self.assertEqual(locators, authored[key].get(field, authored[key]['defined_in']))
        self.assertTrue(all(example['value_kind'] == 'worked_example'
                            for row in contracts.values() for example in row['examples']))
        self.assertTrue(all(result['value_kind'] == 'measured'
                            for row in contracts.values() for result in row['results']))

    def test_explicit_contract_must_match_requested_design_and_model(self):
        for method, design, model in (('ols', 'causal', None), ('ols', 'causal', 'cournot'),
                                      ('cournot', 'structural', 'bertrand')):
            with self.assertRaisesRegex(ValueError, 'MC-cournot-fcff requires'):
                self.reader.for_method(method, design, 'contract', model=model,
                                       contract_id='MC-cournot-fcff')
        result = self.reader.for_method('cournot', 'structural', 'contract', model='cournot',
                                        contract_id='MC-cournot-fcff')
        self.assertEqual(result['status'], 'ready')
        self.assertEqual([c['id'] for c in result['contracts']], ['MC-cournot-fcff'])


class ShippedDeliveryTests(unittest.TestCase):
    """The delivered references answer a search and then the body fetch of every candidate."""

    def test_search_then_fetch_for_three_fields(self):
        queries = ('staggered adoption difference in differences', 'tax incidence', 'environmental policy carbon tax')
        for query in queries:
            with self.subTest(query=query):
                search = subprocess.run([sys.executable, str(SCRIPT), 'search', '--query', query, '--limit', '4'],
                                        capture_output=True, text=True, cwd=ROOT)
                self.assertEqual(search.returncode, 0, search.stderr)
                ids = [row['id'] for row in json.loads(search.stdout)['candidates']]
                self.assertTrue(ids)
                fetch = subprocess.run([sys.executable, str(SCRIPT), 'read', *ids],
                                       capture_output=True, text=True, cwd=ROOT)
                self.assertEqual(fetch.returncode, 0, fetch.stderr)

    def test_only_the_current_specification_is_accepted(self):
        self.assertEqual(knowledge.SPEC_VERSION, 'knowledge-v2')
        self.assertFalse(hasattr(knowledge, 'SEMANTIC_VERSION'))


if __name__ == '__main__':
    unittest.main()
