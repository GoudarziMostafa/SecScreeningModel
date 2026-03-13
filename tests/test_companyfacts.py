import json
from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from caterpillar.fundamentals import extract_quarterly_fundamentals


class CompanyFactsExtractionTest(unittest.TestCase):
    def test_derives_quarter_values_from_ytd_and_annual_facts(self) -> None:
        fixture_path = Path(__file__).resolve().parent / "fixtures" / "companyfacts_sample.json"
        payload = json.loads(fixture_path.read_text())

        rows = extract_quarterly_fundamentals(1234567890, payload)
        by_period = {(row["fiscal_year"], row["fiscal_period"]): row for row in rows}

        self.assertEqual(
            set(by_period),
            {
                (2024, "Q1"),
                (2024, "Q2"),
                (2024, "Q3"),
                (2024, "Q4"),
            },
        )

        q2 = by_period[(2024, "Q2")]
        self.assertAlmostEqual(q2["revenue"], 110.0)
        self.assertAlmostEqual(q2["ocf"], 25.0)
        self.assertAlmostEqual(q2["capex"], 6.0)
        self.assertAlmostEqual(q2["eps_basic"], 0.25)

        q4 = by_period[(2024, "Q4")]
        self.assertEqual(q4["period_end_date"], "2024-12-31")
        self.assertEqual(q4["form_type"], "10-K")
        self.assertAlmostEqual(q4["revenue"], 250.0)
        self.assertAlmostEqual(q4["ocf"], 45.0)
        self.assertAlmostEqual(q4["capex"], 12.0)
        self.assertAlmostEqual(q4["eps_basic"], 0.8)
        self.assertAlmostEqual(q4["cash"], 160.0)
        self.assertAlmostEqual(q4["total_debt"], 400.0)
        self.assertAlmostEqual(q4["total_equity"], 300.0)


if __name__ == "__main__":
    unittest.main()
