"""Literature investigation contracts on economic questions and original source states."""
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research_task import (EXPLORE_EXAMPLE, LITERATURE_COLUMNS, load_literature_contract,
                           select_literature_mode, validate_exploration, validate_literature_contract)


def stopping(reason, unresolved, rationale):
    return dict(reason=reason, unresolved_issue_ids=unresolved, rationale=rationale,
                additional_search_value='May alter the eligible worker population',
                additional_search_cost='Need the official historical edition')


def case():
    conditions = dict(population='retail workers', policy='minimum wage increase', institution='New Jersey',
                      identification_variation='state-border variation', estimand='ATT', outcome='employment')
    questions = [
        dict(issue_id='E1', user_condition='; '.join(conditions.values()),
             estimand='ATT on employment', required_evidence='causal_effect;identification', status='settled',
             passage_id='P1;P2', unresolved_reason=''),
        dict(issue_id='E2', user_condition=conditions['policy'], estimand='workers covered by the statute',
             required_evidence='institution_scope', status='open', passage_id='',
             unresolved_reason='The effective text was not publicly accessible'),
    ]
    source = dict(source_id='S1', issue_ids=['E1'], url='https://example.org/paper', source_type='working_paper',
                  evidence_role='original_estimate', status='adopted', document_id='D1', raw_sha256='a' * 64)
    law = dict(source_id='S2', issue_ids=['E2'], url='https://example.org/law', source_type='legislation',
               evidence_role='official_definition', status='unreachable', unreachable_reason='login required',
               alternate_urls=['https://example.org/official-archive'])
    passages = [dict(passage_id='P1', source_id='S1', locator='p. 12, Table 2', evidence_type='causal_effect'),
                dict(passage_id='P2', source_id='S1', locator='p. 4, Equation 1', evidence_type='identification')]
    rounds = [
        dict(round=0, planned_routes=['index'], route_results=[dict(route_id='index', status='searched', candidate_ids=['S1', 'S2'])],
             delegations=[dict(task_id='retriever-0', status='completed')],
             source_states={'S1': 'candidate', 'S2': 'candidate'}, unretrieved_ids=['S1', 'S2']),
        dict(round=1, planned_routes=['original', 'legal-archive', 'local-language'],
             route_results=[dict(route_id='original', status='searched', candidate_ids=['S1']),
                            dict(route_id='legal-archive', status='failed', candidate_ids=['S2'], reason='Login required'),
                            dict(route_id='local-language', status='zero', candidate_ids=[])],
             delegations=[dict(task_id='retriever-1', status='completed')],
             source_states={'S1': 'adopted', 'S2': 'unreachable'}, unretrieved_ids=['S2']),
    ]
    contract = dict(task_id='minimum-wage', purpose='broad_review', known_field=True, mode='landscape',
                    mode_reason='Compare the estimate with the scope of the statute',
                    user_request='Review the ATT of a minimum wage increase on employment among retail workers in New Jersey using state-border variation',
                    deadline='2026-12-04', conditions=conditions, questions_file='questions.tsv', planned_rounds=1,
                    completed_rounds=1, finding_refs=[dict(finding_id='F-001', issue_id='E1')],
                    sources=[source, law], passages=passages, rounds=rounds,
                    stop=stopping('access_blocked', ['E2'], 'No accessible official text for E2'))
    return contract, questions


def save_contract(root, contract, questions):
    root.mkdir(parents=True, exist_ok=True)
    path = root / 'contract.json'
    path.write_text(json.dumps(contract), encoding='utf-8')
    with (root / 'questions.tsv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=LITERATURE_COLUMNS, delimiter='\t')
        writer.writeheader()
        writer.writerows(questions)
    return path


class LiteratureContractTest(unittest.TestCase):
    def test_purpose_routing(self):
        for purpose, known, expected in [('definition', False, 'targeted'), ('date', True, 'targeted'),
                                         ('citation', True, 'targeted'), ('single_claim', True, 'targeted'),
                                         ('catch_up', False, 'landscape'), ('broad_review', True, 'landscape'),
                                         ('monitor', True, 'monitor'), ('local_knowledge', False, None),
                                         ('explain_read', True, None)]:
            mode, reason = select_literature_mode(purpose, known_field=known)
            self.assertEqual(mode, expected, purpose)
            self.assertTrue(reason)

    def test_coverage_without_confusing_access_and_evidence(self):
        contract, questions = case()
        result = validate_literature_contract(contract, questions, leaf_ids={'E1', 'E2'})
        self.assertEqual(result['mode'], 'landscape')
        self.assertEqual(result['settled_issue_ids'], ['E1'])
        self.assertEqual(result['unresolved_issue_ids'], ['E2'])
        self.assertEqual(result['missing_evidence'], {'E2': ['institution_scope']})
        self.assertEqual(result['closed_rounds'], [0, 1])
        self.assertFalse(result['evidence_satisfied'])
        self.assertTrue(result['stopped'])

    def test_coverage_requires_each_issue_and_conditions(self):
        contract, questions = case()
        with self.assertRaisesRegex(ValueError, 'literature_coverage'):
            validate_literature_contract(contract, questions, leaf_ids={'E1', 'E2', 'E3'})
        questions[0]['user_condition'] = 'minimum wage increase'
        with self.assertRaisesRegex(ValueError, 'literature_conditions'):
            validate_literature_contract(contract, questions)
        contract, questions = case()
        contract['conditions'] = {field: None for field in contract['conditions']}
        questions[0]['user_condition'] = 'Review the ATT'
        self.assertEqual(validate_literature_contract(contract, questions)['settled_issue_ids'], ['E1'])
        questions[0]['user_condition'] = questions[1]['user_condition'] = 'Unrelated topic'
        with self.assertRaisesRegex(ValueError, 'retain the request'):
            validate_literature_contract(contract, questions)
        contract, questions = case()
        contract['finding_refs'][0]['issue_id'] = 'E4'
        with self.assertRaisesRegex(ValueError, 'literature_finding'):
            validate_literature_contract(contract, questions)

    def test_existence_and_unread_sources_are_not_effect_evidence(self):
        for state, evidence, expected in [('candidate', 'causal_effect', 'literature_passage'),
                                          ('acquired', 'causal_effect', 'literature_passage'),
                                          ('read', 'causal_effect', 'literature_coverage'),
                                          ('adopted', 'existence', 'literature_coverage')]:
            with self.subTest(state=state, evidence=evidence):
                contract, questions = case()
                contract['sources'][0]['status'] = state
                contract['passages'][0]['evidence_type'] = evidence
                with self.assertRaisesRegex(ValueError, expected):
                    validate_literature_contract(contract, questions)
        for field, value in [('evidence_role', 'secondary'), ('evidence_role', 'secondary overview'),
                             ('evidence_role', 'reproduction'), ('source_type', 'abstract'),
                             ('source_type', 'search result')]:
            with self.subTest(field=field, value=value):
                contract, questions = case()
                contract['sources'][0][field] = value
                with self.assertRaisesRegex(ValueError, 'lacks adopted evidence'):
                    validate_literature_contract(contract, questions)
        contract, questions = case()
        contract['passages'][1]['raw_sha256'] = 'b' * 64
        with self.assertRaisesRegex(ValueError, 'different edition'):
            validate_literature_contract(contract, questions)

    def test_round_synchronization_and_budgets(self):
        contract, questions = case()
        contract['stop']['reason'] = 'budget_exhausted'
        self.assertFalse(validate_literature_contract(contract, questions)['evidence_satisfied'])
        contract['stop']['reason'] = 'evidence_satisfied'
        with self.assertRaisesRegex(ValueError, 'not evidence coverage'):
            validate_literature_contract(contract, questions)
        contract, questions = case()
        contract['rounds'][1]['delegations'][0]['status'] = 'pending'
        contract['completed_rounds'] = 0
        with self.assertRaisesRegex(ValueError, 'synchronize'):
            validate_literature_contract(contract, questions)
        contract['stop'] = None
        self.assertFalse(validate_literature_contract(contract, questions)['stopped'])
        contract, questions = case()
        contract['rounds'][1]['unretrieved_ids'] = []
        with self.assertRaisesRegex(ValueError, 'unretrieved sources'):
            validate_literature_contract(contract, questions)
        contract, questions = case()
        contract['rounds'][1]['route_results'][2]['candidate_ids'] = ['S1']
        with self.assertRaisesRegex(ValueError, 'reconcile route results'):
            validate_literature_contract(contract, questions)

    def test_unreachable_records_alternative_access_and_unsettled_issue(self):
        contract, questions = case()
        contract['sources'][1].pop('unreachable_reason')
        with self.assertRaisesRegex(ValueError, 'literature_fields'):
            validate_literature_contract(contract, questions)
        contract, questions = case()
        contract['stop']['unresolved_issue_ids'] = []
        with self.assertRaisesRegex(ValueError, 'unresolved issue'):
            validate_literature_contract(contract, questions)

    def test_targeted_retains_single_claim_and_monitor_has_a_distinct_mode(self):
        contract, questions = case()
        contract.update(purpose='single_claim', mode='targeted', mode_reason='One estimate', sources=contract['sources'][:1],
                        rounds=[contract['rounds'][1]], stop=stopping('evidence_satisfied', [], 'Verified table and identification'))
        contract['rounds'][0].update(planned_routes=['original'], route_results=[contract['rounds'][0]['route_results'][0]],
                                     source_states={'S1': 'adopted'}, unretrieved_ids=[])
        self.assertTrue(validate_literature_contract(contract, questions[:1])['evidence_satisfied'])
        contract, questions = case()
        contract.update(purpose='monitor', mode='monitor', mode_reason='Monitor future estimates',
                        monitor=dict(scope='Minimum wage studies with state-border variation', cadence='monthly'))
        self.assertEqual(validate_literature_contract(contract, questions)['mode'], 'monitor')
        del contract['monitor']
        with self.assertRaisesRegex(ValueError, 'literature_monitor'):
            validate_literature_contract(contract, questions)
        contract['mode'] = 'landscape'
        with self.assertRaisesRegex(ValueError, 'literature_mode'):
            validate_literature_contract(contract, questions)

    def test_legacy_record_and_optional_reference(self):
        body = EXPLORE_EXAMPLE.read_text(encoding='utf-8')
        old = validate_exploration(body)
        self.assertEqual(len(old[0]), 6)
        self.assertEqual(len(old[2]), 4)
        contract, questions = case()
        leaves = ('E3', 'E5', 'E7', 'E8', 'E9')
        questions = [dict(issue_id=key, user_condition=questions[0]['user_condition'], estimand='ATT',
                          required_evidence='identification', status='open', passage_id='',
                          unresolved_reason='No deciding estimate') for key in leaves]
        contract.update(sources=[], passages=[], finding_refs=[], rounds=[dict(round=0, planned_routes=['search'],
                        route_results=[dict(route_id='search', status='zero', candidate_ids=[])], delegations=[],
                        source_states={}, unretrieved_ids=[])], completed_rounds=0,
                        stop=stopping('decision_settled', list(leaves), 'Keep the descriptive employment estimate'))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            contract_path = save_contract(root / 'lit' / 'topic', contract, questions)
            path = root / 'exploration-record.md'
            linked = body + '\n## 文献探索\n\n[探索契約](lit/topic/contract.json)\n'
            path.write_text(linked, encoding='utf-8')
            self.assertEqual(validate_exploration(linked, path), old)
            self.assertEqual(load_literature_contract(contract_path)['unresolved_issue_ids'], sorted(leaves))
            save_contract(root / 'lit' / 'topic', contract, questions[:-1])
            with self.assertRaisesRegex(ValueError, 'literature_coverage'):
                validate_exploration(linked, path)


if __name__ == '__main__':
    unittest.main()
