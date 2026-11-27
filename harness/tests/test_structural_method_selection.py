"""Numerical examples for structural method and identification choices (H6)."""
import math
from pathlib import Path
import unittest

import numpy as np
from scipy.integrate import quad
from scipy.optimize import brentq
from scipy.special import expit, logsumexp
from scipy.stats import beta as beta_distribution, norm
from statsmodels.discrete.conditional_models import ConditionalLogit
from statsmodels.discrete.discrete_model import MNLogit

ROOT = Path(__file__).resolve().parents[2]
DESIGNS = ROOT / "skills/econ-design/references/designs.md"
EXECUTION = ROOT / "skills/econ-data/references/implementation-structural.md"


class ObservationAndIdentification(unittest.TestCase):
    def test_repeated_choices_distinguish_persistent_heterogeneity(self):
        # One-period choices have probability 1/2 under either model.
        # Independent errors yield repeat probability 1/2; a persistent type
        # with conditional choice probability 1/4 or 3/4 yields 5/8.
        probabilities = np.array([0.25, 0.75])
        self.assertEqual(probabilities.mean(), 0.5)
        self.assertEqual(np.mean(probabilities**2 + (1-probabilities)**2), 0.625)

    def test_support_and_observation_map(self):
        # A feasible binary action recorded with symmetric misclassification
        # generates recorded ones even when the underlying model chooses zero.
        p_true = 0
        p_error = 0.1
        self.assertAlmostEqual(p_true*(1-p_error)+(1-p_true)*p_error, 0.1)
        # The map Y=2E+1, E~N(0,1), needs the inverse Jacobian.
        density = lambda y: norm.pdf((y-1)/2)/2
        self.assertAlmostEqual(quad(density, -np.inf, np.inf)[0], 1)
        # Censoring places all of the lower tail at the boundary.
        self.assertAlmostEqual(norm.cdf(0)+quad(norm.pdf, 0, np.inf)[0], 1)
        self.assertAlmostEqual(norm.cdf(0), 0.5)

    def test_included_regressor_plus_noise_is_not_an_exclusion(self):
        x = np.array([-1., -1., 1., 1.] * 2)
        noise = np.array([-1., 1., -1., 1.] * 2)
        u = np.array([-1.] * 4 + [1.] * 4)
        d = x + 2*u
        z = x + noise
        controls = np.column_stack([np.ones(len(x)), x])
        residual = lambda v: v - controls @ np.linalg.lstsq(controls, v, rcond=None)[0]
        self.assertAlmostEqual(residual(z) @ residual(d), 0)
        self.assertEqual(np.linalg.matrix_rank(np.array([[residual(z) @ residual(d)]]), tol=1e-12), 0)

    def test_projection_differs_from_local_response(self):
        x = np.array([0., 1., 2.])
        y = (x-0.5)**2
        slope = np.linalg.lstsq(np.column_stack([np.ones(3), x]), y, rcond=None)[0][1]
        self.assertAlmostEqual(slope, 1)
        self.assertLess(2*(0-0.5), 0)  # derivative at x=0


class DemandAndSupply(unittest.TestCase):
    def test_individual_choice_likelihoods_follow_observation_unit(self):
        # Alternative-varying characteristic: 15 of 20 occasions choose
        # the alternative with characteristic one. Its odds ratio is 3.
        x = np.tile([0., 1.], 20)[:, None]
        choices = np.array([0, 1]*15 + [1, 0]*5)
        groups = np.repeat(np.arange(20), 2)
        fit = ConditionalLogit(choices, x, groups=groups).fit(disp=False)
        self.assertAlmostEqual(fit.params[0], math.log(3), places=3)
        # Chooser attribute x separates the two categorical odds; the
        # multinomial reference alternative is 0.
        group0 = np.array([0]*6+[1]*3+[2])
        group1 = np.array([0]*3+[1]*3+[2]*4)
        chooser_x = np.column_stack([np.ones(20), np.repeat([0., 1.], 10)])
        fit = MNLogit(np.concatenate([group0, group1]), chooser_x).fit(disp=False)
        np.testing.assert_allclose(fit.predict([[1., 0.], [1., 1.]]),
                                   [[.6, .3, .1], [.3, .3, .4]], atol=1e-6)

    def test_adding_close_alternative_changes_aggregate_substitution(self):
        utilities = np.array([0., 1., -1.])  # two inside choices and an outside choice
        choice = lambda u: np.exp(u-logsumexp(u, axis=-1, keepdims=True))
        homogeneous = choice(utilities)
        extended = choice(np.append(utilities, utilities[0]))
        self.assertAlmostEqual(extended[1]/extended[0], homogeneous[1]/homogeneous[0])
        # Two taste types with the same weights, one close to the new item.
        types = np.array([[2., 0., -1.], [-2., 0., -1.]])
        before = choice(types).mean(axis=0)
        after = choice(np.column_stack([types, types[:, 0]])).mean(axis=0)
        self.assertNotAlmostEqual(after[1]/after[0], before[1]/before[0])

    def test_instrument_support_matches_market_comparison(self):
        common_cost = np.array([[1., 1.], [2., 2.]])
        own_price = common_cost + np.array([[1., -1.], [2., -2.]])
        within = lambda a: a-a.mean(axis=1, keepdims=True)
        self.assertTrue(np.all(within(own_price) != 0))
        self.assertTrue(np.all(within(common_cost) == 0))
        # Other markets' prices are valid under orthogonal demand errors;
        # sharing a demand shock creates an invalid moment.
        shock = np.array([-1., 1., -1., 1.])
        cost = np.array([-1., -1., 1., 1.])
        self.assertEqual(cost @ shock, 0)
        self.assertGreater((cost+shock) @ shock, 0)

    def test_zero_share_and_characteristic_support(self):
        # A zero count in three draws does not imply zero underlying share.
        p = 0.2
        self.assertAlmostEqual((1-p)**3, 0.512)
        self.assertEqual((1-0)**3, 1)
        # Two functions identical on observed attributes 0,1 diverge at 2.
        outcome = lambda x: x
        rival = lambda x: x+x*(x-1)
        self.assertEqual([outcome(x) for x in (0, 1)], [rival(x) for x in (0, 1)])
        self.assertNotEqual(outcome(2), rival(2))

    def test_cost_slope_and_conduct_require_independent_variation(self):
        # P=a-bQ and P=c+(m+b*theta)Q.
        parameters = [(1, 0.5), (2, 0)]
        b = 2
        self.assertEqual([m+b*theta for m, theta in parameters], [2, 2])
        slopes = [m+4*theta for m, theta in parameters]
        self.assertEqual(slopes, [3, 2])
        # A fixed total of 4 allocated across different shares has
        # different cost under sum_i q_i^2.
        self.assertEqual(sum(q*q for q in [2, 2]), 8)
        self.assertEqual(sum(q*q for q in [4, 0]), 16)

    def test_dynamic_pricing_includes_continuation(self):
        # At the static optimum p=2 for (p-1)(3-p), a marginal
        # price increase also lowers the continuation value by one.
        p = 2
        derivative = 4-2*p
        beta = 0.9
        self.assertEqual(derivative, 0)
        self.assertAlmostEqual(derivative-beta, -0.9)


class ProductionTechnology(unittest.TestCase):
    def test_endogenous_inputs_iv_and_first_stage_rank(self):
        z = np.array([-1., -1., 1., 1.])
        productivity = np.array([-1., 1., -1., 1.])
        x = z+productivity
        y = 2*x+productivity
        self.assertAlmostEqual(x@y/(x@x), 2.5)
        self.assertAlmostEqual(z@y/(z@x), 2)
        # A proxy and labor fixed by the same state cannot be separated.
        proxy = 2*productivity
        labor = 3*productivity
        self.assertEqual(np.linalg.matrix_rank(np.column_stack([proxy, labor])), 1)

    def test_proxy_inversion_and_survival(self):
        w = np.array([-1., 0., 1.])
        self.assertTrue(np.all(np.diff(np.exp(w)) > 0))
        investment = np.maximum(w, 0)
        self.assertEqual(len(np.unique(investment)), 2)
        self.assertEqual(w[0]**2, w[-1]**2)  # nonmonotone proxy
        states = [(1., 0.), (0., 1.)]
        self.assertEqual(sum(states[0]), sum(states[1]))
        self.assertNotEqual(states[0][0], states[1][0])  # same proxy, different productivity
        # Selection on current productivity alters its conditional mean.
        innovation = np.array([-1., 1., -1., 1.])
        survives = innovation > 0
        self.assertEqual(innovation.mean(), 0)
        self.assertEqual(innovation[survives].mean(), 1)
        # A predetermined input is orthogonal to the next innovation.
        predetermined = np.array([-1., -1., 1., 1.])
        self.assertEqual(predetermined @ innovation, 0)
        self.assertNotEqual(innovation @ innovation, 0)
        # Example first-stage composite phi includes an unknown coefficient.
        # The state evolves with zero predictable mean in this example, so
        # E[z*(phi-beta*x)] = 0 identifies beta using predetermined x.
        phi = 2*predetermined+innovation
        beta_hat = (predetermined @ phi)/(predetermined @ predetermined)
        self.assertEqual(beta_hat, 2)
        self.assertEqual(predetermined @ (phi-beta_hat*predetermined), 0)


class DynamicChoiceAndGames(unittest.TestCase):
    def test_ccp_does_not_generally_identify_discount(self):
        # Reference action has zero flow payoff at each state.
        # Choose continuation-consistent flow payoffs at each discount.
        p = np.array([0.2, 0.8])
        p0 = np.eye(2)
        p1 = np.array([[0., 1.], [0., 1.]])
        utilities = []
        for beta in (0.2, 0.9):
            v = np.linalg.solve(np.eye(2)-beta*p0, -np.log1p(-p))
            flow = np.log(p/(1-p))-beta*(p1-p0)@v
            q0 = beta*p0@v
            q1 = flow+beta*p1@v
            np.testing.assert_allclose(expit(q1-q0), p)
            np.testing.assert_allclose(logsumexp([q0, q1], axis=0), v)
            utilities.append(flow)
        self.assertFalse(np.allclose(*utilities))

    def test_state_support_and_latent_type(self):
        counts = np.array([[3, 7], [10, 0]])
        self.assertTrue(np.all(counts[0] > 0))
        self.assertFalse(np.all(counts[1] > 0))
        self.assertTrue(np.isfinite(math.log(counts[0, 0]/counts[0].sum())))
        self.assertEqual(counts[1, 1]/counts[1].sum(), 0)
        # Exchanging latent mixture labels preserves likelihood.
        weights = np.array([0.4, 0.6])
        type_probabilities = np.array([0.1, 0.7])
        likelihood = type_probabilities**2*(1-type_probabilities)
        self.assertAlmostEqual(weights @ likelihood, weights[::-1] @ likelihood[::-1])

    def test_latent_state_can_destroy_observed_markov_property(self):
        # A two-type hidden Markov process with transition persistence .9
        # and noisy observations has different filtered predictions after
        # histories sharing the latest observation.
        transition = np.array([[0.9, 0.1], [0.1, 0.9]])
        emission = np.array([0.2, 0.8])

        def forecast(history):
            state = np.array([0.5, 0.5])
            for choice in history:
                state *= emission if choice else 1-emission
                state /= state.sum()
                state = state @ transition
            return state @ emission

        self.assertGreater(forecast((1, 1)), forecast((0, 1)))
        # A single-adoption model's new cohort starts with no holders;
        # an existing cohort has a distinct initial state distribution.
        self.assertNotEqual(np.array([1., 0.]) @ emission, np.array([0., 1.]) @ emission)

    def test_game_information_and_equilibrium_aggregation(self):
        # The identity of the entrant is ambiguous, but its count is not.
        self.assertEqual({sum(actions) for actions in [(1, 0), (0, 1)]}, {1})
        self.assertEqual({sum(actions) for actions in [(0, 0), (1, 1)]}, {0, 2})
        # With a shared binary shock, marginal independence is false.
        p = 0.5
        self.assertNotEqual(p, p*p)
        # Two distinct equilibria: the pooled CCP may be the CCP of neither.
        self.assertNotIn((0.1+0.9)/2, [0.1, 0.9])
        # p=1/2 is a fixed point of expit(8*(p-1/2)); local derivative=2.
        self.assertEqual(expit(8*(0.5-0.5)), 0.5)
        self.assertGreater(8*0.5*(1-0.5), 1)

    def test_deviations_and_initial_distributions(self):
        # Only information-measurable nonnegative weights preserve the
        # conditional optimality inequality.
        payoff_diff = np.array([1., 2.])
        self.assertGreaterEqual(np.array([0., 1.]) @ payoff_diff, 0)
        self.assertLess(np.array([-2., 0.]) @ payoff_diff, 0)
        # Checking deviations at 0 and 1 misses a profitable deviation at .5.
        gain = lambda deviation: deviation*(1-deviation)
        self.assertEqual(max(gain(0), gain(1)), 0)
        self.assertGreater(gain(0.5), 0)
        delta_v = np.array([1., -1.])
        self.assertEqual(np.array([1., 0.]) @ delta_v, 1)
        self.assertEqual(np.array([0., 1.]) @ delta_v, -1)


class SearchAuctionsAndSimulation(unittest.TestCase):
    def test_search_cost_and_history(self):
        # For independent uniform prices, searching once for a cheaper
        # quote at price p yields expected savings p^2/2. Two different cost
        # distributions above .5 both induce immediate stopping.
        current_price = 0.8
        savings = quad(lambda x: current_price-x, 0, current_price)[0]
        self.assertAlmostEqual(savings, 0.32)
        self.assertTrue(all(c > 0.5 for c in (0.6, 0.9, 1.2, 2)))
        # Uniform prices on [1,2] also arise from distinct supply behavior:
        # competition with market cost p or monopoly with linear demand
        # 2-price and market cost 2*p-2. High search costs induce immediate
        # stopping under both. A marginal price distribution alone cannot
        # distinguish search costs in those two environments.
        prices = np.array([1.2, 1.5, 1.8])
        competitive_costs = prices
        monopoly_costs = 2*prices-2
        np.testing.assert_allclose((2+monopoly_costs)/2, competitive_costs)
        # With a .5 threshold, an independent uniform quote history
        # with two failed draws and then success has probability .125.
        self.assertEqual((1-0.5)**2*0.5, 0.125)
        # A simultaneous sample of two is chosen before either quote.
        expected_minimum_two = quad(lambda p: (1-p)**2, 0, 1)[0]
        self.assertAlmostEqual(expected_minimum_two, 1/3)
        self.assertGreater(0.5-expected_minimum_two, 0.1)

    def test_order_statistics_and_first_price_inverse(self):
        n = 4
        upper = 6
        bid_upper = (n-1)/n*upper
        bid = 2
        G, g = bid/bid_upper, 1/bid_upper
        self.assertAlmostEqual(bid+G/((n-1)*g), n*bid/(n-1))
        self.assertAlmostEqual((G**n)**(1/n), G)
        second_highest = lambda G: G**n+n*(1-G)*G**(n-1)
        q = 0.4
        self.assertAlmostEqual(brentq(lambda G: second_highest(G)-second_highest(q), 0, 1), q)
        # With value support [0,U], reserve at U/2 produces no sale
        # with probability (1/2)^n.
        self.assertEqual((0.5)**n, 1/16)
        # Procurement uses the survivor rather than the CDF and subtracts.
        self.assertLess(bid-(1-G)/((n-1)*g), bid)

    def test_fixed_participant_count_can_hide_information_structure(self):
        # In a two-bidder second-price auction, private values x_i justify
        # bidding x_i. With common value (x_i+x_j)/2, winning by bidding
        # x_i is also optimal: a rival asking x_j changes winning surplus
        # to (x_i-x_j)/2. This holds with correlated signals as well.
        signals = np.array([[0.2, 0.4], [0.6, 0.3], [0.9, 0.7]])
        private_surplus = signals[:, 0]-signals[:, 1]
        common_surplus = signals.mean(axis=1)-signals[:, 1]
        np.testing.assert_array_equal(np.sign(private_surplus), np.sign(common_surplus))
        np.testing.assert_allclose(common_surplus, private_surplus/2)
        # The same bids, allocation and payment thus reveal different values.
        self.assertNotEqual(signals[0, 1], signals[0].mean())

    def test_jump_bids_and_endogenous_participation(self):
        # Given voluntary bids and no foregone profitable raise at the end,
        # a loser's last bid is a lower bound and the winning bid plus the
        # minimum increment an upper bound on that loser's value.
        last_bid, winning_bid, increment = 4, 7, 1
        admissible_values = [5, 6, 7, 8]
        self.assertTrue(all(last_bid <= value <= winning_bid+increment
                            for value in admissible_values))
        self.assertGreater(winning_bid+increment-last_bid, increment)
        # Uniform values on [0,1] participate only above .5; conditional
        # entrant CDF at .75 differs from the potential-participant CDF.
        self.assertEqual((.75-.5)/(.5), .5)
        self.assertNotEqual((.75-.5)/(.5), .75)

    def test_auction_continuation_and_quantities(self):
        # Winning a unit raises continuation value relative to losing it.
        value = 5
        higher_continuation = 2
        beta = 0.9
        willingness = value+beta*higher_continuation
        self.assertAlmostEqual(willingness, 6.8)
        # Residual quantity available at a given rival bid depends on its
        # requested quantity, even with identical rival prices.
        capacity = 10
        self.assertEqual(capacity-3, 7)
        self.assertEqual(capacity-6, 4)

    def test_nonlinear_simulation_bias_and_importance_weights(self):
        # An unbiased probability simulator with these two possible values
        # has a downward biased log; doubling draws mitigates the bias.
        draws = [0.25, 0.75]
        one_log = np.mean(np.log(draws))
        two_log = np.mean([math.log((a+b)/2) for a in draws for b in draws])
        self.assertLess(one_log, two_log)
        self.assertLess(two_log, math.log(np.mean(draws)))
        # Proposal q(x)=2x, target f(x)=1 on (0,1), integrand x^2.
        # f/q times x^2 has expectation 1/3.
        sample = np.sqrt(np.random.default_rng(920).uniform(size=20_000))
        estimate = np.mean(sample**2/(2*sample))
        self.assertAlmostEqual(estimate, 1/3, delta=0.004)
        np.testing.assert_array_equal(sample, np.sqrt(np.random.default_rng(920).uniform(size=20_000)))

    def test_known_posterior_and_particle_weights(self):
        # Beta(2,2) prior plus 3 successes and one failure yields Beta(5,3).
        draws = beta_distribution.rvs(5, 3, size=20_000, random_state=np.random.default_rng(61))
        self.assertAlmostEqual(draws.mean(), 5/8, places=2)
        self.assertAlmostEqual(draws.var(), 5*3/(8**2*9), places=3)
        # Independent direct posterior draws: split-sample means provide
        # an integration-precision check (MCMC diagnostics need another test).
        self.assertAlmostEqual(draws[:10000].mean(), draws[10000:].mean(), delta=.01)
        weights = np.array([0.1, 0.2, 0.7])
        self.assertAlmostEqual(weights.sum(), 1)
        self.assertLess(1/(weights @ weights), len(weights))


class InferenceAndStageContract(unittest.TestCase):
    def test_first_stage_uncertainty_and_rank(self):
        # Two independent mean estimators, product by independent samples.
        # Holding the first-stage mean fixed omits its sampling variance.
        first = np.array([1., 3.])
        second = np.array([2., 4.])
        full = np.array([a*b for a in first for b in second])
        second_only = first.mean()*second
        self.assertGreater(full.var(), second_only.var())
        # Moment covariance of rank 2 despite three listed moments.
        covariance = np.array([[1., 1., 0.], [1., 1., 0.], [0., 0., 1.]])
        moment = np.array([1., 1., 2.])
        rank = np.linalg.matrix_rank(covariance)
        self.assertEqual(rank-1, 1)
        n = 10
        self.assertAlmostEqual(n*moment @ np.linalg.pinv(covariance) @ moment, 50)

    def test_pointwise_coverage_does_not_establish_simultaneous_coverage(self):
        self.assertAlmostEqual(0.95**2, 0.9025)
        self.assertLess(0.95**2, 0.95)
        # A one-sided normal inequality at its binding null has mass at
        # zero for the truncated score; equality-GMM does not.
        scores = np.array([-1., 1.])
        self.assertEqual((np.maximum(scores, 0)**2 == 0).mean(), 0.5)
        self.assertEqual((scores**2 == 0).mean(), 0)

    def test_guidance_keeps_method_choice_and_inference_separate(self):
        text = DESIGNS.read_text()
        structural = text.split("## Structural estimation and counterfactuals", 1)[1].split("## Random assignment", 1)[0]
        self.assertIn("A4 adopt structural estimation", structural)
        inference = text.split("## Inference and interpretation", 1)[1].split("## Specify what the model predicts", 1)[0]
        self.assertIn("A6 for structural estimation", inference)
        self.assertIn("Include explicitly requested analyses", inference)
        execution = EXECUTION.read_text()
        self.assertIn("A4 chooses the share-matching algorithm", execution)
        self.assertIn("At A5 use the installed PyBLP share-inversion path", execution)
        self.assertIn("At A6 account separately", execution)


if __name__ == "__main__":
    unittest.main()
