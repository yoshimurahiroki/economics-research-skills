"""Operation-specific bodies, execution dependencies and intact source retrieval."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import route_registry as reader


class ReaderSelection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.routes = reader.load_routes(ROOT)

    def read(self, operation, stage=None, **kwargs):
        return reader.read_selected(self.routes, ROOT, operation, stage=stage,
                                    limit=1_000_000, **kwargs)

    def stages(self, operation, **kwargs):
        seen = set()
        result = {}
        for stage in reader.READING_STAGES:
            page = self.read(operation, stage, seen=seen, **kwargs)
            result[stage] = page
            seen.update(page['bodies'].values())
        return result

    def scopes(self, result):
        return {row['resource_id']: row['selection'] for row in result['sources']}

    def test_japanese_only_section_follows_the_output_language(self):
        english = self.read('econ-writing:compose', 'compose', language='en')['text']
        japanese = self.read('econ-writing:compose', 'compose', language='ja')['text']
        self.assertNotIn('### Native Japanese composition', english)
        self.assertNotIn('#### Calques to avoid', english)
        self.assertIn('### Native Japanese composition', japanese)
        self.assertIn('#### Calques to avoid', japanese)
        self.assertIn('## 3. Expression rules', english)
        self.assertNotIn('<!-- language:', japanese)

    def test_language_mark_drops_only_the_marked_subtree(self):
        text = ('## A\n\nshared\n\n### B\n<!-- language: ja -->\n\nja body\n\n#### C\n\nja detail\n\n'
                '### D\n\nboth\n')
        english = reader.drop_other_language(text, 'en')
        self.assertEqual(english, '## A\n\nshared\n\n### D\n\nboth\n')
        self.assertEqual(reader.drop_other_language(text, 'ja'), text.replace('<!-- language: ja -->\n', ''))

    def test_routine_contribution_retrieves_command_not_source(self):
        pages = self.stages('project-work:contribute')
        contract = pages['contract']
        self.assertIn('pixi run --locked python harness/research_task.py path/to/card.md', contract['text'])
        self.assertIn('project-task-validator.all', contract['adopted_required_rules'])
        self.assertIn('project-task-card', self.scopes(contract))
        self.assertEqual(self.scopes(contract)['project-practice']['sections'],
                         ['Write and run one research task card', 'P2. Project decision'])
        self.assertEqual(self.scopes(pages['compose'])['project-practice']['sections'], ['P5. Contribute'])
        for page in pages.values():
            self.assertFalse({'project-task-validator', 'meeting-materials', 'project-board'} & self.scopes(page).keys())
        self.assertLess(sum(len(p['text']) for p in pages.values()), 213_996 - 77_228)
        source = self.read('project-task-validator.all')['text']
        self.assertEqual(source, '# Resource: project-task-validator\n\n' +
                         (ROOT / 'harness/research_task.py').read_text().rstrip() + '\n')

    def test_management_prompt_and_clarification_have_distinct_bodies(self):
        manage = self.scopes(self.read('project-work:manage', 'contract'))
        clarify = self.scopes(self.read('project-work:clarify', 'contract'))
        prompt = self.scopes(self.read('project-work:prompt', 'contract'))
        self.assertIn('P6. Manage: work and allocation', manage['project-practice']['sections'])
        self.assertNotIn('project-board', manage)
        self.assertNotIn('meeting-materials', manage)
        self.assertIn('P3. Clarify', clarify['project-practice']['sections'])
        self.assertNotIn('P4. Prompt', clarify['project-practice']['sections'])
        self.assertIn('P4. Prompt', prompt['project-practice']['sections'])
        self.assertNotIn('project-task-card', prompt)

    def test_consult_routes_and_delivers_engagement_procedure(self):
        operation = 'project-work:consult'
        heading = 'P9. Consult: engagement from intake to acceptance'
        for prompt in ('経済コンサルティング案件を受任から検収と引継ぎまで進めてください。',
                       'Carry this client engagement from intake through acceptance and handover.'):
            with self.subTest(prompt=prompt):
                self.assertEqual(reader.select_request_route(ROOT, prompt), [operation])
                self.assertEqual(reader.purpose_candidates(ROOT, prompt)[0], [operation])
        for stage in ('contract', 'compose', 'review', 'finalize'):
            with self.subTest(stage=stage):
                page = self.read(operation, stage)
                self.assertIn(heading, self.scopes(page)['project-practice']['sections'])
                self.assertIn('kernel.all', page['adopted_required_rules'])
                self.assertLessEqual(page['total_characters'], 56000)
        adjacent = self.scopes(self.read('project-work:manage', 'contract'))
        self.assertNotIn(heading, adjacent['project-practice']['sections'])

    def test_specialized_work_selects_existing_procedures(self):
        operation = 'project-work:manage'
        board = self.scopes(self.read(operation, 'contract', conditions=['project_board']))
        self.assertIn('project-board', board)
        self.assertNotIn('meeting-materials', board)
        meeting = self.read(operation, 'contract', conditions=['weekly_research_meeting'])
        self.assertIn('meeting-materials', self.scopes(meeting))
        self.assertIn('project-board', self.scopes(meeting))
        self.assertIn('research-meetings.all', meeting['adopted_required_rules'])
        self.assertNotIn('project-task-validator', self.scopes(meeting))
        ordinary = self.scopes(self.read(operation, 'entry'))
        self.assertEqual(ordinary['project-exploration']['sections'], ['0. Classification'])
        exploration = self.scopes(self.read(operation, 'contract', conditions=['project_exploration']))
        self.assertEqual(exploration['project-exploration'], {'whole_resource': True})
        self.assertEqual(reader.select_request_route(ROOT, 'Review progress and assign the next tasks; update the project board.'),
                         [operation, 'project_board'])
        self.assertEqual(reader.select_request_route(ROOT, '今週の研究会議の資料を作成し、進捗を見て判断し担当を割り当ててください'),
                         [operation, 'weekly_research_meeting'])

    def test_genre_selects_writing_procedures_at_compose_not_entry(self):
        operation = 'econ-writing:compose'
        for genre in ('freeform', 'memo', 'paper', 'seminar'):
            with self.subTest(genre=genre):
                entry = self.scopes(self.read(operation, 'entry', genre=genre))
                self.assertNotIn('writing-artifacts', entry)
                self.assertNotIn('paper-workflow', entry)
                self.assertEqual(entry['prose']['sections'], ['Common core'])
                contract = self.scopes(self.read(operation, 'contract', genre=genre))
                self.assertIn('3. Expression rules', contract['prose']['sections'])
                compose = self.scopes(self.read(operation, 'compose', genre=genre))
                self.assertEqual('paper-workflow' in compose, genre == 'paper')
                self.assertEqual('S1. Talk plan' in compose['writing-artifacts']['sections'], genre == 'seminar')
                self.assertEqual('S5. Other documents' in compose['writing-artifacts']['sections'], genre == 'memo')
                self.assertEqual('publication-example-guide' in compose, genre == 'seminar')
        self.assertEqual(reader.output_genre(ROOT, 'source',
                         prompt='Turn these approved findings into a slide deck for the seminar.')['genre'], 'seminar')
        # Entry selects the genre the writing stage would infer from writing_genres.
        for prompt, genre in (('データ確認票を作成', 'data_verification_sheet'), ('実証論文を書いて', 'paper'),
                              ('policy brief を書いて', 'memo'), ('回帰を回して', 'freeform')):
            self.assertEqual(reader.output_genre(ROOT, 'source', prompt=prompt)['genre'], genre)
        # The stage delivers the file without its generated contents list, which serves direct reads.
        original = reader.GENERATED_CONTENTS.sub('', (ROOT / 'skills/econ-writing/references/artifact-writing.md').read_text()).rstrip()
        self.assertIn('# Resource: writing-artifacts\n\n' + original, self.read('writing-artifacts.all')['text'])

    def test_literature_search_reads_landscape_only_under_its_condition(self):
        plain = self.read('econ-literature:investigate', 'contract')['text']
        self.assertIn('L2. Search', plain)
        self.assertNotIn('Official media monitoring', plain)
        self.assertNotIn('Initial map and successive rounds', plain)
        landscape = self.read('econ-literature:investigate', 'contract', conditions=['literature_landscape'])['text']
        self.assertIn('Initial map and successive rounds', landscape)
        self.assertIn('Evidence contract for landscape and monitor', landscape)
        self.assertNotIn('Official media monitoring', landscape)

    def test_shared_heading_and_seen_hash(self):
        operation = 'project-work:contribute'
        conditions = ['project_contact', 'project_artifact']
        resolved = reader.resolve_operation(self.routes, operation, conditions=conditions)
        refs = reader.select_reading_sections(self.routes, resolved, 'compose')
        handover = [row for row in refs if row['resource_id'] == 'project-practice' and
                    self.routes['sections']['project-practice'][row['section_id']].get('heading', '').startswith('P8.')]
        self.assertEqual(len(handover), 1)
        self.assertIn('project-practice.contact-drafts', handover[0]['rule_ids'])
        self.assertIn('project-practice.artifacts-and-integration', handover[0]['rule_ids'])
        first = self.read(operation, 'contract', conditions=conditions)
        second = self.read(operation, 'contract', conditions=conditions, seen=list(first['bodies'].values()))
        self.assertTrue(second['text'].startswith('Already delivered in this session (bodies omitted): '))
        self.assertNotIn('# Resource:', second['text'])
        self.assertEqual(first['bodies'], second['bodies'])


if __name__ == '__main__':
    unittest.main()
