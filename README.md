# Caterpillar

This workspace now contains a minimal SEC filing turnaround screener that is runnable as a small local data platform.

What is implemented:

- SEC ticker to CIK sync from `company_tickers.json`
- New filing polling via `submissions/CIK##########.json` for `10-Q` and `10-K`
- CompanyFacts ingestion into a local quarterly fundamentals table
- Quarterly normalization that derives `Q2`, `Q3`, and `Q4` from YTD or annual facts when needed
- Derived metrics and a mechanical turnaround signal with ranking
- A separate SEC-only quality-compounder screen
- A SQLite-backed CLI so the pipeline can run in cron without extra infrastructure

What is intentionally left as an extension:

- Exchange filtering, because the official SEC ticker file does not include exchange metadata
- Price, market cap, or valuation overlays, because they require a secondary market-data feed
- Postgres execution, because this sandbox does not include a Postgres driver; the schema is structured so it can be ported directly

## Layout

- `src/caterpillar/config.py`: environment-driven settings
- `src/caterpillar/db.py`: SQLite schema and upsert helpers
- `src/caterpillar/sec.py`: SEC REST client
- `src/caterpillar/fundamentals.py`: CompanyFacts to quarterly rows
- `src/caterpillar/signals.py`: derived metrics and turnaround ranking
- `src/caterpillar/signals.py`: derived metrics, turnaround ranking, and quality-compounder ranking
- `src/caterpillar/cli.py`: cron-friendly entrypoint
- `docs/usage-and-output.md`: brief operating guide and output interpretation
- `docs/project-steps-summary.md`: brief summary of the build plan, steps taken, and outputs produced
- `tests/`: fixture-based unit tests

## Environment

Set a real SEC user agent before live SEC calls:

```bash
export SEC_USER_AGENT="Your Name your.email@company.com"
```

The default local database is `data/caterpillar.sqlite3`. Override it with:

```bash
export CATERPILLAR_DB_PATH=/absolute/path/to/caterpillar.sqlite3
```

If you point `CATERPILLAR_DB_PATH` at a directory instead of a file, the CLI will create `caterpillar.sqlite3` inside that directory.

## Setup

Create or activate a virtual environment, then install the project dependencies into that environment:

```bash
python3 -m pip install -e .
```

If you are working from the parent folder and the virtual environment lives in `/Users/z133668/Documents/Coinalyze/.venv`, activate it with:

```bash
source .venv/bin/activate
```

If you are inside this `Caterpillar` folder, activate that same environment with:

```bash
source ../.venv/bin/activate
```

## Commands

Initialize the schema:

```bash
PYTHONPATH=src python3 -m caterpillar.cli init-db
```

Load companies:

```bash
PYTHONPATH=src python3 -m caterpillar.cli sync-companies
```

Poll recent 10-Q / 10-K submissions:

```bash
PYTHONPATH=src python3 -m caterpillar.cli poll-filings
```

For a quick smoke test, start with a small subset:

```bash
PYTHONPATH=src python3 -m caterpillar.cli poll-filings --limit 25
```

Refresh quarterly fundamentals for companies with recent filings:

```bash
PYTHONPATH=src python3 -m caterpillar.cli refresh-fundamentals --recent-days 7
```

For a quick smoke test:

```bash
PYTHONPATH=src python3 -m caterpillar.cli refresh-fundamentals --limit 25
```

Recompute metrics and the ranked turnaround list:

```bash
PYTHONPATH=src python3 -m caterpillar.cli compute-signals
PYTHONPATH=src python3 -m caterpillar.cli list-signals
```

Compute the separate quality-compounder list:

```bash
PYTHONPATH=src python3 -m caterpillar.cli compute-quality-signals
PYTHONPATH=src python3 -m caterpillar.cli list-quality-signals
```

Compute the separate SEC risk-flag list:

```bash
PYTHONPATH=src python3 -m caterpillar.cli compute-risk-flags
PYTHONPATH=src python3 -m caterpillar.cli list-risk-flags
```

Show the final shortlist after subtracting active risk flags:

```bash
PYTHONPATH=src python3 -m caterpillar.cli list-shortlist
PYTHONPATH=src python3 -m caterpillar.cli list-shortlist --clean
```

If you already built the database before this quality screen existed, rerun `refresh-fundamentals` to backfill the newly tracked SEC concepts for dilution, receivables, and inventory:

```bash
PYTHONPATH=src python3 -m caterpillar.cli refresh-fundamentals --recent-days 365
```

Run the whole daily flow:

```bash
PYTHONPATH=src python3 -m caterpillar.cli run-daily --recent-days 7 --list-limit 25
```

`poll-filings` across the full SEC company list is slow because it makes one SEC `submissions` request per company. Use `--limit` or `--tickers` while validating the setup.

The signal screens now operate on a common-stock-only universe by default and ignore stale fundamentals whose latest quarter or filing is older than the freshness thresholds.

If a long run fails partway through, resume from the last completed progress count:

```bash
python3 -m caterpillar.cli poll-filings --offset 6500 --progress-every 250
python3 -m caterpillar.cli refresh-fundamentals --offset 6500 --progress-every 250
```

## Cron example

```cron
0 13 * * 1-5 cd /Users/z133668/Documents/Coinalyze/Caterpillar && PYTHONPATH=src SEC_USER_AGENT="Your Name your.email@company.com" python3 -m caterpillar.cli run-daily --recent-days 7 --list-limit 25 >> data/caterpillar.log 2>&1
```

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```
