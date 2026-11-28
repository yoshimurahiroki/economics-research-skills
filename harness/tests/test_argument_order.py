"""The adopted claim sequence controls paragraph prerequisites and revision."""

import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import argument
import paragraph
from test_writing_requirements import evidence_fixture, Host


def design():
    brief, blueprint, specs, sources, rules = evidence_fixture()
    graph = blueprint['argument_structure']
    graph['dependencies'] = [
        {'from': 'n1', 'to': 'n2', 'relation': 'How precise is this estimate?'}]
    graph['exhibits'] = [{
        'exhibit_id': 'precision-table', 'question': 'How precise is this estimate?',
        'quantities_or_relation': 'Estimate and standard error', 'node_ids': ['n2'],
        'meaning': 'Precision of the treatment-effect estimate', 'evidence_relation': 'supports'}]
    specs[0]['relationships']['following_paragraph'] = 'p2'
    specs[1]['relationships']['preceding_paragraph'] = 'p1'
    for spec in specs:
        spec.update(argument.paragraph_argument(graph, spec['argument_node_id']))
    return brief, blueprint, specs, sources, rules


def create_run():
    brief, blueprint, specs, sources, rules = design()
    return paragraph.ParagraphRun.create(
        run_id='order', request=brief['original_request'], authority=brief['authority'],
        author_id='editor', operation='econ-writing:compose', blueprint=blueprint,
        specifications=specs, sources=sources, rules=rules)


def reverse_result(manuscript):
    return {
        'paragraphs': [
            {'paragraph_id': p['paragraph_id'], 'section_id': p['section_id'],
             'central_claim': p['text'], 'role': 'evidence',
             'text_spans': [{'start': 0, 'end': len(p['text']), 'quote': p['text']}]}
            for p in manuscript],
        'sections': [{'section_id': 'results', 'claim': 'Estimate and precision',
                      'paragraph_ids': [p['paragraph_id'] for p in manuscript]}],
        'central_question': 'What is the treatment effect?',
        'central_answer': 'The estimate and its precision determine the answer.'}


class ArgumentOrderTests(unittest.TestCase):
    def test_body_order_uses_adopted_dependencies(self):
        _, blueprint, specs, sources, _ = design()
        graph = blueprint['argument_structure']
        self.assertEqual(argument.paragraph_dependencies(graph), {'p1': [], 'p2': ['p1']})
        paragraph.validate_blueprint(blueprint, sources)
        inverted = copy.deepcopy(blueprint)
        inverted['paragraphs'].reverse()
        with self.assertRaisesRegex(paragraph.ParagraphError, 'explanatory prerequisite'):
            paragraph.validate_blueprint(inverted, sources)
        # The prior immutable design is still readable for a revision.
        inverted['sha256'] = paragraph.validate_blueprint(inverted, sources, current_order=False)
        run = create_run()
        historical = paragraph._design_snapshot(inverted, {s['paragraph_id']: s for s in specs})
        run.state['design_history'] = [historical]
        self.assertEqual(paragraph._design_versions(run.state)[0], historical)
        # An alternative or a related claim is a reference, not a prerequisite
        # of the current text. Preserve reader choice among parallel claims.
        for dep in ({'from': 'n1', 'to': 'n2', 'relation': 'alternative'},
                    {'from': 'n1', 'to': 'n2', 'relation': 'supports',
                     'when': {'specification': ['alternative']}}):
            inverted['argument_structure']['dependencies'] = [dep]
            paragraph.validate_blueprint(inverted, sources)

    def test_revision_reopens_dependent_text_without_reusing_stale_neighbors(self):
        run = create_run()
        self.assertEqual([t['payload']['specification']['paragraph_id'] for t in run.tasks()], ['p1'])
        host = Host()
        self.assertEqual(run.write(host, host.observe), ['p1', 'p2'])
        self.assertEqual(run.contract_binding('p2')['dependencies'],
                         {'p1': run.state['paragraphs']['p1']['text_sha256']})
        self.assertEqual(run.invalidate('specification-change', ['p1'], reason='Adopted estimate changed.'),
                         ['p1', 'p2'])
        self.assertFalse(run._current_draft('p2'))
        self.assertTrue(run.state['paragraphs']['p2']['history'][-1]['text'])
        tasks = run.tasks()
        self.assertEqual([t['payload']['specification']['paragraph_id'] for t in tasks], ['p1'])
        self.assertNotIn('p2', tasks[0]['payload']['neighbors'])

    def test_changed_claim_reaches_consumer_subtree_and_exhibit(self):
        # The supporting paragraph of a later implication uses the main
        # result. An unrelated parallel proposition retains its own evidence.
        graph = {'nodes': [
            {'node_id': 'estimate', 'child_ids': [], 'section_id': 'body', 'paragraph_ids': ['p1']},
            {'node_id': 'implication', 'child_ids': ['detail'], 'section_id': 'body', 'paragraph_ids': []},
            {'node_id': 'detail', 'parent_id': 'implication', 'child_ids': [], 'section_id': 'body',
             'paragraph_ids': ['p2']},
            {'node_id': 'parallel', 'child_ids': [], 'section_id': 'body', 'paragraph_ids': ['p3']}],
            'dependencies': [{'from': 'estimate', 'to': 'implication', 'relation': 'generated_from',
                              'effect': 'regenerate'}],
            'exhibits': [{'exhibit_id': 'table', 'node_ids': ['detail']},
                         {'exhibit_id': 'independent-table', 'node_ids': ['parallel']}]}
        affected = argument.affected_nodes(graph, ['estimate'], changes={'estimate': 'recalculate'})
        self.assertEqual(affected['affected_paragraph_ids'], ['p1', 'p2'])
        self.assertEqual(affected['affected_exhibit_ids'], ['table'])
        self.assertIn('regenerate', affected['node_actions']['detail'])
        self.assertNotIn('parallel', affected['affected_node_ids'])
        self.assertEqual(argument.paragraph_dependencies(graph), {'p1': [], 'p2': ['p1'], 'p3': []})
        graph['dependencies'].append({'from': 'implication', 'to': 'parallel', 'relation': 'supports'})
        self.assertEqual(argument.paragraph_dependencies(graph)['p3'], ['p1', 'p2'])

    def test_reverse_outline_follows_actual_paragraph_order(self):
        _, blueprint, _, sources, _ = design()
        graph = blueprint['argument_structure']
        manuscript = [{'paragraph_id': p['paragraph_id'], 'section_id': p['section_id'],
                       'text': p['central_proposition']} for p in reversed(blueprint['paragraphs'])]
        outline = reverse_result(manuscript)
        with patch.object(argument, '_call', return_value=(copy.deepcopy(outline), {})):
            reconstructed = argument.reverse_outline(manuscript, None)
        with patch.object(argument, '_call', return_value=(
                {'assessment': 'The estimates were recovered.', 'findings': []}, {})):
            comparison = argument.compare_outline(graph, reconstructed, sources, None)
        self.assertFalse(comparison['valid'])
        self.assertEqual(comparison['structural']['issues'][0]['paragraph_ids'], ['p1', 'p2'])
        outline['paragraphs'].reverse()
        with patch.object(argument, '_call', return_value=(outline, {})):
            with self.assertRaisesRegex(argument.ArgumentError, 'manuscript order'):
                argument.reverse_outline(manuscript, None)


if __name__ == '__main__':
    unittest.main()
