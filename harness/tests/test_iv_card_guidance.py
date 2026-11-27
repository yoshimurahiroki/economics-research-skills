"""IV, assignment, exposure and cluster guidance contracts for A1–A6."""

import itertools
import math
from pathlib import Path
import re
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.sandbox.regression.gmm import IV2SLS
from scipy.stats import f as f_distribution
from importlib.util import find_spec

ROOT = Path(__file__).resolve().parents[2]
CARD = ROOT / "skills/econ-design/references/causal-models/rd-iv-experiments.md"
sys.path.insert(0, str(ROOT / "skills/econ-design/scripts"))
sys.path.insert(0, str(ROOT / "skills/econ-data/scripts"))
import research_causal as causal


def section(text, heading):
    """Return the section and its descendants, bounded by heading level."""
    start = re.search(r"^" + re.escape(heading) + r"$", text, re.M)
    if not start:
        raise AssertionError(f"Missing section: {heading}")
    level = len(heading.split()[0])
    body = text[start.end():]
    return re.split(r"^#{1,%d} " % level, body, 1, flags=re.M)[0]


def residualize(a, x):
    return a - x @ np.linalg.lstsq(x, a, rcond=None)[0]


def weighted_effect(weights, effects):
    return np.dot(weights, effects) / np.sum(weights)


def strata(population, probability, first_stage, effects):
    """Binary assignment crosses every type within each prescribing stratum."""
    rows = []
    for j, (n, p, pi, tau) in enumerate(
            zip(population, probability, first_stage, effects)):
        # The always- and never-recipients and compliers face the same
        # stratum-specific assignment probability, exactly in this population.
        for complier, frac in ((True, pi), (False, 1 - pi)):
            for z, zfrac in ((1, p), (0, 1 - p)):
                for _ in range(round(n * frac * zfrac)):
                    d = z if complier else 0
                    rows.append((j, z, d, 12 + j + tau * d))
    return pd.DataFrame(rows, columns=["stratum", "z", "d", "y"])


def wald_components(data):
    groups = data.groupby(["stratum", "z"])[["y", "d"]].mean()
    return (groups.xs(1, level="z") - groups.xs(0, level="z"))


class IVCardGuidance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card = CARD.read_text(encoding="utf-8")
        cls.which = section(cls.card, "## Which method")
        cls.iv = section(cls.card, "## Instrumental variables")
        cls.shift = section(cls.card, "## Shift-share designs")
        cls.rct = section(cls.card, "## Experiments")

    def method(self, name):
        return section(self.card, f"### `{name}`")

    def terms(self, body, *fragments):
        # Match concepts rather than exact sentences or line numbers.
        normalized = re.sub(r"[-–‑]", " ", body.casefold())
        for fragment in fragments:
            with self.subTest(fragment=fragment):
                self.assertTrue(re.sub(r"[-–‑]", " ", fragment.casefold()) in normalized,
                                f"Missing guidance: {fragment}")

    def a6(self, method):
        body = self.method(method)
        match = re.search(r"^\*\*Checks before reporting(?: \(A6\))?\.\*\*(.*?)(?=^\*\*|\Z)",
                          body, re.M | re.S)
        self.assertIsNotNone(match, method)
        self.assertIn("A6", match.group(0), method)
        return match.group(1)

    def test_conditioned_late_and_linear_iv_weight_different_targets(self):
        # T01: the population has both different assignment probabilities
        # and different first stages; prescribing contrasts are heterogeneous.
        n = np.array([64, 128])
        p = np.array([.25, .5])
        pi = np.array([.25, .75])
        tau = np.array([-4., -1.])
        d = strata(n, p, pi, tau)
        deltas = wald_components(d)
        late = np.dot(n, deltas.y) / np.dot(n, deltas.d)
        variance = p * (1 - p)
        iv = weighted_effect(n * pi * variance, tau)
        ai = weighted_effect(n * pi**2 * variance, tau)
        x = pd.get_dummies(d.stratum, dtype=float)
        exog = np.column_stack((x, d.d))
        fit = IV2SLS(d.y, exog, np.column_stack((x, d.z))).fit()
        z_interacted = x.mul(d.z, axis=0)
        interacted = IV2SLS(d.y, exog, np.column_stack((x, z_interacted))).fit()
        self.assertAlmostEqual(late, weighted_effect(n * pi, tau))
        self.assertAlmostEqual(fit.params.iloc[-1], iv)
        self.assertAlmostEqual(interacted.params.iloc[-1], ai)
        self.assertEqual(len({round(v, 8) for v in (late, iv, ai)}), 3)
        common_p, common_pi = np.full(2, .5), np.full(2, .5)
        for weights in (n * common_pi,
                        n * common_pi * common_p * (1-common_p),
                        n * common_pi**2 * common_p * (1-common_p)):
            self.assertAlmostEqual(weighted_effect(weights, tau), np.average(tau, weights=n))
        self.terms(self.iv, "late", "wald", "linear", "interaction", "weight", "propensity")
        self.terms(self.method("iv_gmm"), "moment", "linear")

    def test_standardization_and_ipw_for_nonlinear_assignment_probability(self):
        # T02: a quadratic pattern of assignment probabilities requires more
        # than a linear probability model on the ordered covariate.
        p = np.array([.25, .75, .25])
        n = np.array([64, 64, 128])
        d = strata(n, p, np.array([.25, .5, .75]), np.array([-4., -2., 1.]))
        exog = np.column_stack((np.ones(3), np.arange(3)))
        self.assertGreater(np.linalg.norm(residualize(p, exog)), .2)
        propensity = p[d.stratum]
        weights_1 = d.z / propensity
        weights_0 = (1 - d.z) / (1 - propensity)

        def ipw_gap(v):
            return np.average(v, weights=weights_1) - np.average(v, weights=weights_0)

        delta = wald_components(d)
        self.assertAlmostEqual(ipw_gap(d.y) / ipw_gap(d.d),
                               np.dot(n, delta.y) / np.dot(n, delta.d))
        self.terms(self.iv, "dml_iivm", "dml_pliv", "standardiz", "ipw", "cross-fit")
        self.assertRegex(self.iv, r"(?i)normalize_ipw\s*=?\s*`?true")

    def test_assignment_overlap_and_leave_cluster_out(self):
        # T03–04: compare two assignment strata and exclude the whole
        # batch when measuring a decision maker's prescribing tendency.
        assignments = pd.DataFrame({
            "stratum": ["urban"] * 4 + ["rural"] * 4,
            "decision_maker": ["a", "b", "a", "b", "a", "b", "a", "b"],
            "batch": [1, 2, 3, 4, 5, 6, 7, 8],
            "receive": [1, 0, 1, 1, 0, 1, 1, 0],
        })
        self.assertTrue((assignments.groupby("stratum").decision_maker.nunique() == 2).all())
        confounded = assignments.assign(decision_maker=np.where(
            assignments.stratum == "urban", "a", "b"))
        self.assertTrue((confounded.groupby("stratum").decision_maker.nunique() == 1).all())

        batches = pd.DataFrame({"decision_maker": ["a"] * 6,
                                "batch": [1, 1, 2, 2, 3, 3],
                                "receive": [1., 1., 0., 1., 0., 0.]})
        own = batches.batch.eq(1)
        before = batches.loc[~own, "receive"].mean()
        leave_person = batches.loc[batches.index != 0, "receive"].mean()
        batches.loc[own, "receive"] = 0.
        self.assertEqual(batches.loc[~own, "receive"].mean(), before)
        self.assertNotEqual(batches.loc[batches.index != 0, "receive"].mean(), leave_person)
        # Opposite first-stage signs in different assignment strata:
        # ordinary IV weights may be negative; saturated interaction weights
        # derived from the squared first stage are nonnegative.
        pi = np.array([.5, -.25])
        ordinary, interacted = pi * .25, pi**2 * .25
        self.assertLess(ordinary[1], 0)
        self.assertTrue((interacted >= 0).all())
        self.terms(self.iv, "overlap", "assignment", "leave", "cluster", "ujive",
                   "cjive", "fejiv", "manyiv", "monotonicity")
        self.assertRegex(self.iv, r"(?i)external candidates outside the registered runner")

    def test_shift_share_basis_and_incomplete_share_equivalence(self):
        # T05–06: industry composition in locations and external shocks.
        # Exposure aggregation weights recover the IV coefficient if the
        # original share sum is controlled for rather than normalized away.
        rng = np.random.default_rng(915)
        shares = rng.dirichlet([2, 3, 5, 4], size=40) * rng.uniform(.3, .95, (40, 1))
        totals = shares.sum(axis=1)
        shocks = np.array([2., 4., 1., 3.])
        exposure = shares @ shocks
        x = np.column_stack((np.ones(len(shares)), totals))
        treatment = exposure + rng.normal(scale=.15, size=len(shares))
        outcome = -2 * treatment + 5 * totals + rng.normal(scale=.3, size=len(shares))
        t_res = residualize(treatment, x)
        y_res = residualize(outcome, x)
        observation_iv = (exposure @ y_res) / (exposure @ t_res)
        shock_weights = shares.sum(axis=0)
        shock_y, shock_t = (shares.T @ y_res) / shock_weights, (shares.T @ t_res) / shock_weights
        shock_iv = np.dot(shock_weights * shocks, shock_y) / np.dot(shock_weights * shocks, shock_t)
        self.assertAlmostEqual(observation_iv, shock_iv)
        normalized = (shares / totals[:, None]) @ shocks
        self.assertNotAlmostEqual(observation_iv, (normalized @ y_res) / (normalized @ t_res), places=4)
        # Independent shocks vs a concentrated group of shifts.
        independent = np.repeat(.25, 4)
        same_shock_group = np.array([.75, .25])
        self.assertAlmostEqual(1 / np.dot(independent, independent), 4.)
        self.assertLess(1 / np.dot(same_shock_group, same_shock_group), 2.)
        self.terms(self.shift, "shock", "share", "independent", "exogenous",
                   "shares summing to less than one", "sum of shares", "control", "leave_one_out", "fixed")
        self.assertRegex(self.shift, r"(?i)(?:direct|exposure)[^\n]*(?:regression|treatment)")
        self.terms(self.method("shift_share_inference"), "identification_basis", "shock_dependence")

    def test_overidentified_point_estimation_and_weak_inference_routes(self):
        self.terms(self.iv, "liml", "cue", "clr", "overidentified", "multiple endogenous")
        self.terms(self.method("iv_gmm"), "gmm", "j", "weight_type", "cov_type")
        self.terms(self.method("iv_ar"), "one endogenous", "homoskedastic", "confidence set")
        self.terms(self.method("iv_ar_robust"), "one endogenous", "heteroskedastic", "cluster")
        # A6 preserves the distinction between point estimates, tests and
        # sets; a GMM moment statistic cannot be the AR inversion.
        self.terms(self.a6("iv_gmm"), "rank", "stock", "weak")
        self.terms(self.a6("iv_ar_robust"), "first stage", "reduced form", "effective f")
        self.assertRegex(self.which + self.iv, r"(?i)(?:regardless of|irrespective of|any|all|does not depend on)[^\n]*(?:strength|\bF\b)")

    def test_many_assignment_design_checks_and_specialized_inference(self):
        # T09: uneven assignment probabilities across strata need not
        # indicate violation. Conditional outcome and treatment differences
        # are separate; a nonzero additional outcome path can violate exclusion.
        p = strata([64, 64], np.array([.25, .75]), np.array([.5, .5]), np.array([-2., -2.]))
        baseline = 4 * p.stratum
        balance = p.assign(baseline=baseline).groupby(["stratum", "z"]).baseline.mean()
        self.assertEqual(list(balance.xs(1, level="z") - balance.xs(0, level="z")), [0., 0.])
        self.assertNotEqual(p.assign(baseline=baseline).groupby("z").baseline.mean().loc[0],
                            p.assign(baseline=baseline).groupby("z").baseline.mean().loc[1])
        altered = p.copy()
        altered["y"] += (p.stratum == 1) * p.z * 3
        self.assertNotEqual(wald_components(altered).loc[1, "y"], wald_components(p).loc[1, "y"])
        self.terms(self.iv, "balance", "exclusion", "monotonicity", "complier",
                   "heterogeneity", "jackknife", "yap", "a6")
        self.assertRegex(self.iv, r"(?i)(?:testjfe|pairwise monotonicity|pairwise monotonic)")

    def test_share_based_centering_and_exposure_robust_inference(self):
        # T10: complete-share IV is unchanged by a common constant added
        # to all shocks; demeaned shocks select a signed Rotemberg weighting.
        rng = np.random.default_rng(27)
        shares = rng.dirichlet([2, 2, 2, 2], size=48)
        shifts = np.array([-2., .4, 1.5, 3.])
        x = np.ones((len(shares), 1))
        t = residualize(shares @ shifts + rng.normal(size=len(shares)), x)
        y = residualize(-3 * t + rng.normal(size=len(shares)), x)
        residual_shares = residualize(shares, x)
        z = residual_shares @ shifts
        beta = (z @ y) / (z @ t)
        changed = residual_shares @ (shifts + 10)
        self.assertAlmostEqual(beta, (changed @ y) / (changed @ t))
        centered = shifts - shifts.mean()
        raw_weights = centered * (residual_shares.T @ t)
        weights = raw_weights / raw_weights.sum()
        self.assertAlmostEqual(weights.sum(), 1.)
        individual = (residual_shares.T @ y) / (residual_shares.T @ t)
        self.assertAlmostEqual(beta, weights @ individual)
        self.terms(self.a6("shift_share_inference"), "rotemberg", "exposure-robust",
                   "balance", "akm0")
        self.terms(self.shift, "location", "shock", "cluster", "serial", "spatial",
                   "heterogeneity")

    def test_cluster_and_experiment_guidance(self):
        # H5: an equal number of observations in each county does not imply
        # equal information about a DiD coefficient. Its treatment varies in
        # just one county in the first example and in half in the second.
        # Synthetic regional study: the research comparison is
        # a regional before/after contrast. These rates are synthetic and
        # assignment in this fixture represents the hypothetical design.
        panel = pd.DataFrame({
            "group": np.repeat(["treated", "comparison"], 3),
            "period": ["pre2", "pre1", "post"] * 2,
            "prescriptions": [12., 11., 10., 12., 11., 8.],
        })
        paths = panel.pivot(index="group", columns="period", values="prescriptions")
        pre_difference = paths["pre1"] - paths["pre2"]
        changes = paths["post"] - paths["pre1"]
        self.assertEqual(pre_difference.loc["treated"], pre_difference.loc["comparison"])
        self.assertEqual(changes.loc["treated"] - changes.loc["comparison"], 2.)
        group_count = 20
        for treated in (1, 10):
            z = np.arange(group_count) < treated
            x = np.tile([0., 1.], group_count) * np.repeat(z, 2)
            group_dummies = np.repeat(np.eye(group_count), 2, axis=0)
            post = np.tile([0., 1.], group_count)
            residual = residualize(x, np.column_stack((group_dummies, post)))
            leverage = (residual**2).reshape(group_count, 2).sum(axis=1)
            leverage /= leverage.sum()
            effective = 1 / (leverage @ leverage)
            if treated == 1:
                self.assertLess(effective, 2.)
            else:
                self.assertAlmostEqual(effective, group_count)
        # Actual cluster randomization allows 20 assignments with one
        # treated cluster, while arbitrary patient permutations allow many
        # more and do not reproduce the allocation.
        self.assertEqual(len(list(itertools.combinations(range(20), 1))), 20)
        self.assertGreater(math.comb(40, 2), 20)
        # A blocked allocation preserves one treated cluster per block.
        allowed = [a + b for a in itertools.combinations(range(3), 1)
                   for b in itertools.combinations(range(3, 6), 1)]
        self.assertEqual(len(allowed), 9)
        self.terms(self.which, "a6", "inference", "cluster")
        self.terms(self.rct, "sharp null", "assignment", "cluster", "randomization")
        self.terms(self.method("wild_cluster_bootstrap"), "cv3", "wcr", "treated",
                   "control", "9999", "webb", "rademacher", "bootcluster")
        self.terms(self.method("club_sandwich"), "cr2", "satterthwaite", "cv3")
        self.terms(self.a6("wild_cluster_bootstrap"), "seed", "enumeration")
        self.terms(section(self.card, "## Inference: clusters, space and multiple outcomes"),
                   "partial leverage", "effective G", "leave-one-cluster-out")
        self.terms(self.a6("club_sandwich"), "degrees of freedom")

    def test_a6_checks_are_marked_after_estimation_contracts(self):
        # T12: names of native inference methods can appear earlier to
        # describe contracts, but the decision about reporting them is A6.
        for name in ("iv_gmm", "iv_ar", "iv_ar_robust", "rct", "rct_design",
                     "shift_share", "shift_share_inference", "wild_cluster_bootstrap",
                     "club_sandwich"):
            with self.subTest(method=name):
                body = self.method(name)
                self.assertLess(body.index("**Run.**"), body.index("**Checks before reporting"))
                self.assertTrue(self.a6(name).strip())
        self.assertNotIn("cluster at the level of assignment;", self.which.casefold())
        self.assertNotIn("use a first-stage F of 10 as a diagnostic", self.iv)


class IVNativeConfidenceSets(unittest.TestCase):
    """Verify AR set membership against independent direct F tests.

    The optional native runner comparison uses linearmodels when installed.
    The four set-shape and sample comparisons always run in the locked environment.
    """

    def test_robust_ar_null_and_cluster_moment_rank(self):
        # The first-stage and null reduced-form tests use score dependence
        # from the same sample. Neither the i.i.d. F nor a generic threshold
        # determines which variance formula is appropriate.
        rng = np.random.default_rng(122)
        cluster = np.repeat(np.arange(10), 8)
        z = np.repeat(rng.normal(size=10), 8) + rng.normal(scale=.2, size=80)
        d = z + rng.normal(scale=1 + abs(z))
        y = -2 * d + np.repeat(rng.normal(size=10), 8) + rng.normal(size=80)
        X = np.column_stack((np.ones(80), z))
        tests = []
        for covariance, kwargs in (("HC1", {}), ("cluster", {"groups": cluster})):
            first = sm.OLS(d, X).fit(cov_type=covariance, cov_kwds=kwargs)
            reduced = sm.OLS(y, X).fit(cov_type=covariance, cov_kwds=kwargs)
            null = sm.OLS(y - (-2) * d, X).fit(cov_type=covariance, cov_kwds=kwargs)
            estimate = reduced.params[1] / first.params[1]
            self.assertEqual(first.nobs, reduced.nobs)
            self.assertEqual(first.nobs, null.nobs)
            self.assertAlmostEqual(null.params[1], reduced.params[1] + 2 * first.params[1])
            self.assertAlmostEqual(first.tvalues[1]**2, float(first.f_test([0, 1]).fvalue))
            self.assertAlmostEqual(null.tvalues[1]**2, float(null.f_test([0, 1]).fvalue))
            self.assertAlmostEqual(estimate, -2 + null.params[1] / first.params[1])
            tests.append((first.bse[1], null.bse[1]))
        self.assertNotAlmostEqual(tests[0][0], tests[1][0])
        self.assertNotAlmostEqual(tests[0][1], tests[1][1])

        # A hypothetical GMM moment vector includes the intercept and
        # exogenous regressors as well as the excluded instruments.
        scores = rng.normal(size=(3, 4))
        centered = scores - scores.mean(axis=0)
        covariance = centered.T @ centered
        self.assertLess(np.linalg.matrix_rank(covariance), covariance.shape[0])

    def test_strong_weak_and_overidentified_ar_sets(self):
        self.check_ar_sets(run_native=False)

    @unittest.skipUnless(find_spec("linearmodels"), "linearmodels is not installed in the test environment")
    def test_native_ar_runner_against_direct_f_inversion(self):
        self.check_ar_sets(run_native=True)

    def check_ar_sets(self, run_native):
        n = 64
        i = np.arange(n)
        z, z2, e_d, e_y = [(-1.)**((i >> shift) & 1) for shift in range(4)]
        cases = (
            ("bounded", z + e_d, 2 * (z + e_d) + e_y, ["z"]),
            ("rays", .05*z + e_d, 2*z + e_y, ["z"]),
            ("line", .05*z + e_d, .06*z + e_y, ["z"]),
            ("empty", z + e_d, z2 + e_y, ["z", "z2"]),
        )
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            for name, d, y, instruments in cases:
                with self.subTest(set_type=name):
                    data = pd.DataFrame({"id": [f"p{k}" for k in i],
                                         "d": d, "y": y, "z": z, "z2": z2})
                    csv_path, spec_path = path / "prescribing.csv", path / "spec.json"
                    data.to_csv(csv_path, index=False)
                    spec = {"data": str(csv_path), "id": "id", "outcome": "y",
                            "regressors": [], "endogenous": ["d"], "instruments": instruments,
                            "population": "synthetic patient observations",
                            "period": "one period", "unit": "prescriptions per 100 people",
                            "estimand": "linear treatment coefficient",
                            "identification": "valid exclusion in a common-parameter model",
                            "assignment": "synthetic assignment",
                            "inference": {"type": "homoskedastic"}, "method": "iv_ar",
                            "options": {"alpha": .05}}
                    spec_path.write_text("{}", encoding="utf-8")
                    full = sm.add_constant(data[instruments])
                    restricted = np.ones((n, 1))
                    df = n - len(instruments) - 1
                    critical = float(f_distribution.ppf(.95, len(instruments), df))

                    # The null acceptance region solves an inequality in
                    # beta. Recover its quadratic from the direct restricted
                    # and unrestricted residual sums of squares at -1, 0, 1.
                    def inequality(beta):
                        response = y - beta * d
                        rss0 = sm.OLS(response, restricted).fit().ssr
                        rss1 = sm.OLS(response, full).fit().ssr
                        return rss0 - rss1 * (1 + len(instruments)*critical/df)

                    minus, zero, plus = [inequality(b) for b in (-1., 0., 1.)]
                    a, b, c = (plus + minus)/2-zero, (plus-minus)/2, zero
                    roots = np.roots([a, b, c])
                    if np.all(np.isreal(roots)):
                        low, high = sorted(roots.real)
                        intervals = ([{"lower": low, "upper": high}] if a > 0 else
                                     [{"lower": None, "upper": low}, {"lower": high, "upper": None}])
                    else:
                        intervals = [] if a > 0 else [{"lower": None, "upper": None}]
                    if run_native:
                        result = causal.run(spec, spec_path)
                        self.assertEqual(result["sample"]["included_ids"], list(data.id))
                        diag = result["diagnostics"]["anderson_rubin"]
                        self.assertAlmostEqual(diag["f_critical"], critical)
                        actual_intervals = diag["intervals"]
                        self.assertEqual(len(actual_intervals), len(intervals))
                        for actual, expected in zip(actual_intervals, intervals):
                            for end in ("lower", "upper"):
                                if expected[end] is None:
                                    self.assertIsNone(actual[end])
                                else:
                                    self.assertAlmostEqual(actual[end], expected[end])
                        if name == "empty":
                            self.assertEqual(result["display"]["rows"][0]["set_type"], "empty")
                    if name == "bounded":
                        self.assertEqual(len(intervals), 1)
                        self.assertTrue(all(v is not None for v in intervals[0].values()))
                    elif name == "rays":
                        self.assertEqual(len(intervals), 2)
                        self.assertIsNone(intervals[0]["lower"])
                        self.assertIsNone(intervals[1]["upper"])
                    elif name == "line":
                        self.assertEqual(intervals, [{"lower": None, "upper": None}])
                    else:
                        self.assertEqual(intervals, [])
                    for beta in (-100., -2., 0., 2., 6., 100.):
                        residual_outcome = y - beta * d
                        f_stat, _, _ = sm.OLS(residual_outcome, full).fit().compare_f_test(
                            sm.OLS(residual_outcome, restricted).fit())
                        in_set = any((interval["lower"] is None or beta >= interval["lower"])
                                     and (interval["upper"] is None or beta <= interval["upper"])
                                     for interval in intervals)
                        self.assertEqual(in_set, f_stat <= critical)
                    if len(instruments) == 1:
                        # Same sample, covariates and weights for all three
                        # estimates: RF = first-stage * IV and F = t squared.
                        first = sm.OLS(data.d, full).fit()
                        reduced = sm.OLS(data.y, full).fit()
                        native = IV2SLS(data.y, np.column_stack((restricted, data.d)), full).fit()
                        self.assertAlmostEqual(reduced.params["z"],
                                               first.params["z"] * native.params.iloc[-1])
                        if run_native:
                            self.assertAlmostEqual(native.params.iloc[-1], result["coefficients"]["d"])
                        self.assertAlmostEqual(float(first.fvalue), first.tvalues["z"]**2)
                    else:
                        multiple = dict(spec, endogenous=["d", "z2"],
                                        instruments=["z", "unused"])
                        with self.assertRaisesRegex(ValueError, "one endogenous"):
                            causal.run(multiple, spec_path)


if __name__ == "__main__":
    unittest.main()
