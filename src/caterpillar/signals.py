"""Derived metrics and turnaround signal generation."""

from datetime import date
import json
from typing import Dict, List, Optional

import pandas as pd

from .config import (
    EPS_BASE_MIN,
    EPS_DELTA_MIN,
    EPS_YOY_CAP,
    FCF_TTM_MIN,
    GM_TOLERANCE,
    OCF_COVER_MIN,
    QUALITY_DEBT_TO_EQUITY_MAX,
    QUALITY_DILUTION_DATA_MAX,
    QUALITY_DILUTION_MAX,
    QUALITY_GROSS_MARGIN_TOLERANCE,
    QUALITY_OCF_COVER_MIN,
    QUALITY_REVENUE_TTM_MIN,
    QUALITY_REVENUE_TTM_PREV_MIN,
    QUALITY_REVENUE_TTM_GROWTH_MIN,
    QUALITY_WORKING_CAPITAL_GAP_MAX,
    RISK_DEBT_TO_EQUITY_MIN,
    RISK_DILUTION_MIN,
    RISK_GROSS_MARGIN_DROP_MIN,
    RISK_OCF_COVER_MAX,
    RISK_WORKING_CAPITAL_GAP_MIN,
    REV_BASE_MIN,
    REV_DELTA_MIN,
    REVENUE_TTM_MIN,
    REV_YOY_CAP,
    SIGNAL_MAX_FILED_AGE_DAYS,
    SIGNAL_MAX_PERIOD_AGE_DAYS,
)


NUMERIC_COLUMNS = [
    "revenue",
    "eps_basic",
    "net_income",
    "ocf",
    "capex",
    "cash",
    "total_debt",
    "total_equity",
    "gross_profit",
    "accounts_receivable",
    "inventory",
    "diluted_shares",
]


def compute_metrics_frame(fundamentals: pd.DataFrame) -> pd.DataFrame:
    if fundamentals.empty:
        return pd.DataFrame()

    frame = fundamentals.copy()
    frame["period_end_date"] = pd.to_datetime(frame["period_end_date"])
    if "filed_date" not in frame.columns:
        frame["filed_date"] = pd.NaT
    frame["filed_date"] = pd.to_datetime(frame["filed_date"], errors="coerce")
    for column in NUMERIC_COLUMNS:
        if column not in frame.columns:
            frame[column] = pd.NA
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.sort_values(["cik", "period_end_date"])

    groups = []
    for _, group in frame.groupby("cik", sort=False):
        ordered = group.copy().sort_values("period_end_date")
        ordered["revenue_prev_year"] = ordered["revenue"].shift(4)
        ordered["eps_prev_year"] = ordered["eps_basic"].shift(4)
        ordered["revenue_delta"] = ordered["revenue"] - ordered["revenue_prev_year"]
        ordered["eps_delta"] = ordered["eps_basic"] - ordered["eps_prev_year"]
        ordered["revenue_ttm"] = ordered["revenue"].rolling(4, min_periods=4).sum()
        ordered["revenue_ttm_prev"] = ordered["revenue_ttm"].shift(4)
        ordered["revenue_ttm_growth"] = _safe_change(ordered["revenue_ttm"], ordered["revenue_ttm_prev"])
        ordered["net_income_ttm"] = ordered["net_income"].rolling(4, min_periods=4).sum()
        ordered["valid_rev_base"] = ordered["revenue_prev_year"] >= REV_BASE_MIN
        ordered["valid_eps_base"] = ordered["eps_prev_year"].abs() >= EPS_BASE_MIN
        ordered["rev_yoy_raw"] = _safe_yoy(ordered["revenue"], ordered["valid_rev_base"])
        ordered["eps_yoy_raw"] = _safe_yoy(ordered["eps_basic"], ordered["valid_eps_base"])
        ordered["rev_yoy"] = _cap_series(ordered["rev_yoy_raw"], REV_YOY_CAP)
        ordered["eps_yoy"] = _cap_series(ordered["eps_yoy_raw"], EPS_YOY_CAP)
        ordered["rev_prev_3_avg"] = ordered["rev_yoy"].shift(1).rolling(3, min_periods=3).mean()
        ordered["eps_prev_3_avg"] = ordered["eps_yoy"].shift(1).rolling(3, min_periods=3).mean()
        ordered["rev_prev_4_avg"] = ordered["rev_yoy"].shift(1).rolling(4, min_periods=4).mean()
        ordered["eps_prev_4_avg"] = ordered["eps_yoy"].shift(1).rolling(4, min_periods=4).mean()
        ordered["rev_acceleration"] = ordered["rev_yoy"] - ordered["rev_prev_3_avg"]
        ordered["eps_acceleration"] = ordered["eps_yoy"] - ordered["eps_prev_3_avg"]
        ordered["surprise_rev"] = ordered["rev_yoy"] - ordered["rev_prev_4_avg"]
        ordered["surprise_eps"] = ordered["eps_yoy"] - ordered["eps_prev_4_avg"]
        equity = ordered["total_equity"].mask(ordered["total_equity"] == 0)
        revenue = ordered["revenue"].mask(ordered["revenue"] == 0)
        revenue_ttm = ordered["revenue_ttm"].mask(ordered["revenue_ttm"] == 0)
        net_income_ttm = ordered["net_income_ttm"].mask(ordered["net_income_ttm"].abs() == 0)
        ordered["debt_to_equity"] = ordered["total_debt"] / equity
        ordered["ocf_ttm"] = ordered["ocf"].rolling(4, min_periods=4).sum()
        ordered["fcf_ttm"] = (ordered["ocf"] - ordered["capex"]).rolling(4, min_periods=4).sum()
        ordered["gross_margin"] = ordered["gross_profit"] / revenue
        ordered["gross_margin_prev_avg"] = ordered["gross_margin"].shift(1).rolling(4, min_periods=3).mean()
        ordered["gross_margin_change"] = ordered["gross_margin"] - ordered["gross_margin_prev_avg"]
        ordered["ocf_margin"] = ordered["ocf_ttm"] / revenue_ttm
        ordered["ocf_coverage_ratio"] = ordered["ocf_ttm"] / net_income_ttm.abs()
        ordered["accounts_receivable_prev_year"] = ordered["accounts_receivable"].shift(4)
        ordered["inventory_prev_year"] = ordered["inventory"].shift(4)
        ordered["diluted_shares_prev_year"] = ordered["diluted_shares"].shift(4)
        ordered["receivables_yoy"] = _safe_change(ordered["accounts_receivable"], ordered["accounts_receivable_prev_year"])
        ordered["inventory_yoy"] = _safe_change(ordered["inventory"], ordered["inventory_prev_year"])
        ordered["dilution_yoy"] = _safe_change(ordered["diluted_shares"], ordered["diluted_shares_prev_year"])
        ordered["receivables_gap"] = ordered["receivables_yoy"] - ordered["rev_yoy"]
        ordered["inventory_gap"] = ordered["inventory_yoy"] - ordered["rev_yoy"]
        groups.append(ordered)

    return pd.concat(groups, ignore_index=True)


def metrics_records_from_frame(metrics: pd.DataFrame) -> List[Dict[str, object]]:
    if metrics.empty:
        return []

    records = []
    for _, row in metrics.iterrows():
        records.append(
            {
                "cik": int(row["cik"]),
                "period_end_date": row["period_end_date"].date().isoformat(),
                "fiscal_year": int(row["fiscal_year"]),
                "fiscal_period": str(row["fiscal_period"]),
                "rev_yoy": _clean_value(row["rev_yoy"]),
                "eps_yoy": _clean_value(row["eps_yoy"]),
                "rev_yoy_prev_avg": _clean_value(row["rev_prev_4_avg"]),
                "eps_yoy_prev_avg": _clean_value(row["eps_prev_4_avg"]),
                "debt_to_equity": _clean_value(row["debt_to_equity"]),
                "ocf_ttm": _clean_value(row["ocf_ttm"]),
                "fcf_ttm": _clean_value(row["fcf_ttm"]),
                "gross_margin": _clean_value(row["gross_margin"]),
            }
        )
    return records


def build_signal_records(
    metrics: pd.DataFrame,
    signal_date: Optional[date] = None,
) -> List[Dict[str, object]]:
    if metrics.empty:
        return []

    as_of = signal_date or date.today()
    raw_signals = []
    for _, group in metrics.groupby("cik", sort=False):
        ordered = group.copy().sort_values("period_end_date")
        if len(ordered) < 8:
            continue
        last = ordered.iloc[-1]
        prior = ordered.iloc[-5:-1]
        if prior.empty:
            continue
        if not _passes_freshness(last, as_of):
            continue

        rev_streak = _max_consecutive_negatives(prior["rev_yoy"])
        eps_streak = _max_consecutive_negatives(prior["eps_yoy"])
        quarters_in_decline = max(rev_streak, eps_streak)

        has_material_bases = bool(last["valid_rev_base"]) and bool(last["valid_eps_base"])
        has_growth_recovery = _is_greater_than(last["rev_yoy"], 0.05) and (
            _is_greater_than(last["eps_yoy"], 0.0) or _is_greater_than(last["eps_delta"], 0.0)
        )
        has_acceleration = _is_greater_than(last["rev_acceleration"], 0.15)
        has_absolute_improvement = _is_greater_than(last["revenue_delta"], REV_DELTA_MIN) and _is_greater_than(
            last["eps_delta"], EPS_DELTA_MIN
        )
        has_scale = _is_greater_than(last["revenue_ttm"], REVENUE_TTM_MIN)
        condition_a = quarters_in_decline >= 3
        if not all((condition_a, has_material_bases, has_growth_recovery, has_acceleration, has_absolute_improvement, has_scale)):
            continue

        quality_reasons: List[str] = []
        if not _is_greater_than(last["ocf_ttm"], 0.0):
            quality_reasons.append("ocf_ttm<=0")
        if not _is_greater_than(last["fcf_ttm"], FCF_TTM_MIN):
            quality_reasons.append("fcf_ttm<=0")
        if not pd.isna(last["debt_to_equity"]) and float(last["debt_to_equity"]) > 1.5:
            quality_reasons.append("debt_to_equity>1.5")
        if not (
            pd.isna(last["gross_margin"])
            or pd.isna(last["gross_margin_prev_avg"])
            or float(last["gross_margin"]) >= float(last["gross_margin_prev_avg"]) - GM_TOLERANCE
        ):
            quality_reasons.append("gross_margin_deterioration")
        if (
            not pd.isna(last["net_income_ttm"])
            and float(last["net_income_ttm"]) > 0
            and not pd.isna(last["ocf_coverage_ratio"])
            and float(last["ocf_coverage_ratio"]) < OCF_COVER_MIN
        ):
            quality_reasons.append("ocf_coverage<0.8")
        quality_ok = not quality_reasons

        turnaround_strength = _clean_value(last["rev_acceleration"])
        eps_acceleration = _clean_value(last["eps_acceleration"])
        surprise_rev = _clean_value(last["surprise_rev"])
        surprise_eps = _clean_value(last["surprise_eps"])
        signal_score = (
            0.60 * max(turnaround_strength or 0.0, 0.0)
            + 0.25 * max(eps_acceleration or 0.0, 0.0)
            + 0.15 * max(surprise_rev or 0.0, 0.0)
        )

        raw_signals.append(
            {
                "cik": int(last["cik"]),
                "ticker": str(last["ticker"]),
                "signal_date": as_of.isoformat(),
                "period_end_date": last["period_end_date"].date().isoformat(),
                "quarters_in_decline": quarters_in_decline,
                "rev_yoy": _clean_value(last["rev_yoy"]),
                "eps_yoy": _clean_value(last["eps_yoy"]),
                "turnaround_strength": turnaround_strength,
                "signal_score": signal_score,
                "quality_ok": 1 if quality_ok else 0,
                "signal_rank": None,
                "details_json": json.dumps(
                    {
                        "rev_yoy_raw": _clean_value(last["rev_yoy_raw"]),
                        "eps_yoy_raw": _clean_value(last["eps_yoy_raw"]),
                        "revenue_delta": _clean_value(last["revenue_delta"]),
                        "eps_delta": _clean_value(last["eps_delta"]),
                        "revenue_ttm": _clean_value(last["revenue_ttm"]),
                        "rev_acceleration": turnaround_strength,
                        "eps_acceleration": eps_acceleration,
                        "surprise_rev": surprise_rev,
                        "surprise_eps": surprise_eps,
                        "rev_yoy_prev_avg": _clean_value(last["rev_prev_4_avg"]),
                        "eps_yoy_prev_avg": _clean_value(last["eps_prev_4_avg"]),
                        "debt_to_equity": _clean_value(last["debt_to_equity"]),
                        "ocf_ttm": _clean_value(last["ocf_ttm"]),
                        "fcf_ttm": _clean_value(last["fcf_ttm"]),
                        "gross_margin": _clean_value(last["gross_margin"]),
                        "gross_margin_prev_avg": _clean_value(last["gross_margin_prev_avg"]),
                        "ocf_coverage_ratio": _clean_value(last["ocf_coverage_ratio"]),
                        "excluded_reason": ", ".join(quality_reasons) if quality_reasons else None,
                    },
                    sort_keys=True,
                ),
            }
        )

    raw_signals.sort(
        key=lambda record: (
            -int(record["quality_ok"]),
            -float(record["signal_score"]),
            -float(record["turnaround_strength"] or 0.0),
            str(record["ticker"]),
        )
    )
    for index, record in enumerate(raw_signals, start=1):
        record["signal_rank"] = index
    return raw_signals


def build_quality_signal_records(
    metrics: pd.DataFrame,
    signal_date: Optional[date] = None,
) -> List[Dict[str, object]]:
    if metrics.empty:
        return []

    as_of = signal_date or date.today()
    raw_signals = []
    for _, group in metrics.groupby("cik", sort=False):
        ordered = group.copy().sort_values("period_end_date")
        if len(ordered) < 8:
            continue
        last = ordered.iloc[-1]
        if not _passes_freshness(last, as_of):
            continue

        failure_reasons: List[str] = []
        warnings: List[str] = []

        if not _is_greater_than(last["revenue_ttm"], QUALITY_REVENUE_TTM_MIN):
            failure_reasons.append("revenue_ttm_below_min")
        if not _is_greater_than(last["revenue_ttm_prev"], QUALITY_REVENUE_TTM_PREV_MIN):
            failure_reasons.append("revenue_ttm_prev_below_min")
        if not _is_greater_than(last["revenue_ttm_growth"], QUALITY_REVENUE_TTM_GROWTH_MIN):
            failure_reasons.append("revenue_ttm_growth_below_min")
        if not _is_greater_than(last["net_income_ttm"], 0.0):
            failure_reasons.append("net_income_ttm<=0")
        if not _is_greater_than(last["ocf_ttm"], 0.0):
            failure_reasons.append("ocf_ttm<=0")
        if not _is_greater_than(last["ocf_coverage_ratio"], QUALITY_OCF_COVER_MIN):
            failure_reasons.append("ocf_coverage_below_min")
        if not _is_greater_than(last["total_equity"], 0.0):
            failure_reasons.append("equity<=0")
        if pd.isna(last["debt_to_equity"]) or float(last["debt_to_equity"]) < 0.0 or float(last["debt_to_equity"]) > QUALITY_DEBT_TO_EQUITY_MAX:
            failure_reasons.append("debt_to_equity_above_max")
        if (
            pd.isna(last["gross_margin"])
            or pd.isna(last["gross_margin_prev_avg"])
            or float(last["gross_margin"]) < float(last["gross_margin_prev_avg"]) - QUALITY_GROSS_MARGIN_TOLERANCE
        ):
            failure_reasons.append("gross_margin_below_baseline")

        if pd.isna(last["dilution_yoy"]):
            warnings.append("missing_dilution")
        elif abs(float(last["dilution_yoy"])) > QUALITY_DILUTION_DATA_MAX:
            warnings.append("unreliable_dilution")
        elif float(last["dilution_yoy"]) > QUALITY_DILUTION_MAX:
            failure_reasons.append("dilution_above_max")

        if pd.isna(last["receivables_gap"]):
            warnings.append("missing_receivables_gap")
        elif float(last["receivables_gap"]) > QUALITY_WORKING_CAPITAL_GAP_MAX:
            failure_reasons.append("receivables_gap_above_max")

        if pd.isna(last["inventory_gap"]):
            warnings.append("missing_inventory_gap")
        elif float(last["inventory_gap"]) > QUALITY_WORKING_CAPITAL_GAP_MAX:
            failure_reasons.append("inventory_gap_above_max")

        if failure_reasons:
            continue

        revenue_ttm_growth = _clean_value(last["revenue_ttm_growth"])
        gross_margin = _clean_value(last["gross_margin"])
        gross_margin_change = _clean_value(last["gross_margin_change"])
        ocf_coverage_ratio = _clean_value(last["ocf_coverage_ratio"])
        debt_to_equity = _clean_value(last["debt_to_equity"])
        dilution_yoy = _clean_value(last["dilution_yoy"])
        receivables_gap = _clean_value(last["receivables_gap"])
        inventory_gap = _clean_value(last["inventory_gap"])
        leverage_component = 0.0 if debt_to_equity is None else max(QUALITY_DEBT_TO_EQUITY_MAX - debt_to_equity, 0.0)
        if dilution_yoy is None or abs(dilution_yoy) > QUALITY_DILUTION_DATA_MAX:
            dilution_component = QUALITY_DILUTION_MAX * 0.5
        else:
            dilution_component = max(QUALITY_DILUTION_MAX - max(dilution_yoy, 0.0), 0.0)
        signal_score = (
            0.35 * max(revenue_ttm_growth or 0.0, 0.0)
            + 0.20 * max(gross_margin_change or 0.0, 0.0)
            + 0.20 * min(max((ocf_coverage_ratio or 0.0) - QUALITY_OCF_COVER_MIN, 0.0), 1.0)
            + 0.15 * leverage_component
            + 0.10 * dilution_component
        )

        raw_signals.append(
            {
                "cik": int(last["cik"]),
                "ticker": str(last["ticker"]),
                "signal_date": as_of.isoformat(),
                "period_end_date": last["period_end_date"].date().isoformat(),
                "revenue_ttm_growth": revenue_ttm_growth,
                "gross_margin": gross_margin,
                "gross_margin_change": gross_margin_change,
                "ocf_coverage_ratio": ocf_coverage_ratio,
                "debt_to_equity": debt_to_equity,
                "dilution_yoy": dilution_yoy,
                "receivables_gap": receivables_gap,
                "inventory_gap": inventory_gap,
                "signal_score": signal_score,
                "signal_rank": None,
                "details_json": json.dumps(
                    {
                        "revenue_ttm": _clean_value(last["revenue_ttm"]),
                        "net_income_ttm": _clean_value(last["net_income_ttm"]),
                        "ocf_ttm": _clean_value(last["ocf_ttm"]),
                        "gross_margin_prev_avg": _clean_value(last["gross_margin_prev_avg"]),
                        "rev_yoy": _clean_value(last["rev_yoy"]),
                        "receivables_yoy": _clean_value(last["receivables_yoy"]),
                        "inventory_yoy": _clean_value(last["inventory_yoy"]),
                        "data_warnings": ", ".join(warnings) if warnings else None,
                    },
                    sort_keys=True,
                ),
            }
        )

    raw_signals.sort(
        key=lambda record: (
            -float(record["signal_score"]),
            -float(record["revenue_ttm_growth"] or 0.0),
            str(record["ticker"]),
        )
    )
    for index, record in enumerate(raw_signals, start=1):
        record["signal_rank"] = index
    return raw_signals


def build_risk_flag_records(
    metrics: pd.DataFrame,
    signal_date: Optional[date] = None,
) -> List[Dict[str, object]]:
    if metrics.empty:
        return []

    as_of = signal_date or date.today()
    raw_flags = []
    for _, group in metrics.groupby("cik", sort=False):
        ordered = group.copy().sort_values("period_end_date")
        if len(ordered) < 4:
            continue
        last = ordered.iloc[-1]
        if not _passes_freshness(last, as_of):
            continue

        flag_reasons: List[str] = []
        warnings: List[str] = []
        risk_score = 0.0

        if _is_greater_than(last["net_income_ttm"], 0.0) and not _is_greater_than(last["ocf_ttm"], 0.0):
            flag_reasons.append("earnings_not_cash")
            risk_score += 1.25
        elif (
            _is_greater_than(last["net_income_ttm"], 0.0)
            and not pd.isna(last["ocf_coverage_ratio"])
            and float(last["ocf_coverage_ratio"]) < RISK_OCF_COVER_MAX
        ):
            flag_reasons.append("weak_cash_conversion")
            risk_score += 0.90 + min(RISK_OCF_COVER_MAX - float(last["ocf_coverage_ratio"]), 1.0)

        if not pd.isna(last["fcf_ttm"]) and float(last["fcf_ttm"]) < 0.0:
            flag_reasons.append("negative_fcf")
            denominator = max(abs(float(last["revenue_ttm"])) if not pd.isna(last["revenue_ttm"]) else 0.0, 1.0)
            risk_score += 0.75 + min(abs(float(last["fcf_ttm"])) / denominator, 1.0)

        if (
            pd.isna(last["total_equity"])
            or float(last["total_equity"]) <= 0.0
            or (not pd.isna(last["debt_to_equity"]) and float(last["debt_to_equity"]) >= RISK_DEBT_TO_EQUITY_MIN)
        ):
            flag_reasons.append("leverage_stress")
            if pd.isna(last["debt_to_equity"]) or pd.isna(last["total_equity"]) or float(last["total_equity"]) <= 0.0:
                risk_score += 1.25
            else:
                risk_score += 1.00 + min(float(last["debt_to_equity"]) - RISK_DEBT_TO_EQUITY_MIN, 2.0)

        if pd.isna(last["dilution_yoy"]):
            warnings.append("missing_dilution")
        elif abs(float(last["dilution_yoy"])) > QUALITY_DILUTION_DATA_MAX:
            warnings.append("unreliable_dilution")
        elif float(last["dilution_yoy"]) >= RISK_DILUTION_MIN:
            flag_reasons.append("dilution_spike")
            risk_score += 0.70 + min(float(last["dilution_yoy"]) - RISK_DILUTION_MIN, 0.5)

        if pd.isna(last["receivables_gap"]):
            warnings.append("missing_receivables_gap")
        elif float(last["receivables_gap"]) >= RISK_WORKING_CAPITAL_GAP_MIN:
            flag_reasons.append("receivables_build")
            risk_score += 0.60 + min(float(last["receivables_gap"]) - RISK_WORKING_CAPITAL_GAP_MIN, 0.5)

        if pd.isna(last["inventory_gap"]):
            warnings.append("missing_inventory_gap")
        elif float(last["inventory_gap"]) >= RISK_WORKING_CAPITAL_GAP_MIN:
            flag_reasons.append("inventory_build")
            risk_score += 0.60 + min(float(last["inventory_gap"]) - RISK_WORKING_CAPITAL_GAP_MIN, 0.5)

        if (
            not pd.isna(last["gross_margin_change"])
            and float(last["gross_margin_change"]) <= -RISK_GROSS_MARGIN_DROP_MIN
        ):
            flag_reasons.append("margin_compression")
            risk_score += 0.60 + min(abs(float(last["gross_margin_change"])) - RISK_GROSS_MARGIN_DROP_MIN, 0.5)

        if not flag_reasons:
            continue

        raw_flags.append(
            {
                "cik": int(last["cik"]),
                "ticker": str(last["ticker"]),
                "signal_date": as_of.isoformat(),
                "period_end_date": last["period_end_date"].date().isoformat(),
                "flag_count": len(flag_reasons),
                "risk_score": risk_score,
                "ocf_coverage_ratio": _clean_value(last["ocf_coverage_ratio"]),
                "debt_to_equity": _clean_value(last["debt_to_equity"]),
                "dilution_yoy": _clean_value(last["dilution_yoy"]),
                "receivables_gap": _clean_value(last["receivables_gap"]),
                "inventory_gap": _clean_value(last["inventory_gap"]),
                "gross_margin_change": _clean_value(last["gross_margin_change"]),
                "details_json": json.dumps(
                    {
                        "flag_reasons": flag_reasons,
                        "data_warnings": warnings,
                        "net_income_ttm": _clean_value(last["net_income_ttm"]),
                        "ocf_ttm": _clean_value(last["ocf_ttm"]),
                        "fcf_ttm": _clean_value(last["fcf_ttm"]),
                        "revenue_ttm": _clean_value(last["revenue_ttm"]),
                        "gross_margin": _clean_value(last["gross_margin"]),
                        "gross_margin_prev_avg": _clean_value(last["gross_margin_prev_avg"]),
                    },
                    sort_keys=True,
                ),
            }
        )

    raw_flags.sort(
        key=lambda record: (
            -float(record["risk_score"]),
            -int(record["flag_count"]),
            str(record["ticker"]),
        )
    )
    return raw_flags


def _safe_yoy(series: pd.Series, valid_base: pd.Series) -> pd.Series:
    previous = series.shift(4)
    denominator = previous.abs().mask(previous.abs() == 0)
    yoy = (series - previous) / denominator
    return yoy.where(valid_base)


def _safe_change(current: pd.Series, previous: pd.Series) -> pd.Series:
    denominator = previous.abs().mask(previous.abs() == 0)
    return ((current - previous) / denominator).where(previous.abs() > 0)


def _cap_series(series: pd.Series, cap: float) -> pd.Series:
    return series.clip(lower=-cap, upper=cap)


def _passes_freshness(row: pd.Series, as_of: date) -> bool:
    as_of_ts = pd.Timestamp(as_of)
    period_end = row.get("period_end_date")
    if not pd.isna(period_end):
        period_age = (as_of_ts - period_end).days
        if period_age > SIGNAL_MAX_PERIOD_AGE_DAYS:
            return False
    filed_date = row.get("filed_date")
    if not pd.isna(filed_date):
        filed_age = (as_of_ts - filed_date).days
        if filed_age > SIGNAL_MAX_FILED_AGE_DAYS:
            return False
    return True


def _max_consecutive_negatives(series: pd.Series) -> int:
    longest = 0
    current = 0
    for value in series.fillna(0):
        if value < 0:
            current += 1
            longest = max(longest, current)
        else:
            current = 0
    return longest


def _is_greater_than(value: object, threshold: float) -> bool:
    if pd.isna(value):
        return False
    return float(value) >= threshold


def _clean_value(value: object) -> Optional[float]:
    if pd.isna(value):
        return None
    return float(value)
