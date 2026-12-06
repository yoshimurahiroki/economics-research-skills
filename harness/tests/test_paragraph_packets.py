import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import exemplar_pages  # noqa: E402
import paragraph_packets as packets  # noqa: E402


class ParagraphPacketsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        (root / 'a.txt').write_text('Deaths nearly quadrupled between 1999 and 2010. We study the reformulation.\n')
        (root / 'b.txt').write_text('Overdoses increased dramatically since 1999. We compare exposed states.\n')
        self.plan_path = root / 'plan.json'
        self.plan_path.write_text(json.dumps({
            'record': str(root / 'imitation.tsv'), 'language': 'en', 'voice': 'I', 'exemplars': ['a.txt', 'b.txt'],
            'paragraphs': [{'id': 'abstract', 'section': 'Abstract', 'part': 'all', 'job': 'problem, then design',
                            'facts': {'F1': 'Surrenders rose by a quarter between 2016 and 2025.',
                                      'F2': 'The design compares prefectures by stop loss.'}}]}))
        self.plan = packets.load(self.plan_path)
        self.out = root / 'packets'

    def select(self, refs):
        packet = packets.build_select(self.plan, 'abstract')
        self.assertIn('[a.txt all ¶1.1] Deaths nearly quadrupled', packet.read_text())
        (self.out / 'abstract-select.json').write_text(json.dumps({'moves': 'problem, design', 'sentences': [
            {'n': 1, 'job': 'problem', 'from': refs, 'facts': ['F1']},
            {'n': 2, 'job': 'design', 'from': ['a.txt all ¶1.2', 'b.txt all ¶1.2'], 'facts': ['F2']}], 'unplaced': []}))

    def test_a_paragraph_passes_select_write_ingest_review_and_accept(self):
        self.select(['[a.txt all ¶1.1]', 'b.txt all ¶1.1'])
        write = packets.build_write(self.plan, 'abstract').read_text()
        self.assertIn('EXEMPLAR: Deaths nearly quadrupled between 1999 and 2010.', write)
        self.assertIn('FACT F2: The design compares prefectures by stop loss.', write)
        (self.out / 'abstract-text.txt').write_text('Surrenders rose by a quarter between 2016 and 2025.\n')
        self.assertIn('1 sentences written for 2 planned', packets.ingest(self.plan, 'abstract')[0])
        (self.out / 'abstract-text.txt').write_text(
            'Surrenders rose by a quarter between 2016 and 2025.\nI compare prefectures by their loss of stops.\n')
        self.assertEqual(packets.ingest(self.plan, 'abstract'), [])
        record = Path(self.plan['record'])
        self.assertEqual([row['unit'] for row in exemplar_pages.read_rows(record)], ['paragraph', 'sentence', 'sentence'])
        review = packets.build_review(self.plan, 'abstract').read_text()
        self.assertIn('DRAFT     I compare prefectures by their loss of stops.', review)
        self.assertIn('FACT      The design compares prefectures by stop loss.', review)
        self.assertIn('never ask for a hedge', review)
        (self.out / 'abstract-review.txt').write_text('ok\n')
        self.assertIn('abstract s1: no verdict line', packets.accept(self.plan, 'abstract'))
        (self.out / 'abstract-review.txt').write_text(
            'abstract s1 verdict: same\nabstract s2 verdict: the exemplar names the design first\n')
        self.assertTrue(packets.accept(self.plan, 'abstract'))
        rewrite = packets.build_write(self.plan, 'abstract').read_text()
        self.assertIn('the exemplar names the design first', rewrite)
        self.assertIn('I compare prefectures by their loss of stops.', rewrite)
        (self.out / 'abstract-review.txt').write_text(
            'abstract s1 verdict: same: the clauses follow\nabstract s2 verdict: samely ordered\n')
        self.assertEqual(packets.verdicts(self.plan, 'abstract'), ([], ['abstract s2: samely ordered']))
        for line in ('same', 'same.', 'same | the order follows', 'Same. The draft follows'):
            (self.out / 'abstract-review.txt').write_text(f'abstract s1 verdict: same\nabstract s2 verdict: {line}\n')
            self.assertEqual(packets.verdicts(self.plan, 'abstract'), ([], []))
        self.assertEqual(packets.accept(self.plan, 'abstract'), [])
        exemplar_pages.log(record, 'read', 'a.txt', 'pages 1-1')
        exemplar_pages.log(record, 'read', 'b.txt', 'pages 1-1')
        self.assertEqual(exemplar_pages.record_problems(record), [])
        self.assertIn('## Abstract', packets.assemble(self.plan))
        paper = ('\\begin{abstract}\nSurrenders rose by a quarter between 2016 and 2025. '
                 'I compare prefectures by their loss of stops.\n\\end{abstract}\n')
        self.assertEqual(packets.accepted_problems(record, [('paper.tex', paper)]), [])
        edited = paper.replace('by a quarter', 'by 26 percent, a quarter,')
        self.assertIn('1 of 1 paragraphs carry no accepted mark', packets.accepted_problems(record, [('paper.tex', edited)])[0])
        self.assertEqual(packets.accepted_problems(record, [('deck.md', 'Orders rose.\n')]), [])

    def test_selection_takes_only_printed_sentences(self):
        self.select(['a.txt all ¶1.1', 'b.txt all ¶3.1'])
        with self.assertRaisesRegex(ValueError, 'b.txt all ¶3.1 was not printed'):
            packets.build_write(self.plan, 'abstract')


if __name__ == '__main__':
    unittest.main()
