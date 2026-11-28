"""M3 P3/P5/P8: economic interpretation and existing review contracts.

The paired texts and reader judgments are constructed fixtures. Tests check the
retrieval, arithmetic, quote/version binding and disposition of those judgments;
actual improvement in generated research answers needs a reader comparison.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

# Sibling test modules and harness modules resolve under both `python -m unittest harness.tests.X`
# and `unittest discover -s harness/tests`.
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from test_writing_review import imported_run
from test_writing_review_events import ReaderHost
import paragraph as p

ROOT = Path(__file__).resolve().parents[2]
KNOWLEDGE = ROOT / 'skills/econ-knowledge/scripts/knowledge.py'


def knowledge(*args):
    result = subprocess.run([sys.executable, str(KNOWLEDGE), *args], cwd=ROOT,
                            check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


class KnowledgeApplicationTests(unittest.TestCase):
    def test_method_stages_retain_definitions_and_supply_interpretation_units(self):
        stages = {stage: knowledge('method', '--method', 'iv_gmm', '--design', 'iv',
                                   '--stage', stage)
                  for stage in ('contract', 'compose', 'review')}
        base = {row['id']: row['version'] for row in stages['contract']['units']}
        for stage, result in stages.items():
            with self.subTest(stage=stage):
                self.assertEqual(result['status'], 'ready')
                self.assertEqual([row['id'] for row in result['units']], result['closure_ids'])
                versions = {row['id']: row['version'] for row in result['units']}
                self.assertTrue(base.items() <= versions.items())
                seen = set()
                for row in result['units']:
                    self.assertTrue(set(row['metadata']['prerequisites']) <= seen)
                    self.assertTrue(row['body'])
                    seen.add(row['id'])
        review = {row['id']: row for row in stages['review']['units']}
        self.assertIn('STAT-06', review)
        self.assertNotIn('STAT-06', base)

    def test_t4_selected_definition_and_prerequisite_versions(self):
        plan = knowledge('plan', 'DEMAND-01', '--read')
        self.assertEqual(plan['selected_ids'], ['DEMAND-01'])
        self.assertEqual([row['id'] for row in plan['units']], plan['required_ids'])
        seen = set()
        for row in plan['units']:
            self.assertTrue(set(row['metadata']['prerequisites']) <= seen)
            self.assertTrue(row['version'])
            seen.add(row['id'])
        unit = next(row for row in plan['units'] if row['id'] == 'DEMAND-01')
        self.assertIn('離散選択需要', unit['body'])
        self.assertIn(r'-\alpha p', unit['body'])
        # Homogeneous logit, fixed rival utilities and outside option. These are
        # stipulated model inputs; the derivative is not a measured case value.
        alpha, share = 1, 0.5
        self.assertEqual(-alpha * share * (1 - share), -0.25)


# The input and original question stay fixed within each pair. The type and
# reason are manually specified reader findings, not a lexical quality score.
# Questions 4–8 refer to the existing oversight reader contract.
CASES = (
    dict(id='T2', type=4, decision='research-review',
         question='What explains the change in transactions?',
         evidence='Transactions rose from 10 to 12. Contacts and conditional conversion both predict an increase; their separate values were not recorded.',
         quote='Transactions rose from 10 to 12.',
         shallow='The count rose by 20%. Additional contacts are ruled out; conversion increased.',
         observed='Additional contacts are ruled out; conversion increased.',
         improved='Transactions increased by 20%. More contacts and a higher conversion rate each explain this count; their separate values would discriminate the mechanisms.',
         reason='The shared prediction of both mechanisms is the observed increase. The comparison gives neither the number of contacts nor the conditional rate.'),
    dict(id='T4', type=7, decision='research-review',
         question='What does the model predict for the change in own share per unit price increase?',
         evidence='DEMAND-01 gives the homogeneous logit share with price entering utility as minus alpha times price. For this model calculation alpha is 1 and own share is 0.5; rival utilities are fixed.',
         quote='For this model calculation alpha is 1 and own share is 0.5; rival utilities are fixed.',
         shallow='DEMAND-01 is the logit model. The measured price effect is −0.25.',
         observed='The measured price effect is −0.25.',
         improved='Under homogeneous logit (DEMAND-01), fixed rival utilities and alpha of 1 imply a share derivative of −0.25 per unit of price at share 0.5, from −alpha times share times one minus share.',
         reason='The derivative follows from the stipulated homogeneous logit inputs and fixed rival utilities; the evidence records a model calculation, not measured prices and quantities.'),
    dict(id='T6', type=6, decision='research-review',
         question='Did market transactions rise?',
         evidence='Continuing sellers recorded 40 and then 48 transactions. All sellers recorded 100 and then 95 transactions over the same two periods.',
         quote='All sellers recorded 100 and then 95 transactions',
         shallow='Continuing sellers had 8 additional transactions. Market transactions increased.',
         observed='Market transactions increased.',
         improved='Market transactions fell by 5 despite 8 more transactions among continuing sellers. The contribution of other sellers fell by 13.',
         reason='The increase of 8 is correct for continuing sellers; the adopted market comparison is 95 minus 100. The wider claim reverses the sign.'),
    dict(id='T8-magnitude', type=5, decision='accept',
         question='How large is the difference in establishment counts?',
         evidence='Over the same period group A contained 13 establishments and group B contained 10 establishments.',
         quote='group B contained 10 establishments',
         shallow='Group A has more establishments. Establishment counts are higher in group A.',
         observed='Establishment counts are higher in group A.',
         improved='Group A has 3 more establishments, or 30% more than group B.',
         reason='The second sentence repeats the sign but omits 3 establishments relative to a baseline of 10, which answers the magnitude question.'),
    dict(id='T8-choice', type=7, decision='research-review',
         question='Should the firm run the additional service?',
         evidence='An additional service adds revenue of 8 and a fixed cost of 10. An alternative demand setting gives additional revenue of 12 with the same cost.',
         quote='An additional service adds revenue of 8 and a fixed cost of 10.',
         shallow='The additional service increases revenue. Operating the service maximizes profit.',
         observed='Operating the service maximizes profit.',
         improved='Do not operate the service at revenue of 8: profit falls by 2. With revenue of 12, profit rises by 2; the decision threshold is revenue of 10.',
         reason='Compare incremental revenue with incremental cost. Profit falls by 2 in the adopted setting and rises by 2 in the alternative setting.'),
    dict(id='T8-precision', type=8, decision='accept',
         question='Does the estimate rule out an increase above 2% under the adopted comparison?',
         evidence='Under the maintained common-trend comparison the effect estimate is +0.1%, with interval [−1.0%, +1.2%]. A different trend restriction gives an interval with upper endpoint +3%. The analysis completed 12 checks.',
         quote='interval [−1.0%, +1.2%]',
         shallow='The estimate is +0.1%. The analysis completed 12 checks.',
         observed='The analysis completed 12 checks.',
         improved='The common-trend estimate of +0.1% has interval [−1.0%, +1.2%], excluding increases above 2% under that comparison. The other trend restriction admits increases up to 3%.',
         reason='The interval and the trend restriction determine which changes the estimate excludes; the count of checks gives neither.'),
)


def make_run(case, text):
    # The existing fixture supplies the versioned manuscript machinery. Put the
    # common synthetic evidence in the fixed body so all decision quotations can
    # be checked by that machinery against the same facts in both variants.
    return imported_run({'p1': case['evidence'], 'p2': text})


def packet_for(run, case):
    return run.reader_packet(prior_knowledge=f"Economist. {case['question']} Reply in at most 50 words.")


def quote_in(packet, quote, paragraph):
    rows = [row for row in packet['units']
            if row['paragraph_id'] == paragraph and quote in row['text']]
    if len(rows) != 1:
        raise AssertionError(f'Expected a unique frozen quotation: {quote!r}')
    return {key: rows[0][key] for key in ('unit_id', 'generation')} | {'quote': quote}


class ReaderComparisonTests(unittest.TestCase):
    def test_fixed_pairs_and_versioned_reader_findings(self):
        for index, case in enumerate(CASES):
            with self.subTest(case=case['id']):
                # Alternating labels avoid tying the fixture verdict to A or B.
                labels = ('A', 'B') if index % 2 else ('B', 'A')
                variants = dict(zip(labels, (case['shallow'], case['improved'])))
                runs = {label: make_run(case, answer) for label, answer in variants.items()}
                packets = {label: packet_for(run, case) for label, run in runs.items()}
                self.assertEqual(packets['A']['prior_knowledge'], packets['B']['prior_knowledge'])
                common = lambda packet: [row['text'] for row in packet['units'] if row['paragraph_id'] == 'p1']
                self.assertEqual(common(packets['A']), common(packets['B']))
                for label, text in variants.items():
                    self.assertLessEqual(len(text.split()), 50)
                    run, packet = runs[label], packets[label]
                    if text == case['improved']:
                        # The fixed reader judgment is that this answer resolves
                        # the question. The empty finding list is valid.
                        result = run.record_reader_review(packet, [], reviewer_id='fixture-reader')
                        self.assertEqual(result['findings'], [])
                        continue
                    finding = quote_in(packet, case['observed'], 'p2') | dict(
                        type=case['type'], reader_problem=case['reason'], suggested_edit=case['improved'])
                    # An adapter exercises the existing independent-return
                    # contract; it is a test double, not a fresh human or model.
                    host = ReaderHost(lambda task: {'packet_sha256': task['payload']['sha256'],
                                                    'findings': [finding]}, independent=True)
                    review = run.read_independently(host, host.observe, independent=True,
                                                    prior_knowledge=packet['prior_knowledge'])
                    self.assertEqual(review['findings'], [finding])
                    self.assertEqual(review['execution_kind'], 'independent-subagent')
                    evidence = [quote_in(packet, case['quote'], 'p1')]
                    with self.assertRaises(ValueError):
                        run.decide_reader_finding(review['sha256'], 0, decision=case['decision'],
                            reason=case['reason'], evidence=[{**evidence[0], 'quote': 'Fabricated value'}],
                            actor_id=run.state['author_id'], authority='Author')
                    accepted = run.decide_reader_finding(review['sha256'], 0, decision=case['decision'],
                        reason=case['reason'], evidence=evidence,
                        actor_id=run.state['author_id'], authority='Author')
                    self.assertEqual(accepted['decision'], case['decision'])
                    self.assertEqual(accepted['evidence'][0]['quote'], case['quote'])
                    with tempfile.TemporaryDirectory() as tmp:
                        path = Path(tmp) / 'review.json'
                        run.save(path)
                        restored = p.ParagraphRun.load(path, resume=False)
                    self.assertEqual(restored.reader_review_status(), run.reader_review_status())

    def test_findings_cannot_use_a_quote_or_generation_from_another_answer(self):
        case = CASES[2]
        run = make_run(case, case['improved'])
        packet = packet_for(run, case)
        quote = quote_in(packet, 'Market transactions fell by 5', 'p2')
        finding = quote | dict(type=6, reader_problem=case['reason'], suggested_edit=case['improved'])
        for change in ({'quote': case['observed']}, {'generation': quote['generation'] + 1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                run.record_reader_review(packet, [finding | change], reviewer_id='fixture-reader')

    def test_magnitude_and_contribution_use_the_same_observations(self):
        self.assertEqual((13 - 10) / 10, 0.3)
        self.assertEqual((12 - 10) / 10, 0.2)
        self.assertEqual((95 - 48) - (100 - 40), -13)
        self.assertEqual((48 - 40) - 13, 95 - 100)
        self.assertEqual((8 - 10, 12 - 10), (-2, 2))

    def test_brief_fixed_value_request_needs_no_mechanism_finding(self):
        case = dict(question='Return the saved number only.', evidence='The saved count is 13.')
        run = make_run(case, '13.')
        packet = packet_for(run, case)
        result = run.record_reader_review(packet, [], reviewer_id='fixture-reader')
        self.assertEqual(result['findings'], [])


if __name__ == '__main__':
    unittest.main()
