"""Thin SEC client wrappers."""

from dataclasses import dataclass
import time
from typing import Dict, List, Optional, Sequence

import requests


COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


@dataclass(frozen=True)
class CompanyRecord:
    cik: int
    ticker: str
    name: str
    exchange: Optional[str] = None


@dataclass(frozen=True)
class FilingRecord:
    cik: int
    accession_number: str
    form_type: str
    filed_date: str
    accepted_at: Optional[str]
    primary_document: Optional[str]
    filing_url: Optional[str]


class SECRequestError(RuntimeError):
    """Raised when the SEC client exhausts retries for a request."""


class SECClient:
    def __init__(
        self,
        user_agent: str,
        timeout: float = 30.0,
        delay_seconds: float = 0.25,
        max_retries: int = 4,
        retry_backoff_seconds: float = 1.0,
        session: Optional[requests.Session] = None,
    ) -> None:
        self.timeout = timeout
        self.delay_seconds = delay_seconds
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds
        self.session = session or requests.Session()
        self.session.headers.update(
            {
                "User-Agent": user_agent,
                "Accept-Encoding": "gzip, deflate",
                "Accept": "application/json",
            }
        )
        self._last_request_at = 0.0

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)

    def _get_json(self, url: str) -> Dict[str, object]:
        last_error: Optional[BaseException] = None
        for attempt in range(self.max_retries + 1):
            response: Optional[requests.Response] = None
            retry_after: Optional[float] = None
            self._throttle()
            try:
                response = self.session.get(url, timeout=self.timeout)
                self._last_request_at = time.monotonic()
                if response.status_code == 404:
                    raise FileNotFoundError(url)
                if response.status_code in RETRYABLE_STATUS_CODES:
                    retry_after = _retry_after_seconds(response.headers.get("Retry-After"))
                    raise requests.exceptions.HTTPError(
                        f"Retryable SEC status {response.status_code}",
                        response=response,
                    )
                response.raise_for_status()
                return response.json()
            except FileNotFoundError:
                raise
            except requests.exceptions.RequestException as exc:
                self._last_request_at = time.monotonic()
                last_error = exc
                if attempt >= self.max_retries:
                    raise SECRequestError(f"SEC request failed for {url}") from exc
                time.sleep(self._retry_delay(attempt, retry_after))
            finally:
                if response is not None:
                    response.close()
        raise SECRequestError(f"SEC request failed for {url}") from last_error

    def _retry_delay(self, attempt: int, retry_after: Optional[float]) -> float:
        if retry_after is not None:
            return max(retry_after, self.retry_backoff_seconds)
        return self.retry_backoff_seconds * (2 ** attempt)

    def get_company_tickers(self) -> List[CompanyRecord]:
        payload = self._get_json(COMPANY_TICKERS_URL)
        companies = []
        for record in payload.values():
            companies.append(
                CompanyRecord(
                    cik=int(record["cik_str"]),
                    ticker=str(record["ticker"]).upper(),
                    name=str(record["title"]),
                    exchange=None,
                )
            )
        companies.sort(key=lambda item: item.ticker)
        return companies

    def get_submissions(self, cik: int) -> Dict[str, object]:
        return self._get_json(SUBMISSIONS_URL.format(cik=cik))

    def get_companyfacts(self, cik: int) -> Dict[str, object]:
        return self._get_json(COMPANYFACTS_URL.format(cik=cik))

    def recent_filings(
        self,
        cik: int,
        forms: Optional[Sequence[str]] = None,
    ) -> List[FilingRecord]:
        allowed_forms = set(forms or ("10-Q", "10-K"))
        submissions = self.get_submissions(cik)
        recent = submissions.get("filings", {}).get("recent", {})
        forms_list = recent.get("form", [])
        filings = []
        for index, form_type in enumerate(forms_list):
            if form_type not in allowed_forms:
                continue
            accession_number = recent["accessionNumber"][index]
            primary_document = None
            if "primaryDocument" in recent:
                primary_document = recent["primaryDocument"][index]
            filing_url = None
            if primary_document:
                accession_no_dashes = accession_number.replace("-", "")
                filing_url = (
                    "https://www.sec.gov/Archives/edgar/data/"
                    f"{cik}/{accession_no_dashes}/{primary_document}"
                )
            filings.append(
                FilingRecord(
                    cik=cik,
                    accession_number=accession_number,
                    form_type=form_type,
                    filed_date=recent["filingDate"][index],
                    accepted_at=recent.get("acceptanceDateTime", [None] * len(forms_list))[index],
                    primary_document=primary_document,
                    filing_url=filing_url,
                )
            )
        return filings


def _retry_after_seconds(value: Optional[str]) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
