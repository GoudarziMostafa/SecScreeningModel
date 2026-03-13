"""Runtime configuration."""

from dataclasses import dataclass
from pathlib import Path
import os


@dataclass(frozen=True)
class Settings:
    db_path: Path
    sec_user_agent: str
    request_timeout: float
    request_delay: float


REV_BASE_MIN = float(os.getenv("CATERPILLAR_REV_BASE_MIN", "10000000"))
EPS_BASE_MIN = float(os.getenv("CATERPILLAR_EPS_BASE_MIN", "0.10"))
REV_YOY_CAP = float(os.getenv("CATERPILLAR_REV_YOY_CAP", "2.0"))
EPS_YOY_CAP = float(os.getenv("CATERPILLAR_EPS_YOY_CAP", "2.0"))
REV_DELTA_MIN = float(os.getenv("CATERPILLAR_REV_DELTA_MIN", "50000000"))
EPS_DELTA_MIN = float(os.getenv("CATERPILLAR_EPS_DELTA_MIN", "0.20"))
REVENUE_TTM_MIN = float(os.getenv("CATERPILLAR_REVENUE_TTM_MIN", "200000000"))
GM_TOLERANCE = float(os.getenv("CATERPILLAR_GM_TOLERANCE", "0.02"))
OCF_COVER_MIN = float(os.getenv("CATERPILLAR_OCF_COVER_MIN", "0.8"))
FCF_TTM_MIN = float(os.getenv("CATERPILLAR_FCF_TTM_MIN", "0"))
QUALITY_REVENUE_TTM_MIN = float(os.getenv("CATERPILLAR_QUALITY_REVENUE_TTM_MIN", "100000000"))
QUALITY_REVENUE_TTM_PREV_MIN = float(os.getenv("CATERPILLAR_QUALITY_REVENUE_TTM_PREV_MIN", "100000000"))
QUALITY_REVENUE_TTM_GROWTH_MIN = float(os.getenv("CATERPILLAR_QUALITY_REVENUE_TTM_GROWTH_MIN", "0.05"))
QUALITY_OCF_COVER_MIN = float(os.getenv("CATERPILLAR_QUALITY_OCF_COVER_MIN", "0.8"))
QUALITY_DEBT_TO_EQUITY_MAX = float(os.getenv("CATERPILLAR_QUALITY_DEBT_TO_EQUITY_MAX", "1.5"))
QUALITY_DILUTION_MAX = float(os.getenv("CATERPILLAR_QUALITY_DILUTION_MAX", "0.10"))
QUALITY_DILUTION_DATA_MAX = float(os.getenv("CATERPILLAR_QUALITY_DILUTION_DATA_MAX", "1.0"))
QUALITY_WORKING_CAPITAL_GAP_MAX = float(os.getenv("CATERPILLAR_QUALITY_WORKING_CAPITAL_GAP_MAX", "0.15"))
QUALITY_GROSS_MARGIN_TOLERANCE = float(os.getenv("CATERPILLAR_QUALITY_GROSS_MARGIN_TOLERANCE", "0.03"))
RISK_OCF_COVER_MAX = float(os.getenv("CATERPILLAR_RISK_OCF_COVER_MAX", "0.75"))
RISK_DEBT_TO_EQUITY_MIN = float(os.getenv("CATERPILLAR_RISK_DEBT_TO_EQUITY_MIN", "2.0"))
RISK_DILUTION_MIN = float(os.getenv("CATERPILLAR_RISK_DILUTION_MIN", "0.05"))
RISK_WORKING_CAPITAL_GAP_MIN = float(os.getenv("CATERPILLAR_RISK_WORKING_CAPITAL_GAP_MIN", "0.15"))
RISK_GROSS_MARGIN_DROP_MIN = float(os.getenv("CATERPILLAR_RISK_GROSS_MARGIN_DROP_MIN", "0.03"))
SIGNAL_MAX_PERIOD_AGE_DAYS = int(os.getenv("CATERPILLAR_SIGNAL_MAX_PERIOD_AGE_DAYS", "180"))
SIGNAL_MAX_FILED_AGE_DAYS = int(os.getenv("CATERPILLAR_SIGNAL_MAX_FILED_AGE_DAYS", "180"))


def load_settings() -> Settings:
    return Settings(
        db_path=Path(os.getenv("CATERPILLAR_DB_PATH", "data/caterpillar.sqlite3")),
        sec_user_agent=os.getenv("SEC_USER_AGENT", "").strip(),
        request_timeout=float(os.getenv("CATERPILLAR_TIMEOUT", "30")),
        request_delay=float(os.getenv("CATERPILLAR_REQUEST_DELAY", "0.25")),
    )


def validate_sec_user_agent(settings: Settings) -> None:
    if not settings.sec_user_agent:
        raise ValueError(
            "Set SEC_USER_AGENT to a real contact string before calling SEC, "
            'for example: "Your Name your.email@company.com".'
        )
