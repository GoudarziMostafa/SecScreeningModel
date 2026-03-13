"""SQLite storage for the turnaround pipeline."""

from pathlib import Path
import re
import sqlite3
from typing import Dict, Iterable, List, Optional, Sequence


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS companies (
    cik INTEGER PRIMARY KEY,
    ticker TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    exchange TEXT,
    security_type TEXT,
    is_common_stock INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS filings (
    cik INTEGER NOT NULL,
    accession_number TEXT NOT NULL,
    form_type TEXT NOT NULL,
    filed_date TEXT NOT NULL,
    accepted_at TEXT,
    primary_document TEXT,
    filing_url TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (cik, accession_number),
    FOREIGN KEY (cik) REFERENCES companies(cik)
);

CREATE INDEX IF NOT EXISTS idx_filings_filed_date ON filings (filed_date);
CREATE INDEX IF NOT EXISTS idx_filings_form_type ON filings (form_type);

CREATE TABLE IF NOT EXISTS fundamentals_quarterly (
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
    accounts_receivable REAL,
    inventory REAL,
    diluted_shares REAL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (cik, period_end_date),
    FOREIGN KEY (cik) REFERENCES companies(cik)
);

CREATE INDEX IF NOT EXISTS idx_fundamentals_period_end_date
    ON fundamentals_quarterly (period_end_date);
CREATE INDEX IF NOT EXISTS idx_fundamentals_cik_period_end_date
    ON fundamentals_quarterly (cik, period_end_date);

CREATE TABLE IF NOT EXISTS fundamentals_metrics (
    cik INTEGER NOT NULL,
    period_end_date TEXT NOT NULL,
    fiscal_year INTEGER NOT NULL,
    fiscal_period TEXT NOT NULL,
    rev_yoy REAL,
    eps_yoy REAL,
    rev_yoy_prev_avg REAL,
    eps_yoy_prev_avg REAL,
    debt_to_equity REAL,
    ocf_ttm REAL,
    fcf_ttm REAL,
    gross_margin REAL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (cik, period_end_date),
    FOREIGN KEY (cik) REFERENCES companies(cik)
);

CREATE TABLE IF NOT EXISTS turnaround_signals (
    cik INTEGER NOT NULL,
    ticker TEXT NOT NULL,
    signal_date TEXT NOT NULL,
    period_end_date TEXT NOT NULL,
    quarters_in_decline INTEGER NOT NULL,
    rev_yoy REAL,
    eps_yoy REAL,
    turnaround_strength REAL,
    signal_score REAL,
    signal_rank INTEGER,
    quality_ok INTEGER NOT NULL,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (cik, period_end_date),
    FOREIGN KEY (cik) REFERENCES companies(cik)
);

CREATE INDEX IF NOT EXISTS idx_signals_signal_date ON turnaround_signals (signal_date);
CREATE INDEX IF NOT EXISTS idx_signals_rank ON turnaround_signals (signal_date, signal_rank);

CREATE TABLE IF NOT EXISTS quality_signals (
    cik INTEGER NOT NULL,
    ticker TEXT NOT NULL,
    signal_date TEXT NOT NULL,
    period_end_date TEXT NOT NULL,
    revenue_ttm_growth REAL,
    gross_margin REAL,
    gross_margin_change REAL,
    ocf_coverage_ratio REAL,
    debt_to_equity REAL,
    dilution_yoy REAL,
    receivables_gap REAL,
    inventory_gap REAL,
    signal_score REAL,
    signal_rank INTEGER,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (cik, period_end_date),
    FOREIGN KEY (cik) REFERENCES companies(cik)
);

CREATE INDEX IF NOT EXISTS idx_quality_signals_signal_date ON quality_signals (signal_date);
CREATE INDEX IF NOT EXISTS idx_quality_signals_rank ON quality_signals (signal_date, signal_rank);

CREATE TABLE IF NOT EXISTS risk_flags (
    cik INTEGER NOT NULL,
    ticker TEXT NOT NULL,
    signal_date TEXT NOT NULL,
    period_end_date TEXT NOT NULL,
    flag_count INTEGER NOT NULL,
    risk_score REAL NOT NULL,
    ocf_coverage_ratio REAL,
    debt_to_equity REAL,
    dilution_yoy REAL,
    receivables_gap REAL,
    inventory_gap REAL,
    gross_margin_change REAL,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (cik, period_end_date),
    FOREIGN KEY (cik) REFERENCES companies(cik)
);

CREATE INDEX IF NOT EXISTS idx_risk_flags_signal_date ON risk_flags (signal_date);
CREATE INDEX IF NOT EXISTS idx_risk_flags_rank ON risk_flags (signal_date, risk_score DESC);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    db_path = normalize_db_path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(db_path))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


def init_db(connection: sqlite3.Connection) -> None:
    connection.executescript(SCHEMA_SQL)
    _ensure_column(connection, "companies", "security_type", "TEXT")
    _ensure_column(connection, "companies", "is_common_stock", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(connection, "fundamentals_quarterly", "accounts_receivable", "REAL")
    _ensure_column(connection, "fundamentals_quarterly", "inventory", "REAL")
    _ensure_column(connection, "fundamentals_quarterly", "diluted_shares", "REAL")
    _refresh_company_classification(connection)
    connection.commit()


def upsert_companies(
    connection: sqlite3.Connection,
    companies: Iterable[Dict[str, object]],
) -> int:
    rows = [_normalize_company_row(row) for row in companies]
    if not rows:
        return 0
    connection.executemany(
        """
        INSERT INTO companies (cik, ticker, name, exchange, security_type, is_common_stock, updated_at)
        VALUES (:cik, :ticker, :name, :exchange, :security_type, :is_common_stock, CURRENT_TIMESTAMP)
        ON CONFLICT(cik) DO UPDATE SET
            ticker = excluded.ticker,
            name = excluded.name,
            exchange = COALESCE(excluded.exchange, companies.exchange),
            security_type = excluded.security_type,
            is_common_stock = excluded.is_common_stock,
            updated_at = CURRENT_TIMESTAMP
        """,
        rows,
    )
    connection.commit()
    return len(rows)


def upsert_filings(
    connection: sqlite3.Connection,
    filings: Iterable[Dict[str, object]],
) -> int:
    rows = list(filings)
    if not rows:
        return 0
    connection.executemany(
        """
        INSERT INTO filings (
            cik,
            accession_number,
            form_type,
            filed_date,
            accepted_at,
            primary_document,
            filing_url
        )
        VALUES (
            :cik,
            :accession_number,
            :form_type,
            :filed_date,
            :accepted_at,
            :primary_document,
            :filing_url
        )
        ON CONFLICT(cik, accession_number) DO UPDATE SET
            form_type = excluded.form_type,
            filed_date = excluded.filed_date,
            accepted_at = excluded.accepted_at,
            primary_document = excluded.primary_document,
            filing_url = excluded.filing_url
        """,
        rows,
    )
    connection.commit()
    return len(rows)


def upsert_fundamentals(
    connection: sqlite3.Connection,
    fundamentals: Iterable[Dict[str, object]],
) -> int:
    rows = list(fundamentals)
    if not rows:
        return 0
    connection.executemany(
        """
        INSERT INTO fundamentals_quarterly (
            cik,
            fiscal_year,
            fiscal_period,
            period_end_date,
            form_type,
            filed_date,
            revenue,
            eps_basic,
            net_income,
            ocf,
            capex,
            cash,
            total_debt,
            total_equity,
            gross_profit,
            accounts_receivable,
            inventory,
            diluted_shares
        )
        VALUES (
            :cik,
            :fiscal_year,
            :fiscal_period,
            :period_end_date,
            :form_type,
            :filed_date,
            :revenue,
            :eps_basic,
            :net_income,
            :ocf,
            :capex,
            :cash,
            :total_debt,
            :total_equity,
            :gross_profit,
            :accounts_receivable,
            :inventory,
            :diluted_shares
        )
        ON CONFLICT(cik, period_end_date) DO UPDATE SET
            fiscal_year = excluded.fiscal_year,
            fiscal_period = excluded.fiscal_period,
            form_type = excluded.form_type,
            filed_date = excluded.filed_date,
            revenue = excluded.revenue,
            eps_basic = excluded.eps_basic,
            net_income = excluded.net_income,
            ocf = excluded.ocf,
            capex = excluded.capex,
            cash = excluded.cash,
            total_debt = excluded.total_debt,
            total_equity = excluded.total_equity,
            gross_profit = excluded.gross_profit,
            accounts_receivable = excluded.accounts_receivable,
            inventory = excluded.inventory,
            diluted_shares = excluded.diluted_shares
        """,
        rows,
    )
    connection.commit()
    return len(rows)


def upsert_metrics(
    connection: sqlite3.Connection,
    metrics: Iterable[Dict[str, object]],
) -> int:
    rows = list(metrics)
    if not rows:
        return 0
    connection.executemany(
        """
        INSERT INTO fundamentals_metrics (
            cik,
            period_end_date,
            fiscal_year,
            fiscal_period,
            rev_yoy,
            eps_yoy,
            rev_yoy_prev_avg,
            eps_yoy_prev_avg,
            debt_to_equity,
            ocf_ttm,
            fcf_ttm,
            gross_margin
        )
        VALUES (
            :cik,
            :period_end_date,
            :fiscal_year,
            :fiscal_period,
            :rev_yoy,
            :eps_yoy,
            :rev_yoy_prev_avg,
            :eps_yoy_prev_avg,
            :debt_to_equity,
            :ocf_ttm,
            :fcf_ttm,
            :gross_margin
        )
        ON CONFLICT(cik, period_end_date) DO UPDATE SET
            fiscal_year = excluded.fiscal_year,
            fiscal_period = excluded.fiscal_period,
            rev_yoy = excluded.rev_yoy,
            eps_yoy = excluded.eps_yoy,
            rev_yoy_prev_avg = excluded.rev_yoy_prev_avg,
            eps_yoy_prev_avg = excluded.eps_yoy_prev_avg,
            debt_to_equity = excluded.debt_to_equity,
            ocf_ttm = excluded.ocf_ttm,
            fcf_ttm = excluded.fcf_ttm,
            gross_margin = excluded.gross_margin
        """,
        rows,
    )
    connection.commit()
    return len(rows)


def upsert_signals(
    connection: sqlite3.Connection,
    signals: Iterable[Dict[str, object]],
) -> int:
    rows = list(signals)
    if not rows:
        return 0
    connection.executemany(
        """
        INSERT INTO turnaround_signals (
            cik,
            ticker,
            signal_date,
            period_end_date,
            quarters_in_decline,
            rev_yoy,
            eps_yoy,
            turnaround_strength,
            signal_score,
            signal_rank,
            quality_ok,
            details_json
        )
        VALUES (
            :cik,
            :ticker,
            :signal_date,
            :period_end_date,
            :quarters_in_decline,
            :rev_yoy,
            :eps_yoy,
            :turnaround_strength,
            :signal_score,
            :signal_rank,
            :quality_ok,
            :details_json
        )
        ON CONFLICT(cik, period_end_date) DO UPDATE SET
            ticker = excluded.ticker,
            signal_date = excluded.signal_date,
            quarters_in_decline = excluded.quarters_in_decline,
            rev_yoy = excluded.rev_yoy,
            eps_yoy = excluded.eps_yoy,
            turnaround_strength = excluded.turnaround_strength,
            signal_score = excluded.signal_score,
            signal_rank = excluded.signal_rank,
            quality_ok = excluded.quality_ok,
            details_json = excluded.details_json
        """,
        rows,
    )
    connection.commit()
    return len(rows)


def replace_signals(
    connection: sqlite3.Connection,
    signals: Iterable[Dict[str, object]],
) -> int:
    connection.execute("DELETE FROM turnaround_signals")
    connection.commit()
    return upsert_signals(connection, signals)


def replace_quality_signals(
    connection: sqlite3.Connection,
    signals: Iterable[Dict[str, object]],
) -> int:
    connection.execute("DELETE FROM quality_signals")
    connection.commit()
    rows = list(signals)
    if not rows:
        return 0
    connection.executemany(
        """
        INSERT INTO quality_signals (
            cik,
            ticker,
            signal_date,
            period_end_date,
            revenue_ttm_growth,
            gross_margin,
            gross_margin_change,
            ocf_coverage_ratio,
            debt_to_equity,
            dilution_yoy,
            receivables_gap,
            inventory_gap,
            signal_score,
            signal_rank,
            details_json
        )
        VALUES (
            :cik,
            :ticker,
            :signal_date,
            :period_end_date,
            :revenue_ttm_growth,
            :gross_margin,
            :gross_margin_change,
            :ocf_coverage_ratio,
            :debt_to_equity,
            :dilution_yoy,
            :receivables_gap,
            :inventory_gap,
            :signal_score,
            :signal_rank,
            :details_json
        )
        ON CONFLICT(cik, period_end_date) DO UPDATE SET
            ticker = excluded.ticker,
            signal_date = excluded.signal_date,
            revenue_ttm_growth = excluded.revenue_ttm_growth,
            gross_margin = excluded.gross_margin,
            gross_margin_change = excluded.gross_margin_change,
            ocf_coverage_ratio = excluded.ocf_coverage_ratio,
            debt_to_equity = excluded.debt_to_equity,
            dilution_yoy = excluded.dilution_yoy,
            receivables_gap = excluded.receivables_gap,
            inventory_gap = excluded.inventory_gap,
            signal_score = excluded.signal_score,
            signal_rank = excluded.signal_rank,
            details_json = excluded.details_json
        """,
        rows,
    )
    connection.commit()
    return len(rows)


def replace_risk_flags(
    connection: sqlite3.Connection,
    flags: Iterable[Dict[str, object]],
) -> int:
    connection.execute("DELETE FROM risk_flags")
    connection.commit()
    rows = list(flags)
    if not rows:
        return 0
    connection.executemany(
        """
        INSERT INTO risk_flags (
            cik,
            ticker,
            signal_date,
            period_end_date,
            flag_count,
            risk_score,
            ocf_coverage_ratio,
            debt_to_equity,
            dilution_yoy,
            receivables_gap,
            inventory_gap,
            gross_margin_change,
            details_json
        )
        VALUES (
            :cik,
            :ticker,
            :signal_date,
            :period_end_date,
            :flag_count,
            :risk_score,
            :ocf_coverage_ratio,
            :debt_to_equity,
            :dilution_yoy,
            :receivables_gap,
            :inventory_gap,
            :gross_margin_change,
            :details_json
        )
        ON CONFLICT(cik, period_end_date) DO UPDATE SET
            ticker = excluded.ticker,
            signal_date = excluded.signal_date,
            flag_count = excluded.flag_count,
            risk_score = excluded.risk_score,
            ocf_coverage_ratio = excluded.ocf_coverage_ratio,
            debt_to_equity = excluded.debt_to_equity,
            dilution_yoy = excluded.dilution_yoy,
            receivables_gap = excluded.receivables_gap,
            inventory_gap = excluded.inventory_gap,
            gross_margin_change = excluded.gross_margin_change,
            details_json = excluded.details_json
        """,
        rows,
    )
    connection.commit()
    return len(rows)


def list_company_ciks(
    connection: sqlite3.Connection,
    tickers: Optional[Sequence[str]] = None,
    limit: Optional[int] = None,
    offset: int = 0,
    common_only: bool = True,
) -> List[int]:
    query = "SELECT cik FROM companies"
    params: List[object] = []
    clauses = []
    if common_only:
        clauses.append("is_common_stock = 1")
    if tickers:
        placeholders = ",".join("?" for _ in tickers)
        clauses.append("ticker IN ({})".format(placeholders))
        params.extend([ticker.upper() for ticker in tickers])
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY ticker"
    if limit is not None:
        query += " LIMIT ?"
        params.append(limit)
    elif offset:
        query += " LIMIT -1"
    if offset:
        query += " OFFSET ?"
        params.append(offset)
    rows = connection.execute(query, params).fetchall()
    return [int(row["cik"]) for row in rows]


def count_rows(connection: sqlite3.Connection, table_name: str) -> int:
    row = connection.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()
    return int(row[0])


def signal_counts(
    connection: sqlite3.Connection,
    signal_date: Optional[str] = None,
) -> Dict[str, int]:
    params: List[object] = []
    where = ""
    if signal_date:
        where = " WHERE signal_date = ?"
        params.append(signal_date)
    total = connection.execute(
        f"SELECT COUNT(*) FROM turnaround_signals{where}",
        params,
    ).fetchone()[0]
    quality = connection.execute(
        f"SELECT COUNT(*) FROM turnaround_signals{where}"
        + (" AND" if where else " WHERE")
        + " quality_ok = 1",
        params,
    ).fetchone()[0]
    return {"total": int(total), "quality": int(quality)}


def ticker_for_cik(connection: sqlite3.Connection, cik: int) -> Optional[str]:
    row = connection.execute(
        "SELECT ticker FROM companies WHERE cik = ?",
        (cik,),
    ).fetchone()
    if row is None:
        return None
    return str(row["ticker"])


def recent_filing_ciks(
    connection: sqlite3.Connection,
    recent_days: int,
    common_only: bool = True,
) -> List[int]:
    clauses = ["f.filed_date >= date('now', ?)"]
    if common_only:
        clauses.append("c.is_common_stock = 1")
    rows = connection.execute(
        f"""
        SELECT DISTINCT cik
        FROM filings f
        JOIN companies c USING (cik)
        WHERE {' AND '.join(clauses)}
        ORDER BY cik
        """,
        (f"-{recent_days} day",),
    ).fetchall()
    return [int(row["cik"]) for row in rows]


def fundamentals_frame(
    connection: sqlite3.Connection,
    ciks: Optional[Sequence[int]] = None,
    common_only: bool = True,
):
    import pandas as pd

    query = """
        SELECT
            f.cik,
            c.ticker,
            f.fiscal_year,
            f.fiscal_period,
            f.period_end_date,
            f.form_type,
            f.filed_date,
            f.revenue,
            f.eps_basic,
            f.net_income,
            f.ocf,
            f.capex,
            f.cash,
            f.total_debt,
            f.total_equity,
            f.gross_profit,
            f.accounts_receivable,
            f.inventory,
            f.diluted_shares
        FROM fundamentals_quarterly f
        JOIN companies c USING (cik)
    """
    params: List[object] = []
    clauses = []
    if common_only:
        clauses.append("c.is_common_stock = 1")
    if ciks:
        placeholders = ",".join("?" for _ in ciks)
        clauses.append("f.cik IN ({})".format(placeholders))
        params.extend(ciks)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY f.cik, f.period_end_date"
    return pd.read_sql_query(query, connection, params=params)


def count_common_companies(connection: sqlite3.Connection) -> int:
    row = connection.execute("SELECT COUNT(*) FROM companies WHERE is_common_stock = 1").fetchone()
    return int(row[0])


def ranked_signals_frame(
    connection: sqlite3.Connection,
    signal_date: Optional[str] = None,
    quality_only: bool = True,
    limit: int = 25,
):
    import pandas as pd

    query = """
        SELECT
            ticker,
            signal_date,
            period_end_date,
            quarters_in_decline,
            rev_yoy,
            eps_yoy,
            turnaround_strength,
            signal_score,
            signal_rank,
            quality_ok,
            details_json
        FROM turnaround_signals
    """
    params: List[object] = []
    clauses = []
    if signal_date:
        clauses.append("signal_date = ?")
        params.append(signal_date)
    if quality_only:
        clauses.append("quality_ok = 1")
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY signal_rank ASC, signal_score DESC LIMIT ?"
    params.append(limit)
    return pd.read_sql_query(query, connection, params=params)


def ranked_quality_signals_frame(
    connection: sqlite3.Connection,
    signal_date: Optional[str] = None,
    limit: int = 25,
):
    import pandas as pd

    query = """
        SELECT
            ticker,
            signal_date,
            period_end_date,
            revenue_ttm_growth,
            gross_margin,
            gross_margin_change,
            ocf_coverage_ratio,
            debt_to_equity,
            dilution_yoy,
            receivables_gap,
            inventory_gap,
            signal_score,
            signal_rank,
            details_json
        FROM quality_signals
    """
    params: List[object] = []
    if signal_date:
        query += " WHERE signal_date = ?"
        params.append(signal_date)
    query += " ORDER BY signal_rank ASC, signal_score DESC LIMIT ?"
    params.append(limit)
    return pd.read_sql_query(query, connection, params=params)


def ranked_risk_flags_frame(
    connection: sqlite3.Connection,
    signal_date: Optional[str] = None,
    limit: int = 25,
):
    import pandas as pd

    query = """
        SELECT
            ticker,
            signal_date,
            period_end_date,
            flag_count,
            risk_score,
            ocf_coverage_ratio,
            debt_to_equity,
            dilution_yoy,
            receivables_gap,
            inventory_gap,
            gross_margin_change,
            details_json
        FROM risk_flags
    """
    params: List[object] = []
    if signal_date:
        query += " WHERE signal_date = ?"
        params.append(signal_date)
    query += " ORDER BY risk_score DESC, flag_count DESC, ticker ASC LIMIT ?"
    params.append(limit)
    return pd.read_sql_query(query, connection, params=params)


def quality_shortlist_frame(
    connection: sqlite3.Connection,
    signal_date: Optional[str] = None,
    limit: int = 25,
    max_risk_score: float = 0.0,
    include_flagged: bool = False,
):
    import pandas as pd

    query = """
        SELECT
            q.ticker,
            q.signal_date,
            q.period_end_date,
            q.revenue_ttm_growth,
            q.gross_margin,
            q.gross_margin_change,
            q.ocf_coverage_ratio,
            q.debt_to_equity,
            q.signal_score AS quality_score,
            q.signal_rank AS quality_rank,
            q.details_json AS quality_details_json,
            r.flag_count,
            r.risk_score,
            r.details_json AS risk_details_json
        FROM quality_signals q
        LEFT JOIN risk_flags r
          ON r.cik = q.cik
         AND r.period_end_date = q.period_end_date
         AND r.signal_date = q.signal_date
    """
    params: List[object] = []
    clauses = []
    if signal_date:
        clauses.append("q.signal_date = ?")
        params.append(signal_date)
    if not include_flagged:
        clauses.append("(r.risk_score IS NULL OR r.risk_score <= ?)")
        params.append(max_risk_score)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY q.signal_rank ASC, q.signal_score DESC LIMIT ?"
    params.append(limit)
    return pd.read_sql_query(query, connection, params=params)


def normalize_db_path(db_path: Path) -> Path:
    resolved = db_path.expanduser()
    if resolved.exists() and resolved.is_dir():
        return resolved / "caterpillar.sqlite3"
    return resolved


def _ensure_column(
    connection: sqlite3.Connection,
    table_name: str,
    column_name: str,
    column_type: str,
) -> None:
    rows = connection.execute(f"PRAGMA table_info({table_name})").fetchall()
    columns = {str(row["name"]) for row in rows}
    if column_name in columns:
        return
    connection.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}")


def _normalize_company_row(row: Dict[str, object]) -> Dict[str, object]:
    ticker = str(row["ticker"]).upper()
    name = str(row["name"])
    security_type, is_common_stock = _classify_security(ticker, name)
    normalized = dict(row)
    normalized["ticker"] = ticker
    normalized["name"] = name
    normalized["exchange"] = row.get("exchange")
    normalized["security_type"] = security_type
    normalized["is_common_stock"] = is_common_stock
    return normalized


def _refresh_company_classification(connection: sqlite3.Connection) -> None:
    rows = connection.execute("SELECT cik, ticker, name FROM companies").fetchall()
    if not rows:
        return
    updates = []
    for row in rows:
        security_type, is_common_stock = _classify_security(str(row["ticker"]), str(row["name"]))
        updates.append(
            {
                "cik": int(row["cik"]),
                "security_type": security_type,
                "is_common_stock": is_common_stock,
            }
        )
    connection.executemany(
        """
        UPDATE companies
        SET security_type = :security_type,
            is_common_stock = :is_common_stock
        WHERE cik = :cik
        """,
        updates,
    )


def _classify_security(ticker: str, name: str) -> tuple[str, int]:
    ticker_upper = ticker.upper().strip()
    name_upper = re.sub(r"\s+", " ", name.upper().strip())

    if re.fullmatch(r"[A-Z]{5}", ticker_upper):
        suffix_type = {
            "W": "warrant",
            "R": "right",
            "U": "unit",
            "P": "preferred_stock",
        }.get(ticker_upper[-1])
        if suffix_type is not None:
            return suffix_type, 0

    classifications = [
        ("warrant", (r"\bWARRANTS?\b",), (r"-(W|WS|WT)$",)),
        ("right", (r"\bRIGHTS?\b",), (r"-(R|RT)$",)),
        ("unit", (r"\bUNITS?\b",), (r"-(U|UN)$",)),
        ("preferred_stock", (r"\bPREFERRED\b", r"\bPREFERENCE\b", r"\bDEPOSITARY\b"), (r"-P[A-Z]*$",)),
        ("debt_security", (r"\bNOTES?\b", r"\bDEBENTURES?\b", r"\bBONDS?\b"), ()),
    ]
    for security_type, name_patterns, ticker_patterns in classifications:
        if any(re.search(pattern, name_upper) for pattern in name_patterns):
            return security_type, 0
        if any(re.search(pattern, ticker_upper) for pattern in ticker_patterns):
            return security_type, 0
    return "common_stock", 1
