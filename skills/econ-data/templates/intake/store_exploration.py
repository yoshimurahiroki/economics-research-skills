"""Continue the store-month DAG from its saved description to the board."""

import argparse
import io
from itertools import product
import json
from pathlib import Path
import sys

import pandas as pd

from store_month import POPULATION, UNIT, descriptive_spec, reference
from exploration import (HANDOFF, PRIORITY, independence_reference, index_components, next_exploration,
                         panel_change, panel_variation, participation, product_change, rate_composition, shares)
from research_data import describe, digest, write_json

FIRST, SECOND, LAST = '2020-01', '2020-02', '2020-04'
RESULT = 'store-month-exploration-v1'
DENOMINATOR = '来店件数'
QUESTION = '2020年1月から2月の成約率低下は各店の率と来店構成のどちらに対応するか'


def read(path):
    return json.loads(path.read_bytes())


def block(identity, title, rows, *, unit, denominator, period='2020-01〜04', **extra):
    return {'figure_id': identity, 'kind': 'table', 'title': title, 'rows': rows,
            'metadata': {'unit': unit, 'denominator': denominator, 'population': POPULATION,
                         'period': period, 'observation_unit': UNIT, 'sample': 'observed-store-months-v1',
                         **extra}}


def panel_rows(panel, monthly):
    present = {month: month_rows.set_index('store_id') for month, month_rows in panel.groupby('month')}
    common = sorted(set.intersection(*(set(group.index) for group in present.values())))
    rows = []
    for month in pd.period_range(FIRST, LAST, freq='M'):
        month = str(month)
        values = present.get(month)
        for series in ('全観測店舗', '全観測月に共通する店舗'):
            subset = None if values is None else values if series == '全観測店舗' else values.loc[common]
            orders = 0 if subset is None else int(subset.orders.sum())
            visits = 0 if subset is None else int(subset.visits.sum())
            value = (None if not visits else monthly.loc[month, 'pooled_pct'] if series == '全観測店舗'
                     else 100 * orders / visits)
            rows.append({'series': series, 'period': pd.Period(month, freq='M').ordinal,
                         'month': month, 'n': 0 if subset is None else len(subset),
                         'numerator': orders, 'denominator': visits, 'value': value})
    return present, common, rows


def conditional_rates(panel):
    bins = [0, 30, 100]
    bands = pd.cut(panel.visits, bins, right=False)
    grouped = panel.groupby(['store_id', bands], observed=True).conversion_pct
    cells = grouped.agg(['count', 'mean', 'median'])
    return [{'store': store, 'bin_low': int(band.left), 'bin_high': int(band.right),
             'n': int(row['count']), 'mean': row['mean'], 'median': row['median']}
            for (store, band), row in cells.iterrows()]


def decomposition(panel, periods):
    jan, feb, apr = (periods[month] for month in (FIRST, SECOND, LAST))
    rate = rate_composition(
        {key: (row.orders, row.visits) for key, row in jan.iterrows()},
        {key: (row.orders, row.visits) for key, row in feb.iterrows()})
    totals = {month: {'levels': group.orders.to_dict(), 'total': int(group.orders.sum()),
                      'subjects': len(group), 'mean': group.orders.mean()}
              for month, group in periods.items()}
    volume = product_change(totals[FIRST]['subjects'], totals[FIRST]['mean'],
                            totals[SECOND]['subjects'], totals[SECOND]['mean'])
    bills = {}
    for month, group in periods.items():
        transactions = int(group.orders.sum())
        visits = int(group.visits.sum())
        revenue = int(group.revenue_yen.sum())
        purchasing_stores = int(group.orders.gt(0).sum())
        bills[month] = {'visits': visits, 'orders': transactions, 'revenue': revenue,
                        'purchasing_stores': purchasing_stores, 'price': revenue / transactions,
                        'orders_per_purchasing_store': transactions / purchasing_stores,
                        'orders_per_visit': transactions / visits}
    a, b = bills[FIRST], bills[SECOND]
    revenue = product_change(a['price'], a['orders'], b['price'], b['orders'])
    exchange = panel_change(feb.orders.to_dict(), apr.orders.to_dict())
    revenue_participation = {month: participation(group.orders.tolist()) for month, group in periods.items()}
    participation_change = product_change(revenue_participation[FIRST]['rate'], revenue_participation[FIRST]['intensity'],
                                          revenue_participation[SECOND]['rate'], revenue_participation[SECOND]['intensity'])
    by_store, deviations = panel_variation(
        {store: group.conversion_pct.tolist() for store, group in panel.groupby('store_id')})
    visit_shares = []
    for month, group in periods.items():
        fraction = shares(group.visits.to_dict())
        visit_shares.extend({'group': store, 'month': month, 'visits': int(group.loc[store, 'visits']),
                             'total_visits': bills[month]['visits'], 'share': share}
                            for store, share in fraction.items())
    weights = {'visits': .5, 'orders': .5}
    scores = {month: {key: 100 * bill[key] / a[key] for key in weights} for month, bill in bills.items()}
    index = [{'month': month, 'component': name, 'weight': weights[name], 'score': scores[month][name],
              'contribution': value} for month, score in scores.items()
             for name, value in index_components(score, weights).items()]
    counts = panel.groupby(['store_id', 'month']).size()
    reference_cells = independence_reference({(store, month): int(counts.get((store, month), 0))
                                               for store, month in product(sorted(panel.store_id.unique()), sorted(periods))})
    probabilities = [.1, .25, .5, .75, .9]
    quantiles = panel.groupby('store_id').conversion_pct.quantile(probabilities).unstack(0)
    quantile_difference = [{'quantile': q, 'A': row.A, 'B': row.B, 'difference': row.A - row.B}
                           for q, row in quantiles.iterrows()]
    top = panel.nlargest(1, 'orders').iloc[0]
    top_orders = shares({'top': int(top.orders), 'remainder': int(panel.orders.sum() - top.orders)})
    return {'rate': rate, 'totals': totals, 'volume_change': volume, 'bills': bills,
            'revenue_change': revenue, 'entry_exit': exchange, 'participation': revenue_participation,
            'participation_change': participation_change, 'variance': by_store, 'deviations': deviations,
            'visit_shares': visit_shares, 'index': index, 'reference': reference_cells,
            'quantiles': quantile_difference,
            'top_orders': {'row_id': top.row_id, 'orders': int(top.orders), 'share': top_orders['top']}}


def finding(observation, artifact, offsets, period, denominator, unit, *, records, entities):
    return {'observation': observation, 'population': POPULATION, 'period': period,
            'denominator': denominator, 'unit': unit, 'artifact_id': artifact,
            'source_rows': offsets, 'result_id': RESULT, 'n_observations': records, 'n_entities': entities}


def round_record(rules, inputs, outputs, **kwargs):
    return {'input_finding_ids': inputs, 'output_finding_ids': outputs,
            'decision': next_exploration(rules, **kwargs), **kwargs}


def candidate(rule, *criteria):
    return {'rule': rule, **{key: key in criteria for key in PRIORITY}}


def board_source(findings):
    return f"""# 店舗月の成約率

## 目的

- 来店当たり成約率の変化を調べる。

## サマリ

| 問い | 現在の主張 | 論理の骨格 |
| --- | --- | --- |
| {QUESTION} | {findings['F-002']['observation']} | 1月の来店構成に固定して2月の率を計算する。 |

## 観点

| ID | 観点 | 目的 | 論点ID |
| --- | --- | --- | --- |
| sales | 来店と成約 | 来店構成と店舗内の率を検証する。 | Q-001, Q-002 |

## 論点

| ID | 問い | 決める判断 | `未解決性` | `重要性` | 解決可能性 | 影響 | 不確実性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Q-001 | 2月のB店に何が起きたか | 店舗内の率を生む機序を調べる | 来店目的と在庫の観測 | 1月の全来店100件のうちB店は90件 | 日別の来店・成約と在庫を照合する | 影響大 | 不確実性大 |
| Q-002 | 4月の観測店舗はどこか | 共通標本の推移を採る | 収録状況を照合する | A店は4月に20件の来店を記録 | 店舗別の受領履歴を照合する | 影響小 | 不確実性大 |

## 仮説

| 論点ID | 現在の仮説 | 理由 | 検証項目 | 判定条件 | 検証状況 | 次の作業 | 仮説ID | 発見ID |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Q-002 | 4月の全店率と共通店舗率は一致する | 4月の観測はA店 | 月別の対象店舗 | 4月の両系列が10%で採用 | 確認済み | W2 | H-002 | [F-003](result.json) |
| Q-001 | 2月低下の過半は店舗内成約率の変化に対応する | B店の率は20%から0% | 基準構成での率寄与 | 率寄与が低下幅の半分を超えれば採用 | 記述で支持 | W1 | H-001a | [F-001](result.json), [F-002](result.json) |
| Q-001 | 2月低下の過半は店舗間の来店構成に対応する | A店の来店比重が移動 | 2月の率で評価した構成寄与 | 構成寄与が低下幅の半分を超えれば採用、反対符号で棄却 | 記述で棄却 | W1 | H-001b | [F-002](result.json) |

## ストーリー

| 論拠 | 根拠 | 検証状況 | ワークプランID |
| --- | --- | --- | --- |
| 率の寄与が低下を説明する | [F-002](result.json) | 確認済み | W1 |

## アイデア

| ID | 種類 | 内容 | 観点 | 影響 | 解決可能性 | 状態 | ワークプランID | 出典 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| I1 | 疑問 | B店の日別成約率を在庫別に読む | sales | 5 | 3 | 保留 | W1 | F-002 |

## ワークプラン

| ID | 論点ID | 観点 | 検証内容 | 成果物 | 判定条件 | 情報源 | 担当 | 期限 | 状態 | 次に分かること |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| W2 | Q-002 | sales | 共通店舗と全店舗の率を照合 | 店舗月パネル図 | 4月の両系列が10%で一致 | [F-003](result.json) | 分析担当 | 2026-11-20 | 完了 | 収録店舗と両系列の対応 |
| W1 | Q-001 | sales | B店の日別率を在庫と来店目的で比較 | 在庫・来店目的別成約率表 | 在庫ありと在庫切れの成約率差を同じ来店目的で計算 | [F-002](result.json) | 分析担当 | 2026-11-27 | 待ち | 成約率低下が集中する在庫状態と来店目的 |

## 決定

| ID | 内容 | 決定者 | 日付 | 根拠 |
| --- | --- | --- | --- | --- |
| D1 | 1月と2月の率分解に両店を使う | 分析担当 | 2026-11-20 | 両月にA店とB店を観測した |

## フィードバック

| 受付 | 対象 | 内容 | 対応 |
| --- | --- | --- | --- |
"""


def verified_panel(panel_path, record_path, description_path):
    """Read the panel only when its bytes match the data record and the description was built from that record."""
    record_bytes = record_path.read_bytes()
    panel_bytes = panel_path.read_bytes()
    if digest(panel_bytes) != json.loads(record_bytes)['table']['sha256']:
        raise ValueError('The panel differs from the table hash in the data record')
    description_record = (read(description_path).get('data_construction') or {}).get('record') or {}
    if description_record.get('sha256') != digest(record_bytes):
        raise ValueError('The description was built from a different data record')
    return pd.read_csv(io.BytesIO(panel_bytes), dtype={'store_id': str, 'row_id': str})


def run(args):
    sys.path.insert(0, str(args.root / 'harness'))
    from project_board import update
    from research_artifacts import prepare_gallery_items, save_registry

    panel = verified_panel(args.panel, args.record, args.description)
    monthly = pd.read_csv(args.monthly).set_index('month')
    base = read(args.description)
    rules = read(args.rules)
    group_spec = {**descriptive_spec(args.root, args.record),
                  'group': {'column': 'store_id', 'levels': ['A', 'B'], 'missing': 'exclude'},
                  'quantiles': {'probabilities': [.01, .05, .1, .25, .5, .75, .9, .95, .99], 'type': 7},
                  'distributions': {'conversion_pct': {'histogram': {'breaks': [0, 5, 10, 15, 20, 25], 'closed': 'left'}}}}
    groups = describe(group_spec, args.root, args.result.parent)
    periods, common, timeline = panel_rows(panel, monthly)
    cuts = decomposition(panel, periods)
    rate0 = monthly.loc[FIRST, 'pooled_pct']
    rate1 = monthly.loc[SECOND, 'pooled_pct']
    within = 100 * sum(row['rate_effect'] for row in cuts['rate'])
    composition = 100 * sum(row['composition_effect'] for row in cuts['rate'])
    fixed_composition_rate = rate0 + within
    comparisons = block('table-store-rate', '1月から2月の成約率の変化', [
        {'period': FIRST, 'orders': int(monthly.loc[FIRST, 'total_orders']), 'visits': int(monthly.loc[FIRST, 'total_visits']),
         'rate': rate0, 'fixed_composition_rate': rate0},
        {'period': SECOND, 'orders': int(monthly.loc[SECOND, 'total_orders']), 'visits': int(monthly.loc[SECOND, 'total_visits']),
         'rate': rate1, 'fixed_composition_rate': fixed_composition_rate}],
        unit='percent', denominator=DENOMINATOR, period=f'{FIRST}〜{SECOND}')
    contributions = [{**row, 'rate_pp': 100 * row['rate_effect'], 'composition_pp': 100 * row['composition_effect']}
                     for row in cuts['rate']]
    rate = block('table-store-rate-contributions', '店舗別の率寄与と構成寄与',
                 contributions, unit='percentage points', denominator=DENOMINATOR, period=f'{FIRST}〜{SECOND}',
                 base_period=FIRST, comparison=SECOND)
    trend = {**block('fig-store-panel', '全観測店舗と共通店舗の成約率', timeline, unit='percent',
                     denominator=DENOMINATOR, coordinate_type='line', period_step=1),
             'kind': 'figure', 'display': {'plot_type': 'line', 'x': 'period', 'y': 'value', 'series': 'series'}}
    findings = {
        'F-001': finding(f'来店成約率は{rate0:g}%から{rate1:g}%へ低下した。',
                         comparisons['figure_id'], [0, 1], f'{FIRST}〜{SECOND}', DENOMINATOR, 'percent',
                         records=4, entities=2),
        'F-002': finding(f'成約率{rate1-rate0:+g}ポイントのうち率寄与は{within:+g}、構成寄与は{composition:+g}ポイントだった。',
                         rate['figure_id'], [0, 1], f'{FIRST}〜{SECOND}', DENOMINATOR, 'percentage points',
                         records=4, entities=2),
        'F-003': finding(f"4月の両系列は{monthly.loc[LAST, 'pooled_pct']:g}%で、共通店舗は{'・'.join(common)}店だった。",
                         trend['figure_id'], [6, 7], LAST, DENOMINATOR, 'percent', records=1, entities=1),
    }
    rounds = [
        round_record(rules, ['F-001'], ['F-002'],
                     candidates=[candidate('D28', 'low_cost'), candidate('D21', 'strongest_finding', 'discrimination', 'low_cost')]),
        round_record(rules, ['F-002'], ['F-003'],
                     candidates=[candidate('D28', 'strongest_finding', 'discrimination', 'low_cost')]),
        round_record(rules, ['F-002', 'F-003'], [], candidates=[], ready=list(HANDOFF)),
    ]
    result = {'result_id': RESULT, 'status': 'completed', 'method': 'Store-month descriptive exploration',
              'sample': base['sample'], 'variables': base['variables'], 'data_construction': groups['data_construction'],
              'provenance': {key: reference(args.root, path) for key, path in
                             [('description', args.description), ('monthly', args.monthly),
                              ('rules', args.rules), ('record', args.record)]},
              'display': groups['display'],
              'displays': {'univariate': {**base['display']['distributions']['conversion_pct']['ecdf'],
                                          'figure_id': 'fig-store-ecdf'},
                           'comparison': comparisons, 'decomposition': rate, 'panel': trend,
                           'conditional_rates': block('table-store-visit-bands', '来店階級別の店舗成約率',
                                                      conditional_rates(panel), unit='percent', denominator=DENOMINATOR,
                                                      bin_closure='left'),
                           'panel_changes': block('table-store-panel-changes', '観測標本の移動と成約件数',
                                                  cuts['entry_exit'], unit='orders', denominator='観測店舗'),
                           'reference': block('table-store-reference', '店舗月の実績件数と独立参照値',
                                              cuts['reference'], unit='store-month', denominator='観測店舗月')},
              'decomposition': cuts,
              'exploration': {'mode': 'question-first', 'question_id': 'Q-001', 'question': QUESTION,
                              'data_meaning': '店舗の来店・成約・名目売上を暦月末に記録する合成台帳。',
                              'population': POPULATION, 'period': f'{FIRST}〜{LAST}', 'grain': ['store_id', 'month'],
                              'outcome': 'conversion_pct', 'numerator': 'orders', 'denominator': 'visits',
                              'comparison': [FIRST, SECOND], 'weights': '来店1件を同じ重みで数える。',
                              'findings': findings, 'rounds': rounds,
                              'handoff': {'hypothesis_ids': ['H-001a', 'H-001b', 'H-002'],
                                          'next': 'W1', 'variables': ['来店目的', '在庫', '来店件数', '成約件数'],
                                          'grain': '店舗日', 'comparison': 'B店の1月と2月の同じ来店目的と在庫状態',
                                          'selection': '来店者と在庫の記録範囲を店舗日で照合する。'}}}
    construction = result['data_construction']
    construction['record'] = reference(args.root, args.record)
    write_json(args.result, result)
    registry = {'schema': 'research-artifact-registry-v1', 'records': {RESULT: {'source_result': read(args.result)}}}
    registry['items'] = prepare_gallery_items(registry)
    save_registry(args.gallery, registry)
    args.board.write_text(board_source(findings), encoding='utf8')
    update(args.board.parent, now='2026-11-20T00:00:00+09:00')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('root', 'panel', 'record', 'description', 'monthly', 'rules', 'result', 'gallery', 'board'):
        parser.add_argument(name, type=Path)
    run(parser.parse_args())


if __name__ == '__main__':
    main()
