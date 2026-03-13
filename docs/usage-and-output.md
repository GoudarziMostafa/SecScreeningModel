# Usage And Output Guide

This document explains how to run the Caterpillar pipeline and how to interpret the output it produces.

## What The Code Does

The project is a filing-driven turnaround screener for US companies that report to the SEC.

All signal screens now default to a common-stock-only universe and skip stale rows where the latest `period_end_date` or `filed_date` is older than the freshness thresholds.

The pipeline has five main stages:

1. `sync-companies`
   Loads the SEC ticker-to-CIK mapping into the local database.

2. `poll-filings`
   Pulls recent `10-Q` and `10-K` filing metadata from the SEC `submissions` endpoint and stores it in `filings`.

3. `refresh-fundamentals`
   Pulls SEC CompanyFacts XBRL data and converts it into quarterly rows in `fundamentals_quarterly`.

4. `compute-signals`
   Computes derived metrics such as YoY growth, debt-to-equity, operating cash flow TTM, free cash flow TTM, and gross margin. It then applies the turnaround rules and stores candidates in `turnaround_signals`.

5. `list-signals`
   Prints the ranked turnaround candidates from `turnaround_signals`.

There is also a separate SEC-only quality screen:

1. `compute-quality-signals`
   Builds a quality-compounder list using revenue TTM growth, gross margin stability, cash-flow coverage, leverage, dilution, and working-capital discipline. The current tuning is meant to produce a shortlist rather than a near-empty screen.

2. `list-quality-signals`
   Prints the ranked rows from `quality_signals`.

There is also a separate SEC-only risk screen:

1. `compute-risk-flags`
   Builds a ranked list of companies with weak cash conversion, leverage stress, dilution, working-capital buildup, or margin compression.

2. `list-risk-flags`
   Prints the ranked rows from `risk_flags`.

There is also a combined shortlist view:

1. `list-shortlist`
   Starts from `quality_signals` and removes names that still have active `risk_flags`. By default it is strict and excludes any flagged name.

## Recommended Run Order

For a first run:

```bash
python3 -m caterpillar.cli sync-companies
python3 -m caterpillar.cli poll-filings --limit 500 --progress-every 50
python3 -m caterpillar.cli refresh-fundamentals --limit 500 --progress-every 50
python3 -m caterpillar.cli compute-signals
python3 -m caterpillar.cli list-signals
```

For a full backfill, remove `--limit`.

If a long run is interrupted, resume from the last completed progress count with `--offset`. Example:

```bash
python3 -m caterpillar.cli poll-filings --offset 6500 --progress-every 250
python3 -m caterpillar.cli refresh-fundamentals --offset 6500 --progress-every 250
```

For repeated daily use:

```bash
python3 -m caterpillar.cli run-daily --recent-days 7 --list-limit 25
```

For the quality-compounder screen:

```bash
python3 -m caterpillar.cli compute-quality-signals
python3 -m caterpillar.cli list-quality-signals
```

For the risk-flag screen:

```bash
python3 -m caterpillar.cli compute-risk-flags
python3 -m caterpillar.cli list-risk-flags
```

For the final shortlist:

```bash
python3 -m caterpillar.cli list-shortlist
python3 -m caterpillar.cli list-shortlist --clean
```

If your database was created before this screen existed, rerun `refresh-fundamentals` to backfill the newly tracked CompanyFacts fields:

```bash
python3 -m caterpillar.cli refresh-fundamentals --recent-days 365
```

## What Each Command Output Means

### `sync-companies`

Example:

```text
Processed 10416 SEC ticker records; database now has 8073 unique companies by CIK (7230 classified as common-stock tickers)
```

Interpretation:

- `SEC ticker records` is the number of rows read from the SEC ticker file.
- `unique companies by CIK` is the number of unique issuers stored locally.
- `common-stock tickers` is the subset used by the signal screens by default.
- The second number can be lower because some SEC ticker records map to the same company/CIK.

### `poll-filings`

Example:

```text
Updated filings for 360 companies (13510 filing records written or refreshed)
```

Interpretation:

- `360 companies` means 360 of the selected companies had matching `10-Q` or `10-K` filing records available.
- `13510 filing records` counts filing rows written into the `filings` table.
- If you rerun the same command, similar numbers are normal because rows are upserted, not duplicated.

### `refresh-fundamentals`

Example:

```text
Refreshed fundamentals for 357 companies (13783 quarterly rows written or refreshed)
```

Interpretation:

- `357 companies` means CompanyFacts data was available and usable for 357 of the selected companies.
- `13783 quarterly rows` is the number of quarterly rows written into `fundamentals_quarterly`.
- Rows represent normalized quarter-level values, not raw SEC fact rows.

### `compute-signals`

Example:

```text
Stored 7403 metric rows and 7 turnaround signals (2 passed the quality filter)
```

Interpretation:

- `metric rows` are quarter-level derived rows written into `fundamentals_metrics`.
- `turnaround signals` are raw candidates that passed the turnaround rule.
- `passed the quality filter` is the subset that also passed the balance-sheet and cash-flow filters.

### `list-signals`

Default behavior:

- Shows only `quality_ok = yes`.
- To show all raw candidates, use:

```bash
python3 -m caterpillar.cli list-signals --include-low-quality
```

If the command says `No signals found`, it means either:

- no candidates were generated at all, or
- candidates exist but none passed the quality filter and you did not use `--include-low-quality`.
- non-common securities and stale companies are excluded before the screen runs, which can materially reduce the count.

### `compute-quality-signals`

Example:

```text
Stored 18 quality signals
```

Interpretation:

- Each row is a quality-compounder candidate stored in `quality_signals`.
- This screen is separate from the turnaround logic and is designed to surface steadier businesses rather than recoveries.
- `No quality signals found` is a valid result when the quality thresholds, common-stock filter, and freshness filter leave no qualifying names.

### `list-quality-signals`

Example columns:

| Column | How it is created | How to interpret it |
| --- | --- | --- |
| `ticker` | Loaded from `companies.ticker` | The stock symbol |
| `signal_date` | The date when `compute-quality-signals` was run | The model run date |
| `period_end_date` | The latest quarter end used in the screen | The quarter that anchored the quality check |
| `revenue_ttm_growth` | `(revenue_ttm - prior_year_revenue_ttm) / abs(prior_year_revenue_ttm)` | Trailing-12-month sales growth |
| `gross_margin` | `gross_profit / revenue` | Current quarter gross margin |
| `gross_margin_change` | `gross_margin - avg(previous 4 gross margins)` | Margin stability or improvement |
| `ocf_coverage_ratio` | `ocf_ttm / abs(net_income_ttm)` | Cash-flow support for earnings |
| `debt_to_equity` | `total_debt / total_equity` | Leverage; lower is generally better |
| `dilution_yoy` | YoY change in diluted share count | Positive values mean share dilution |
| `receivables_gap` | `receivables_yoy - revenue_yoy` | Receivables growing faster than sales can be a warning sign |
| `inventory_gap` | `inventory_yoy - revenue_yoy` | Inventory growing faster than sales can be a warning sign |
| `signal_score` | Weighted blend of growth, margin stability, cash conversion, low leverage, and low dilution | Higher is better |
| `signal_rank` | Rank after sorting by `signal_score` | `1` is the highest-ranked quality candidate |
| `data_warnings` | Optional missing-data notes for dilution or working-capital checks | Tells you which secondary inputs were unavailable or treated as unreliable |

### `compute-risk-flags`

Example:

```text
Stored 2596 risk flags
```

Interpretation:

- Each row is a company with one or more accounting or balance-sheet warning signals.
- This screen is separate from the turnaround and quality screens.
- A larger count is normal because this is a warning list, not a shortlist of candidates to buy.

### `list-risk-flags`

Example columns:

| Column | How it is created | How to interpret it |
| --- | --- | --- |
| `ticker` | Loaded from `companies.ticker` | The stock symbol |
| `signal_date` | The date when `compute-risk-flags` was run | The model run date |
| `period_end_date` | The latest quarter end used in the screen | The quarter that triggered the warning set |
| `flag_count` | Count of triggered risk conditions on the latest quarter | Higher means more simultaneous red flags |
| `risk_score` | Weighted sum of the triggered warning conditions and their severity | Higher means a riskier profile |
| `ocf_coverage_ratio` | `ocf_ttm / abs(net_income_ttm)` | Low or negative values mean earnings are not converting into cash |
| `debt_to_equity` | `total_debt / total_equity` | Very high values suggest leverage stress |
| `dilution_yoy` | YoY change in diluted share count | Large positive values suggest dilution |
| `receivables_gap` | `receivables_yoy - revenue_yoy` | Large positive values can point to aggressive revenue recognition or weaker collections |
| `inventory_gap` | `inventory_yoy - revenue_yoy` | Large positive values can point to inventory buildup ahead of weak demand |
| `gross_margin_change` | `gross_margin - avg(previous 4 gross margins)` | Negative values mean margin compression |
| `flag_reasons` | Named reasons stored in `details_json` | The specific warnings that drove the row into the list |
| `data_warnings` | Missing-data notes for dilution or working-capital checks | Tells you which secondary inputs were unavailable |

### `list-shortlist`

Example behavior:

- Starts from the ranked quality list.
- Left joins the active risk flags on the same company and quarter.
- Excludes flagged names by default.
- `--clean` also removes names with the `unreliable_dilution` warning.
- Use `--max-risk-score` to allow mild flags.
- Use `--include-flagged` to inspect the full overlap between quality and risk.

Example columns:

| Column | How it is created | How to interpret it |
| --- | --- | --- |
| `ticker` | From `quality_signals.ticker` | The stock symbol |
| `signal_date` | From `quality_signals.signal_date` | The model run date |
| `period_end_date` | From `quality_signals.period_end_date` | The latest quarter used |
| `quality_rank` | From `quality_signals.signal_rank` | Lower is better |
| `quality_score` | From `quality_signals.signal_score` | Higher is better |
| `revenue_ttm_growth` | From `quality_signals` | TTM sales growth |
| `gross_margin` | From `quality_signals` | Current quarter gross margin |
| `gross_margin_change` | From `quality_signals` | Margin change vs prior baseline |
| `ocf_coverage_ratio` | From `quality_signals` | Cash conversion support |
| `debt_to_equity` | From `quality_signals` | Leverage level |
| `flag_count` | From `risk_flags.flag_count` if present | Number of active risk flags on the same quarter |
| `risk_score` | From `risk_flags.risk_score` if present | Severity of the active risk flags |
| `risk_reasons` | From `risk_flags.details_json.flag_reasons` | Why a quality name was filtered or downgraded |
| `quality_warnings` | From `quality_signals.details_json.data_warnings` | Data-quality notes for the quality screen |
| `risk_warnings` | From `risk_flags.details_json.data_warnings` | Data-quality notes for the risk screen |

## How The Main Output Table Is Built

`list-signals` reads from the `turnaround_signals` table, which is created by `compute-signals`.

Example columns:

| Column | How it is created | How to interpret it |
| --- | --- | --- |
| `ticker` | Loaded from `companies.ticker` for the company that triggered the signal | The stock symbol |
| `signal_date` | The date when `compute-signals` was run | The day the model flagged the setup |
| `period_end_date` | The end date of the latest quarter used in the signal | The quarter that caused the signal |
| `quarters_in_decline` | The longest consecutive negative streak in the prior 4 quarters, using `rev_yoy` or `eps_yoy` | Higher means a longer weak period before the rebound |
| `rev_yoy` | Materiality-checked and capped revenue YoY | The screened revenue growth input actually used by the model |
| `eps_yoy` | Materiality-checked and capped EPS YoY | The screened EPS growth input actually used by the model |
| `revenue_delta` | `revenue_t - revenue_t-4` | Absolute year-over-year revenue improvement in dollars |
| `eps_delta` | `eps_t - eps_t-4` | Absolute year-over-year EPS improvement |
| `rev_acceleration` | `rev_yoy - avg(previous 3 rev_yoy)` | Revenue trend change versus the recent 3-quarter baseline |
| `eps_acceleration` | `eps_yoy - avg(previous 3 eps_yoy)` | EPS trend change versus the recent 3-quarter baseline |
| `surprise_rev` | `rev_yoy - avg(previous 4 rev_yoy)` | Filing-based proxy for a positive revenue surprise |
| `surprise_eps` | `eps_yoy - avg(previous 4 eps_yoy)` | Filing-based proxy for a positive EPS surprise |
| `ocf_coverage_ratio` | `ocf_ttm / abs(net_income_ttm)` | Cash-flow support for earnings; higher is better when net income is positive |
| `turnaround_strength` | Same as `rev_acceleration` | Short label for the main trend-change metric |
| `signal_score` | `0.60 * rev_acceleration + 0.25 * max(eps_acceleration, 0) + 0.15 * max(surprise_rev, 0)` | The ranking score; higher is better |
| `signal_rank` | Rank of all raw signals after sorting | `1` is the highest-ranked candidate |
| `quality_ok` | `yes` if the quality filter passed, `no` otherwise | Whether the candidate also met the cash-flow/leverage/margin checks |
| `excluded_reason` | Quality filter failure reasons stored in signal details | Helpful when using `--include-low-quality` to understand why a raw candidate was filtered out |

## How The Derived Metrics Are Created

These metrics are computed in `compute-signals` before the final screen is applied.

### `rev_yoy`

Formula:

```text
(current quarter revenue - revenue 4 quarters ago) / abs(revenue 4 quarters ago)
```

Use:

- It is only computed when prior-year revenue is at least `$10M`.
- After computation it is capped at `±200%`.
- Positive values mean revenue grew year over year.
- Negative values mean revenue fell year over year.

### `eps_yoy`

Formula:

```text
(current quarter EPS - EPS 4 quarters ago) / abs(EPS 4 quarters ago)
```

Use:

- It is only computed when absolute prior-year EPS is at least `0.10`.
- After computation it is capped at `±200%`.
- Positive values mean earnings improved versus the same quarter last year.

### `revenue_delta`

Formula:

```text
revenue_t - revenue_t-4
```

Use:

- Removes fake high-percent signals that come from tiny prior-year bases.
- The current raw signal requires at least `$50M` of improvement.

### `eps_delta`

Formula:

```text
eps_t - eps_t-4
```

Use:

- The current raw signal requires at least `0.20` of improvement.

### `rev_acceleration`

Formula:

```text
rev_yoy - avg(previous 3 rev_yoy)
```

Use:

- This is the main turnaround-strength metric.
- Positive values mean the latest quarter is improving versus the recent growth trend.

### `eps_acceleration`

Formula:

```text
eps_yoy - avg(previous 3 eps_yoy)
```

Use:

- Positive values mean earnings momentum improved versus the recent trend.

### `surprise_rev`

Formula:

```text
rev_yoy - avg(previous 4 rev_yoy)
```

Use:

- Practical PEAD-style proxy without analyst estimates.
- Positive values mean the latest revenue growth came in above the company’s own recent baseline.

### `surprise_eps`

Formula:

```text
eps_yoy - avg(previous 4 eps_yoy)
```

Use:

- Practical PEAD-style proxy for earnings.

### `debt_to_equity`

Formula:

```text
total_debt / total_equity
```

Use:

- Lower is generally safer.
- The current quality filter requires `<= 1.5` when the metric is available.

### `ocf_ttm`

Formula:

- Sum of operating cash flow over the latest 4 quarters.

Use:

- Positive values suggest the business is generating cash from operations.
- It is required to be positive for a `quality_ok = yes` signal.

### `fcf_ttm`

Formula:

```text
sum over 4 quarters of (operating cash flow - capex)
```

Use:

- The current quality filter requires it to be non-negative.

### `gross_margin`

Formula:

```text
gross_profit / revenue
```

Use:

- Helps detect low-quality rebounds where revenue improves but core economics deteriorate.

### `ocf_coverage_ratio`

Formula:

```text
ocf_ttm / abs(net_income_ttm)
```

Use:

- This is the cash-flow support check for reported earnings.
- When net income is positive, the current quality filter prefers a ratio of at least `0.8`.

## Turnaround Rule Used

A raw signal is created only if all of these conditions are true:

1. Bad streak:
   The prior 4 quarters contain a decline streak of at least 3 consecutive negative `rev_yoy` or `eps_yoy` readings.

2. Material prior-year bases:
   Prior-year revenue must be at least `$10M` and absolute prior-year EPS must be at least `0.10`.

3. Latest quarter improved:
   `rev_yoy > 5%` and either `eps_yoy > 0` or `eps_delta > 0`.

4. Improvement is meaningful:
   `rev_acceleration > 15 percentage points`.

5. Absolute improvement is meaningful:
   `revenue_delta >= $50M` and `eps_delta >= 0.20`.

6. Minimum operating scale:
   `revenue_ttm >= $200M`.

## Quality Filter Used

A raw signal gets `quality_ok = yes` only if:

1. `ocf_ttm > 0`
2. `fcf_ttm >= 0`
3. `debt_to_equity <= 1.5`, when that metric exists
4. `gross_margin` is not worse than the average gross margin of the prior 4 quarters minus a `2%` tolerance, when margin data exists
5. when `net_income_ttm > 0`, `ocf_coverage_ratio >= 0.8`

If debt or gross-margin data is missing, the candidate is not automatically rejected on that field.

## How To Use The Output

The output is best used as a review queue, not as a direct buy list.

Suggested workflow:

1. Run `list-signals`
2. Start with `signal_rank` near the top
3. Check `quality_ok`
4. Review the filing itself for one-time effects, acquisitions, accounting changes, or easy comps
5. Decide whether the improvement looks structural or temporary

## Important Limits

- The screen is based on SEC fundamentals only. It does not include price, valuation, market cap, or liquidity filters yet.
- Market-cap and price-confirmation filters were intentionally not added because the current pipeline does not have a market-data feed.
- Sector exclusions were not added yet because the current stored schema does not carry a reliable sector classification.
- Companies with incomplete XBRL tagging may have missing fields.
- This is a fundamental turnaround screen, not a full portfolio or execution model.
