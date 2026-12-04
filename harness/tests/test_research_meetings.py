"""Meeting bundles: verified assets, render receipts for issued drafts, and serialized source edits."""
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import research_meetings as meetings

PNG = b'\x89PNG saved exhibit'


class MeetingBundleTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.bundle = self.root / 'meetings' / 'm1'
        (self.bundle / 'assets').mkdir(parents=True)
        (self.bundle / 'assets' / 'f.png').write_bytes(PNG)
        self.meeting = {
            'schema': 'ers-meeting-v1', 'title': 'T', 'date': '2026-12-04', 'language': 'en', 'project_id': 'p1',
            'kind': 'meeting',
            'sections': [{'id': 's1', 'title': 'One', 'visible': True, 'layout': 'stack', 'artifacts': ['a1'],
                          'caption': '', 'speaker_notes': ''}],
            'artifacts': {'a1': {'id': 'a1', 'title': 'Fig', 'kind': 'figure', 'files': {'png': 'assets/f.png'},
                                 'content_versions': {'png': hashlib.sha256(PNG).hexdigest()},
                                 'public_text': ['The effect is positive.']}}}
        (self.bundle / 'meeting.json').write_text(json.dumps(self.meeting))
        (self.bundle / 'content.md').write_text('<!-- section:s1 -->\n\nBody text.\n')

    def revision(self):
        return meetings.load_meeting(self.bundle)[2]

    def test_verified_asset_checks_saved_hash_for_render_and_native_slides(self):
        entry = self.meeting['artifacts']['a1']
        path, digest = meetings.verified_asset(self.bundle, entry, 'png')
        self.assertEqual((path.name, digest), ('f.png', hashlib.sha256(PNG).hexdigest()))
        self.assertEqual(len(meetings.native_slides_requests(self.bundle)['images']), 1)
        (self.bundle / 'assets' / 'f.png').write_bytes(b'changed after saving')
        with self.assertRaisesRegex(ValueError, 'Saved exhibit changed'):
            meetings.verified_asset(self.bundle, entry, 'png')
        with self.assertRaisesRegex(ValueError, 'Saved exhibit changed'):
            meetings.native_slides_requests(self.bundle)

    def test_issue_draft_needs_a_matching_render_receipt(self):
        meeting, _, _ = meetings.load_meeting(self.bundle)
        source_hash = meetings.content_sha256(meeting, (self.bundle / 'content.md').read_text())
        out = self.root / 'out'
        out.mkdir()
        artifact = out / 'index.html'
        artifact.write_text('<html>deck</html>')
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()

        def issue(draft_id):
            return meetings.issue_draft(self.root, project_id='p1', draft_id=draft_id,
                                        manuscript='meetings/m1', outputs=['out/index.html'])
        with self.assertRaisesRegex(ValueError, 'needs the render receipt'):
            issue('d1')
        good = {'artifact': 'index.html', 'artifact_sha256': digest, 'source_content_sha256': source_hash}
        for name, change in (('artifact', {'artifact': 'other.html'}), ('artifact_sha256', {'artifact_sha256': '0' * 64}),
                             ('source_content_sha256', {'source_content_sha256': '0' * 64})):
            with self.subTest(field=name):
                (out / 'render.json').write_text(json.dumps({**good, **change}))
                with self.assertRaisesRegex(ValueError, 'differs from the selected manuscript'):
                    issue('d1')
        (out / 'render.json').write_text(json.dumps(good))
        self.assertEqual(issue('d1')['draft_id'], 'd1')

    def test_source_edits_hold_the_bundle_lock_and_reject_stale_revisions(self):
        first = self.revision()
        meetings.edit_section(self.bundle, 's1', {'caption': 'first'}, expected_revision=first, body='New body.')
        with self.assertRaisesRegex(ValueError, 'Meeting sources changed'):
            meetings.edit_section(self.bundle, 's1', {'caption': 'second'}, expected_revision=first)
        self.assertEqual(meetings.load_meeting(self.bundle)[0]['sections'][0]['caption'], 'first')
        current = self.revision()
        with meetings.bundle_locked(self.bundle):
            for call in (
                lambda: meetings.edit_section(self.bundle, 's1', {'caption': 'x'}, expected_revision=current),
                lambda: meetings.change_sections(self.bundle, expected_revision=current, order=['s1']),
                lambda: meetings.register_edition(self.bundle, 'https://example.org/d', kind='html',
                                                  expected_revision=current),
                lambda: meetings.fold_into_exhibit(self.bundle, 's1', 's1')):
                with self.assertRaisesRegex(ValueError, 'State writer active'):
                    call()
        self.assertEqual(self.revision(), current)
        meetings.register_edition(self.bundle, 'https://example.org/d', kind='html', expected_revision=current)
        with self.assertRaisesRegex(ValueError, 'Meeting sources changed'):
            meetings.register_edition(self.bundle, 'https://example.org/e', kind='html', expected_revision=current)
        with self.assertRaisesRegex(ValueError, 'Meeting sources changed'):
            meetings.change_sections(self.bundle, expected_revision=current, order=['s1'])


if __name__ == '__main__':
    unittest.main()
