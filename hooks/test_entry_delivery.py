"""Tests for stage delivery, operation routing and role export in scripts/route_registry.py."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('ers_route_registry_u1', ROOT / 'scripts/route_registry.py')
registry = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(registry)


class RoleExportTests(unittest.TestCase):
    def test_public_role_strips_model_and_keeps_effort(self):
        text = 'name = "lead"\nmodel = "gpt-x"\nmodel_reasoning_effort = "medium"\ndescription = "d"\n'
        result = tomllib.loads(registry.public_codex_role(text))
        self.assertNotIn('model', result)
        self.assertEqual(result['model_reasoning_effort'], 'medium')
        self.assertEqual(result['name'], 'lead')

    def test_shipped_roles_keep_their_effort(self):
        for role in registry.PUBLIC_CODEX_ROLES:
            source = (ROOT / '.codex/agents' / (role + '.toml')).read_text(encoding='utf-8')
            expected = tomllib.loads(source).get('model_reasoning_effort')
            exported = tomllib.loads(registry.public_codex_role(source))
            self.assertEqual(exported.get('model_reasoning_effort'), expected, role)
            self.assertNotIn('model', exported)


ROUTES = registry.load_routes(ROOT)


def read(operation, stage, *, conditions=(), genre='freeform', seen=()):
    return registry.read_selected(ROUTES, ROOT, operation, stage=stage, conditions=conditions, limit=10**9,
                                  genre=genre, language='en', seen=seen)


class StageDeliveryTests(unittest.TestCase):
    def test_entry_delivers_common_cores_only(self):
        for operation in ('econ-design:design', 'econ-knowledge:verify', 'econ-data:execute', 'econ-review:assess'):
            with self.subTest(operation=operation):
                packet = read(operation, 'entry')
                scopes = {row['resource_id']: row['selection'] for row in packet['sources']}
                self.assertEqual(scopes['core'], {'sections': ['Common core']})
                self.assertEqual(scopes['prose'], {'sections': ['Common core']})
                self.assertLess(len(packet["text"]), 12000)

    def test_full_recipes_load_only_for_a_text_deliverable(self):
        analysis = read('econ-design:design', 'compose')
        self.assertEqual({row['resource_id']: row['selection'] for row in analysis['sources']}['prose'],
                         {'sections': ['Common core']})
        memo = read('econ-data:execute', 'compose', genre='memo')
        self.assertGreater(len(
            {row['resource_id']: row['selection'] for row in memo['sources']}['prose']['sections']), 1)
        writing = read('econ-writing:compose', 'entry')
        self.assertEqual({row['resource_id']: row['selection'] for row in writing['sources']}['prose']['sections'],
                         ['Common core'])
        later = read('econ-writing:compose', 'contract')
        self.assertIn('3. Expression rules',
                      {row['resource_id']: row['selection'] for row in later['sources']}['prose']['sections'])

    def test_later_stages_pass_delivered_bodies_by_reference(self):
        seen = set()
        deferred = read('econ-design:design', 'entry')
        self.assertIn('design-workflow', deferred['deferred'])
        seen |= set(deferred['bodies'].values())
        contract = read('econ-design:design', 'contract', seen=seen)
        self.assertIn('# Resource: design-workflow', contract['text'])
        self.assertIn('core#common-core', contract['reused'])
        seen |= set(contract['bodies'].values())
        again = read('econ-design:design', 'contract', seen=seen)
        self.assertNotIn('# Resource:', again['text'])
        self.assertTrue(again['text'].startswith('Already delivered in this session'))

    def test_exploration_body_follows_the_classified_condition(self):
        plain = read('econ-design:design', 'contract')
        scopes = {row['resource_id']: row['selection'] for row in plain['sources']}
        self.assertEqual(scopes['project-exploration'], {'sections': ['0. Classification']})
        self.assertIn('Delivered with a matching condition: project-exploration', plain['text'])
        explored = read('econ-design:design', 'contract', conditions=('project_exploration',))
        self.assertEqual({row['resource_id']: row['selection'] for row in explored['sources']}[
            'project-exploration'], {'whole_resource': True})
        self.assertNotIn('Delivered with a matching condition', explored['text'])

    def test_macro_method_condition_delivers_the_method_index(self):
        for stage in ('contract', 'compose', 'review'):
            packet = read('econ-knowledge:verify', stage, conditions=('method_extended_macro',))
            scopes = {row['resource_id']: row['selection'] for row in packet['sources']}
            self.assertFalse({'models-macro-extended-households', 'models-macro-extended-equilibrium',
                              'models-macro-extended-spatial', 'models-dsge'} & set(scopes), stage)
        contract = read('econ-knowledge:verify', 'contract', conditions=('method_extended_macro',))
        self.assertIn('# Resource: models-macro-extended', contract['text'])
        self.assertLess(len(contract['text']), 25000)

    def test_every_stage_core_heading_exists(self):
        text = (ROOT / 'runtime/ECONOMIST.md').read_text(encoding='utf-8')
        titles = {line[3:] for line in text.splitlines() if line.startswith('## ')}
        delivery = ROUTES['stage_delivery']
        for stage, groups in delivery['core'].items():
            for group, headings in groups.items():
                named = {ROUTES['sections']['core'].get(name, {}).get('heading', name) for name in headings}
                self.assertLessEqual(named, titles, (stage, group))
        self.assertIn('Common core', {line[3:] for line in (ROOT / 'runtime/WRITING.md').read_text(
            encoding='utf-8').splitlines() if line.startswith('## ')})

    def test_sessionless_next_command_carries_reusable_hashes(self):
        env = {**os.environ, 'PLUGIN_DATA': tempfile.mkdtemp()}
        def run(*args):
            done = subprocess.run([sys.executable, str(ROOT / 'scripts/route_registry.py'), 'read',
                                   'econ-design:design', '--format', 'json', *args],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            return json.loads(done.stdout)
        entry = run('--stage', 'entry')
        self.assertIn('--seen', entry['next_command'])
        words = entry['next_command'].rstrip(')').split()
        hashes = [words[i + 1] for i, word in enumerate(words) if word == '--seen']
        self.assertTrue(set(hashes) <= set(entry['bodies'].values()))


class RoutingTests(unittest.TestCase):
    def route(self, prompt):
        return registry.select_request_route(ROOT, prompt)

    def purposes(self, prompt):
        return [row[0] for row in registry.purpose_candidates(ROOT, prompt)]

    def test_purpose_routes_in_both_languages(self):
        cases = {
            'Estimate the employment effect of a wage floor with an event-study regression.': 'econ-data:execute',
            '最低賃金の効果を合成コントロールで推定してください。': 'econ-data:execute',
            'Which comparison identifies the effect of a transit subsidy? Propose a research design.': 'econ-design:design',
            '住宅補助の効果を識別する研究設計を考えてください。': 'econ-design:design',
            'Derive the conditions under which a Cournot merger raises prices in this model.': 'econ-knowledge:verify',
            '独占モデルで税の転嫁が起きる条件を導出してください。': 'econ-knowledge:verify',
            'Find prior studies on school vouchers.': 'econ-literature:investigate',
            'Does the conclusion follow from these estimates? Please evaluate.': 'econ-review:assess',
        }
        for prompt, operation in cases.items():
            with self.subTest(prompt=prompt):
                self.assertEqual(self.purposes(prompt), [operation])

    def test_denied_and_mentioned_kinds_do_not_route(self):
        self.assertEqual(self.route('これは査読報告ではありません。原稿の結論が推定結果から導けるか評価してください。'), [])
        self.assertEqual(self.purposes('これは査読報告ではありません。原稿の結論が推定結果から導けるか評価してください。'),
                         ['econ-review:assess'])
        self.assertEqual(self.route('The term translate in this article refers to labor mobility: explain the mechanism.'), [])
        self.assertEqual(self.route('Translate this abstract into Japanese.'), ['econ-writing:translate'])

    def test_hook_offers_candidates_with_read_commands(self):
        spec = importlib.util.spec_from_file_location('check_u1', ROOT / 'hooks/check.py')
        check = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(check)
        self.assertEqual(check.entry_route('Design a difference-in-differences identification strategy for a '
                                           'city minimum wage increase. What is the estimand?'), ['econ-design:design'])
        offered = check.candidate_context([['econ-design:design'], ['econ-data:execute']], 'S', 'codex')
        self.assertIn('index', offered)
        for operation in ('econ-design:design', 'econ-data:execute'):
            self.assertIn('read ' + operation + ' --session S --stage entry', offered)
        self.assertTrue(check.entry_candidates('{#econ} 何か研究について相談したい'))
        self.assertEqual(check.entry_candidates('おはようございます'), [])


if __name__ == '__main__':
    unittest.main()
