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
        (root / 'c.txt').write_text('Cases rose after 2000. We compare regions.\n')
        self.plan_path = root / 'plan.json'
        self.plan_path.write_text(json.dumps({
            'record': str(root / 'imitation.tsv'), 'language': 'en', 'voice': 'I', 'exemplars': ['a.txt', 'b.txt', 'c.txt'],
            'question': 'Why did surrenders rise?', 'answer': 'Stops matter',
            'claims': {'C1': {'claim': 'Stops matter', 'parent': None},
                       'C2': {'claim': 'Surrenders rose', 'parent': 'C1'}},
            'paragraphs': [{'claim': 'C2', 'id': 'abstract', 'section': 'Abstract', 'part': 'all', 'job': 'problem, then design',
                            'facts': {'F1': 'surrenders: up a quarter, 2016 to 2025',
                                      'F2': 'The design compares prefectures by stop loss.'}}]}))
        self.plan = packets.load(self.plan_path)
        self.out = root / 'packets'

    def test_load_rejects_unlinked_paragraph_and_leaf(self):
        self.plan['paragraphs'][0]['claim'] = 'outside'
        self.plan_path.write_text(json.dumps(self.plan))
        with self.assertRaises(ValueError) as result:
            packets.load(self.plan_path)
        self.assertIn('outside', str(result.exception))
        self.assertIn('C2', str(result.exception))

    def select(self, refs):
        packet = packets.build_select(self.plan, 'abstract')
        self.assertIn('[a.txt all ¶1.1] Deaths nearly quadrupled', packet.read_text())
        (self.out / 'abstract-select.json').write_text(json.dumps({'paragraphs': ['[a.txt all ¶1]', 'b.txt all ¶1', 'c.txt all ¶1'],
            'moves': 'problem, design', 'sentences': [
            {'n': 1, 'job': 'problem', 'from': refs, 'facts': ['F1']},
            {'n': 2, 'job': 'design', 'from': ['a.txt all ¶1.2', 'b.txt all ¶1.2'], 'facts': ['F2']}], 'unplaced': []}))

    def test_a_paragraph_passes_select_write_ingest_review_and_accept(self):
        self.select(['[a.txt all ¶1.1]', 'b.txt all ¶1.1'])
        write = packets.build_write(self.plan, 'abstract').read_text()
        self.assertIn('[a.txt all ¶1]\nDeaths nearly quadrupled between 1999 and 2010. We study the reformulation.', write)
        self.assertIn('EXEMPLAR: Deaths nearly quadrupled between 1999 and 2010.', write)
        self.assertIn('FACT F2 (content only; its wording is no model): The design compares prefectures by stop loss.', write)
        (self.out / 'abstract-text.txt').write_text('Surrenders rose by a quarter between 2016 and 2025.\n')
        self.assertIn('1 sentences written for 2 planned', packets.ingest(self.plan, 'abstract')[0])
        (self.out / 'abstract-text.txt').write_text(
            'Surrenders rose by a quarter between 2016 and 2025.\nI compare prefectures by their loss of stops.\n')
        self.assertEqual(packets.ingest(self.plan, 'abstract'), [])
        record = Path(self.plan['record'])
        self.assertEqual([row['unit'] for row in exemplar_pages.read_rows(record)], ['paragraph', 'sentence', 'sentence'])
        review = packets.build_review(self.plan, 'abstract').read_text()
        self.assertIn('DRAFT PARAGRAPH\nSurrenders rose by a quarter between 2016 and 2025. I compare prefectures by their loss of stops.', review)
        self.assertIn('DRAFT     I compare prefectures by their loss of stops.', review)
        self.assertIn('FACT      The design compares prefectures by stop loss.', review)
        self.assertIn('never ask for a hedge', review)
        (self.out / 'abstract-review.txt').write_text('ok\n')
        self.assertIn('abstract s1: no verdict line', packets.accept(self.plan, 'abstract'))
        (self.out / 'abstract-review.txt').write_text(
            'PARAGRAPH form: problem, design\nPARAGRAPH verdict: same\nabstract s1 form: problem\nabstract s1 verdict: same\n'
            'abstract s2 form: design\nabstract s2 verdict: the exemplar names the design first\n')
        self.assertTrue(packets.accept(self.plan, 'abstract'))
        rewrite = packets.build_write(self.plan, 'abstract').read_text()
        self.assertIn('the exemplar names the design first', rewrite)
        self.assertIn('the exemplar names the design first', packets.build_select(self.plan, 'abstract').read_text())
        self.assertIn('I compare prefectures by their loss of stops.', rewrite)
        (self.out / 'abstract-review.txt').write_text(
            'PARAGRAPH form: problem, design\nPARAGRAPH verdict: same\nabstract s1 form: problem\nabstract s1 verdict: same: the clauses follow\n'
            'abstract s2 form: design\nabstract s2 verdict: samely ordered\n')
        self.assertEqual(packets.verdicts(self.plan, 'abstract'), ([], ['abstract s2: samely ordered']))
        for line in ('same', 'same.', 'same | the order follows', 'Same. The draft follows'):
            (self.out / 'abstract-review.txt').write_text('PARAGRAPH form: problem, design\nPARAGRAPH verdict: same\nabstract s1 form: problem\nabstract s1 verdict: same\n'
                                                       f'abstract s2 form: design\nabstract s2 verdict: {line}\n')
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

    def test_review_marks_a_sentence_that_keeps_its_fact_wording(self):
        self.select(['a.txt all ¶1.1', 'b.txt all ¶1.1'])
        fact = self.plan['paragraphs'][0]['facts']['F2']
        (self.out / 'abstract-text.txt').write_text('Surrenders rose by a quarter between 2016 and 2025.\n' + fact + '\n')
        self.assertEqual(packets.ingest(self.plan, 'abstract'), [])
        review = packets.build_review(self.plan, 'abstract').read_text()
        self.assertIn(f'FACT      {fact}  [the draft sentence keeps this wording]', review)
        self.assertIn('FACT      surrenders: up a quarter, 2016 to 2025\n', review)

    def test_exemplar_names_with_spaces_pass_select_and_ingest(self):
        root = Path(self.tmp.name)
        for old, new in (('a.txt', 'a one.txt'), ('b.txt', 'b two.txt')):
            (root / old).rename(root / new)
        plan = json.loads(self.plan_path.read_text())
        plan['exemplars'] = ['a one.txt', 'b two.txt', 'c.txt']
        self.plan_path.write_text(json.dumps(plan))
        self.plan = packets.load(self.plan_path)
        self.assertIn('[a one.txt all ¶1.1] Deaths nearly quadrupled', packets.build_select(self.plan, 'abstract').read_text())
        (self.out / 'abstract-select.json').write_text(json.dumps({'paragraphs': ['a one.txt all ¶1', 'b two.txt all ¶1', 'c.txt all ¶1'],
            'moves': 'problem, design', 'sentences': [
            {'n': 1, 'job': 'problem', 'from': ['a one.txt all ¶1.1', 'b two.txt all ¶1.1'], 'facts': ['F1']},
            {'n': 2, 'job': 'design', 'from': ['a one.txt all ¶1.2', 'b two.txt all ¶1.2'], 'facts': ['F2']}],
            'unplaced': []}))
        (self.out / 'abstract-text.txt').write_text('Surrenders rose by a quarter between 2016 and 2025.\n'
                                                    'I compare prefectures by their loss of stops.\n')
        self.assertEqual(packets.ingest(self.plan, 'abstract'), [])

    def prepare_review(self):
        self.select(['a.txt all ¶1.1', 'b.txt all ¶1.1'])
        text = self.out / 'abstract-text.txt'
        text.write_text('Surrenders rose by a quarter between 2016 and 2025.\n'
                        'I compare prefectures by their loss of stops.\n')
        self.assertEqual(packets.ingest(self.plan, 'abstract'), [])
        packets.build_review(self.plan, 'abstract')
        (self.out / 'abstract-review.txt').write_text(
            'PARAGRAPH form: problem, design\nPARAGRAPH verdict: same\nabstract s1 form: problem\nabstract s1 verdict: same\n'
            'abstract s2 form: design\nabstract s2 verdict: same\n')
        return text

    def test_accept_rejects_text_changed_after_review(self):
        text = self.prepare_review()
        text.write_text(text.read_text().replace('a quarter', 'a third'))
        problems = packets.accept(self.plan, 'abstract')
        self.assertTrue(problems)
        self.assertIn('sentence 1', ' '.join(problems))
        self.assertIn('new agent', ' '.join(problems))
        self.assertFalse((self.out / 'abstract-accepted').exists())

    def test_assemble_uses_accepted_text(self):
        text = self.prepare_review()
        self.assertEqual(packets.accept(self.plan, 'abstract'), [])
        original = packets.assemble(self.plan)
        self.assertIn('a quarter', original)
        text.write_text(text.read_text().replace('a quarter', 'a third'))
        self.assertEqual(packets.assemble(self.plan), original)
        text.unlink()
        self.assertEqual(packets.assemble(self.plan), original)

    def test_selection_requires_printed_paragraphs_and_their_sentences(self):
        with (Path(self.tmp.name) / 'a.txt').open('a') as file:
            file.write('\nAnother result. We study another reform.\n\nA third result. We compare firms.\n')
        self.select(['a.txt all ¶1.1', 'b.txt all ¶1.1'])
        path = self.out / 'abstract-select.json'
        chosen = json.loads(path.read_text())
        for paragraphs, message in [
            (['a.txt all ¶1'] * 3, 'three or more'),
            (['a.txt all ¶1', 'a.txt all ¶2', 'a.txt all ¶3'], 'two or more'),
            (['a.txt all ¶1', 'b.txt all ¶1', 'c.txt all ¶2'], 'was not printed'),
            (['a.txt all ¶1', 'a.txt all ¶2', 'c.txt all ¶1'], 'outside the chosen paragraphs'),
        ]:
            with self.subTest(paragraphs=paragraphs):
                chosen['paragraphs'] = paragraphs
                path.write_text(json.dumps(chosen))
                with self.assertRaisesRegex(ValueError, message):
                    packets.selection(self.plan, 'abstract')

    def test_selection_requires_distinct_labels(self):
        self.select(['a.txt all ¶1.1', '[a.txt all ¶1.1]'])
        with self.assertRaisesRegex(ValueError, 'two or more exemplar sentences'):
            packets.selection(self.plan, 'abstract')

    def test_verdicts_requires_form_for_each_sentence(self):
        self.prepare_review()
        (self.out / 'abstract-review.txt').write_text(
            'PARAGRAPH form: problem, design\nPARAGRAPH verdict: same\nabstract s1 form: problem\nabstract s1 verdict: same\nabstract s2 verdict: same\n')
        self.assertEqual(packets.verdicts(self.plan, 'abstract'), (['abstract s2: no form line'], []))
        path = self.out / 'abstract-review.txt'
        complete = path.read_text().replace('abstract s2 verdict:', 'abstract s2 form: design\nabstract s2 verdict:')
        path.write_text(complete.replace('PARAGRAPH verdict: same\n', ''))
        self.assertEqual(packets.verdicts(self.plan, 'abstract'), (['PARAGRAPH: no verdict line'], []))
        path.write_text(complete.replace('PARAGRAPH form: problem, design\n', ''))
        self.assertEqual(packets.verdicts(self.plan, 'abstract'), (['PARAGRAPH: no form line'], []))
        path.write_text(complete.replace('PARAGRAPH verdict: same', 'PARAGRAPH verdict: departs: order'))
        self.assertEqual(packets.verdicts(self.plan, 'abstract'), ([], ['PARAGRAPH: departs: order']))

    def test_selection_checks_fact_coverage(self):
        self.select(['a.txt all ¶1.1', 'b.txt all ¶1.1'])
        path = self.out / 'abstract-select.json'
        chosen = json.loads(path.read_text())
        chosen['sentences'][1]['facts'] = []
        chosen['unplaced'] = ['OUTSIDE']
        path.write_text(json.dumps(chosen))
        with self.assertRaises(ValueError) as result:
            packets.selection(self.plan, 'abstract')
        self.assertIn('F2', str(result.exception))
        self.assertIn('OUTSIDE', str(result.exception))
        chosen['unplaced'] = ['F2']
        path.write_text(json.dumps(chosen))
        chosen['paragraphs'][0] = 'a.txt all ¶1'
        self.assertEqual(packets.selection(self.plan, 'abstract'), chosen)

    def test_selection_takes_only_printed_sentences(self):
        self.select(['a.txt all ¶1.1', 'b.txt all ¶3.1'])
        with self.assertRaisesRegex(ValueError, 'b.txt all ¶3.1 was not printed'):
            packets.build_write(self.plan, 'abstract')


if __name__ == '__main__':
    unittest.main()
