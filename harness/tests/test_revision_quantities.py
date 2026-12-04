"""R3: quantity comparison with economic scopes and registered contracts."""
import hashlib
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import research_artifacts as artifacts
import slop


class RevisionQuantityTests(unittest.TestCase):
    def compare(self, old, new, **kwargs):
        return artifacts.compare_revision_artifacts(old, new, **kwargs)['quantities']

    def test_unit_conversion_is_not_percent_substitution(self):
        old = '処置群で2.6ポイント上昇。'
        converted = self.compare(old, '処置群で260 bp上昇。')
        self.assertEqual(converted['candidates'], [])
        self.assertEqual(len(converted['equivalents']), 1)
        match = converted['equivalents'][0]
        self.assertEqual(match['new']['conversion_factor'], '0.01')
        changed = self.compare(old, '処置群で2.6%上昇。')['candidates']
        self.assertEqual(len(changed), 1)
        self.assertIn('canonical_unit', changed[0]['fields'])
        self.assertEqual(changed[0]['severity'], 'review')

    def test_exact_decimal_and_original_unicode_positions(self):
        old = '\ufeff# Estimated LATE\r\n係数は２．６ｅ−３。\r\n'
        result = self.compare(old, '# Estimated LATE\n係数は0.0026。\n')
        self.assertFalse(result['candidates'])
        number = result['old'][0]
        self.assertEqual(number['value'], '0.0026')
        self.assertEqual(old[number['raw_start']:number['raw_end']], '２．６ｅ−３')
        self.assertEqual(number['line'], 2)
        self.assertEqual(number['section'], 'Estimated LATE')
        json.dumps(result, ensure_ascii=False)

    def test_local_number_notation(self):
        for old, new in [('係数は三点二 pp。', '係数は3.2 pp。'),
                         ('標本数は千二百五十人。', '標本数は1,250人。'),
                         ('標本数はさん人。', '標本数は3人。'),
                         ('標本数はじゅうに人。', '標本数は12人。'),
                         ('厚生は3万円。', '厚生は30,000円。'),
                         ('係数は2.6×10^-3。', '係数は0.0026。')]:
            with self.subTest(old=old):
                result = self.compare(old, new)
                self.assertEqual(result['candidates'], [])
                self.assertEqual(len(result['equivalents']), 1)

    def test_sign_and_comparison_operator(self):
        for sign in ('−', '▲', '△'):
            self.assertFalse(self.compare(f'推定値は{sign}0.2。', '推定値は-0.2。')['candidates'])
        sign = self.compare('推定値は−0.2。', '推定値は0.2。')['candidates'][0]
        self.assertEqual(sign['old']['value'], '-0.2')
        self.assertIn('value', sign['fields'])
        bound = self.compare('p<0.05。', 'p≥0.05。')['candidates'][0]
        self.assertEqual((bound['old']['bound'], bound['new']['bound']), ('<', '>='))
        # A triangle without a neighboring number does not become a quantity.
        self.assertEqual(artifacts.revision_quantities('識別の評価は△。'), [])

    def test_distinct_dimension_and_unrecognized_unit(self):
        for old, new in [('ATT 2.6 log points.', 'ATT 2.6 pp.'),
                         ('Welfare 20 USD.', 'Welfare 20 JPY.'),
                         ('Emissions 10 kg.', 'Emissions 10.')]:
            with self.subTest(old=old):
                result = self.compare(old, new)
                self.assertTrue(result['candidates'])
                self.assertIn('canonical_unit', result['candidates'][0]['fields'])
        self.assertEqual(artifacts.revision_quantities('Emissions 10 kg.')[0]['unit'], 'unknown:kg')

    def test_confidence_interval_endpoint_and_inclusivity(self):
        old = '95% CI [-0.2, 0.4]。'
        new = '95% CI (-0.1, 0.5]。'
        changes = self.compare(old, new)['candidates']
        self.assertEqual(len(changes), 2)
        self.assertEqual([r['old']['range_endpoint'] for r in changes], ['lower', 'upper'])
        self.assertIn('inclusive', changes[0]['fields'])
        self.assertIn('value', changes[1]['fields'])
        self.assertEqual(changes[0]['old']['scope']['statistic'], 'ci')

    def test_range_and_RD_bound(self):
        self.assertFalse(self.compare('ATT 2-3 pp.', 'ATT 2〜3 pp.')['candidates'])
        self.assertFalse(self.compare('所得30万円以上。', '所得300,000円以上。')['candidates'])
        result = self.compare('RDの対象は所得30万円以上。', 'RDの対象は所得30万円超。')
        self.assertIn('bound', result['candidates'][0]['fields'])
        self.assertEqual(result['candidates'][0]['new']['bound'], '>')

    def test_approximate_and_deadline(self):
        approx = self.compare('標本数は約500人。', '標本数は500人。')['candidates'][0]
        self.assertIn('approximate', approx['fields'])
        date = self.compare('2024年1月5日までに提出。', '2024年1月5日に提出。')['candidates'][0]
        self.assertEqual(date['old']['value'], '2024-01-05')
        self.assertIn('deadline', date['fields'])
        self.assertTrue(self.compare('Submit by 2024-01-05.', 'Submit on 2024-01-05.')['candidates'])

    def test_publication_and_effective_date_are_distinct(self):
        old = '公表日は2024年1月5日、施行日は2024年3月1日。'
        same = '公表日は2024/1/5、施行日は2024-03-01。'
        self.assertEqual(self.compare(old, same)['candidates'], [])
        changed = '公表日は2024/3/1、施行日は2024/1/5。'
        changes = self.compare(old, changed)['candidates']
        self.assertEqual(len(changes), 2)
        self.assertEqual([r['old']['scope']['event'] for r in changes], ['publication', 'effective'])
        self.assertTrue(all('value' in r['fields'] for r in changes))

    def test_time_notation_and_zones(self):
        old = 'イベント時刻は午後3時 JST。'
        for new in ('イベント時刻は15:00 +09:00。', 'イベント時刻は06:00 UTC。'):
            self.assertFalse(self.compare(old, new)['candidates'])
        changed = self.compare(old, 'イベント時刻は午前3時 JST。')['candidates'][0]
        self.assertIn('value', changed['fields'])
        self.assertFalse(self.compare('Survey at 2024-01-05T15:00+09:00.',
                                      'Survey at 2024-01-05T06:00Z.')['candidates'])
        self.assertTrue(self.compare('Survey at 3:00 pm JST.', 'Survey at 3:00 am JST.')['candidates'])

    def test_time_binding_with_same_set(self):
        old = 'Tokyo: 10:00. Osaka: 11:00.'
        new = 'Tokyo: 11:00. Osaka: 10:00.'
        changes = self.compare(old, new)['candidates']
        self.assertEqual(len(changes), 2)
        self.assertEqual({r['old']['scope']['label'] for r in changes}, {'Tokyo', 'Osaka'})

    def test_group_and_statistic_binding(self):
        same = self.compare('処置群で2.6 pp上昇。', '全標本で2.6 pp上昇。')['candidates'][0]
        self.assertIn('scope', same['fields'])
        both = self.compare('処置群で2.6ポイント上昇。', '全標本で2.6%上昇。')['candidates']
        self.assertEqual(len(both), 1)
        self.assertIn('scope', both[0]['fields'])
        self.assertIn('canonical_unit', both[0]['fields'])
        self.assertEqual((both[0]['old']['scope']['group'], both[0]['new']['scope']['group']), ('treated', 'all'))
        old = 'Treated group: ATT = 2.6. Control group: ATT = 1.2.'
        new = 'Treated group: ATT = 1.2. Control group: ATT = 2.6.'
        changes = self.compare(old, new)['candidates']
        self.assertEqual(len(changes), 2)
        self.assertEqual([r['old']['scope']['group'] for r in changes], ['treated', 'control'])
        self.assertEqual(len(self.compare('係数は2.6、標準誤差は0.2。', '係数は0.2、標準誤差は2.6。')['candidates']), 2)

    def test_table_row_and_column_reordering(self):
        old = '# Wage regressions\n| Term | Treated | Control |\n|---|---|---|\n| ATT | 1.2 | 3.4 |\n| SE | 0.1 | 0.3 |\n'
        reordered = '# Wage regressions\n| Term | Control | Treated |\n|---|---|---|\n| SE | 0.3 | 0.1 |\n| ATT | 3.4 | 1.2 |\n'
        self.assertEqual(self.compare(old, reordered)['candidates'], [])
        swapped = old.replace('| ATT | 1.2 | 3.4 |', '| ATT | 3.4 | 1.2 |')
        changes = self.compare(old, swapped)['candidates']
        self.assertEqual(len(changes), 2)
        self.assertEqual([r['old']['scope']['column'] for r in changes], ['Treated', 'Control'])
        self.assertTrue(all(r['old']['scope']['row'] == 'ATT' for r in changes))
        row_swap = old.replace('| ATT | 1.2 | 3.4 |', '| ATT | 0.1 | 0.3 |').replace('| SE | 0.1 | 0.3 |', '| SE | 1.2 | 3.4 |')
        self.assertEqual(len(self.compare(old, row_swap)['candidates']), 4)

    def test_protected_numbers_are_excluded(self):
        body = 'The coefficient is 2.6 (Angrist 1994) [1] [@Card1990].\n' \
               '“The sample has 1500 observations.” See https://example.org/v2.\n' \
               '\\cite{Author2022} \\ref{tab:2023} 10.1016/j.jeconom.2020.12.003.\n' \
               'Contact: test2024@example.org.\n`result_2000`'
        values = artifacts.revision_quantities(body)
        self.assertEqual([r['value'] for r in values], ['2.6'])

    def test_estimate_sign_target_population_and_statistic(self):
        old = 'The IV estimate is −0.12 for compliers in 2018–2020. The clustered standard error is 0.04.'
        self.assertEqual(self.compare(old, old)['candidates'], [])
        sign = self.compare(old, old.replace('−0.12', '0.12'))['candidates']
        self.assertEqual([r['fields'] for r in sign], [['value']])
        self.assertEqual(sign[0]['old']['scope']['group'], 'compliers')
        target = self.compare(old, old.replace('compliers', 'all residents'))['candidates']
        self.assertTrue(target)
        self.assertTrue(all('scope' in r['fields'] for r in target))
        self.assertEqual(target[0]['old']['scope']['group'], 'compliers')
        standard_error = self.compare(old, old.replace('0.04', '0.4'))['candidates']
        self.assertEqual(standard_error[0]['old']['scope']['statistic'], 'se')

    def test_added_and_removed_are_candidates(self):
        self.assertEqual(self.compare('標本数は200人。', '標本数を記述する。')['candidates'][0]['subkind'], 'removed')
        self.assertEqual(self.compare('標本数を記述する。', '標本数は200人。')['candidates'][0]['subkind'], 'added')


class RegisteredRevisionTests(unittest.TestCase):
    def setUp(self):
        self.old = 'Treated households in 2024: welfare +2.6 pp.'
        self.result = {'id': 'welfare', 'labels': 'welfare', 'unit': 'pp', 'population': 'Treated households', 'period': '2024'}
        self.contract = {'results': [self.result]}

    def test_legacy_and_detailed_values(self):
        self.assertTrue(artifacts.revision_matches(self.old, self.old, self.contract))
        new = self.old.replace('+2.6', '+3.6')
        self.assertFalse(artifacts.revision_matches(self.old, new, self.contract))
        detail = artifacts.revision_details(self.old, new, self.contract)
        self.assertFalse(detail['legacy_pass'])
        self.assertEqual(detail['candidates'][0]['subkind'], 'quantity_value')
        self.assertEqual(detail['candidates'][0]['severity'], 'block')
        self.assertEqual(detail['candidates'][0]['values'], [['+2.6'], ['+3.6']])

    def test_rounding_tolerance_is_explicit(self):
        new = self.old.replace('+2.6', '+2.59')
        self.assertEqual(artifacts.revision_details(self.old, new, self.contract)['candidates'][0]['severity'], 'block')
        self.result['rounding_tolerance'] = '0.02'
        detail = artifacts.revision_details(self.old, new, self.contract)
        self.assertEqual(detail['candidates'][0]['severity'], 'info')
        self.assertFalse(artifacts.revision_matches(self.old, new, self.contract))

    def test_yen_multipliers_apply_before_comparison(self):
        contract = {'results': [{'id': 'cost', 'labels': '費用', 'unit': 'JPY', 'population': '世帯', 'period': '2025年'}]}
        text = '2025年の世帯の費用は{}。'
        match = lambda a, b: artifacts.revision_matches(text.format(a), text.format(b), contract)
        self.assertFalse(match('+3万円', '+3円'))
        self.assertTrue(match('+3万円', '+30000円'))
        self.assertTrue(match('+3万円', '+30,000円'))
        self.assertTrue(match('+3億円', '+300,000,000円'))
        self.assertFalse(match('+3万円', '+3千円'))
        self.assertTrue(match('+3万円', '+3万円'))
        self.assertEqual(artifacts.quantities(text.format('+3~5万円'), {'cost': contract['results'][0]})['cost']
                         ['occurrences'][0]['values'], ['+30000', '+50000'])

    def test_registered_population_and_period_reasons(self):
        new = self.old.replace('Treated households', 'All households').replace('2024', '2025')
        detail = artifacts.revision_details(self.old, new, self.contract)
        self.assertEqual([r['subkind'] for r in detail['candidates']], ['population', 'period'])
        self.assertFalse(detail['legacy_pass'])

    def test_fixed_and_invalid_contract(self):
        quote = '“Identification requires parallel trends.”'
        contract = {'fixed': [{'id': 'identification', 'text': quote, 'sha256': hashlib.sha256(quote.encode()).hexdigest()}]}
        self.assertTrue(artifacts.revision_matches(quote, quote, contract))
        self.assertFalse(artifacts.revision_matches(quote, quote + '\n' + quote, contract))
        detail = artifacts.revision_details(quote, quote.replace('requires', 'assumes'), contract)
        self.assertEqual(detail['candidates'][0]['subkind'], 'fixed')
        self.assertEqual(detail['candidates'][0]['severity'], 'block')
        self.assertFalse(artifacts.revision_matches('', '', {}))
        self.assertFalse(artifacts.revision_matches('', '', {'fixed': [{'text': ''}]}))
        self.assertFalse(artifacts.revision_matches('', '', {'results': [{}]}))

    def test_registered_contact_is_masked(self):
        old = 'Corresponding author: author123@example.org'
        new = 'Corresponding author: removed for review'
        text = 'author123@example.org'
        contract = {'fixed': [{'text': text, 'sha256': hashlib.sha256(text.encode()).hexdigest()}]}
        result = artifacts.compare_revision_artifacts(old, new, contract, anonymized=True)
        self.assertNotIn(text, json.dumps(result))
        self.assertEqual(result['registered']['candidates'][0]['old']['raw'], '[masked]')


if __name__ == '__main__':
    unittest.main()
