"""CompanyFacts normalization into quarterly fundamentals."""

from dataclasses import dataclass
from datetime import date
from typing import Dict, Iterable, List, Optional, Tuple


QUARTERS = ("Q1", "Q2", "Q3", "Q4")


@dataclass(frozen=True)
class ConceptSpec:
    tags: Tuple[str, ...]
    unit_kind: str
    fact_kind: str


@dataclass(frozen=True)
class FactCandidate:
    fy: int
    fp: str
    form: str
    end: str
    filed: str
    value: float
    duration_days: Optional[int] = None


@dataclass(frozen=True)
class SelectedFact:
    value: float
    period_end_date: str
    form_type: str
    filed_date: str


CONCEPTS: Dict[str, ConceptSpec] = {
    "revenue": ConceptSpec(
        tags=(
            "Revenues",
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "SalesRevenueNet",
        ),
        unit_kind="usd",
        fact_kind="duration",
    ),
    "eps_basic": ConceptSpec(
        tags=("EarningsPerShareBasic", "EarningsPerShareDiluted"),
        unit_kind="eps",
        fact_kind="duration",
    ),
    "net_income": ConceptSpec(
        tags=("NetIncomeLoss",),
        unit_kind="usd",
        fact_kind="duration",
    ),
    "ocf": ConceptSpec(
        tags=("NetCashProvidedByUsedInOperatingActivities",),
        unit_kind="usd",
        fact_kind="duration",
    ),
    "capex": ConceptSpec(
        tags=(
            "PaymentsToAcquirePropertyPlantAndEquipment",
            "PropertyPlantAndEquipmentAdditions",
        ),
        unit_kind="usd",
        fact_kind="duration",
    ),
    "cash": ConceptSpec(
        tags=("CashAndCashEquivalentsAtCarryingValue",),
        unit_kind="usd",
        fact_kind="instant",
    ),
    "total_debt": ConceptSpec(
        tags=(
            "LongTermDebtAndCapitalLeaseObligations",
            "LongTermDebtNoncurrent",
            "LongTermDebt",
        ),
        unit_kind="usd",
        fact_kind="instant",
    ),
    "total_equity": ConceptSpec(
        tags=(
            "StockholdersEquity",
            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        ),
        unit_kind="usd",
        fact_kind="instant",
    ),
    "gross_profit": ConceptSpec(
        tags=("GrossProfit",),
        unit_kind="usd",
        fact_kind="duration",
    ),
    "accounts_receivable": ConceptSpec(
        tags=(
            "AccountsReceivableNetCurrent",
            "ReceivablesNetCurrent",
        ),
        unit_kind="usd",
        fact_kind="instant",
    ),
    "inventory": ConceptSpec(
        tags=("InventoryNet",),
        unit_kind="usd",
        fact_kind="instant",
    ),
    "diluted_shares": ConceptSpec(
        tags=(
            "WeightedAverageNumberOfDilutedSharesOutstanding",
            "WeightedAverageNumberOfShareOutstandingBasicAndDiluted",
            "WeightedAverageNumberOfSharesOutstandingDiluted",
        ),
        unit_kind="shares",
        fact_kind="duration",
    ),
}


def extract_quarterly_fundamentals(
    cik: int,
    facts_json: Dict[str, object],
) -> List[Dict[str, object]]:
    rows: Dict[Tuple[int, str], Dict[str, object]] = {}
    facts = facts_json.get("facts", {})
    gaap = facts.get("us-gaap", {})

    for metric, spec in CONCEPTS.items():
        concept = _resolve_concept(gaap, spec.tags)
        if not concept:
            continue
        entries = _extract_candidates(concept, spec)
        if spec.fact_kind == "duration":
            selected = _normalize_duration_candidates(entries)
        else:
            selected = _normalize_instant_candidates(entries)
        for (fiscal_year, fiscal_period), fact in selected.items():
            row = rows.setdefault(
                (fiscal_year, fiscal_period),
                {
                    "cik": cik,
                    "fiscal_year": fiscal_year,
                    "fiscal_period": fiscal_period,
                    "period_end_date": fact.period_end_date,
                    "form_type": fact.form_type,
                    "filed_date": fact.filed_date,
                    "revenue": None,
                    "eps_basic": None,
                    "net_income": None,
                    "ocf": None,
                    "capex": None,
                    "cash": None,
                    "total_debt": None,
                    "total_equity": None,
                    "gross_profit": None,
                    "accounts_receivable": None,
                    "inventory": None,
                    "diluted_shares": None,
                },
            )
            row[metric] = fact.value
            if fact.filed_date > str(row["filed_date"]):
                row["filed_date"] = fact.filed_date
                row["form_type"] = fact.form_type
            if fact.period_end_date > str(row["period_end_date"]):
                row["period_end_date"] = fact.period_end_date

    output = list(rows.values())
    output.sort(key=lambda row: row["period_end_date"])
    return output


def _resolve_concept(
    gaap_facts: Dict[str, object],
    tags: Iterable[str],
) -> Optional[Dict[str, object]]:
    for tag in tags:
        concept = gaap_facts.get(tag)
        if concept and concept.get("units"):
            return concept
    return None


def _extract_candidates(
    concept: Dict[str, object],
    spec: ConceptSpec,
) -> List[FactCandidate]:
    unit_entries = _select_units(concept.get("units", {}), spec.unit_kind)
    candidates = []
    for entry in unit_entries:
        fy = entry.get("fy")
        fp = entry.get("fp")
        form = entry.get("form")
        end = entry.get("end")
        filed = entry.get("filed")
        value = entry.get("val")
        if fy is None or fp is None or form not in {"10-Q", "10-K"}:
            continue
        if end is None or filed is None or value is None:
            continue
        duration_days = None
        if spec.fact_kind == "duration":
            start = entry.get("start")
            if not start:
                continue
            duration_days = (_parse_date(end) - _parse_date(start)).days + 1
        candidates.append(
            FactCandidate(
                fy=int(fy),
                fp=str(fp),
                form=str(form),
                end=str(end),
                filed=str(filed),
                value=float(value),
                duration_days=duration_days,
            )
        )
    return candidates


def _select_units(
    units_map: Dict[str, List[Dict[str, object]]],
    unit_kind: str,
) -> List[Dict[str, object]]:
    if unit_kind == "usd":
        if "USD" in units_map:
            return units_map["USD"]
        for key, values in units_map.items():
            if key.upper().startswith("USD"):
                return values
    if unit_kind == "eps":
        for key, values in units_map.items():
            normalized = key.upper()
            if "USD" in normalized and "SHARES" in normalized:
                return values
        if "pure" in units_map:
            return units_map["pure"]
    if unit_kind == "shares":
        if "shares" in units_map:
            return units_map["shares"]
        for key, values in units_map.items():
            if "SHARES" in key.upper():
                return values
    return next(iter(units_map.values()), [])


def _normalize_duration_candidates(
    candidates: List[FactCandidate],
) -> Dict[Tuple[int, str], SelectedFact]:
    selected: Dict[Tuple[int, str], SelectedFact] = {}
    by_year: Dict[int, List[FactCandidate]] = {}
    for candidate in candidates:
        by_year.setdefault(candidate.fy, []).append(candidate)

    for fiscal_year, items in by_year.items():
        direct_quarters = {
            period: _best_duration_match(
                [item for item in items if item.fp == period],
                target_days=91,
                min_days=70,
                max_days=120,
            )
            for period in QUARTERS
        }
        ytd = {
            "Q1": _best_duration_match(
                [item for item in items if item.fp == "Q1"],
                target_days=91,
                min_days=70,
                max_days=120,
            ),
            "Q2": _best_duration_match(
                [item for item in items if item.fp == "Q2"],
                target_days=182,
                min_days=150,
                max_days=220,
            ),
            "Q3": _best_duration_match(
                [item for item in items if item.fp == "Q3"],
                target_days=273,
                min_days=240,
                max_days=320,
            ),
        }
        annual = _best_duration_match(
            [item for item in items if item.fp in {"FY", "Q4"}],
            target_days=365,
            min_days=300,
            max_days=380,
        )

        values: Dict[str, SelectedFact] = {}
        if direct_quarters["Q1"]:
            values["Q1"] = _to_selected_fact(direct_quarters["Q1"])
        elif ytd["Q1"]:
            values["Q1"] = _to_selected_fact(ytd["Q1"])

        if direct_quarters["Q2"]:
            values["Q2"] = _to_selected_fact(direct_quarters["Q2"])
        elif ytd["Q2"] and "Q1" in values:
            values["Q2"] = SelectedFact(
                value=ytd["Q2"].value - values["Q1"].value,
                period_end_date=ytd["Q2"].end,
                form_type=ytd["Q2"].form,
                filed_date=ytd["Q2"].filed,
            )

        if direct_quarters["Q3"]:
            values["Q3"] = _to_selected_fact(direct_quarters["Q3"])
        elif ytd["Q3"] and "Q1" in values and "Q2" in values:
            values["Q3"] = SelectedFact(
                value=ytd["Q3"].value - values["Q1"].value - values["Q2"].value,
                period_end_date=ytd["Q3"].end,
                form_type=ytd["Q3"].form,
                filed_date=ytd["Q3"].filed,
            )

        if direct_quarters["Q4"]:
            values["Q4"] = _to_selected_fact(direct_quarters["Q4"])
        elif annual and all(period in values for period in ("Q1", "Q2", "Q3")):
            values["Q4"] = SelectedFact(
                value=annual.value - values["Q1"].value - values["Q2"].value - values["Q3"].value,
                period_end_date=annual.end,
                form_type=annual.form,
                filed_date=annual.filed,
            )

        for period, fact in values.items():
            selected[(fiscal_year, period)] = fact

    return selected


def _normalize_instant_candidates(
    candidates: List[FactCandidate],
) -> Dict[Tuple[int, str], SelectedFact]:
    selected: Dict[Tuple[int, str], SelectedFact] = {}
    for candidate in candidates:
        fiscal_period = candidate.fp if candidate.fp in QUARTERS else "Q4" if candidate.fp == "FY" else None
        if fiscal_period is None:
            continue
        key = (candidate.fy, fiscal_period)
        existing = selected.get(key)
        if existing is None or candidate.filed > existing.filed_date:
            selected[key] = _to_selected_fact(candidate)
    return selected


def _best_duration_match(
    candidates: List[FactCandidate],
    target_days: int,
    min_days: int,
    max_days: int,
) -> Optional[FactCandidate]:
    filtered = [
        candidate
        for candidate in candidates
        if candidate.duration_days is not None
        and min_days <= candidate.duration_days <= max_days
    ]
    if not filtered:
        return None
    filtered.sort(
        key=lambda candidate: (
            abs(int(candidate.duration_days) - target_days),
            -_parse_date(candidate.filed).toordinal(),
        )
    )
    return filtered[0]


def _to_selected_fact(candidate: FactCandidate) -> SelectedFact:
    return SelectedFact(
        value=candidate.value,
        period_end_date=candidate.end,
        form_type=candidate.form,
        filed_date=candidate.filed,
    )


def _parse_date(value: str) -> date:
    return date.fromisoformat(value)
