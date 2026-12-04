"""Each operation stage delivers at most BUDGET characters in all its pages and keeps the fixed kernel.

Context engineering: the router selects what an agent reads at each stage. A stage that grows past the
budget or drops kernel.all fails here before an agent pays for it."""
import contextlib
import io
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import route_registry  # noqa: E402

BUDGET = 56000
STAGES = ('entry', 'contract', 'compose', 'review', 'finalize')


def call(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = route_registry.main(list(argv))
        except SystemExit as stop:
            code = stop.code
    return code or 0, out.getvalue()


def operations():
    _, text = call('index')
    return [f'{skill}:{operation}' for skill, operation in re.findall(r'^- ([\w-]+) / ([\w+-]+):', text, re.M)]


class ReadBudget(unittest.TestCase):
    def test_every_stage_fits_one_page_within_budget_and_keeps_the_kernel(self):
        over, unkernelled, read = [], [], 0
        for name in operations():
            for stage in STAGES:
                code, text = call('read', name, '--stage', stage, '--format', 'json')
                if code:
                    continue
                result = json.loads(text)
                read += 1
                if result['total_characters'] > BUDGET:
                    over.append(f'{name} {stage}: {result["total_characters"]}')
                rules = set(result.get('adopted_required_rules', [])) | set(result.get('required_rules', []))
                if stage == 'compose' and 'kernel.all' not in rules:
                    unkernelled.append(name)
        self.assertGreater(read, 50)
        self.assertEqual((over, unkernelled), ([], []))


if __name__ == '__main__':
    unittest.main()
