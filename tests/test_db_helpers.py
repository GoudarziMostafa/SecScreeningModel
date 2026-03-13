from pathlib import Path
import sys
import tempfile
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from caterpillar import db


class DatabaseHelperTest(unittest.TestCase):
    def test_list_company_ciks_supports_offset_and_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            connection = db.connect(Path(tmp_dir) / "test.sqlite3")
            db.init_db(connection)
            db.upsert_companies(
                connection,
                [
                    {"cik": 1, "ticker": "AAA", "name": "AAA", "exchange": None},
                    {"cik": 2, "ticker": "BBB", "name": "BBB", "exchange": None},
                    {"cik": 3, "ticker": "CCC", "name": "CCC", "exchange": None},
                    {"cik": 4, "ticker": "DDD", "name": "DDD", "exchange": None},
                ],
            )

            self.assertEqual(db.list_company_ciks(connection), [1, 2, 3, 4])
            self.assertEqual(db.list_company_ciks(connection, offset=2), [3, 4])
            self.assertEqual(db.list_company_ciks(connection, limit=2, offset=1), [2, 3])

            connection.close()

    def test_list_company_ciks_defaults_to_common_stock_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            connection = db.connect(Path(tmp_dir) / "test.sqlite3")
            db.init_db(connection)
            db.upsert_companies(
                connection,
                [
                    {"cik": 1, "ticker": "AAA", "name": "AAA COMMON STOCK", "exchange": None},
                    {"cik": 2, "ticker": "AAA-WT", "name": "AAA WARRANT", "exchange": None},
                    {"cik": 3, "ticker": "BBB-PA", "name": "BBB PREFERRED STOCK", "exchange": None},
                    {"cik": 4, "ticker": "LOCLW", "name": "Local Bounti Corporation/DE", "exchange": None},
                    {"cik": 5, "ticker": "NEWTP", "name": "NewtekOne, Inc.", "exchange": None},
                ],
            )

            self.assertEqual(db.list_company_ciks(connection), [1])
            self.assertEqual(db.list_company_ciks(connection, common_only=False), [1, 2, 3, 4, 5])

            connection.close()

    def test_init_db_adds_quality_schema_columns_for_existing_databases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = Path(tmp_dir) / "test.sqlite3"
            connection = db.connect(db_path)
            connection.executescript(
                """
                CREATE TABLE companies (
                    cik INTEGER PRIMARY KEY,
                    ticker TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    exchange TEXT,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE fundamentals_quarterly (
                    cik INTEGER NOT NULL,
                    fiscal_year INTEGER NOT NULL,
                    fiscal_period TEXT NOT NULL,
                    period_end_date TEXT NOT NULL,
                    form_type TEXT,
                    filed_date TEXT,
                    revenue REAL,
                    eps_basic REAL,
                    net_income REAL,
                    ocf REAL,
                    capex REAL,
                    cash REAL,
                    total_debt REAL,
                    total_equity REAL,
                    gross_profit REAL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (cik, period_end_date)
                );
                """
            )
            connection.commit()

            db.init_db(connection)

            column_rows = connection.execute("PRAGMA table_info(fundamentals_quarterly)").fetchall()
            columns = {row["name"] for row in column_rows}
            self.assertIn("accounts_receivable", columns)
            self.assertIn("inventory", columns)
            self.assertIn("diluted_shares", columns)

            table_rows = connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'quality_signals'"
            ).fetchall()
            self.assertEqual(len(table_rows), 1)
            company_column_rows = connection.execute("PRAGMA table_info(companies)").fetchall()
            company_columns = {row["name"] for row in company_column_rows}
            self.assertIn("security_type", company_columns)
            self.assertIn("is_common_stock", company_columns)

            connection.close()

    def test_quality_shortlist_frame_excludes_flagged_names_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            connection = db.connect(Path(tmp_dir) / "test.sqlite3")
            db.init_db(connection)
            db.upsert_companies(
                connection,
                [
                    {"cik": 1, "ticker": "SAFE", "name": "Safe Inc", "exchange": None},
                    {"cik": 2, "ticker": "FLAG", "name": "Flagged Inc", "exchange": None},
                ],
            )
            connection.executemany(
                """
                INSERT INTO quality_signals (
                    cik, ticker, signal_date, period_end_date, revenue_ttm_growth,
                    gross_margin, gross_margin_change, ocf_coverage_ratio, debt_to_equity,
                    dilution_yoy, receivables_gap, inventory_gap, signal_score, signal_rank, details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (1, "SAFE", "2026-03-12", "2025-12-31", 0.20, 0.40, 0.02, 1.2, 0.5, None, None, None, 0.30, 1, "{}"),
                    (2, "FLAG", "2026-03-12", "2025-12-31", 0.18, 0.38, 0.01, 1.1, 0.6, None, None, None, 0.28, 2, "{}"),
                ],
            )
            connection.executemany(
                """
                INSERT INTO risk_flags (
                    cik, ticker, signal_date, period_end_date, flag_count, risk_score,
                    ocf_coverage_ratio, debt_to_equity, dilution_yoy, receivables_gap,
                    inventory_gap, gross_margin_change, details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (2, "FLAG", "2026-03-12", "2025-12-31", 1, 0.80, 0.7, 2.5, None, None, None, None, '{"flag_reasons":["negative_fcf"]}'),
                ],
            )
            connection.commit()

            shortlist = db.quality_shortlist_frame(connection)
            self.assertEqual(list(shortlist["ticker"]), ["SAFE"])

            relaxed = db.quality_shortlist_frame(connection, max_risk_score=1.0)
            self.assertEqual(list(relaxed["ticker"]), ["SAFE", "FLAG"])

            included = db.quality_shortlist_frame(connection, include_flagged=True)
            self.assertEqual(list(included["ticker"]), ["SAFE", "FLAG"])

            connection.close()


if __name__ == "__main__":
    unittest.main()
