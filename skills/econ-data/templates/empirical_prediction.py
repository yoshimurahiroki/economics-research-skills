"""Prediction workflows for the synthetic employment panel."""

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.feature_selection import VarianceThreshold
from sklearn.impute import SimpleImputer
from sklearn.linear_model import ElasticNet, Lasso, LinearRegression, LogisticRegression, Ridge
from sklearn.metrics import roc_auc_score, roc_curve
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, SplineTransformer, StandardScaler
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor


SEED = 1709
FEATURES = {
    'hours': ['x'], 'log_capacity': ['capacity'], 'interaction': ['x', 'program'],
    'pair': ['capacity', 'wait'], 'service': ['district'], 'notice_flag': ['notice'],
    'past_hours': ['district', 'month', 'x'],
}
NUMERIC = ['hours', 'log_capacity', 'interaction', 'notice_flag', 'past_hours']
# Column roles. A study in another field maps its own columns here and passes the map on.
COLUMNS = {'group': 'district', 'time': 'month', 'available': 'label_at', 'released': 'feature_at',
           'history': 'x', 'outcome': 'wage', 'id': 'id'}
# Split design: held-out groups and window of the final test, then one validation fold per entry.
SPLIT = {'mode': 'group_time', 'test_groups': [5, 6, 7], 'origin': 8, 'end': 9, 'lookback': 6, 'horizon': 2,
         'folds': [{'groups': [1, 2], 'origin': 5, 'end': 5}, {'groups': [3, 4], 'origin': 5, 'end': 6}],
         'alternatives': [('group', 'district', [7]), ('group', 'program', [1]), ('time', 'district', [7])]}


def split_rows(d, mode, test_groups, start, end, *, group=None, lookback=None, columns=COLUMNS):
    """Hold out groups, a time window, or both; training rows have their labels available by `start`."""
    group = group or columns['group']
    time, available = columns['time'], columns['available']
    ordered = d.sort_index()
    training = pd.Series(True, index=ordered.index)
    evaluation = training.copy()
    if mode in ('group', 'group_time'):
        training &= ~ordered[group].isin(test_groups)
        evaluation &= ordered[group].isin(test_groups)
    if mode in ('time', 'group_time'):
        training &= ordered[available].le(start) & ordered[time].lt(start)
        evaluation &= ordered[time].between(start, end)
        if lookback is not None:
            training &= ordered[time] >= start - lookback
    if mode not in ('group', 'time', 'group_time') or not training.any() or not evaluation.any():
        raise ValueError('Split requires a supported mode and populated training and evaluation sets')
    train, test = ordered.loc[training], ordered.loc[evaluation]
    shared = set(train[columns['id']]) & set(test[columns['id']])
    if shared:
        raise ValueError(f'Training and evaluation rows overlap: {sorted(shared)[:10]}')
    return train, test


def features(rows, training, columns=COLUMNS):
    group, time, history_column = columns['group'], columns['time'], columns['history']
    if (rows[columns['released']] > rows[time]).any():
        raise ValueError('A feature was released after its prediction origin')
    earlier = training[[group, time, history_column]].rename(columns={time: 'history_month', history_column: 'history_hours'})
    history = rows[[columns['id'], group, time]].rename_axis(None).merge(earlier, on=group)
    history = history.loc[history.history_month < history[time]].groupby(columns['id']).history_hours.mean()
    return pd.DataFrame({'hours': rows.x, 'log_capacity': np.log1p(rows.capacity),
        'interaction': rows.x * rows.program, 'notice_flag': rows.notice.str.contains('evening').astype(int),
        'past_hours': history.reindex(rows.index), 'capacity': rows.capacity, 'wait': rows.wait,
        'service': rows.service, 'constant': 1}, index=rows.index)


def recipe(simple=False):
    if simple:
        return ColumnTransformer([('hours', StandardScaler(), ['hours'])])
    scale = make_pipeline(SimpleImputer(strategy='median', keep_empty_features=True), StandardScaler())
    pair = make_pipeline(SimpleImputer(strategy='median'), StandardScaler(), PCA(n_components=1))
    return ColumnTransformer([
        ('numeric', scale, NUMERIC + ['constant']),
        ('components', pair, ['capacity', 'wait']),
        ('curve', SplineTransformer(n_knots=3, degree=2, knots='quantile'), ['hours']),
        ('category', OneHotEncoder(handle_unknown='infrequent_if_exist', min_frequency=2,
                                   sparse_output=False), ['service']),
    ])


def fit_candidate(model, training, evaluation, outcome, *, simple=False, log=False, resample=False):
    from sklearn.base import clone

    fit_x, eval_x = features(training, training), features(evaluation, training)
    preprocessing = make_pipeline(recipe(simple), VarianceThreshold())
    x = preprocessing.fit_transform(fit_x)
    y = training[outcome].to_numpy()
    fitted = clone(model)
    effective = np.arange(len(y))
    if resample:
        rng = np.random.default_rng(SEED)
        groups = [np.flatnonzero(y == label) for label in np.unique(y)]
        maximum = max(map(len, groups))
        effective = np.concatenate([np.append(g, rng.choice(g, maximum - len(g))) for g in groups])
    fitted.fit(x[effective], np.log(y[effective]) if log else y[effective])
    state = preprocessing[0]
    if simple:
        parameters = {'mean': state.named_transformers_['hours'].mean_.tolist()}
    else:
        transformers = state.named_transformers_
        parameters = {
            'impute': transformers['numeric'][0].statistics_.tolist(),
            'mean': transformers['numeric'][1].mean_.tolist(),
            'scale': transformers['numeric'][1].scale_.tolist(),
            'levels': [values.tolist() for values in transformers['category'].categories_],
            'rare': [values.tolist() if values is not None else [] for values in transformers['category'].infrequent_categories_],
            'unknown': transformers['category'].handle_unknown,
            'pca': transformers['components'][-1].components_.tolist(),
            'knots': transformers['curve'].bsplines_[0].t.tolist(),
        }
    names = state.get_feature_names_out()[preprocessing[1].get_support()].tolist()
    record = {'training_ids': training.id.tolist(), 'evaluation_ids': evaluation.id.tolist(),
              'estimation_ids': training.id.iloc[effective].tolist(), 'parameters': parameters,
              'feature_names': names, 'model_parameters': fitted.get_params()}
    return preprocessing, fitted, eval_x, x, record


def loss_rows(rows, prediction, columns=COLUMNS):
    outcome = rows[columns['outcome']]
    error = outcome.to_numpy() - prediction
    return [{'id': identity, 'district': int(group), 'actual': actual, 'prediction': float(p),
             'squared': float(e**2), 'absolute': float(abs(e)),
             'asymmetric': float(max(2 * e, -e))}
            for identity, group, actual, p, e in zip(rows[columns['id']], rows[columns['group']], outcome, prediction, error)]


def losses(rows):
    frame = pd.DataFrame(rows)
    means = frame[['squared', 'absolute', 'asymmetric']].mean()
    return {'n': len(frame), 'rmse': float(np.sqrt(means.squared)),
            'equal_district_rmse': float(np.sqrt(frame.groupby('district').squared.mean().mean())),
            'mae': float(means.absolute), 'asymmetric': float(means.asymmetric)}


def explanations(model, fitted, x, rows):
    rng = np.random.default_rng(SEED)
    baseline = model.predict(fitted.transform(x))
    mse = np.mean((rows.wage - baseline)**2)
    permutation = {}
    for name, columns in {'hours': ['hours', 'interaction'], 'service': ['service'],
                          'capacity': ['log_capacity', 'capacity'], 'wait': ['wait']}.items():
        changed = x.copy()
        order = rng.permutation(len(changed))
        changed[columns] = changed[columns].iloc[order].to_numpy()
        permutation[name] = float(np.mean((rows.wage - model.predict(fitted.transform(changed)))**2) - mse)
    dependence = []
    for value in (1, 4, 7):
        changed = x.assign(hours=value, interaction=value * rows.program)
        support = rows.x.between(value - 1, value + 1)
        dependence.append({'hours': value, 'support_ids': rows.id[support].tolist(),
            'value': float(model.predict(fitted.transform(changed.loc[support])).mean()) if support.any() else None})
    return {'seed': SEED, 'permutation_mse_difference': permutation, 'partial_dependence': dependence,
            'support': [int(rows.x.min()), int(rows.x.max())],
            'district_loss': {str(g): losses([r for r in loss_rows(rows, baseline) if r['district'] == g])
                              for g in sorted(rows.district.unique())}}


def regression(folds, training, test):
    powers = (.01, .1, 1.)
    candidates = {'mean': DummyRegressor(), 'hours': LinearRegression(), 'log_hours': LinearRegression(),
        **{f'ridge_{a}': Ridge(alpha=a) for a in powers},
        **{f'lasso_{a}': Lasso(alpha=a, max_iter=10000) for a in powers},
        **{f'elastic_{ratio}_{a}': ElasticNet(alpha=a, l1_ratio=ratio, max_iter=10000)
           for ratio in (.25, .75) for a in powers},
        **{f'tree_{depth}': DecisionTreeRegressor(max_depth=depth, min_samples_leaf=3, ccp_alpha=.01, random_state=SEED)
           for depth in (2, 4)},
        'forest': RandomForestRegressor(n_estimators=30, max_features=.7, min_samples_leaf=3, random_state=SEED, n_jobs=1),
        **{f'boost_{n}': GradientBoostingRegressor(n_estimators=n, max_depth=2,
                  min_samples_leaf=3, learning_rate=.1, random_state=SEED) for n in (10, 30, 60)}}

    def evaluate(name, train, assessment):
        logged = name == 'log_hours'
        prep, model, x, fit_x, record = fit_candidate(candidates[name], train, assessment, 'wage',
                              simple=name in ('mean', 'hours', 'log_hours'), log=logged)
        predicted = model.predict(prep.transform(x))
        if logged:
            residual = np.log(train.wage) - model.predict(fit_x)
            smear = float(np.exp(residual).mean())
            endpoints = np.quantile(residual, [.025, .975])
            record.update(smearing=smear, log_residuals=residual.tolist(),
                log_prediction=predicted.tolist(), log_error_quantiles=endpoints.tolist(),
                prediction_interval=np.exp(predicted[:, None] + endpoints).tolist())
            predicted = smear * np.exp(predicted)
        if name in ('mean', 'hours'):
            n = len(train)
            rss = float(np.sum((train.wage - model.predict(fit_x))**2))
            record['bic'] = {'value': n * (np.log(2 * np.pi * rss / n) + 1)
                + (2 if name == 'mean' else 3) * np.log(n), 'scale': 'level', 'likelihood': 'Gaussian ML'}
        if hasattr(model, 'coef_'):
            record['coefficients'] = dict(zip(record['feature_names'], model.coef_.tolist()))
            record['selected_features'] = [key for key, value in record['coefficients'].items() if value != 0]
        record['rows'] = loss_rows(assessment, predicted)
        record['metrics'] = losses(record['rows'])
        return record, prep, model, x

    comparisons = {}
    for name in candidates:
        records = [evaluate(name, train, validation)[0] for train, validation in folds]
        comparisons[name] = {'folds': records, 'pooled': losses([r for f in records for r in f['rows']]),
                             'rmse_sd': float(np.std([f['metrics']['rmse'] for f in records]))}
    baseline = comparisons['mean']['pooled']['rmse']
    for candidate in comparisons.values():
        candidate['rmse_minus_mean'] = candidate['pooled']['rmse'] - baseline
    best = min(comparisons, key=lambda name: (comparisons[name]['pooled']['rmse'], name))
    report, prep, model, _ = evaluate(best, training, test)
    # The forest explanation uses validation data and a model fitted on that fold.
    train, validation = folds[0]
    _, forest_prep, forest, forest_x = evaluate('forest', train, validation)
    return {'selection_metric': 'pooled RMSE in yen', 'selected': best, 'comparison': comparisons,
            'test': report, 'forest_explanation': explanations(forest, forest_prep, forest_x, validation)}, (prep, model, training)


def rates(actual, predicted):
    a, p = np.asarray(actual, dtype=bool), np.asarray(predicted, dtype=bool)
    tp, tn, fp, fn = (int(mask.sum()) for mask in (a & p, ~a & ~p, ~a & p, a & ~p))
    return {'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn, 'sensitivity': tp / (tp + fn) if tp + fn else None,
            'specificity': tn / (tn + fp) if tn + fp else None, 'precision': tp / (tp + fp) if tp + fp else None}


def classify(folds, training, test):
    candidates = {'majority': DummyClassifier(strategy='most_frequent'), 'logit': LogisticRegression(),
                  'balanced_logit': LogisticRegression(),
                  **{f'knn_{k}': KNeighborsClassifier(n_neighbors=k) for k in (3, 5)},
                  **{f'tree_{k}': DecisionTreeClassifier(max_depth=k, min_samples_leaf=3, ccp_alpha=.01,
                                                       random_state=SEED) for k in (2, 4)}}
    costs = {'fp': 1, 'fn': 3}

    def predict(name, train, evaluation, outcome='placed'):
        train = train.loc[train[outcome].notna()]
        evaluation = evaluation.loc[evaluation[outcome].notna()]
        prep, model, x, _, record = fit_candidate(candidates[name], train, evaluation, outcome,
                                                 resample=name == 'balanced_logit')
        prob = model.predict_proba(prep.transform(x))
        record['class_order'] = model.classes_.tolist()
        record['truth'] = evaluation[outcome].tolist()
        record['probability'] = prob.tolist()
        return record, (prep, model, train)

    def decision(actual, probabilities, threshold):
        predicted = probabilities > threshold
        summary = rates(actual, predicted)
        return {**summary, 'cost': costs['fp'] * summary['fp'] + costs['fn'] * summary['fn'],
                'accuracy': (summary['tp'] + summary['tn']) / len(actual),
                'labels': predicted.astype(int).tolist()}

    scores = {}
    for name in candidates:
        records = [predict(name, *fold)[0] for fold in folds]
        truth = np.concatenate([record['truth'] for record in records])
        prob = np.concatenate([np.array(record['probability'])[:, record['class_order'].index(1)] for record in records])
        scores[name] = {'folds': records, 'brier': float(np.mean((truth - prob)**2)),
            'thresholds': {str(t): decision(truth, prob, t) for t in (.25, .4, .5, .65)}}
    best = min((name for name in scores if name != 'majority'), key=lambda name: (scores[name]['brier'], name))
    threshold, _ = min(scores[best]['thresholds'].items(), key=lambda pair: (pair[1]['cost'], float(pair[0])))
    threshold = float(threshold)
    report, final = predict(best, training, test)
    truth = np.asarray(report['truth'])
    prob = np.array(report['probability'])[:, report['class_order'].index(1)]
    both_classes = np.unique(truth).size == 2
    fpr, tpr, cutoffs = roc_curve(truth, prob) if both_classes else (np.array([]),) * 3
    by_threshold = decision(truth, prob, threshold)
    prevalence = float(truth.mean())
    se, sp = by_threshold['sensitivity'], by_threshold['specificity']
    capacity = 4
    expected_gain = costs['fn'] * prob - costs['fp'] * (1 - prob)
    ranked = sorted(zip(report['evaluation_ids'], expected_gain), key=lambda row: (-row[1], row[0]))
    edges = np.linspace(0, 1, 5)
    bins = np.minimum(np.searchsorted(edges, prob, side='right') - 1, len(edges) - 2)
    majority, _ = predict('majority', training, test)
    report.update(positive_event=1, threshold=threshold, prevalence=prevalence, decision=by_threshold,
        calibrated_cost_threshold=costs['fp'] / sum(costs.values()),
        capacity=capacity, selected_ids=[identity for identity, gain in ranked[:capacity] if gain > 0],
        expected_gain=expected_gain.tolist(), probability_brier=float(np.mean((truth - prob)**2)),
        default_majority=decision(truth, np.array(majority['probability'])[:, majority['class_order'].index(1)], .5),
        roc_auc=float(roc_auc_score(truth, prob)) if both_classes else None, roc=[{'fpr': x, 'tpr': y, 'threshold': z if np.isfinite(z) else None}
            for x, y, z in zip(fpr.tolist(), tpr.tolist(), cutoffs.tolist())],
        precision_by_prevalence=[{'prevalence': p, 'precision': se * p / (se*p + (1-sp)*(1-p))
            if se is not None and sp is not None and se*p + (1-sp)*(1-p) else None} for p in (.1, prevalence, .5)],
        calibration_bins={'breaks': edges.tolist(), 'closure': 'left-last-closed', 'weight': 'equal district-month weights'},
        calibration=[{'bin': int(b), 'x_low': float(edges[b]), 'x_high': float(edges[b + 1]),
                      'n': int((bins == b).sum()), 'observed': float(truth[bins == b].mean()),
                      'predicted': float(prob[bins == b].mean())} for b in sorted(set(bins))])
    multi, _ = predict('tree_2', training, test, 'wage_band')
    predicted = np.asarray(multi['class_order'])[np.argmax(multi['probability'], axis=1)]
    multi['labels'] = predicted.tolist()
    multi['by_class'] = {str(label): rates(np.asarray(multi['truth']) == label, predicted == label)
                         for label in multi['class_order']}
    for metric in ('sensitivity', 'specificity', 'precision'):
        eligible = [(row[metric], row['tp'] + row['fn']) for row in multi['by_class'].values() if row[metric] is not None]
        values, weights = zip(*eligible) if eligible else ((), ())
        multi.setdefault('macro', {})[metric] = float(np.mean(values)) if values else None
        multi.setdefault('frequency_weighted', {})[metric] = float(
            np.average(values, weights=weights)) if sum(weights) else None
    return {'costs': costs, 'selected': best, 'validation': scores, 'test': report, 'multiclass': multi}, final


def prediction_panel(d, horizon=SPLIT['horizon']):
    labeled = d[['district', 'month', 'wage', 'placed']].rename(columns={'month': 'label_at'})
    dated = d.drop(columns=['wage', 'placed']).assign(label_at=d.month + horizon)
    d = dated.merge(labeled, on=['district', 'label_at'], how='left', validate='one_to_one')
    d = d.loc[d.wage.notna()].set_index('id', drop=False)
    return d.assign(feature_at=d.month,
                 service=np.where(d.district < 5, 'local', 'regional'),
                 notice=np.where(d.x > 3, 'evening appointment', 'day appointment'),
                 wage_band=pd.cut(d.wage, [-np.inf, 27, 35, np.inf], labels=['low', 'middle', 'high']).astype(str))



def prediction(d, split=SPLIT):
    d = prediction_panel(d, split['horizon'])
    training, test = split_rows(d, split['mode'], split['test_groups'], split['origin'], split['end'])
    periods = [(fold['groups'], fold['origin'], fold['end']) for fold in split['folds']]
    folds = [split_rows(training, 'group_time', groups, start, end, lookback=split['lookback'])
             for groups, start, end in periods]
    alternatives = {}
    for mode, column, groups in split['alternatives']:
        left, right = split_rows(d, mode, groups, split['origin'], split['end'], group=column)
        alternatives[f'{mode}_{column}'] = {'train': left.id.tolist(), 'evaluation': right.id.tolist()}
    reg, reg_model = regression(folds, training, test)
    clf, clf_model = classify(folds, training, test)
    contract = {'seed': SEED, 'scope': 'future months in new districts', 'horizon': split['horizon'],
             'label_clock': 'months after prediction origin', 'features': FEATURES,
             'text_rule': 'evening substring', 'category_source': 'district service roster',
             'training': training.id.tolist(), 'test': test.id.tolist(), 'test_window': [split['origin'], split['end']],
             'folds': [{'training': tr.id.tolist(), 'validation': va.id.tolist(), 'window': [start, end],
                        'lookback': split['lookback'], 'held_districts': groups}
                       for (tr, va), (groups, start, end) in zip(folds, periods)],
             'alternatives': alternatives,
             'availability': d[['id', 'month', 'label_at', 'feature_at', 'notice']].to_dict('records')}
    return {'contract': contract, 'regression': reg, 'classification': clf}, {'regression': reg_model, 'classification': clf_model}
