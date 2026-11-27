#!/usr/bin/env python3
"""Exercise TEAM's dispatch loop with the existing project and task state commands."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import state


class ParallelDelegationTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / 'data').mkdir()
        (self.root / 'work/state').mkdir(parents=True)
        (self.root / 'data/input.csv').write_text('state,drug,payer,age\nA,X,P,40\n', encoding='utf-8')
        self.command('init', '--max-active', '2')

    def command(self, *args):
        return state.main(['--root', str(self.root), *args])

    def write_json(self, path, value):
        (self.root / path).write_text(json.dumps(value), encoding='utf-8')

    def add(self, task, target, scope, *args):
        self.command('add', task, '--owner', f'worker-{task}', '--parent', 'case',
                     '--scope', scope, '--read-dependency', 'data/input.csv',
                     '--required-output', json.dumps({'role': 'result', 'kind': 'file', 'target': target}),
                     '--next', f'Produce {target}', *args)

    def view(self, kind='summary', *args):
        return self.command('project-view', 'case', '--role', 'manage', '--view', kind, *args)

    def test_dispatch_on_each_completion(self):
        # Constructed decomposition: four independent analyses and one dependent interpretation.
        self.command('add', 'case', '--owner', 'lead', '--scope', 'work',
                     '--required-output', json.dumps({'role': 'summary', 'kind': 'file', 'target': 'work/summary.md'}),
                     '--next', 'Compare the decomposition results')
        state_path = 'work/state/counts.csv'
        state_body = b'state,count\nA,1\n'
        versions = {'sample': 'v1'}
        consumed = {'producer_id': 'state', 'output_id': state_path, 'kind': 'file',
                    'content_version': hashlib.sha256(state_body).hexdigest(), 'definition_versions': versions}
        self.add('state', state_path, 'work/state')
        self.add('drug', 'work/drug.csv', 'work/drug.csv')
        self.add('interpret', 'work/state/interpretation.md', 'work/state',
                 '--after', 'state', '--consumes', json.dumps(consumed))
        self.add('payer', 'work/payer.csv', 'work/payer.csv')
        self.add('age', 'work/age.csv', 'work/age.csv')

        claim = 'The four decompositions share a fixed sample.'
        question = 'Which analyses use the common sample?'
        sha = hashlib.sha256(claim.encode()).hexdigest()
        self.write_json('work/sources.json', {'sample': {'text': claim}})
        self.write_json('work/argument.json', {
            'schema_version': 1, 'version': 'v1', 'central_question': question, 'central_answer': claim,
            'root_ids': ['root'], 'source_ids': ['sample'], 'source_manifest': {'sample': sha},
            'groups': [], 'dependencies': [], 'nodes': [{
                'node_id': 'root', 'parent_id': None, 'child_ids': [], 'claim': claim, 'question': question,
                'next_questions': [], 'logical_role': 'conclusion', 'inference_form': 'atomic',
                'abstraction_level': 0, 'scope': {}, 'section_id': 'results', 'paragraph_ids': [],
                'source_refs': [{'source_id': 'sample', 'source_sha256': sha, 'start': 0, 'end': len(claim), 'quote': claim}],
                'reasoning': 'Compare the four results.', 'order': {'basis': 'inference', 'position': 1, 'rationale': 'Common sample'},
            }],
        })
        durations = {'state': 1, 'drug': 3, 'interpret': 1, 'payer': 2, 'age': 2}
        self.write_json('work/plan.json', {
            'schema_version': 1, 'argument': {'path': 'work/argument.json', 'sources_path': 'work/sources.json'},
            'resources': {'child': {'capacity_units': 2, 'hourly_cost': 0}},
            'work': [{'task_id': task, 'node_ids': ['root'], 'duration_hours': duration, 'resources': {'child': 1}}
                     for task, duration in durations.items()],
            'priority': list(durations), 'decision_rights': {}, 'data_date_hour': 0, 'time_unit': 'hours',
            'origin': 'relative:dispatch-example', 'target_finish_hour': 9, 'approved_finish_hour': 9,
        })
        self.command('project-bind', 'case', '--definition', 'work/plan.json')

        serial = self.view('forecast', '--capacity', '{"child":1}')
        parallel = self.view('forecast')
        self.assertEqual(serial['next_tasks'], ['state'])
        self.assertEqual(parallel['next_tasks'], ['state', 'drug'])
        self.assertEqual(serial['projects']['case']['forecast_finish_hour'], 9)
        self.assertEqual(parallel['projects']['case']['forecast_finish_hour'], 5)
        print('Planned completion (hours): one slot=9, two slots=5')

        self.command('start', 'state')
        self.command('start', 'drug')
        self.assertEqual({row['task_id'] for row in self.view()['active']}, {'state', 'drug'})
        self.assertEqual(self.view()['next'], [])

        # Receive the first child while the drug analysis retains its slot.
        (self.root / state_path).write_bytes(state_body)
        self.command('output', 'state', state_path, '--definition-versions', json.dumps(versions))
        self.command('transition', 'state', 'completed')
        summary = self.view()
        self.assertEqual(summary['next_tasks'], ['drug', 'interpret'])
        self.assertEqual([row['task_id'] for row in summary['next']], ['interpret'])
        self.assertEqual([row['task_id'] for row in summary['active']], ['drug'])
        self.command('start', 'interpret')
        self.assertEqual({row['task_id'] for row in self.view()['active']}, {'drug', 'interpret'})
        self.assertTrue(self.command('show', 'state')['stages']['completed'])
        self.assertEqual(self.view()['next'], [])
        print('First completion: interpretation starts while drug remains running.')


if __name__ == '__main__':
    unittest.main()
