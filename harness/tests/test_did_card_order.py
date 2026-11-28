"""Source quotations and page locators in the DiD card."""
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


class DidCardSources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.response = section(CARD.read_text(encoding="utf-8"),
                               "## Response to pre-treatment trends")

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


if __name__ == "__main__":
    unittest.main()
