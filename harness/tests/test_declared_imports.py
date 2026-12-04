"""Every module an ERS script imports at top level resolves in the environment that runs the checks.

A missing third-party module stops the script before its --help (lxml in equity_company_case.py, 2026-12)."""
import ast
import importlib.util
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
DIRS = ('harness', 'hooks', 'scripts', 'skills')


def scripts():
    files = subprocess.run(['git', 'ls-files', *DIRS], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    return [ROOT / f for f in files if f.endswith('.py') and '/tests/' not in f and not Path(f).name.startswith('test_')
            and '/templates/' not in f]


def top_level_imports(path):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    for node in tree.body:
        if isinstance(node, ast.Import):
            yield from (alias.name.split('.')[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module.split('.')[0]


class DeclaredImports(unittest.TestCase):
    def test_top_level_imports_resolve(self):
        files = scripts()
        local = {f.stem for f in files} | {p.name for p in ROOT.glob('*') if p.is_dir()}
        missing = []
        for path in files:
            for name in sorted(set(top_level_imports(path))):
                if name in sys.stdlib_module_names or name in local or name == '__future__':
                    continue
                if importlib.util.find_spec(name) is None:
                    missing.append(f'{path.relative_to(ROOT)}: {name}')
        self.assertEqual(missing, [], 'declare these modules in pyproject.toml [tool.pixi.dependencies]')


if __name__ == '__main__':
    unittest.main()
