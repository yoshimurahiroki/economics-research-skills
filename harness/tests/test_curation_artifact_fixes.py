"""Regression tests for adoption, gallery cache and curation consistency checks."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import research_artifacts as artifacts
import research_curation as curation


def material(ident, status, *, supersedes=(), depends_on=None, body=None):
    header = {'id': ident, 'kind': 'analysis', 'status': status,
              'supersedes': json.dumps(list(supersedes)), 'depends_on': json.dumps(depends_on or {})}
    lines = ''.join(f'{key}: {value}\n' for key, value in header.items())
    body = body or '# Title\n\n## 目的\n\nSettle the question.\n\n## 結論\n\nThe answer is stated.\n'
    return f'---\n{lines}---\n{body}'


class Fixture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    def docs(self):
        return list(curation.materials(self.root, {'documents': ['docs']}))


class AdoptionSupersession(Fixture):
    def adopt(self, result_id):
        registry = {'schema': 'research-artifact-registry-v1', 'records': {'old': {}, 'new': {}},
                    'superseded': {'old': 'new'},
                    'statistics': {'old.x': {'value': 1, 'unit': '1'}, 'new.x': {'value': 2, 'unit': '1'}}}
        self.write('registry.json', json.dumps(registry))
        self.write('adoption.json', json.dumps({'decision': 'adopted', 'gallery_registry': 'registry.json',
                                                'curation_results': {'R-1': result_id + '.x'}}))
        return artifacts.adopted_statistics(self.root, 'adoption.json')

    def test_superseded_result_is_rejected_and_current_result_passes(self):
        with self.assertRaisesRegex(ValueError, 'Adoption references a superseded result: old'):
            self.adopt('old')
        self.assertEqual(self.adopt('new')['R-1']['value'], 2)


class GalleryCache(Fixture):
    ITEM = {'id': 'fig', 'title': 'Figure', 'rows': [], 'columns': [], 'display': {}, 'metadata': {}}

    def render(self, files):
        def write(item, directory, stem, formats):
            for extension in formats:
                if files:
                    (directory / (stem + '.' + extension)).write_text('x')
        with patch.object(artifacts, 'validate_gallery_item'), patch.object(artifacts, 'write_gallery_exports', side_effect=write) as writer:
            return artifacts.render_gallery_item(self.root, dict(self.ITEM), 'assets', ('html',)), writer

    def test_cached_generation_is_reused_only_when_complete(self):
        first, writer = self.render(True)
        self.assertEqual(writer.call_count, 1)
        again, writer = self.render(True)
        self.assertEqual((again, writer.call_count), (first, 0))
        (self.root / first[0]).unlink()
        with self.assertRaisesRegex(ValueError, 'Incomplete display generation'):
            self.render(True)


class SupersessionChains(Fixture):
    def test_cycle_and_missing_end_are_findings(self):
        self.write('archive/m1.md', material('M-1', 'superseded', supersedes=['M-2']))
        self.write('archive/m2.md', material('M-2', 'superseded', supersedes=['M-1']))
        self.write('m1.md', curation.POINTER + '[M-2](archive/m2.md)\n')
        self.write('m2.md', curation.POINTER + '[M-1](archive/m1.md)\n')
        problems = curation.inspect(self.root, self.docs(), {}, {})
        self.assertEqual({path for path, rows in problems.items()
                          if any(row[0] == '3.1' and '連鎖' in row[2] for row in rows)}, {'archive/m1.md', 'archive/m2.md'})

    def test_live_successor_walk(self):
        def walk(start, rows):
            docs = [curation.parse('a.md', material(i, s, supersedes=sup)) for i, s, sup in rows]
            return curation.live_successor(start, curation.replacements(docs))
        chain = (('M-1', 'superseded', ['M-0']), ('M-2', 'current', ['M-1']))
        self.assertEqual(walk('M-0', chain).header['id'], 'M-2')
        self.assertIsNone(walk('M-0', chain[:1]))  # M-1 is superseded and nothing replaces it
        self.assertIsNone(walk('M-9', chain))


class DependencyPins(Fixture):
    def test_missing_dependency_never_matches_a_pinned_value(self):
        self.assertIsNone(curation.dependency_version(self.root, 'M-2', {}, {}, {}))
        self.write('docs/m1.md', material('M-1', 'current', depends_on={'M-2': '参照先なし'}))
        problems = curation.inspect(self.root, self.docs(), {}, {})
        self.assertEqual([row[0] for row in problems['docs/m1.md']], ['3.3'])
        self.assertIn('M-2 は 参照先なし から 参照先なし に変わりました', problems['docs/m1.md'][0][2])


class HookRefresh(Fixture):
    def test_pending_work_refreshes_once_and_failure_keeps_pending(self):
        self.write(curation.CONFIG, json.dumps({'documents': ['docs'], 'title': 'T', 'purpose': 'P',
                                                'question': 'Q', 'answer': 'A'}))
        self.write('CONTEXT.md', 'context')
        self.write('docs/m1.md', material('M-1', 'current'))
        self.write(curation.STORE, json.dumps({'pending': {'canonical': 'x', 'feedback': {}}}))
        calls = {'materials': 0}
        original = curation.materials

        def counted(*args):
            calls['materials'] += 1
            return original(*args)
        with patch.object(curation, 'materials', counted), \
                patch.object(curation, 'writer', side_effect=ValueError('worker down')) as writer:
            text = curation.hook_context(self.root, 'UserPromptSubmit')
        self.assertEqual(calls['materials'], 1)
        self.assertEqual(writer.call_count, 1)
        self.assertIn('整理の作業が待機中です。make curate: worker down', text)
        self.assertTrue(json.loads((self.root / curation.STORE).read_text()).get('pending'))


if __name__ == '__main__':
    unittest.main()
