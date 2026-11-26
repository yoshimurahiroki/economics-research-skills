"""Project-scoped lexical decisions remain proposals, never scientific rewrites."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import slop


class ProjectLexiconTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'labor'
        self.root.mkdir()
        self.policy = slop.delivery_policy()

    def write(self, rows, *, root=None, path=None, version='labor-v1', **extra):
        root = self.root if root is None else root
        path = root / slop.PROJECT_LEXICON if path is None else path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'version': version, 'entries': rows, **extra}, ensure_ascii=False, indent=2),
                        encoding='utf-8')
        return path

    @staticmethod
    def entry(id='equilibrium', action='watch', term='均衡推定', **kwargs):
        return {'id': id, 'action': action, 'term': term, 'positive': term + 'を報告した。',
                'negative': '標準誤差を報告した。', 'reason': '採択した推定対象と定義を照合する。', **kwargs}

    def resolve(self, rows, **kwargs):
        self.write(rows, **kwargs)
        project = slop.resolve(self.root)
        self.assertEqual([d for d in project['diagnostics'] if d['severity'] == 'error'], [])
        return project

    def scan(self, source, project, **kwargs):
        result = slop.project_candidates(source, self.policy, project, **kwargs)
        self.assertEqual(result['diagnostics'], [])
        for hit in result['candidates']:
            self.assertEqual(source[hit['start']:hit['end']], hit['text'])
        return result

    def test_resolution_scope_and_versions(self):
        path = self.write([self.entry()])
        first = slop.resolve(self.root)
        self.assertEqual(first['project_sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(first['version'], 'labor-v1')
        self.assertEqual(len(first['sha256']), 64)
        self.assertEqual(len(slop.whitelist()), len(first['base']))
        self.assertEqual(len(first['entries']), 1)
        self.assertEqual(slop.resolve(self.root)['sha256'], first['sha256'])
        explicit = self.write([self.entry('alternative', term='需要推定')], path=self.root / 'review.json', version='v2')
        override = slop.resolve(self.root, explicit.relative_to(self.root))
        self.assertEqual([r['id'] for r in override['entries']], ['alternative'])
        self.assertNotEqual(override['sha256'], first['sha256'])
        self.assertEqual(override['base_sha256'], first['base_sha256'])
        other = self.root.parent / 'different-study'
        other.mkdir()
        self.assertEqual(slop.resolve(other)['entries'], [])
        self.assertEqual(slop.resolve(self.root / 'private-config')['entries'], [])
        self.assertEqual(slop.resolve(other, path)['diagnostics'][0]['severity'], 'error')
        bad = self.write([self.entry()], path=self.root / 'scoped.json', project_root='../different-study')
        self.assertEqual(slop.resolve(self.root, bad)['diagnostics'][0]['code'], 'invalid_dictionary')
        target = other / 'private-config/lexicon.json'
        self.write([self.entry()], root=other, path=target)
        symlink = self.root / 'outside.json'
        symlink.symlink_to(target)
        self.assertEqual(slop.resolve(self.root, symlink)['diagnostics'][0]['code'], 'invalid_dictionary')
        secret = self.root / 'credentials.json'
        secret.write_text('not read', encoding='utf-8')
        self.assertIsNone(slop.resolve(self.root, secret)['project_sha256'])

    def test_literals_scope_preference_and_protected_span(self):
        rows = [self.entry('term', 'preferred', '処置', preferred='処置群', genres=['paper'], fields=['labor'],
                           positive='処置の推定値を表2に示した。', negative='処置群の推定値を示した。'),
                self.entry('estimate', 'watch', 'ATT', kind='estimand',
                           positive='ATTを報告した。', negative='ATTENTIONを引く。'),
                self.entry('institution', 'watch', '労働力調査', kind='source',
                           context='標本', positive='労働力調査の標本を用いた。', negative='労働力調査を紹介した。')]
        project = self.resolve(rows)
        source = '処置の推定値を表2に示した。処置群の推定値を示した。ATTを報告した。ATTENTION、att。\n'
        source += '労働力調査の標本を用いた。労働力調査を紹介した。`ATT`と$ATT$。'
        result = self.scan(source, project, genre='paper', field='labor', profile='general',
                           section_at=lambda a, b: {'section': '推定結果'})
        self.assertEqual([r['id'] for r in result['candidates']], ['term', 'estimate', 'institution'])
        self.assertEqual(result['candidates'][0]['preferred'], '処置群')
        self.assertEqual(result['candidates'][0]['section'], '推定結果')
        self.assertEqual(result['candidates'][0]['dictionary_sha256'], project['sha256'])
        self.assertIn('処置の推定値', result['candidates'][0]['context'])
        self.assertTrue(all(r['decision'] == 'consult' and r['action'] == 'review' and not r['applied']
                            for r in result['candidates']))
        self.assertTrue(any(r['reason'] == 'inside preferred term' for r in result['excluded']))
        self.assertTrue(any(r['reason'] == 'context differs' for r in result['excluded']))
        self.assertTrue(any(r['reason'] == 'protected source span' for r in result['excluded']))
        out = self.scan(source, project, genre='slides', field='macro')
        self.assertNotIn('term', [r['id'] for r in out['candidates']])

    def test_lexical_only_allow_does_not_hide_science_or_other_hit(self):
        rows = [self.entry('allow', 'allow', '価格を動かす', rule='ja-variable-move-calque',
                           positive='政策は価格を動かす。', negative='需要を動かす。'),
                self.entry('watch', 'watch', '価格を動かす'),
                self.entry('watch-demand', 'watch', '需要を動かす'),
                self.entry('allow-description', 'allow', '推定値', reason='推定値の名称は統一済み。')]
        project = self.resolve(rows)
        source = '政策は価格を動かす。政策は需要を動かす。推定値はゼロと整合する。'
        result = self.scan(source, project)
        self.assertEqual([source[a:b] for a, b in result['exemptions']['ja-variable-move-calque']],
                         ['価格を動かす', '推定値'])
        matches = [(r['id'], m.group()) for r, m in slop.prose_matches(source, self.policy, project=project)]
        self.assertIn(('ja-variable-move-calque', '需要を動かす'), matches)
        self.assertNotIn(('ja-variable-move-calque', '価格を動かす'), matches)
        self.assertTrue(any(id == 'ja-reading-inference-phrasing' for id, _ in matches))
        self.assertEqual(len(slop.whitelist(project)), len(slop.whitelist()) + 2)
        self.assertEqual(len(slop.whitelist_patterns(project)['project']), 2)
        rows.append(self.entry('allow-all', 'allow', '価格を動かす'))
        result = self.scan(source, self.resolve(rows))
        self.assertEqual([r['id'] for r in result['candidates']], ['watch-demand'])
        invalid = self.entry('science', 'allow', 'ゼロと整合', rule='ja-reading-inference-phrasing')
        self.write([invalid])
        self.assertEqual(slop.resolve(self.root)['diagnostics'][0]['code'], 'invalid_entry')

    def test_definition_first_occurrence_and_distinct_estimands(self):
        rows = [self.entry('late', 'definition', 'LATE', kind='estimand', importance=5, definition_text='局所平均処置効果'),
                self.entry('att', 'definition', 'ATT', kind='estimand', definition_ref='study.pdf:p11'),
                self.entry('variable', 'watch', 'wage_hat', kind='variable')]
        project = self.resolve(rows)
        source = 'LATEの推定値を示した。ATTとLATEを区別する。`wage_hat`は変数IDである。'
        result = self.scan(source, project, profile='general')
        self.assertEqual([r['id'] for r in result['candidates']], ['late', 'att'])
        first, second = result['candidates']
        self.assertEqual((first['start'], first['occurrences'], first['importance'], first['definition_status']),
                         (0, 2, 5, 'missing'))
        self.assertEqual(second['definition_status'], 'reference_available')
        self.assertEqual(second['definition_ref'], 'study.pdf:p11')
        self.assertTrue(any(p['kind'] == 'variable' for p in result['protected_terms']))
        self.assertEqual(self.scan(source, project, profile='expert')['candidates'], [])
        defined = self.scan('局所平均処置効果（LATE）を推定した。', project, profile='general')
        self.assertEqual(defined['candidates'], [])
        unconfigured = self.scan('The estimate was late. ATTとLATEは推定対象が異なる。', slop.resolve(self.root, self.write([], path=self.root / 'empty.json')))
        self.assertEqual([x['text'] for x in unconfigured['protected_terms']], ['ATT', 'LATE'])

    def test_bad_regex_conflict_scope_and_limits(self):
        valid = {k: v for k, v in self.entry('regex').items() if k != 'term'}
        valid.update(pattern=r'(?P<hit>係数)[0-9]+', positive='係数2を報告した。', negative='係数を報告した。')
        bad = dict(valid, id='bad', pattern='(')
        too_long = dict(valid, id='long', pattern='a' * (slop.MAX_LEXICON_PATTERN + 1))
        bad_example = dict(valid, id='example', negative='係数2を報告した。')
        conflict = self.entry('conflict', 'preferred', '均衡推定', preferred='需要推定')
        self.write([valid, valid, bad, too_long, bad_example, self.entry(), conflict])
        project = slop.resolve(self.root)
        self.assertEqual([d['code'] for d in project['diagnostics']],
                         ['duplicate', 'invalid_entry', 'invalid_entry', 'invalid_entry', 'invalid_entry'])
        self.assertTrue(all(d['line'] and d['entry'] for d in project['diagnostics']))
        result = self.scan('係数2を報告した。', project)
        self.assertEqual(result['candidates'][0]['text'], '係数')
        with patch.object(slop, 'LEXICON_TIMEOUT', 0):
            timeout = slop.project_candidates('係数2を報告した。', self.policy, project)
        self.assertEqual(timeout['diagnostics'][0]['code'], 'regex_timeout')
        self.assertFalse(timeout['candidates'])
        with patch.object(slop, 'MAX_LEXICON_REGEX', 1):
            self.write([valid, dict(valid, id='extra')])
            self.assertEqual(slop.resolve(self.root)['diagnostics'][0]['code'], 'invalid_entry')
        self.write([self.entry()] * (slop.MAX_LEXICON_ENTRIES + 1))
        self.assertEqual(slop.resolve(self.root)['diagnostics'][0]['code'], 'invalid_dictionary')

    def test_adopted_comment_proposal_and_no_dictionary_mutation(self):
        path = self.write([self.entry()])
        before = path.read_bytes()
        comment = {'decision': 'adopted', 'evidence': 'review-v2:comment-8', 'entry': self.entry('review', term='介入群')}
        for flags in ({}, {'approved': True}, {'consent': True}):
            with self.assertRaises(ValueError):
                slop.propose_lexicon_entry(comment, **flags)
        proposed = slop.propose_lexicon_entry(comment, approved=True, consent=True)
        self.assertEqual(proposed['source'], 'review-v2:comment-8')
        self.assertEqual(proposed['positive'], '介入群を報告した。')
        self.assertEqual(path.read_bytes(), before)
        with self.assertRaises(ValueError):
            slop.propose_lexicon_entry(dict(comment, decision='pending'), approved=True, consent=True)

    def test_base_whitelist_legacy_shape_and_context(self):
        entry = next(r for r in slop.whitelist() if r['rule'] == 'g3-ja-translation-follow')
        self.assertEqual(set(entry), {'rule', 'pattern', 'meaning', 'source', 'pass', 'fail'})
        self.assertEqual(slop.fix(entry['pass'], 'draft.md', self.policy, inspect=True)[1]['flagged'], [])
        self.assertTrue(any(r['rule'] == entry['rule'] for r in slop.prose_problems(entry['fail'], self.policy)))


if __name__ == '__main__':
    unittest.main()
