# Project Steps Summary

## Original Plan

The project started as a small SEC-based data pipeline for finding investment opportunities from filing data instead of news or price feeds.

The original plan was:

1. Build a local company universe from SEC ticker and CIK data.
2. Track new `10-Q` and `10-K` filings.
3. Pull CompanyFacts XBRL fundamentals into a local database.
4. Convert raw facts into quarter-level financial series.
5. Compute ranking signals from those quarterly fundamentals.
6. Add filters so the output becomes a usable shortlist instead of a noisy raw screen.

## Steps Taken

| Step | What we did | Why we did it | Main output produced |
| --- | --- | --- | --- |
| 1 | Set up a local SQLite-backed CLI workflow | To make the pipeline runnable on one machine without extra infrastructure | A local database file and CLI commands such as `init-db`, `sync-companies`, and `run-daily` |
| 2 | Synced SEC ticker-to-CIK mappings | To know which SEC company records belong to each stock symbol | The `companies` table and command output showing how many SEC records and companies were loaded |
| 3 | Polled SEC submissions for `10-Q` and `10-K` filings | To know which companies recently filed and to anchor later refreshes to real filing events | The `filings` table and output like `Updated filings for X companies (Y filing records written or refreshed)` |
| 4 | Pulled CompanyFacts data for each company | To collect raw financial statement facts directly from SEC XBRL data | Raw SEC fact coverage turned into local quarterly data refresh output |
| 5 | Normalized CompanyFacts into quarterly rows | To convert messy raw XBRL facts into a clean quarter-by-quarter dataset that can be screened | The `fundamentals_quarterly` table and output like `Refreshed fundamentals for X companies (Y quarterly rows written or refreshed)` |
| 6 | Computed derived quarterly metrics | To turn raw accounting values into comparable screening variables | The `fundamentals_metrics` table with YoY growth, cash-flow, leverage, margin, and TTM metrics |
| 7 | Built the first turnaround screen | To find companies that had a decline period and then showed a strong recent recovery in fundamentals | The `turnaround_signals` table and `list-signals` output ranked by turnaround strength |
| 8 | Tightened the turnaround logic with materiality guards and capped outliers | To stop tiny prior-year denominators from creating fake 500% to 4000% signals | Cleaner turnaround output with fewer distorted ranks |
| 9 | Added progress indicators and resume support | To make long SEC backfills practical and recoverable after interruptions | CLI progress output, `--offset`, and safer long runs |
| 10 | Added common-stock-only filtering | To remove preferreds, warrants, rights, units, and other non-common securities from the screen universe | Cleaner company universe and fewer irrelevant results |
| 11 | Added freshness filtering | To avoid screening companies whose latest quarter or filing was too old | More current outputs and fewer stale names in the signal tables |
| 12 | Built a separate quality-compounder screen | To find steadier businesses, not only turnaround stories | The `quality_signals` table and `list-quality-signals` output ranked by quality score |
| 13 | Retuned the quality screen | To avoid ending up with either no names or an unrealistically strict screen | A usable ranked quality list with a manageable number of candidates |
| 14 | Built a separate risk-flag screen | To identify accounting, balance-sheet, and cash-conversion problems separately from buy candidates | The `risk_flags` table and `list-risk-flags` output with `flag_count`, `risk_score`, and `flag_reasons` |
| 15 | Joined quality and risk into one shortlist | To move from separate lists to a more practical investment candidate list | The `list-shortlist` output, which starts from quality names and removes active risk flags |
| 16 | Added a stricter clean shortlist mode | To hide names that still had unreliable dilution data even if they passed the normal shortlist | The `list-shortlist --clean` output, which shows a smaller but cleaner final list |
| 17 | Wrote operating and interpretation documents | To make the pipeline easier to run and the outputs easier to read later | `docs/usage-and-output.md` and this summary document |

## Output Types Produced By The Project

The project now produces four main output types:

1. `filings`
   Filing-event output. Tells you who filed and when.

2. `fundamentals_quarterly` and `fundamentals_metrics`
   Financial-data output. Tells you what the company reported and the derived ratios or growth rates.

3. `turnaround_signals`, `quality_signals`, and `risk_flags`
   Model output. These are the three separate signal families built from the SEC data.

4. `list-shortlist`
   Decision-support output. This is the most practical final list because it starts from quality candidates and removes companies with active risk flags.

## Current Practical Flow

The project is now used in this order:

1. `sync-companies`
2. `poll-filings`
3. `refresh-fundamentals`
4. `compute-signals`
5. `compute-quality-signals`
6. `compute-risk-flags`
7. `list-shortlist`
8. `list-shortlist --clean`

The final idea is simple:

- `turnaround_signals` finds recovery stories.
- `quality_signals` finds stronger businesses.
- `risk_flags` removes weak or suspicious names.
- `list-shortlist` gives the most useful investment-candidate output.
