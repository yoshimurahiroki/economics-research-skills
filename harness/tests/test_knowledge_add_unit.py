"""Add units through the CLI against an isolated canonical source collection."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
REFERENCES = Path('skills/econ-knowledge/references')
SCRIPT = ROOT / 'skills/econ-knowledge/scripts/knowledge.py'


class AddKnowledgeUnit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        # The generator also verifies repository-relative model contracts and links.
        project = Path(temporary.name) / 'ers'
        shutil.copytree(ROOT, project, symlinks=True,
                        ignore=shutil.ignore_patterns('.git', '.pixi', '.cache', '__pycache__',
                                                      '.ruff_cache', '.econ-distribution-*'))
        cls.base = project / REFERENCES
        cls.catalog = cls.base / 'catalog.json'

    def command(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), '--base', str(self.base), *args],
                              capture_output=True, text=True)

    def add(self, ident='CAUSAL-08', chapter=11, jel='C21', *, extra=()):
        return self.command('add-unit', '--chapter', str(chapter), '--id', ident,
                            '--title', '標本抽出', '--domain', '因果推論', '--subdomain', '標本',
                            '--use-when', '標本を抽出する', '--input', '母集団', '--input', '標本枠',
                            '--output', '標本', '--jel', jel, *extra)

    def rejected(self, *args, **kwargs):
        raw = self.catalog.read_bytes()
        chapters = {p: p.read_bytes() for p in (self.base / 'chapters').glob('*.md')}
        result = self.add(*args, **kwargs)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(self.catalog.read_bytes(), raw)
        self.assertEqual({p: p.read_bytes() for p in chapters}, chapters)
        return result.stderr

    def test_add_build_check(self):
        raw = self.catalog.read_bytes().replace(b'"schema_version": 2', b'"schema_version":  2', 1)
        self.catalog.write_bytes(raw)
        before = json.loads(raw)
        chapter = before['chapters'][10]
        chapter_path = self.base / chapter['file']
        body = chapter_path.read_bytes()
        result = self.add(extra=('--jel', 'C23', '--output', '抽出確率',
                                 '--related', 'CAUSAL-01', '--related', 'STAT-01'))
        self.assertEqual(result.returncode, 0, result.stderr)
        updated_raw = self.catalog.read_bytes()
        self.assertIn(b'"schema_version":  2', updated_raw)
        after = json.loads(updated_raw)
        self.assertEqual(after['unit_count'], before['unit_count'] + 1)
        self.assertEqual(after['chapters'][10]['units'], chapter['units'] + ['CAUSAL-08'])
        index = next(i for i, row in enumerate(after['units']) if row['id'] == 'CAUSAL-08')
        self.assertEqual(after['units'][index - 1]['id'], 'CAUSAL-07')
        self.assertEqual(after['units'][index + 1]['id'], 'ADVCAUSAL-01')
        unit = after['units'][index]
        self.assertEqual(list(unit), list(before['units'][index - 1]))
        self.assertEqual(unit['concept_ids'], ['C-CAUSAL-08', 'C-CH-11'])
        self.assertEqual(unit['contract_ids'], [])
        self.assertEqual(unit['jel_codes'], ['C21', 'C23'])
        concept = after['concepts'][-1]
        self.assertEqual(concept['id'], 'C-CAUSAL-08')
        self.assertEqual(concept['preferred']['ja'], unit['title'])
        self.assertEqual(concept['definition'], {'unit': unit['id'], 'anchor': unit['anchor']})
        self.assertEqual(concept['broader'], ['C-CH-11'])
        self.assertEqual(concept['kind'], 'concept')
        self.assertEqual(concept['jel_codes'], unit['jel_codes'])
        relations = after['relations'][-2:]
        self.assertEqual([row['target'] for row in relations], ['CAUSAL-01', 'STAT-01'])
        self.assertTrue(all(row['source'] == unit['id'] and row['type'] == 'related'
                            for row in relations))
        self.assertTrue(chapter_path.read_bytes().startswith(body))
        self.assertIn('<a id="causal-08"></a>\n\n## CAUSAL-08　標本抽出\n',
                      chapter_path.read_text())
        build = self.command('build')
        self.assertEqual(build.returncode, 0, build.stderr)
        check = self.command('check')
        self.assertEqual(check.returncode, 0, check.stderr)
        self.assertEqual(json.loads(check.stdout)['differing'], 0)
        self.assertTrue((self.base / 'units/CAUSAL-08.md').is_file())
        read = self.command('read', 'CAUSAL-08', '--focus')
        self.assertEqual(read.returncode, 0, read.stderr)
        self.assertEqual(json.loads(read.stdout)['units'][0]['metadata']['related'],
                         ['CAUSAL-01', 'STAT-01'])
        # Invert the semantic changes and compare the whole catalog.
        after['unit_count'] -= 1
        after['chapters'][10]['units'].pop()
        after['units'].pop(index)
        after['concepts'].pop()
        del after['relations'][-2:]
        self.assertEqual(after, before)

    def test_duplicate_id(self):
        error = self.rejected('MATH-01', 1)
        self.assertIn('already used', error)
        self.assertIn('--id MATH-11', error)

    def test_skipped_id(self):
        self.assertIn('--id MATH-11', self.rejected('MATH-12', 1))

    def test_unknown_jel(self):
        self.assertIn('Unknown JEL ZZZ', self.rejected('MATH-11', 1, 'ZZZ'))

    def test_all_errors_in_one_execution(self):
        error = self.rejected('MATH-01', 1, 'ZZZ',
                              extra=('--jel', 'XYZ', '--related', 'UNKNOWN-01',
                                     '--input', '母集団'))
        for message in ('--id MATH-11', 'already used', 'Unknown JEL ZZZ',
                        'Unknown JEL XYZ', 'Invalid related ID UNKNOWN-01', '--input 母集団 once'):
            self.assertIn(message, error)

    def test_wrong_prefix(self):
        self.assertIn('--id MATH-11', self.rejected('STAT-10', 1))

    def test_existing_gap_uses_next_number_after_last(self):
        self.assertIn('--id HEALTH-09', self.rejected('HEALTH-07', 26))

    def test_chapter_without_classification(self):
        result = self.add('FORM-31', 36)
        self.assertEqual(result.returncode, 0, result.stderr)
        catalog = json.loads(self.catalog.read_bytes())
        concept = next(row for row in catalog['concepts'] if row['id'] == 'C-CH-36')
        self.assertEqual(concept['kind'], 'classification')
        self.assertEqual(catalog['units'][-1]['concept_ids'], ['C-FORM-31', 'C-CH-36'])
        build = self.command('build')
        self.assertEqual(build.returncode, 0, build.stderr)
        check = self.command('check')
        self.assertEqual(check.returncode, 0, check.stderr)


if __name__ == '__main__':
    unittest.main()
