"""Command line interface for the turnaround pipeline."""

import argparse
import json
import sys
import time
from typing import List, Optional, Sequence

from .config import load_settings, validate_sec_user_agent
from . import db


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = load_settings()
    connection = db.connect(settings.db_path)
    db.init_db(connection)

    try:
        if args.command == "init-db":
            print(f"Initialized {db.normalize_db_path(settings.db_path)}")
            return 0
        if args.command == "sync-companies":
            from .sec import SECClient

            validate_sec_user_agent(settings)
            client = SECClient(settings.sec_user_agent, settings.request_timeout, settings.request_delay)
            return _sync_companies(connection, client, args.limit)
        if args.command == "poll-filings":
            from .sec import SECClient

            validate_sec_user_agent(settings)
            client = SECClient(settings.sec_user_agent, settings.request_timeout, settings.request_delay)
            return _poll_filings(
                connection,
                client,
                args.limit,
                args.tickers,
                offset=args.offset,
                progress_every=args.progress_every,
            )
        if args.command == "refresh-fundamentals":
            from .sec import SECClient

            validate_sec_user_agent(settings)
            client = SECClient(settings.sec_user_agent, settings.request_timeout, settings.request_delay)
            return _refresh_fundamentals(
                connection,
                client,
                ciks=_resolve_ciks(connection, args.tickers, args.limit, args.recent_days, args.offset),
                progress_every=args.progress_every,
            )
        if args.command == "compute-signals":
            return _compute_signals(connection)
        if args.command == "list-signals":
            return _list_signals(connection, args.signal_date, args.limit, args.include_low_quality)
        if args.command == "compute-quality-signals":
            return _compute_quality_signals(connection)
        if args.command == "list-quality-signals":
            return _list_quality_signals(connection, args.signal_date, args.limit)
        if args.command == "compute-risk-flags":
            return _compute_risk_flags(connection)
        if args.command == "list-risk-flags":
            return _list_risk_flags(connection, args.signal_date, args.limit)
        if args.command == "list-shortlist":
            return _list_shortlist(
                connection,
                args.signal_date,
                args.limit,
                args.max_risk_score,
                args.include_flagged,
                args.clean,
            )
        if args.command == "run-daily":
            from .sec import SECClient

            validate_sec_user_agent(settings)
            client = SECClient(settings.sec_user_agent, settings.request_timeout, settings.request_delay)
            _sync_companies(connection, client, args.limit, quiet=True)
            _poll_filings(connection, client, args.limit, args.tickers, offset=args.offset, progress_every=250, quiet=True)
            ciks = _resolve_ciks(connection, args.tickers, args.limit, args.recent_days, args.offset)
            _refresh_fundamentals(connection, client, ciks, progress_every=250, quiet=True)
            _compute_signals(connection, quiet=True)
            return _list_signals(connection, None, args.list_limit, include_low_quality=False)
        parser.print_help()
        return 1
    finally:
        connection.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="SEC filing turnaround screener")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("init-db", help="Create the local SQLite schema")

    sync = subparsers.add_parser("sync-companies", help="Sync SEC ticker to CIK mapping")
    sync.add_argument("--limit", type=int, default=None, help="Only load the first N companies")

    poll = subparsers.add_parser("poll-filings", help="Fetch recent 10-Q/10-K submissions")
    poll.add_argument("--limit", type=int, default=None, help="Only poll the first N companies")
    poll.add_argument("--offset", type=int, default=0, help="Skip the first N companies for resume runs")
    poll.add_argument("--tickers", nargs="*", default=None, help="Restrict to a ticker subset")
    poll.add_argument(
        "--progress-every",
        type=int,
        default=100,
        help="Print progress every N companies during long runs",
    )

    refresh = subparsers.add_parser(
        "refresh-fundamentals",
        help="Fetch CompanyFacts and refresh quarterly fundamentals",
    )
    refresh.add_argument("--limit", type=int, default=None, help="Only refresh the first N companies")
    refresh.add_argument("--offset", type=int, default=0, help="Skip the first N companies for resume runs")
    refresh.add_argument("--tickers", nargs="*", default=None, help="Restrict to a ticker subset")
    refresh.add_argument(
        "--progress-every",
        type=int,
        default=100,
        help="Print progress every N companies during long runs",
    )
    refresh.add_argument(
        "--recent-days",
        type=int,
        default=None,
        help="Refresh only companies with a filing in the last N days",
    )

    subparsers.add_parser("compute-signals", help="Recompute metrics and turnaround signals")

    list_signals = subparsers.add_parser("list-signals", help="Show the ranked turnaround list")
    list_signals.add_argument("--signal-date", default=None, help="Only show signals from YYYY-MM-DD")
    list_signals.add_argument("--limit", type=int, default=25, help="Maximum rows to print")
    list_signals.add_argument(
        "--include-low-quality",
        action="store_true",
        help="Include signals that failed the quality filter",
    )

    subparsers.add_parser("compute-quality-signals", help="Recompute the quality-compounder signal list")

    list_quality = subparsers.add_parser("list-quality-signals", help="Show the ranked quality-compounder list")
    list_quality.add_argument("--signal-date", default=None, help="Only show signals from YYYY-MM-DD")
    list_quality.add_argument("--limit", type=int, default=25, help="Maximum rows to print")

    subparsers.add_parser("compute-risk-flags", help="Recompute the SEC risk-flag list")

    list_risk = subparsers.add_parser("list-risk-flags", help="Show the ranked SEC risk-flag list")
    list_risk.add_argument("--signal-date", default=None, help="Only show signals from YYYY-MM-DD")
    list_risk.add_argument("--limit", type=int, default=25, help="Maximum rows to print")

    shortlist = subparsers.add_parser(
        "list-shortlist",
        help="Show the quality shortlist after subtracting active risk flags",
    )
    shortlist.add_argument("--signal-date", default=None, help="Only show signals from YYYY-MM-DD")
    shortlist.add_argument("--limit", type=int, default=25, help="Maximum rows to print")
    shortlist.add_argument(
        "--max-risk-score",
        type=float,
        default=0.0,
        help="Allow flagged names up to this risk score before excluding them",
    )
    shortlist.add_argument(
        "--include-flagged",
        action="store_true",
        help="Show quality names even if they also have active risk flags",
    )
    shortlist.add_argument(
        "--clean",
        action="store_true",
        help="Hide shortlist names carrying the unreliable_dilution warning",
    )

    daily = subparsers.add_parser("run-daily", help="Run the full refresh pipeline and print the ranking")
    daily.add_argument("--limit", type=int, default=None, help="Only process the first N companies")
    daily.add_argument("--offset", type=int, default=0, help="Skip the first N companies for resume runs")
    daily.add_argument("--tickers", nargs="*", default=None, help="Restrict to a ticker subset")
    daily.add_argument(
        "--recent-days",
        type=int,
        default=7,
        help="Refresh fundamentals only for companies with recent filings",
    )
    daily.add_argument("--list-limit", type=int, default=25, help="Rows to print at the end")

    return parser


def _sync_companies(
    connection,
    client,
    limit: Optional[int],
    quiet: bool = False,
) -> int:
    companies = client.get_company_tickers()
    if limit is not None:
        companies = companies[:limit]
    processed = db.upsert_companies(connection, [company.__dict__ for company in companies])
    if not quiet:
        unique_ciks = db.count_rows(connection, "companies")
        common_ciks = db.count_common_companies(connection)
        print(
            f"Processed {processed} SEC ticker records; "
            f"database now has {unique_ciks} unique companies by CIK "
            f"({common_ciks} classified as common-stock tickers)"
        )
    return 0


def _poll_filings(
    connection,
    client,
    limit: Optional[int],
    tickers: Optional[Sequence[str]],
    offset: int = 0,
    progress_every: int = 100,
    quiet: bool = False,
) -> int:
    from .sec import SECRequestError

    ciks = db.list_company_ciks(connection, tickers=tickers, limit=limit, offset=offset)
    if not ciks:
        if not quiet:
            print("No companies available. Run sync-companies first.", file=sys.stderr)
        return 1
    total_companies = len(ciks)
    started_at = time.monotonic()
    if not quiet and total_companies > progress_every:
        print(
            "Polling SEC submissions for "
            f"{total_companies} companies. This can take a long time; "
            "use --limit or --tickers for a smaller run."
        )
    total_filings = 0
    affected = 0
    failed_requests = 0
    for index, cik in enumerate(ciks, start=1):
        try:
            filings = [record.__dict__ for record in client.recent_filings(cik)]
        except FileNotFoundError:
            filings = []
        except SECRequestError as exc:
            filings = []
            failed_requests += 1
            if not quiet:
                print(f"Skipping CIK {cik} after repeated SEC request failures: {exc}", file=sys.stderr)
        if filings:
            total_filings += db.upsert_filings(connection, filings)
            affected += 1
        if not quiet and progress_every > 0 and index % progress_every == 0:
            elapsed = time.monotonic() - started_at
            rate = index / elapsed if elapsed > 0 else 0.0
            eta_seconds = (total_companies - index) / rate if rate > 0 else 0.0
            print(
                f"Processed {index}/{total_companies} companies "
                f"({affected} with filings, {total_filings} rows, ETA ~{_format_eta(eta_seconds)})"
            )
    if not quiet:
        print(
            f"Updated filings for {affected} companies "
            f"({total_filings} filing records written or refreshed)"
        )
        if failed_requests:
            print(f"Skipped {failed_requests} companies after repeated SEC request failures", file=sys.stderr)
    return 0


def _refresh_fundamentals(
    connection,
    client,
    ciks: Sequence[int],
    progress_every: int = 100,
    quiet: bool = False,
) -> int:
    from .fundamentals import extract_quarterly_fundamentals
    from .sec import SECRequestError

    if not ciks:
        if not quiet:
            print("No CIKs selected for fundamentals refresh.", file=sys.stderr)
        return 1
    total_companies = len(ciks)
    started_at = time.monotonic()
    if not quiet and total_companies > progress_every:
        print(
            f"Refreshing CompanyFacts for {total_companies} companies. "
            "This can take a long time; use --limit or --tickers for a smaller run."
    )
    total_rows = 0
    refreshed = 0
    failed_requests = 0
    for index, cik in enumerate(ciks, start=1):
        try:
            facts_json = client.get_companyfacts(cik)
        except FileNotFoundError:
            rows = []
        except SECRequestError as exc:
            rows = []
            failed_requests += 1
            if not quiet:
                print(f"Skipping CIK {cik} after repeated SEC request failures: {exc}", file=sys.stderr)
        else:
            rows = extract_quarterly_fundamentals(cik, facts_json)
        if rows:
            total_rows += db.upsert_fundamentals(connection, rows)
            refreshed += 1
        if not quiet and progress_every > 0 and index % progress_every == 0:
            elapsed = time.monotonic() - started_at
            rate = index / elapsed if elapsed > 0 else 0.0
            eta_seconds = (total_companies - index) / rate if rate > 0 else 0.0
            print(
                f"Processed {index}/{total_companies} companies "
                f"({refreshed} refreshed, {total_rows} rows, ETA ~{_format_eta(eta_seconds)})"
            )
    if not quiet:
        print(
            f"Refreshed fundamentals for {refreshed} companies "
            f"({total_rows} quarterly rows written or refreshed)"
        )
        if failed_requests:
            print(f"Skipped {failed_requests} companies after repeated SEC request failures", file=sys.stderr)
    return 0


def _compute_signals(connection, quiet: bool = False) -> int:
    from .signals import build_signal_records, compute_metrics_frame, metrics_records_from_frame

    fundamentals = db.fundamentals_frame(connection)
    if fundamentals.empty:
        if not quiet:
            print("No fundamentals available. Run refresh-fundamentals first.", file=sys.stderr)
        return 1
    metrics = compute_metrics_frame(fundamentals)
    metric_rows = metrics_records_from_frame(metrics)
    signal_rows = build_signal_records(metrics)
    db.upsert_metrics(connection, metric_rows)
    db.replace_signals(connection, signal_rows)
    if not quiet:
        quality_count = sum(int(row["quality_ok"]) for row in signal_rows)
        print(
            f"Stored {len(metric_rows)} metric rows and {len(signal_rows)} turnaround signals "
            f"({quality_count} passed the quality filter)"
        )
    return 0


def _list_signals(
    connection,
    signal_date: Optional[str],
    limit: int,
    include_low_quality: bool,
) -> int:
    def _format_percent(value: object) -> str:
        if value is None:
            return ""
        if isinstance(value, float) and value != value:
            return ""
        return f"{float(value):.2%}"

    frame = db.ranked_signals_frame(
        connection,
        signal_date=signal_date,
        quality_only=not include_low_quality,
        limit=limit,
    )
    if frame.empty:
        print("No signals found")
        return 0
    display = frame.copy()
    details = display["details_json"].map(lambda value: json.loads(value) if value else {})
    for column in (
        "revenue_delta",
        "eps_delta",
        "rev_acceleration",
        "eps_acceleration",
        "surprise_rev",
        "surprise_eps",
        "ocf_coverage_ratio",
        "excluded_reason",
    ):
        display[column] = details.map(lambda item, key=column: item.get(key))
    for column in ("rev_yoy", "eps_yoy", "turnaround_strength", "signal_score"):
        display[column] = display[column].map(_format_percent)
    for column in ("rev_acceleration", "eps_acceleration", "surprise_rev", "surprise_eps"):
        display[column] = display[column].map(_format_percent)
    display["revenue_delta"] = display["revenue_delta"].map(_format_number)
    display["eps_delta"] = display["eps_delta"].map(_format_decimal)
    display["ocf_coverage_ratio"] = display["ocf_coverage_ratio"].map(_format_decimal)
    display["excluded_reason"] = display["excluded_reason"].fillna("")
    display["quality_ok"] = display["quality_ok"].map(lambda value: "yes" if int(value) else "no")
    display = display[
        [
            "ticker",
            "signal_date",
            "period_end_date",
            "quarters_in_decline",
            "rev_yoy",
            "eps_yoy",
            "revenue_delta",
            "eps_delta",
            "rev_acceleration",
            "eps_acceleration",
            "surprise_rev",
            "surprise_eps",
            "ocf_coverage_ratio",
            "turnaround_strength",
            "signal_score",
            "signal_rank",
            "quality_ok",
            "excluded_reason",
        ]
    ]
    print(display.to_string(index=False))
    if not include_low_quality:
        counts = db.signal_counts(connection, signal_date=signal_date)
        hidden = counts["total"] - counts["quality"]
        if hidden > 0:
            print(f"\nShowing {counts['quality']} quality-passing signals out of {counts['total']} total. Use --include-low-quality to see all.")
    return 0


def _compute_quality_signals(connection, quiet: bool = False) -> int:
    from .signals import build_quality_signal_records, compute_metrics_frame

    fundamentals = db.fundamentals_frame(connection)
    if fundamentals.empty:
        if not quiet:
            print("No fundamentals available. Run refresh-fundamentals first.", file=sys.stderr)
        return 1
    metrics = compute_metrics_frame(fundamentals)
    signal_rows = build_quality_signal_records(metrics)
    db.replace_quality_signals(connection, signal_rows)
    if not quiet:
        print(f"Stored {len(signal_rows)} quality signals")
    return 0


def _list_quality_signals(
    connection,
    signal_date: Optional[str],
    limit: int,
) -> int:
    def _format_percent(value: object) -> str:
        if value is None:
            return ""
        if isinstance(value, float) and value != value:
            return ""
        return f"{float(value):.2%}"

    frame = db.ranked_quality_signals_frame(connection, signal_date=signal_date, limit=limit)
    if frame.empty:
        print("No quality signals found")
        return 0
    display = frame.copy()
    details = display["details_json"].map(lambda value: json.loads(value) if value else {})
    display["data_warnings"] = details.map(lambda item: item.get("data_warnings"))
    for column in (
        "revenue_ttm_growth",
        "gross_margin",
        "gross_margin_change",
        "dilution_yoy",
        "receivables_gap",
        "inventory_gap",
        "signal_score",
    ):
        display[column] = display[column].map(_format_percent)
    display["ocf_coverage_ratio"] = display["ocf_coverage_ratio"].map(_format_decimal)
    display["debt_to_equity"] = display["debt_to_equity"].map(_format_decimal)
    display["data_warnings"] = display["data_warnings"].fillna("")
    display = display[
        [
            "ticker",
            "signal_date",
            "period_end_date",
            "revenue_ttm_growth",
            "gross_margin",
            "gross_margin_change",
            "ocf_coverage_ratio",
            "debt_to_equity",
            "dilution_yoy",
            "receivables_gap",
            "inventory_gap",
            "signal_score",
            "signal_rank",
            "data_warnings",
        ]
    ]
    print(display.to_string(index=False))
    return 0


def _compute_risk_flags(connection, quiet: bool = False) -> int:
    from .signals import build_risk_flag_records, compute_metrics_frame

    fundamentals = db.fundamentals_frame(connection)
    if fundamentals.empty:
        if not quiet:
            print("No fundamentals available. Run refresh-fundamentals first.", file=sys.stderr)
        return 1
    metrics = compute_metrics_frame(fundamentals)
    flag_rows = build_risk_flag_records(metrics)
    db.replace_risk_flags(connection, flag_rows)
    if not quiet:
        print(f"Stored {len(flag_rows)} risk flags")
    return 0


def _list_risk_flags(
    connection,
    signal_date: Optional[str],
    limit: int,
) -> int:
    def _format_percent(value: object) -> str:
        if value is None:
            return ""
        if isinstance(value, float) and value != value:
            return ""
        return f"{float(value):.2%}"

    frame = db.ranked_risk_flags_frame(connection, signal_date=signal_date, limit=limit)
    if frame.empty:
        print("No risk flags found")
        return 0
    display = frame.copy()
    details = display["details_json"].map(lambda value: json.loads(value) if value else {})
    display["flag_reasons"] = details.map(lambda item: ", ".join(item.get("flag_reasons", [])))
    display["data_warnings"] = details.map(lambda item: ", ".join(item.get("data_warnings", [])))
    for column in ("dilution_yoy", "receivables_gap", "inventory_gap", "gross_margin_change"):
        display[column] = display[column].map(_format_percent)
    display["ocf_coverage_ratio"] = display["ocf_coverage_ratio"].map(_format_decimal)
    display["debt_to_equity"] = display["debt_to_equity"].map(_format_decimal)
    display["risk_score"] = display["risk_score"].map(_format_decimal)
    display["data_warnings"] = display["data_warnings"].fillna("")
    display = display[
        [
            "ticker",
            "signal_date",
            "period_end_date",
            "flag_count",
            "risk_score",
            "ocf_coverage_ratio",
            "debt_to_equity",
            "dilution_yoy",
            "receivables_gap",
            "inventory_gap",
            "gross_margin_change",
            "flag_reasons",
            "data_warnings",
        ]
    ]
    print(display.to_string(index=False))
    return 0


def _list_shortlist(
    connection,
    signal_date: Optional[str],
    limit: int,
    max_risk_score: float,
    include_flagged: bool,
    clean: bool,
) -> int:
    def _format_percent(value: object) -> str:
        if value is None:
            return ""
        if isinstance(value, float) and value != value:
            return ""
        return f"{float(value):.2%}"

    full_frame = db.quality_shortlist_frame(
        connection,
        signal_date=signal_date,
        limit=10_000,
        max_risk_score=max_risk_score,
        include_flagged=include_flagged,
    )
    if full_frame.empty:
        print("No shortlist names found")
        return 0
    display = full_frame.copy()
    quality_details = display["quality_details_json"].map(_json_object_or_empty)
    risk_details = display["risk_details_json"].map(_json_object_or_empty)
    display["quality_warnings"] = quality_details.map(lambda item: item.get("data_warnings"))
    display["risk_reasons"] = risk_details.map(lambda item: ", ".join(item.get("flag_reasons", [])))
    display["risk_warnings"] = risk_details.map(lambda item: ", ".join(item.get("data_warnings", [])))
    if clean:
        display = display[
            display.apply(
                lambda row: _is_clean_shortlist_row(row["quality_warnings"], row["risk_warnings"]),
                axis=1,
            )
        ].copy()
    frame = display.head(limit).copy()
    if frame.empty:
        print("No shortlist names found")
        return 0
    for column in ("revenue_ttm_growth", "gross_margin", "gross_margin_change", "quality_score"):
        frame[column] = frame[column].map(_format_percent)
    frame["ocf_coverage_ratio"] = frame["ocf_coverage_ratio"].map(_format_decimal)
    frame["debt_to_equity"] = frame["debt_to_equity"].map(_format_decimal)
    frame["risk_score"] = frame["risk_score"].map(_format_decimal)
    frame["flag_count"] = frame["flag_count"].fillna("").map(lambda value: "" if value == "" else int(value))
    frame["quality_warnings"] = frame["quality_warnings"].fillna("")
    frame["risk_reasons"] = frame["risk_reasons"].fillna("")
    frame["risk_warnings"] = frame["risk_warnings"].fillna("")
    frame = frame[
        [
            "ticker",
            "signal_date",
            "period_end_date",
            "quality_rank",
            "quality_score",
            "revenue_ttm_growth",
            "gross_margin",
            "gross_margin_change",
            "ocf_coverage_ratio",
            "debt_to_equity",
            "flag_count",
            "risk_score",
            "risk_reasons",
            "quality_warnings",
            "risk_warnings",
        ]
    ]
    print(frame.to_string(index=False))
    if not include_flagged:
        all_quality = db.ranked_quality_signals_frame(connection, signal_date=signal_date, limit=10_000)
        shortlist_total = len(display)
        hidden = max(len(all_quality) - shortlist_total, 0)
        clean_removed = max(len(full_frame) - shortlist_total, 0)
        if hidden > 0:
            message = (
                f"\nShowing {min(len(frame), shortlist_total)} of {shortlist_total} shortlist names out of {len(all_quality)} quality signals. "
                "Use --include-flagged or raise --max-risk-score to inspect the filtered names."
            )
            if clean and clean_removed > 0:
                message += f" Clean mode removed {clean_removed} names with unreliable dilution warnings."
            print(message)
        elif clean and clean_removed > 0:
            print(f"\nClean mode removed {clean_removed} shortlist names with unreliable dilution warnings.")
    return 0


def _is_clean_shortlist_row(quality_warnings: object, risk_warnings: object) -> bool:
    blocked = {"unreliable_dilution"}
    return not (_warning_tokens(quality_warnings) & blocked or _warning_tokens(risk_warnings) & blocked)


def _json_object_or_empty(value: object) -> dict:
    if value is None:
        return {}
    if isinstance(value, float) and value != value:
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, (bytes, bytearray)):
        value = value.decode("utf-8")
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return {}
        try:
            loaded = json.loads(stripped)
        except json.JSONDecodeError:
            return {}
        return loaded if isinstance(loaded, dict) else {}
    return {}


def _warning_tokens(value: object) -> set[str]:
    if value is None:
        return set()
    if isinstance(value, float) and value != value:
        return set()
    if isinstance(value, str):
        return {token.strip() for token in value.split(",") if token.strip()}
    return set()


def _resolve_ciks(
    connection,
    tickers: Optional[Sequence[str]],
    limit: Optional[int],
    recent_days: Optional[int],
    offset: int = 0,
) -> List[int]:
    if recent_days is not None:
        recent = db.recent_filing_ciks(connection, recent_days)
        if tickers:
            ticker_ciks = set(db.list_company_ciks(connection, tickers=tickers))
            filtered = [cik for cik in recent if cik in ticker_ciks]
            if offset:
                filtered = filtered[offset:]
            return filtered[:limit] if limit is not None else filtered
        if offset:
            recent = recent[offset:]
        if limit is not None:
            return recent[:limit]
        return recent
    return db.list_company_ciks(connection, tickers=tickers, limit=limit, offset=offset)


def _format_eta(seconds: float) -> str:
    rounded = max(int(seconds), 0)
    minutes, secs = divmod(rounded, 60)
    hours, mins = divmod(minutes, 60)
    if hours:
        return f"{hours}h {mins}m"
    if mins:
        return f"{mins}m {secs}s"
    return f"{secs}s"


def _format_number(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value != value:
        return ""
    return f"{float(value):,.0f}"


def _format_decimal(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value != value:
        return ""
    return f"{float(value):.2f}"


if __name__ == "__main__":
    raise SystemExit(main())
