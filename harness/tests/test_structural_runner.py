"""Regression tests for the adopted structural estimator and policy experiment.

The default analysis environment supports the dispatch and numerical tests.
Native-engine tests also run when the documented specialist requirements are installed.
"""
import csv
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills/econ-data/scripts"))
import research_dynamic as dynamic
import research_markets as markets
import research_numerics as numerics


def records(upper):
    return [
        {"auction_id": f"a{i}", "bids": [{"bidder_id": "a", "amount": low},
                                         {"bidder_id": "b", "amount": high}],
         "winner_id": "b", "payment": high}
        for i, (low, high) in enumerate(((upper/4, upper/2), (upper/3, upper/2)))
    ]


def auction_spec(scenario):
    return {"model": "auction_fit",
            "baseline": {"n": 2, "format": "first", "records": records(10),
                         "counterfactual_reserve": 0},
            "scenario": scenario, "unit": "currency",
            "sources": [{"description": "synthetic complete bids"}]}


def write_panel(directory, fields, rows):
    path = Path(directory) / "panel.csv"
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(rows)
    return {"path": str(path), "columns": {key: key for key in fields}}


def replacement_spec(directory, method, sparse=False, **extra):
    fields = ("id", "period", "state", "action", "next_state")
    rows = []
    for state, replace_count in enumerate((0 if sparse else 12, 29, 59)):
        for i in range(100):
            action = int(i < replace_count)
            rows.append((f"{state}-{i}", 0, state, action, 0 if action else min(state+1, 2)))
    return {"model": "replacement", "data": write_panel(directory, fields, rows),
            "options": {"states": 3, "discount_factor": .8, "initial_costs": [1., 2.],
                        "finite_horizon": 5, "replacement_cost_change": .5,
                        "estimation_method": method, **extra}}


def entry_spec(directory, method, **extra):
    fields = ("id", "period", "state", "action_1", "action_2", "next_state")
    rows = []
    policy = dynamic.discrete_game(.8, 1.6, .3, .8)["policies"]
    for state in range(4):
        for a in (0, 1):
            for b in (0, 1):
                p = (policy[0, state] if a else 1-policy[0, state]) * (policy[1, state] if b else 1-policy[1, state])
                for i in range(max(1, round(500*p))):
                    rows.append((f"{state}-{a}-{b}-{i}", 0, state, a, b, 2*a+b))
    return {"model": "discrete_entry", "data": write_panel(directory, fields, rows),
            "options": {"discount_factor": .8, "active_profit": 1.6, "competition": .3,
                        "estimation_bounds": [.1, 2.], "entry_cost_change": .4,
                        "estimation_method": method, **extra}}


class AuctionCounterfactual(unittest.TestCase):
    def test_same_fitted_values_when_reserve_and_format_change(self):
        spec = auction_spec({"counterfactual_reserve": 4., "format": "second"})
        with patch.object(markets, "auction_fit", wraps=markets.auction_fit) as fit:
            out = markets.solve(spec)
        self.assertEqual(fit.call_count, 1)
        before, after = out["baseline"], out["scenario"]
        self.assertEqual(out["execution"]["scenario_estimation"], "reused")
        self.assertEqual(out["execution"]["comparison"], "counterfactual")
        self.assertEqual(after["fit_format"], "first")
        self.assertEqual(after["counterfactual_format"], "second")
        self.assertEqual(before["support_upper_mle"], 10.)
        self.assertEqual(after["support_upper_mle"], 10.)
        self.assertEqual(before["recovered_auctions"], after["recovered_auctions"])
        r = .4
        # With two independent Uniform(0,U) values, revenue equivalence yields
        # E[payment] = U*(1/3+r**2-4*r**3/3) for reserve r*U.
        expected_revenue = 10*(1/3+r*r-4*r**3/3)
        expected_surplus = 10*2/3*(1-r**3)
        self.assertAlmostEqual(after["counterfactual_expected_revenue"], expected_revenue)
        self.assertAlmostEqual(after["counterfactual_expected_total_surplus"], expected_surplus)
        self.assertAlmostEqual(after["counterfactual_expected_bidder_surplus"],
                               expected_surplus-expected_revenue)
        self.assertAlmostEqual(before["counterfactual_expected_revenue"], 10/3)

    def test_legacy_same_records_reuse_and_different_records_rejected(self):
        spec = auction_spec({"n": 2, "format": "first", "records": records(10),
                             "counterfactual_reserve": 3})
        self.assertEqual(markets.solve(spec)["scenario"]["support_upper_mle"], 10.)
        spec["scenario"]["records"] = records(20)
        with self.assertRaises(ValueError):
            markets.solve(spec)

    def test_explicit_descriptive_comparison(self):
        spec = auction_spec({"mode": "descriptive_comparison", "n": 2, "format": "first",
                             "records": records(20), "counterfactual_reserve": 3})
        out = markets.solve(spec)
        self.assertEqual(out["baseline"]["support_upper_mle"], 10.)
        self.assertEqual(out["scenario"]["support_upper_mle"], 20.)
        self.assertNotEqual(out["baseline"]["recovered_auctions"], out["scenario"]["recovered_auctions"])
        self.assertEqual(out["execution"]["scenario_estimation"], "executed")
        self.assertEqual(out["execution"]["comparison"], "descriptive_comparison")


class SpecialistContracts(unittest.TestCase):
    def test_choice_moments_are_not_integration_records(self):
        for spec in ({"micro_moments": []}, {"solve": {"micro_moments": []}}):
            with self.assertRaisesRegex(ValueError, "integration nodes and weights"):
                markets.blp(spec)

    def test_search_with_known_cost_is_a_calculation(self):
        result = markets.search({"offers": 3, "search_cost": .125, "outside_option": 0.})
        self.assertAlmostEqual(result["reservation_value"], .5)
        self.assertAlmostEqual(result["expected_searches"], 1.75)
        with self.assertRaisesRegex(ValueError, "estimate costs from histories"):
            markets.search({"offers": 3, "records": [], "outside_option": 0.})


class DynamicSelection(unittest.TestCase):
    def test_likelihood_dispatch_does_not_require_interior_empirical_ccp(self):
        for method, function in (("nfxp", "fit_replacement"), ("mpec", "fit_replacement_mpec")):
            with self.subTest(method=method), tempfile.TemporaryDirectory() as directory:
                spec = replacement_spec(directory, method, sparse=True)
                data, _ = dynamic.panel_data(spec["data"], Path(directory), 3)
                with self.assertRaisesRegex(ValueError, "both observed actions"):
                    dynamic.ccp_fit(data, .8, 3)
                estimate = {"parameters": [1.1, 2.3], "negative_log_likelihood": 30.,
                            "engine": method, "original_likelihood_abs_difference": 0.}
                with patch.object(dynamic, function, return_value=estimate) as chosen, \
                     patch.object(dynamic, "ccp_fit", side_effect=AssertionError("unselected CCP ran")), \
                     patch.object(dynamic, "fit_replacement_smm", side_effect=AssertionError("unselected SMM ran")):
                    out = dynamic.observed_run(spec, Path(directory))
                chosen.assert_called_once()
                result = out["fullresults"]
                self.assertEqual(out["computation"]["estimation_method"], method)
                self.assertNotIn("ccp", result)
                self.assertNotIn("smm", result)
                self.assertAlmostEqual(out["statistics"]["replacement_cost_"+method]["value"], 2.3)
                np.testing.assert_allclose(result["scenario"]["policy"],
                                           dynamic.replacement(.8, [1.1, 2.8], 3)["policy"])
                self.assertTrue(out["displays"]["parameters"]["rows"])

    def test_ccp_uses_own_parameters_and_rejects_sparse_cells(self):
        with tempfile.TemporaryDirectory() as directory:
            spec = replacement_spec(directory, "ccp")
            with patch.object(dynamic, "fit_replacement", side_effect=AssertionError("unselected NFXP ran")), \
                 patch.object(dynamic, "fit_replacement_mpec", side_effect=AssertionError("unselected MPEC ran")):
                out = dynamic.observed_run(spec, Path(directory))
            fit = out["fullresults"]["ccp"]
            costs = np.array(fit["parameters"])
            np.testing.assert_allclose(out["fullresults"]["baseline"]["policy"],
                                       dynamic.replacement(.8, costs, 3)["policy"])
            self.assertEqual(out["computation"]["estimation_method"], "ccp")
            self.assertTrue(out["displays"]["parameters"]["rows"])
            spec = replacement_spec(directory, "ccp", sparse=True)
            with self.assertRaisesRegex(ValueError, "both observed actions"):
                dynamic.observed_run(spec, Path(directory))

    def test_explicit_replacement_comparison_preserves_old_policy_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            spec = replacement_spec(directory, "nfxp", comparison_methods=["ccp", "smm"], smm={})
            nfxp = {"parameters": [1., 2.], "engine": "nfxp", "negative_log_likelihood": 30.,
                    "original_likelihood_abs_difference": 0.}
            smm = {"parameters": [.75, 1.4], "engine": "smm",
                   "criterion": .01, "expected_moment_jacobian_rank": 2}
            with patch.object(dynamic, "fit_replacement", return_value=nfxp), \
                 patch.object(dynamic, "fit_replacement_smm", return_value=smm):
                out = dynamic.observed_run(spec, Path(directory))
            result = out["fullresults"]
            self.assertEqual(out["computation"]["comparison_methods"], ["ccp", "smm"])
            self.assertTrue({"nfxp", "ccp", "smm", "smm_baseline", "smm_scenario"} <= set(result))
            np.testing.assert_allclose(result["scenario"]["policy"],
                                       dynamic.replacement(.8, [1., 2.5], 3)["policy"])
            np.testing.assert_allclose(result["smm_scenario"]["policy"],
                                       dynamic.replacement(.8, [.75, 1.9], 3)["policy"])
            spec = replacement_spec(directory, "smm", smm={})
            with patch.object(dynamic, "fit_replacement", side_effect=AssertionError("unselected NFXP ran")), \
                 patch.object(dynamic, "ccp_fit", side_effect=AssertionError("unselected CCP ran")), \
                 patch.object(dynamic, "fit_replacement_smm", return_value=smm):
                selected = dynamic.observed_run(spec, Path(directory))
            self.assertEqual(selected["computation"]["estimation_method"], "smm")
            np.testing.assert_allclose(selected["fullresults"]["scenario"]["policy"], result["smm_scenario"]["policy"])

    def test_selector_alias_and_explicit_comparison_precedence(self):
        self.assertEqual(dynamic.selected_estimators({"estimation_component": "ccp"},
                                                       ("ccp", "nfxp"), "nfxp"),
                         ("ccp", ["ccp"]))
        with self.assertRaisesRegex(ValueError, "must agree"):
            dynamic.selected_estimators({"estimation_component": "ccp", "estimation_method": "nfxp"},
                                        ("ccp", "nfxp"), "nfxp")
        self.assertEqual(dynamic.selected_estimators({"estimation_component": "moment_inequalities"},
                                                    ("bbl", "epl"), "epl",
                                                    {"moment_inequalities": "bbl"}),
                         ("bbl", ["bbl"]))
        with tempfile.TemporaryDirectory() as directory:
            spec = replacement_spec(directory, "nfxp", smm={})
            nfxp = {"parameters": [1., 2.], "engine": "nfxp", "negative_log_likelihood": 30.,
                    "original_likelihood_abs_difference": 0.}
            smm = {"parameters": [.75, 1.4], "engine": "smm", "criterion": .01,
                   "expected_moment_jacobian_rank": 2}
            with patch.object(dynamic, "fit_replacement", return_value=nfxp), \
                 patch.object(dynamic, "fit_replacement_smm", return_value=smm) as comparison:
                out = dynamic.observed_run(spec, Path(directory))
                comparison.assert_called_once()
                self.assertEqual(out["computation"]["comparison_methods"], ["smm"])
                spec["options"]["comparison_methods"] = []
                out = dynamic.observed_run(spec, Path(directory))
                self.assertEqual(comparison.call_count, 1)
                self.assertNotIn("smm", out["fullresults"])

    def test_game_selection_and_recomputed_policies(self):
        for method, cost in (("npl", .55), ("epl", .75), ("slc", .95), ("bbl", 1.15)):
            with self.subTest(method=method), tempfile.TemporaryDirectory() as directory:
                spec = entry_spec(directory, method, initial_state_distribution=[0., 0., 0., 1.])
                def sequence(*args):
                    self.assertEqual(args[-1], method)
                    return {"method": method, "entry_cost": cost}
                with patch.object(dynamic, "sequential_estimate", side_effect=(
                        AssertionError("unselected sequential estimator ran") if method == "bbl" else sequence)) as seq, \
                     patch.object(dynamic, "bbl_estimate", **(
                        {"return_value": {"entry_cost": cost, "sample_inequality_set": [1., 1.3],
                                          "parameter_status": "sample_set_midpoint"}}
                        if method == "bbl" else {"side_effect": AssertionError("unselected BBL ran")})) as bbl:
                    out = dynamic.observed_run(spec, Path(directory))
                self.assertEqual(seq.call_count, int(method != "bbl"))
                self.assertEqual(bbl.call_count, int(method == "bbl"))
                self.assertEqual(out["computation"]["estimation_method"], method)
                result = out["fullresults"]
                self.assertEqual(result["counterfactual_parameter"]["status"],
                                 "sample_set_midpoint" if method == "bbl" else "point_estimate")
                self.assertAlmostEqual(result["initial_state_comparison"]["baseline_value"],
                                       np.asarray(result["baseline"]["values"])[:, 3].sum())
                np.testing.assert_allclose(result["baseline"]["policies"],
                                           dynamic.discrete_game(.8, 1.6, .3, cost)["policies"])
                np.testing.assert_allclose(result["scenario"]["policies"],
                                           dynamic.discrete_game(.8, 1.6, .3, cost+.4)["policies"])

    def test_explicit_game_comparison_retains_estimators(self):
        with tempfile.TemporaryDirectory() as directory:
            spec = entry_spec(directory, "epl", comparison_methods=["npl", "slc", "bbl"])
            out = dynamic.observed_run(spec, Path(directory))
        out = out["fullresults"]
        self.assertEqual(set(out["sequential"]), {"npl", "epl", "slc"})
        self.assertIn("bbl", out)
        np.testing.assert_allclose(out["baseline"]["policies"],
                                   dynamic.discrete_game(.8, 1.6, .3, out["sequential"]["epl"]["entry_cost"])["policies"])


@unittest.skipUnless(importlib.util.find_spec("ruspy"), "documented specialist ruspy environment required")
class NativeReplacement(unittest.TestCase):
    def test_native_likelihood_estimators_on_sparse_cell(self):
        with tempfile.TemporaryDirectory() as directory:
            estimates = []
            for method in ("nfxp", "mpec"):
                spec = replacement_spec(directory, method, sparse=True)
                with patch.object(dynamic, "ccp_fit", side_effect=AssertionError("unselected CCP ran")):
                    out = dynamic.observed_run(spec, Path(directory))
                fit = out["fullresults"][method]
                estimates.append(fit["parameters"])
                self.assertLess(fit["original_likelihood_abs_difference"], 1e-7)
                self.assertLess(out["fullresults"]["baseline"]["bellman_residual"], 1e-8)
            np.testing.assert_allclose(estimates[0], estimates[1], atol=2e-4)


@unittest.skipUnless(importlib.util.find_spec("pyblp"), "documented specialist PyBLP environment required")
class NativeDemand(unittest.TestCase):
    def test_share_inversion_repricing_and_money_conversion(self):
        # Exact aggregate shares from fixed individual taste variation and
        # an excluded cost shifter. The integration records are not choices.
        rng = np.random.default_rng(145)
        products, agents, sizes = [], [], {}
        beta = np.array([.3, -1.2, .5])
        nodes, weights = np.array([-1., 1.]), np.array([.4, .6])
        for m in range(12):
            market = str(m)
            sizes[market] = 100 + m
            x = rng.uniform(-1., 1., 3)
            z = rng.uniform(.1, 2., 3)
            prices = 1 + .5*z + .1*x
            delta = beta[0] + beta[1]*prices + beta[2]*x
            utilities = np.exp(delta[:, None] + .25*x[:, None]*nodes)
            shares = (utilities/(1+utilities.sum(axis=0))) @ weights
            for j in range(3):
                products.append({"market_ids": market, "product_ids": str(j), "firm_ids": str(j),
                                 "prices": prices[j], "shares": shares[j], "x": x[j],
                                 "demand_instruments0": z[j]})
            for i, node in enumerate(nodes):
                agents.append({"market_ids": market, "agent_ids": str(i),
                               "weights": weights[i], "nodes0": node})
        baseline = {"products": products, "linear": "1 + prices + x", "nonlinear": "0 + x",
                    "supply": None, "integration": None, "agent_data": agents,
                    "solve": {"sigma": [[.25]], "sigma_bounds": [[[.25]], [[.25]]], "method": "1s"},
                    "counterfactual": {"keep_product_ids": ["0", "1", "2"],
                        "firm_ids": [row["firm_ids"] for row in products],
                        "costs": [.4]*len(products), "utility_shifts": [0.]*len(products)},
                    "optimal_instruments": False, "add_exogenous": True,
                    "market_sizes": sizes, "report_agent_surplus": True}
        zero_share = {**baseline, "products": [{**products[0], "shares": 0.}, *products[1:]]}
        with self.assertRaisesRegex(ValueError, "finite-sample zeros"):
            markets.blp(zero_share)
        out = markets.solve({"model": "blp", "baseline": baseline, "scenario": None,
                             "unit": "currency", "sources": [{"description": "synthetic shares"}]})
        result = out["baseline"]
        np.testing.assert_allclose(np.ravel(result["beta"]), beta, atol=1e-6)
        self.assertLess(result["share_max_abs_error"], 1e-8)
        after = result["counterfactual"]
        self.assertLess(after["profit_gradient_max_abs"], 1e-8)
        self.assertLessEqual(after["profit_hessian_max_eigenvalue"], 1e-8)
        for fit in (result, after):
            for welfare in fit["welfare"]:
                m = str(welfare["market_ids"])
                expected = sum(row["weight"]*row["consumer_surplus"]
                               for row in fit["agent_welfare"] if row["market"] == m)
                self.assertAlmostEqual(welfare["consumer_surplus"], expected, places=8)
            self.assertAlmostEqual(fit["aggregate_welfare"]["social_welfare"],
                sum(sizes[str(w["market_ids"])]*w["social_welfare"] for w in fit["welfare"]))
        self.assertEqual(result["agent_population"]["weights"],
                         [row["weights"] for row in agents])


class FixedQualityAndBoundaries(unittest.TestCase):
    ROWS = np.array([[0, 1, 20, 100], [1, 2, 70, 100], [2, 3, 30, 100]])

    def test_adoption_baseline_reproduces_observed_shares(self):
        out = dynamic.fit_observed_adoption(self.ROWS, np.eye(3), .8, [-.1], [1.], 0.)
        np.testing.assert_allclose(out["baseline"]["shares"], [.2, .7, .3], atol=1e-9)
        self.assertLess(out["baseline_share_max_abs_error"], 1e-9)
        np.testing.assert_allclose(out["scenario"]["shares"], out["baseline"]["shares"], atol=1e-9)
        moved = dynamic.fit_observed_adoption(self.ROWS, np.eye(3), .8, [-.1], [1.], .5)
        self.assertGreater(np.max(np.abs(np.subtract(moved["scenario"]["shares"], moved["baseline"]["shares"]))), 1e-4)

    def test_deterministic_policies_have_finite_values(self):
        zero, _ = dynamic.discrete_policy_value(np.zeros((2, 4)), .9, 1, 1, 1)
        np.testing.assert_allclose(zero, 0.)
        one, _ = dynamic.discrete_policy_value(np.ones((2, 4)), .9, 1, 1, 1)
        self.assertTrue(np.isfinite(one).all())

    def test_complete_market_with_arrow_securities_is_priced(self):
        out = numerics.state_price_bounds([[1, 0], [0, 1]], [.5, .5], [1, 2])
        self.assertEqual(out["price_set"], "singleton")
        self.assertAlmostEqual(out["lower_bound"], 1.5)
        self.assertAlmostEqual(out["upper_bound"], 1.5)
        np.testing.assert_allclose(out["positive_state_prices"], [.5, .5], atol=1e-8)


if __name__ == "__main__":
    unittest.main()
