"""The extension list rejects duplicates under the same case-insensitive match the installer uses."""
from pathlib import Path
import json
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


def dry_run(recommendations):
    with tempfile.TemporaryDirectory() as directory:
        project = Path(directory)
        (project / 'scripts').mkdir()
        (project / '.vscode').mkdir()
        shutil.copy(ROOT / 'scripts/setup_extensions.sh', project / 'scripts')
        (project / '.vscode/extensions.json').write_text(json.dumps({'recommendations': recommendations}))
        return subprocess.run(['bash', str(project / 'scripts/setup_extensions.sh'), '--client', 'code'],
                              capture_output=True, text=True)


class DuplicateExtensions(unittest.TestCase):
    def test_case_variants_of_one_id_are_a_duplicate(self):
        run = dry_run(['ms-python.python', 'MS-Python.Python'])
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('Invalid extension list', run.stderr)

    def test_distinct_ids_are_listed(self):
        run = dry_run(['ms-python.python', 'openai.chatgpt'])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn('ms-python.python', run.stdout)


if __name__ == '__main__':
    unittest.main()
