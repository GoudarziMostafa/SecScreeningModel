from datetime import date
from pathlib import Path
import sys
import unittest

import pandas as pd


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from caterpillar.signals import (
    build_quality_signal_records,
    build_risk_flag_records,
    build_signal_records,
    compute_metrics_frame,
)


class SignalGenerationTest(unittest.TestCase):
    def test_flags_ranked_turnaround_candidate(self) -> None:
        fundamentals = pd.DataFrame(
            [
                {
                    "cik": 1,
                    "ticker": "TURN",
                    "fiscal_year": 2024,
                    "fiscal_period": "Q1",
                    "period_end_date": "2024-03-31",
                    "revenue": 100_000_000,
                    "eps_basic": 0.50,
                    "net_income": 50_000_000,
                    "ocf": 18_000_000,
                    "capex": 4_000_000,
                    "cash": 20_000_000,
                    "total_debt": 100_000_000,
                    "total_equity": 120_000_000,
                    "gross_profit": 40_000_000,
                },
                {
                    "cik": 1,
                    "ticker": "TURN",
                    "fiscal_year": 2024,
                    "fiscal_period": "Q2",
                    "period_end_date": "2024-06-30",
                    "revenue": 110_000_000,
                    "eps_basic": 0.55,
                    "net_income": 55_000_000,
                    "ocf": 20_000_000,
                    "capex": 4_000_000,
                    "cash": 22_000_000,
                    "total_debt": 101_000_000,
                    "total_equity": 122_000_000,
                    "gross_profit": 44_000_000,
                },
                {
                    "cik": 1,
                    "ticker": "TURN",
                    "fiscal_year": 2024,
                    "fiscal_period": "Q3",
                    "period_end_date": "2024-09-30",
                    "revenue": 120_000_000,
                    "eps_basic": 0.60,
                    "net_income": 60_000_000,
                    "ocf": 22_000_000,
                    "capex": 4_000_000,
                    "cash": 24_000_000,
                    "total_debt": 102_000_000,
                    "total_equity": 124_000_000,
                    "gross_profit": 48_000_000,
                },
                {
                    "cik": 1,
                    "ticker": "TURN",
                    "fiscal_year": 2024,
                    "fiscal_period": "Q4",
                    "period_end_date": "2024-12-31",
                    "revenue": 130_000_000,
                    "eps_basic": 0.70,
                    "net_income": 65_000_000,
                    "ocf": 24_000_000,
                    "capex": 5_000_000,
                    "cash": 25_000_000,
                    "total_debt": 103_000_000,
                    "total_equity": 126_000_000,
                    "gross_profit": 52_000_000,
                },
                {
                    "cik": 1,
                    "ticker": "TURN",
                    "fiscal_year": 2025,
                    "fiscal_period": "Q1",
                    "period_end_date": "2025-03-31",
                    "revenue": 90_000_000,
                    "eps_basic": 0.30,
                    "net_income": 15_000_000,
                    "ocf": 17_000_000,
                    "capex": 4_000_000,
                    "cash": 23_000_000,
                    "total_debt": 103_000_000,
                    "total_equity": 127_000_000,
                    "gross_profit": 35_000_000,
                },
                {
                    "cik": 1,
                    "ticker": "TURN",
                    "fiscal_year": 2025,
                    "fiscal_period": "Q2",
                    "period_end_date": "2025-06-30",
                    "revenue": 95_000_000,
                    "eps_basic": 0.32,
                    "net_income": 16_000_000,
                    "ocf": 18_000_000,
                    "capex": 4_000_000,
                    "cash": 24_000_000,
                    "total_debt": 104_000_000,
                    "total_equity": 128_000_000,
                    "gross_profit": 38_000_000,
                },
                {
                    "cik": 1,
                    "ticker": "TURN",
                    "fiscal_year": 2025,
                    "fiscal_period": "Q3",
                    "period_end_date": "2025-09-30",
                    "revenue": 100_000_000,
                    "eps_basic": 0.35,
                    "net_income": 17_000_000,
                    "ocf": 19_000_000,
                    "capex": 4_000_000,
                    "cash": 26_000_000,
                    "total_debt": 105_000_000,
                    "total_equity": 129_000_000,
                    "gross_profit": 42_000_000,
                },
                {
                    "cik": 1,
                    "ticker": "TURN",
                    "fiscal_year": 2025,
                    "fiscal_period": "Q4",
                    "period_end_date": "2025-12-31",
                    "revenue": 190_000_000,
                    "eps_basic": 0.95,
                    "net_income": 35_000_000,
                    "ocf": 30_000_000,
                    "capex": 5_000_000,
                    "cash": 35_000_000,
                    "total_debt": 106_000_000,
                    "total_equity": 130_000_000,
                    "gross_profit": 80_000_000,
                },
            ]
        )

        metrics = compute_metrics_frame(fundamentals)
        signals = build_signal_records(metrics, signal_date=date(2026, 3, 10))

        self.assertEqual(len(signals), 1)
        signal = signals[0]
        self.assertEqual(signal["ticker"], "TURN")
        self.assertEqual(signal["signal_date"], "2026-03-10")
        self.assertEqual(signal["period_end_date"], "2025-12-31")
        self.assertEqual(signal["quarters_in_decline"], 3)
        self.assertEqual(signal["quality_ok"], 1)
        self.assertEqual(signal["signal_rank"], 1)
        self.assertGreater(signal["turnaround_strength"], 0.15)
        self.assertGreater(signal["signal_score"], 0.0)

    def test_small_prior_year_bases_are_ignored(self) -> None:
        fundamentals = pd.DataFrame(
            [
                {"cik": 2, "ticker": "NOISY", "fiscal_year": 2024, "fiscal_period": "Q1", "period_end_date": "2024-03-31", "revenue": 5_000_000, "eps_basic": 0.05, "net_income": 1_000_000, "ocf": 1_000_000, "capex": 100_000, "cash": 2_000_000, "total_debt": 1_000_000, "total_equity": 5_000_000, "gross_profit": 2_000_000},
                {"cik": 2, "ticker": "NOISY", "fiscal_year": 2024, "fiscal_period": "Q2", "period_end_date": "2024-06-30", "revenue": 5_500_000, "eps_basic": 0.06, "net_income": 1_100_000, "ocf": 1_100_000, "capex": 100_000, "cash": 2_000_000, "total_debt": 1_000_000, "total_equity": 5_000_000, "gross_profit": 2_200_000},
                {"cik": 2, "ticker": "NOISY", "fiscal_year": 2024, "fiscal_period": "Q3", "period_end_date": "2024-09-30", "revenue": 6_000_000, "eps_basic": 0.07, "net_income": 1_200_000, "ocf": 1_200_000, "capex": 100_000, "cash": 2_000_000, "total_debt": 1_000_000, "total_equity": 5_000_000, "gross_profit": 2_400_000},
                {"cik": 2, "ticker": "NOISY", "fiscal_year": 2024, "fiscal_period": "Q4", "period_end_date": "2024-12-31", "revenue": 6_500_000, "eps_basic": 0.08, "net_income": 1_300_000, "ocf": 1_300_000, "capex": 100_000, "cash": 2_000_000, "total_debt": 1_000_000, "total_equity": 5_000_000, "gross_profit": 2_600_000},
                {"cik": 2, "ticker": "NOISY", "fiscal_year": 2025, "fiscal_period": "Q1", "period_end_date": "2025-03-31", "revenue": 25_000_000, "eps_basic": 0.50, "net_income": 3_000_000, "ocf": 3_000_000, "capex": 100_000, "cash": 2_500_000, "total_debt": 1_000_000, "total_equity": 5_500_000, "gross_profit": 10_000_000},
            ]
        )

        metrics = compute_metrics_frame(fundamentals)
        latest = metrics.sort_values("period_end_date").iloc[-1]
        self.assertTrue(pd.isna(latest["rev_yoy_raw"]))
        self.assertTrue(pd.isna(latest["eps_yoy_raw"]))

    def test_flags_quality_compounder_candidate(self) -> None:
        fundamentals = pd.DataFrame(
            [
                {"cik": 3, "ticker": "QUAL", "fiscal_year": 2024, "fiscal_period": "Q1", "period_end_date": "2024-03-31", "revenue": 110_000_000, "eps_basic": 0.40, "net_income": 11_000_000, "ocf": 12_000_000, "capex": 2_000_000, "cash": 35_000_000, "total_debt": 45_000_000, "total_equity": 120_000_000, "gross_profit": 49_500_000, "accounts_receivable": 20_000_000, "inventory": 14_000_000, "diluted_shares": 100_000_000},
                {"cik": 3, "ticker": "QUAL", "fiscal_year": 2024, "fiscal_period": "Q2", "period_end_date": "2024-06-30", "revenue": 115_000_000, "eps_basic": 0.42, "net_income": 11_500_000, "ocf": 12_500_000, "capex": 2_000_000, "cash": 36_000_000, "total_debt": 44_000_000, "total_equity": 122_000_000, "gross_profit": 52_000_000, "accounts_receivable": 20_500_000, "inventory": 14_200_000, "diluted_shares": 100_200_000},
                {"cik": 3, "ticker": "QUAL", "fiscal_year": 2024, "fiscal_period": "Q3", "period_end_date": "2024-09-30", "revenue": 120_000_000, "eps_basic": 0.44, "net_income": 12_000_000, "ocf": 13_000_000, "capex": 2_000_000, "cash": 37_000_000, "total_debt": 43_000_000, "total_equity": 124_000_000, "gross_profit": 54_600_000, "accounts_receivable": 21_000_000, "inventory": 14_500_000, "diluted_shares": 100_300_000},
                {"cik": 3, "ticker": "QUAL", "fiscal_year": 2024, "fiscal_period": "Q4", "period_end_date": "2024-12-31", "revenue": 125_000_000, "eps_basic": 0.46, "net_income": 12_500_000, "ocf": 13_500_000, "capex": 2_000_000, "cash": 38_000_000, "total_debt": 42_000_000, "total_equity": 126_000_000, "gross_profit": 57_500_000, "accounts_receivable": 21_500_000, "inventory": 14_700_000, "diluted_shares": 100_400_000},
                {"cik": 3, "ticker": "QUAL", "fiscal_year": 2025, "fiscal_period": "Q1", "period_end_date": "2025-03-31", "revenue": 130_000_000, "eps_basic": 0.50, "net_income": 13_500_000, "ocf": 14_000_000, "capex": 2_200_000, "cash": 40_000_000, "total_debt": 40_000_000, "total_equity": 130_000_000, "gross_profit": 61_100_000, "accounts_receivable": 22_000_000, "inventory": 15_000_000, "diluted_shares": 101_000_000},
                {"cik": 3, "ticker": "QUAL", "fiscal_year": 2025, "fiscal_period": "Q2", "period_end_date": "2025-06-30", "revenue": 136_000_000, "eps_basic": 0.53, "net_income": 14_000_000, "ocf": 14_700_000, "capex": 2_200_000, "cash": 42_000_000, "total_debt": 38_000_000, "total_equity": 133_000_000, "gross_profit": 64_600_000, "accounts_receivable": 22_600_000, "inventory": 15_300_000, "diluted_shares": 101_200_000},
                {"cik": 3, "ticker": "QUAL", "fiscal_year": 2025, "fiscal_period": "Q3", "period_end_date": "2025-09-30", "revenue": 142_000_000, "eps_basic": 0.56, "net_income": 14_600_000, "ocf": 15_500_000, "capex": 2_300_000, "cash": 44_000_000, "total_debt": 36_000_000, "total_equity": 136_000_000, "gross_profit": 67_500_000, "accounts_receivable": 23_100_000, "inventory": 15_600_000, "diluted_shares": 101_400_000},
                {"cik": 3, "ticker": "QUAL", "fiscal_year": 2025, "fiscal_period": "Q4", "period_end_date": "2025-12-31", "revenue": 150_000_000, "eps_basic": 0.60, "net_income": 15_500_000, "ocf": 16_800_000, "capex": 2_500_000, "cash": 46_000_000, "total_debt": 34_000_000, "total_equity": 140_000_000, "gross_profit": 72_000_000, "accounts_receivable": 23_900_000, "inventory": 16_000_000, "diluted_shares": 101_500_000},
            ]
        )

        metrics = compute_metrics_frame(fundamentals)
        signals = build_quality_signal_records(metrics, signal_date=date(2026, 3, 10))

        self.assertEqual(len(signals), 1)
        signal = signals[0]
        self.assertEqual(signal["ticker"], "QUAL")
        self.assertEqual(signal["signal_date"], "2026-03-10")
        self.assertEqual(signal["period_end_date"], "2025-12-31")
        self.assertEqual(signal["signal_rank"], 1)
        self.assertGreater(signal["revenue_ttm_growth"], 0.08)
        self.assertGreater(signal["signal_score"], 0.0)

    def test_flags_risky_candidate(self) -> None:
        fundamentals = pd.DataFrame(
            [
                {"cik": 4, "ticker": "RISK", "fiscal_year": 2024, "fiscal_period": "Q1", "period_end_date": "2024-03-31", "revenue": 120_000_000, "eps_basic": 0.40, "net_income": 12_000_000, "ocf": 11_000_000, "capex": 2_000_000, "cash": 18_000_000, "total_debt": 80_000_000, "total_equity": 45_000_000, "gross_profit": 54_000_000, "accounts_receivable": 24_000_000, "inventory": 16_000_000, "diluted_shares": 100_000_000},
                {"cik": 4, "ticker": "RISK", "fiscal_year": 2024, "fiscal_period": "Q2", "period_end_date": "2024-06-30", "revenue": 122_000_000, "eps_basic": 0.42, "net_income": 12_500_000, "ocf": 11_500_000, "capex": 2_000_000, "cash": 17_000_000, "total_debt": 82_000_000, "total_equity": 44_000_000, "gross_profit": 54_900_000, "accounts_receivable": 24_500_000, "inventory": 16_200_000, "diluted_shares": 100_500_000},
                {"cik": 4, "ticker": "RISK", "fiscal_year": 2024, "fiscal_period": "Q3", "period_end_date": "2024-09-30", "revenue": 124_000_000, "eps_basic": 0.43, "net_income": 12_700_000, "ocf": 11_600_000, "capex": 2_000_000, "cash": 16_500_000, "total_debt": 83_000_000, "total_equity": 43_000_000, "gross_profit": 55_800_000, "accounts_receivable": 25_000_000, "inventory": 16_400_000, "diluted_shares": 101_000_000},
                {"cik": 4, "ticker": "RISK", "fiscal_year": 2024, "fiscal_period": "Q4", "period_end_date": "2024-12-31", "revenue": 126_000_000, "eps_basic": 0.44, "net_income": 13_000_000, "ocf": 11_800_000, "capex": 2_000_000, "cash": 16_000_000, "total_debt": 84_000_000, "total_equity": 42_000_000, "gross_profit": 56_700_000, "accounts_receivable": 25_500_000, "inventory": 16_600_000, "diluted_shares": 101_500_000},
                {"cik": 4, "ticker": "RISK", "fiscal_year": 2025, "fiscal_period": "Q1", "period_end_date": "2025-03-31", "revenue": 135_000_000, "eps_basic": 0.45, "net_income": 14_000_000, "ocf": -6_000_000, "capex": 3_000_000, "cash": 12_000_000, "total_debt": 96_000_000, "total_equity": 40_000_000, "gross_profit": 53_000_000, "accounts_receivable": 34_000_000, "inventory": 23_000_000, "diluted_shares": 108_000_000},
            ]
        )

        metrics = compute_metrics_frame(fundamentals)
        flags = build_risk_flag_records(metrics, signal_date=date(2025, 5, 20))

        self.assertEqual(len(flags), 1)
        flag = flags[0]
        self.assertEqual(flag["ticker"], "RISK")
        self.assertEqual(flag["signal_date"], "2025-05-20")
        self.assertEqual(flag["period_end_date"], "2025-03-31")
        self.assertGreaterEqual(flag["flag_count"], 5)
        self.assertGreater(flag["risk_score"], 0.0)
        details = flag["details_json"]
        self.assertIn("weak_cash_conversion", details)
        self.assertIn("leverage_stress", details)
        self.assertIn("dilution_spike", details)

    def test_quality_screen_ignores_unreliable_dilution_outliers(self) -> None:
        fundamentals = pd.DataFrame(
            [
                {"cik": 6, "ticker": "ODIL", "fiscal_year": 2024, "fiscal_period": "Q1", "period_end_date": "2024-03-31", "filed_date": "2024-05-01", "revenue": 120_000_000, "eps_basic": 0.40, "net_income": 12_000_000, "ocf": 13_000_000, "capex": 2_000_000, "cash": 35_000_000, "total_debt": 55_000_000, "total_equity": 140_000_000, "gross_profit": 54_000_000, "accounts_receivable": 21_000_000, "inventory": 14_000_000, "diluted_shares": 100_000_000},
                {"cik": 6, "ticker": "ODIL", "fiscal_year": 2024, "fiscal_period": "Q2", "period_end_date": "2024-06-30", "filed_date": "2024-08-01", "revenue": 125_000_000, "eps_basic": 0.42, "net_income": 12_500_000, "ocf": 13_500_000, "capex": 2_000_000, "cash": 36_000_000, "total_debt": 54_000_000, "total_equity": 142_000_000, "gross_profit": 56_500_000, "accounts_receivable": 21_300_000, "inventory": 14_200_000, "diluted_shares": 100_200_000},
                {"cik": 6, "ticker": "ODIL", "fiscal_year": 2024, "fiscal_period": "Q3", "period_end_date": "2024-09-30", "filed_date": "2024-11-01", "revenue": 130_000_000, "eps_basic": 0.45, "net_income": 13_000_000, "ocf": 14_000_000, "capex": 2_000_000, "cash": 37_000_000, "total_debt": 53_000_000, "total_equity": 144_000_000, "gross_profit": 58_500_000, "accounts_receivable": 21_700_000, "inventory": 14_400_000, "diluted_shares": 100_400_000},
                {"cik": 6, "ticker": "ODIL", "fiscal_year": 2024, "fiscal_period": "Q4", "period_end_date": "2024-12-31", "filed_date": "2025-02-15", "revenue": 135_000_000, "eps_basic": 0.48, "net_income": 13_500_000, "ocf": 14_500_000, "capex": 2_000_000, "cash": 38_000_000, "total_debt": 52_000_000, "total_equity": 146_000_000, "gross_profit": 61_000_000, "accounts_receivable": 22_000_000, "inventory": 14_600_000, "diluted_shares": 100_500_000},
                {"cik": 6, "ticker": "ODIL", "fiscal_year": 2025, "fiscal_period": "Q1", "period_end_date": "2025-03-31", "filed_date": "2025-05-01", "revenue": 142_000_000, "eps_basic": 0.52, "net_income": 14_500_000, "ocf": 15_000_000, "capex": 2_200_000, "cash": 40_000_000, "total_debt": 50_000_000, "total_equity": 150_000_000, "gross_profit": 65_000_000, "accounts_receivable": 22_400_000, "inventory": 14_900_000, "diluted_shares": 101_000_000},
                {"cik": 6, "ticker": "ODIL", "fiscal_year": 2025, "fiscal_period": "Q2", "period_end_date": "2025-06-30", "filed_date": "2025-08-01", "revenue": 148_000_000, "eps_basic": 0.55, "net_income": 15_000_000, "ocf": 15_600_000, "capex": 2_200_000, "cash": 41_000_000, "total_debt": 48_000_000, "total_equity": 153_000_000, "gross_profit": 67_800_000, "accounts_receivable": 22_800_000, "inventory": 15_100_000, "diluted_shares": 101_200_000},
                {"cik": 6, "ticker": "ODIL", "fiscal_year": 2025, "fiscal_period": "Q3", "period_end_date": "2025-09-30", "filed_date": "2025-11-01", "revenue": 154_000_000, "eps_basic": 0.58, "net_income": 15_500_000, "ocf": 16_100_000, "capex": 2_300_000, "cash": 42_000_000, "total_debt": 46_000_000, "total_equity": 156_000_000, "gross_profit": 70_500_000, "accounts_receivable": 23_100_000, "inventory": 15_300_000, "diluted_shares": 101_400_000},
                {"cik": 6, "ticker": "ODIL", "fiscal_year": 2025, "fiscal_period": "Q4", "period_end_date": "2025-12-31", "filed_date": "2026-02-15", "revenue": 160_000_000, "eps_basic": 0.62, "net_income": 16_500_000, "ocf": 17_000_000, "capex": 2_400_000, "cash": 44_000_000, "total_debt": 44_000_000, "total_equity": 160_000_000, "gross_profit": 73_600_000, "accounts_receivable": 23_500_000, "inventory": 15_500_000, "diluted_shares": 251_250_000},
            ]
        )

        metrics = compute_metrics_frame(fundamentals)
        signals = build_quality_signal_records(metrics, signal_date=date(2026, 3, 10))

        self.assertEqual(len(signals), 1)
        self.assertEqual(signals[0]["ticker"], "ODIL")
        self.assertIn("unreliable_dilution", signals[0]["details_json"])
        risk_flags = build_risk_flag_records(metrics, signal_date=date(2026, 3, 10))
        self.assertEqual(risk_flags, [])

    def test_skips_stale_quality_candidate(self) -> None:
        fundamentals = pd.DataFrame(
            [
                {"cik": 5, "ticker": "STALE", "fiscal_year": 2023, "fiscal_period": "Q1", "period_end_date": "2023-03-31", "filed_date": "2023-05-01", "revenue": 100_000_000, "eps_basic": 0.40, "net_income": 10_000_000, "ocf": 11_000_000, "capex": 2_000_000, "cash": 30_000_000, "total_debt": 40_000_000, "total_equity": 120_000_000, "gross_profit": 45_000_000, "accounts_receivable": 18_000_000, "inventory": 13_000_000, "diluted_shares": 100_000_000},
                {"cik": 5, "ticker": "STALE", "fiscal_year": 2023, "fiscal_period": "Q2", "period_end_date": "2023-06-30", "filed_date": "2023-08-01", "revenue": 105_000_000, "eps_basic": 0.41, "net_income": 10_500_000, "ocf": 11_500_000, "capex": 2_000_000, "cash": 31_000_000, "total_debt": 39_000_000, "total_equity": 121_000_000, "gross_profit": 47_000_000, "accounts_receivable": 18_500_000, "inventory": 13_200_000, "diluted_shares": 100_200_000},
                {"cik": 5, "ticker": "STALE", "fiscal_year": 2023, "fiscal_period": "Q3", "period_end_date": "2023-09-30", "filed_date": "2023-11-01", "revenue": 110_000_000, "eps_basic": 0.42, "net_income": 11_000_000, "ocf": 12_000_000, "capex": 2_000_000, "cash": 32_000_000, "total_debt": 38_000_000, "total_equity": 122_000_000, "gross_profit": 49_000_000, "accounts_receivable": 19_000_000, "inventory": 13_400_000, "diluted_shares": 100_400_000},
                {"cik": 5, "ticker": "STALE", "fiscal_year": 2023, "fiscal_period": "Q4", "period_end_date": "2023-12-31", "filed_date": "2024-02-15", "revenue": 115_000_000, "eps_basic": 0.44, "net_income": 11_500_000, "ocf": 12_500_000, "capex": 2_000_000, "cash": 33_000_000, "total_debt": 37_000_000, "total_equity": 123_000_000, "gross_profit": 52_000_000, "accounts_receivable": 19_500_000, "inventory": 13_600_000, "diluted_shares": 100_600_000},
                {"cik": 5, "ticker": "STALE", "fiscal_year": 2024, "fiscal_period": "Q1", "period_end_date": "2024-03-31", "filed_date": "2024-05-01", "revenue": 120_000_000, "eps_basic": 0.47, "net_income": 12_500_000, "ocf": 13_500_000, "capex": 2_000_000, "cash": 35_000_000, "total_debt": 36_000_000, "total_equity": 125_000_000, "gross_profit": 55_000_000, "accounts_receivable": 20_000_000, "inventory": 13_800_000, "diluted_shares": 100_800_000},
                {"cik": 5, "ticker": "STALE", "fiscal_year": 2024, "fiscal_period": "Q2", "period_end_date": "2024-06-30", "filed_date": "2024-08-01", "revenue": 125_000_000, "eps_basic": 0.50, "net_income": 13_000_000, "ocf": 14_000_000, "capex": 2_100_000, "cash": 36_000_000, "total_debt": 35_000_000, "total_equity": 127_000_000, "gross_profit": 57_500_000, "accounts_receivable": 20_500_000, "inventory": 14_000_000, "diluted_shares": 101_000_000},
                {"cik": 5, "ticker": "STALE", "fiscal_year": 2024, "fiscal_period": "Q3", "period_end_date": "2024-09-30", "filed_date": "2024-11-01", "revenue": 130_000_000, "eps_basic": 0.53, "net_income": 13_500_000, "ocf": 14_500_000, "capex": 2_100_000, "cash": 37_000_000, "total_debt": 34_000_000, "total_equity": 129_000_000, "gross_profit": 60_000_000, "accounts_receivable": 21_000_000, "inventory": 14_200_000, "diluted_shares": 101_200_000},
                {"cik": 5, "ticker": "STALE", "fiscal_year": 2024, "fiscal_period": "Q4", "period_end_date": "2024-12-31", "filed_date": "2025-02-15", "revenue": 138_000_000, "eps_basic": 0.58, "net_income": 14_500_000, "ocf": 15_500_000, "capex": 2_200_000, "cash": 39_000_000, "total_debt": 33_000_000, "total_equity": 132_000_000, "gross_profit": 64_000_000, "accounts_receivable": 21_500_000, "inventory": 14_500_000, "diluted_shares": 101_400_000},
            ]
        )

        metrics = compute_metrics_frame(fundamentals)
        signals = build_quality_signal_records(metrics, signal_date=date(2026, 3, 10))

        self.assertEqual(signals, [])


if __name__ == "__main__":
    unittest.main()
