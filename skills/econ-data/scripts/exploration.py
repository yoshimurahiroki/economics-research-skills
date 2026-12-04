"""Calculate descriptive decompositions and select the next exploration operation."""

from math import fsum, isfinite, sqrt


def shares(levels):
    """Compute the shares of an exhaustive partition on its original scale."""
    if any(not isfinite(level) or level < 0 for level in levels.values()):
        raise ValueError('Shares require finite nonnegative levels')
    total = fsum(levels.values())
    if total <= 0:
        raise ValueError('Shares require positive total exposure')
    return {group: level / total for group, level in levels.items()}


def product_change(left0, right0, left1, right1):
    """Allocate a product change using the average of the other factor."""
    return {'from': left0 * right0, 'to': left1 * right1,
            'left': (left1 - left0) * (right0 + right1) / 2,
            'right': (right1 - right0) * (left0 + left1) / 2}


def rate_composition(before, after):
    """Decompose pooled rates on a fixed partition with common positive support.

    Each group maps to (numerator, exposure). Groups entering or leaving the
    comparison need an explicit reference rate or a separate entry/exit split.
    """
    if not before or before.keys() != after.keys():
        raise ValueError('Rate decomposition requires the same groups in both periods')
    for numerator, exposure in (*before.values(), *after.values()):
        if not isfinite(numerator) or not isfinite(exposure) or exposure <= 0:
            raise ValueError('Rate decomposition requires finite numerators and positive group exposure')
    w0 = shares({group: pair[1] for group, pair in before.items()})
    w1 = shares({group: pair[1] for group, pair in after.items()})
    rows = []
    for group in sorted(before):
        r0 = before[group][0] / before[group][1]
        r1 = after[group][0] / after[group][1]
        rows.append({'group': group, 'numerator0': before[group][0], 'exposure0': before[group][1],
                     'numerator1': after[group][0], 'exposure1': after[group][1],
                     'share0': w0[group], 'share1': w1[group], 'rate0': r0, 'rate1': r1,
                     'rate_effect': w0[group] * (r1 - r0),
                     'composition_effect': (w1[group] - w0[group]) * r1})
    return rows


def panel_change(before, after):
    """Attribute a change in a total to continuers, entrants and exits."""
    if any(not isfinite(level) for level in (*before.values(), *after.values())):
        raise ValueError('Panel change requires finite levels')
    return [{'entity': entity, 'state': ('entrant' if entity not in before else
                                         'exit' if entity not in after else 'continuing'),
             'before': before.get(entity), 'after': after.get(entity),
             'contribution': after.get(entity, 0) - before.get(entity, 0)}
            for entity in sorted(before.keys() | after.keys())]


def panel_variation(groups):
    """Partition the record-weighted population variance by entity."""
    n = sum(map(len, groups.values()))
    if not n or any(not values or not all(map(isfinite, values)) for values in groups.values()):
        raise ValueError('Panel variation requires nonempty groups with finite values')
    mean = fsum(fsum(values) for values in groups.values()) / n
    entities, deviations = [], []
    for entity, values in sorted(groups.items()):
        center = fsum(values) / len(values)
        entities.append({'entity': entity, 'n': len(values), 'mean': center,
                         'between': len(values) * (center - mean)**2 / n,
                         'within': fsum((value - center)**2 for value in values) / n})
        deviations.extend({'entity': entity, 'value': value, 'deviation': value - center} for value in values)
    return entities, deviations


def participation(values):
    """Decompose a nonnegative mean into participation and positive intensity."""
    if not values or any(not isfinite(value) or value < 0 for value in values):
        raise ValueError('Participation requires finite nonnegative observations')
    positive = [value for value in values if value > 0]
    return {'n': len(values), 'participants': len(positive), 'total': fsum(values),
            'mean': fsum(values) / len(values), 'rate': len(positive) / len(values),
            'intensity': fsum(positive) / len(positive) if positive else None}


def index_components(scores, weights):
    """Compute each additive contribution on the scale of the composite index."""
    if not scores or scores.keys() != weights.keys() or any(
            not isfinite(value) for value in (*scores.values(), *weights.values())):
        raise ValueError('Index requires matching finite scores and weights')
    return {name: weights[name] * scores[name] for name in sorted(scores)}


def independence_reference(counts):
    """Compute cell references and standardized gaps for a complete count matrix."""
    if not counts:
        raise ValueError('Cross-tabulation requires observed cells')
    rows = sorted({row for row, _ in counts})
    cols = sorted({col for _, col in counts})
    if (len(counts) != len(rows) * len(cols)
            or any(type(value) is not int or value < 0 for value in counts.values())
            or (total := sum(counts.values())) == 0):
        raise ValueError('Cross-tabulation requires a complete nonnegative count matrix with a positive total')
    row_totals = {row: sum(counts[row, col] for col in cols) for row in rows}
    col_totals = {col: sum(counts[row, col] for row in rows) for col in cols}
    cells = []
    for row in rows:
        for col in cols:
            expected = row_totals[row] * col_totals[col] / total
            observed = counts[row, col]
            cells.append({'row': row, 'column': col, 'observed': observed, 'expected': expected,
                          'row_n': row_totals[row], 'column_n': col_totals[col], 'total_n': total,
                          'row_share': observed / row_totals[row] if row_totals[row] else None,
                          'column_share': observed / col_totals[col] if col_totals[col] else None,
                          'gap': observed - expected, 'ratio': observed / expected if expected else None,
                          'standardized_gap': (observed - expected) / sqrt(expected) if expected else None})
    return cells


PRIORITY = ('measurement', 'strongest_finding', 'discrimination', 'low_cost', 'goal')
SCORE = ('impact', 'discrimination', 'feasibility', 'duplication')
HANDOFF = ('phenomenon', 'measurement', 'comparisons', 'predictions', 'distinction', 'design')
SIGNALS = {'measurement_erased': 'remeasure', 'question_unformed': 'define_question',
           'new_pattern': 'continue', 'missing_observation': 'acquire',
           'equivalent_can_acquire': 'acquire', 'equivalent': 'identify'}


def next_exploration(rules, candidates, *, signal=None, ready=(), stagnant=0, limit=2,
                     method='ordered'):
    """Select one operation or the next research stage from recorded judgments."""
    if limit not in (2, 3) or type(stagnant) is not int or stagnant < 0:
        raise ValueError('Exploration uses a two- or three-round stopping threshold')
    if set(ready) - set(HANDOFF) or method not in ('ordered', 'score'):
        raise ValueError('Unknown exploration readiness or priority rule')
    if signal is not None:
        action = SIGNALS[signal]
        if action != 'continue':
            return {'action': action, 'reason': signal}
    else:
        if set(ready) == set(HANDOFF):
            return {'action': 'handoff', 'reason': 'complete'}
        if stagnant >= limit:
            return {'action': 'handoff' if 'design' in ready else 'prepare_handoff', 'reason': 'stagnant'}

    keys = PRIORITY if method == 'ordered' else SCORE
    ranked = []
    for candidate in candidates:
        rule = candidate['rule']
        points = tuple(candidate[key] for key in keys)
        valid = all(type(v) is bool for v in points) if method == 'ordered' else all(
            type(v) is int and 0 <= v <= 3 for v in points)
        if rule not in rules or not valid:
            raise ValueError(f'Invalid exploration operation or priority: {rule}')
        rank = points if method == 'ordered' else (sum(points[:3]) - points[3],)
        ranked.append((tuple(-point for point in rank), rule))
    if not ranked or len({rule for _, rule in ranked}) != len(ranked):
        raise ValueError('An exploration round requires distinct candidate operations')
    _, rule = min(ranked)
    return {'action': 'continue', 'rule': rule, 'operation': rules[rule]['operation']}
