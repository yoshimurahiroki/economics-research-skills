"""Regression checks for the DiD workflow and its generic examples."""
from pathlib import Path
import re
import unittest


CARD = (
    Path(__file__).resolve().parents[2]
    / "skills/econ-design/references/causal-models/did.md"
)


def section(text, heading):
    start = text.index(f"{heading}\n")
    body = text[start + len(heading) + 1:]
    return re.split(r"^## ", body, maxsplit=1, flags=re.MULTILINE)[0]


class DidCardOrder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.card = CARD.read_text(encoding="utf-8")
        cls.sequence = section(cls.card, "## Analysis sequence")
        cls.response = section(cls.card, "## Response to pre-treatment trends")
        cls.staggered = section(cls.card, "## Staggered adoption")
        cls.inference = section(cls.card, "## Inference")
        cls.sensitivity = section(cls.card, "## Sensitivity to parallel trends")

    def assert_order(self, text, *fragments):
        positions = [text.index(fragment) for fragment in fragments]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(len(set(positions)), len(positions))

    def test_six_stages_from_question_to_placed_results_and_inference(self):
        self.assert_order(
            self.sequence,
            "1. Develop the research question, hypotheses and storyline",
            "2. Compare group means, time series and conditional descriptive statistics",
            "3. Reconsider the question, hypotheses and storyline",
            "4. Choose the candidate specifications",
            "5. Run the candidate analyses",
            "6. After placing the main results in the exhibits",
        )
        self.assertIn("retain the results in the work record", self.sequence)
        self.assertIn("the minimum [sensitivity analysis]", self.sequence)

    def test_covariates_before_residual_trend_sensitivity(self):
        # A predetermined policy status or baseline predictor
        # can explain part of a group trend; some adjusted gaps still slope.
        self.assert_order(
            self.response,
            "1. **Conditional parallel trends.**",
            "Fix their values before treatment and the anticipation window",
            "Compare unconditional and conditional pre-treatment group trends",
            "assess overlap",
            "2. **Rambachan–Roth sensitivity analysis.**",
            "When differential pre-treatment trends remain after conditioning",
            "smoothness (SD) and relative magnitudes (RM)",
            "3. **Unit-specific linear trends.**",
            "alongside the SD case M=0",
        )
        self.assertIn("predetermined policy status or baseline characteristic", self.response)
        self.assertIn("When the adjusted group gap continues to slope before treatment", self.response)

    def test_baker_original_sentences_and_page_locators(self):
        self.assertIn(
            "§5.1.2, p. 531](https://doi.org/10.1257/jel.20251650): "
            "“When pre-trends suggest that Assumption PT-ES fails",
            self.response,
        )
        self.assertIn("Section 5.1.4.”", self.response)
        self.assertIn(
            "§5.1.4, p. 533: “Figure 4 shows weighted event study estimates",
            self.response,
        )
        self.assertIn(
            "§5.1.2, p. 530](https://doi.org/10.1257/jel.20251650): "
            "“Rambachan and Roth (2023) develop inference methods",
            self.response,
        )
        self.assertIn(
            "§5.1.2, p. 531](https://doi.org/10.1257/jel.20251650): "
            "“We note, however, that the practice of using unit-specific linear trends "
            "deviates from the standard DiD procedures: It relies on alternative "
            "identification assumptions involving an explicit parametric model "
            "for unit-specific trends.”",
            self.response,
        )

    def test_reference_year_sample_weights_and_types_warning(self):
        # Defining the sample, weights and types using the reference year
        # can mechanically produce a trough at that reference period.
        warning = self.sequence.split("**Reference-period selection warning.**", 1)[1]
        self.assertIn("sample, weights or unit types", warning)
        self.assertIn("V-shaped pattern with a trough at the reference period", warning)
        for fragment in (
            "selecting units by their 2021 outcome",
            "weighting by 2021 outcome-related counts",
            "classifying unit types by 2021 outcomes",
            "earlier information or pre-treatment averages",
        ):
            self.assertIn(fragment, warning)

    def test_inference_and_sensitivity_follow_estimation_cards(self):
        self.assert_order(
            self.card,
            "## Staggered adoption",
            "## Synthetic control",
            "## Inference",
            "## Sensitivity to parallel trends",
            "### `honest_did`",
        )
        self.assertIn('Set `base_period="universal"`', self.staggered)
        self.assertNotIn("pre-treatment test p-value from att_gt", self.staggered)
        self.assertNotIn("For joint inference on the event-study curve", self.staggered)
        self.assertIn("after the selection and placement of the main specifications and exhibits", self.inference)
        self.assertIn("pre-treatment test p-value from att_gt", self.inference)
        self.assertIn("For joint inference on the event-study curve", self.inference)

    def test_honest_did_both_restrictions_use_adopted_event_study(self):
        for fragment in (
            '`HonestDiD::createSensitivityResults` for `restriction="smoothness"`',
            '`HonestDiD::createSensitivityResults_relativeMagnitudes` for `restriction="relative_magnitudes"`',
            "saved event-study coefficients with their full joint covariance",
            '`base_period="universal"`',
            "`Mvec` (SD bounds; via options.args; evaluate M=0 and positive bounds)",
            "`Mbarvec`",
            "At M=0 the gap is linear over time",
            "largest absolute pre-treatment period-to-period change",
            "Present linear trend extrapolation alongside SD M=0",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.sensitivity)


if __name__ == "__main__":
    unittest.main()
