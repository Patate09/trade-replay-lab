# From a directory to a replay

Always give a count for each step. A global directory, a valid company record, a setup, a complete replay and a viable net target are different observations.

### Directory

```sh
python scripts/run.py universe --download --watch NVDA SONY --out directory
python scripts/run.py universe --companies companies.csv --date 2026-12-21 --sales sales.csv --earnings earnings.csv --pe pe.csv --extra additions.csv --out local-directory
```

The first command explicitly requests four [CompaniesMarketCap](https://companiesmarketcap.com/) CSV snapshots. Access may change. The second uses local, authorized files. Do not mix collection dates or publish source data without permission. Historical testing requires point-in-time listings including delistings. Today's directory alone creates survivorship bias.

The main table and additions require `Symbol,Name,country,price (USD),marketcap`. Use a single instrument key per listing, with a suffix if needed. Optional `kind` can be `equity`, `stock`, `common`, `ordinary`, `adr` or `preferred`. Keep depositary receipts and different listings distinct. The supplements use the first four fields plus their own `revenue_ttm`, `earnings_ttm` or `pe_ratio_ttm` column. Keep currencies consistent. A name/country conflict or price difference greater than 2% blocks the join. Empty prices and nonpositive market capitalizations remain in exclusions. The provider does not certify security type. A positive multiple alone does not establish quality.

Read `coverage.json` and `universe.csv`. Report observed date, counts, flags, missing watch symbols and exclusions. `intraday` stays zero in this stage. Directory prices in USD are indicative. Always obtain the actual listing currency, native price, tick and hours independently. Add `--through YYYY-MM-DD` to compare with a specific research date. If it differs from `--date`, rows are excluded as stale or future and the monetary columns are blank. Without a comparison date `freshness` is `not_compared`. The observation date applies to every file supplied. The engine cannot verify the collection date or split adjustments of an undated supplement.

### Daily watchlist

```sh
python scripts/run.py daily --bars closing.csv.gz --through 2026-12-18 --out daily-review
```

Group rows of `symbol,date,open,high,low,close,volume` by symbol. Supply the last completed date for the exchange. The filter uses the most recent 24 sessions through that date. Earlier rows and future exclusions are counted. The optional CSV fields `price_unit` and `adjustment` can instead be specified for a homogeneous input with `--unit USD --adjustment split_adjusted`. Mixed units, conflicting adjustments or malformed bars yield INVALID. Other accepted adjustment labels are `unknown`, `raw` and `total_return`. Invalid rows in the selected dates are never replaced with older observations.

Supply `synthetic` on each selected row or declare one origin for the file with `--historical` or `--synthetic`. Older and future dates cannot supply those flags. Inspect `price_origin`, `assumption_origin` and `synthetic` in `daily.csv` and the corresponding counts in `daily.json`. WATCH requires a pattern, consistent units, declared historical prices, split adjustments and a documented session calendar covering the window. An exercise produces EXERCISE on a pattern. Conflicting price origins yield INVALID. Unknown origin limits a pattern to REVIEW.

Use `--calendar calendar.json` or the nested `profile.market.calendar` object for intraday cases. The following file illustrates the format only. It is not an exchange calendar.

```json
{
  "source": "SYNTHETIC",
  "as_of": "2025-01-01",
  "start": "2025-01-01",
  "through": "2025-03-03",
  "weekdays": [0, 1, 2, 3, 4],
  "closed": ["2025-02-17"]
}
```

Monday is 0 and Sunday is 6. The default is Monday through Friday. A documented calendar needs a public HTTPS source, known by the cutoff, and coverage of the entire window. Use one exchange per calendar. Scheduled closures are removed from the expected count. An absent, partial or later calendar falls back to a weekday estimate with explicit uncertainty. Synthetic metadata stays illustrative. The intraday coverage count includes the current partial session and records all skipped-session reasons separately. It never counts later prices. A calendar must cover the proposed day and be available by that date. A declared closed date overrides a permitted weekday. A weekend session requires the corresponding weekday in the calendar to be confirmed. A missing, future or out-of-range calendar leaves the date unverified.

Read the span, expected and used counts, first five missing dates, unexpected dates, longest inter-observation gap and exclusions. STALE means the cutoff is absent, SHORT means fewer than 24 observations. DISCONTINUOUS suppresses patterns if sessions are missing or if dates conflict with a covered calendar. A pattern with uncertain metadata is marked REVIEW. NONE means the filters found no pattern. WATCH remains a paper research observation only.

- A breakout closes above the preceding 20 highs on at least 1.5 times the prior 20-volume median.
- A rebound follows a drawdown of at least 15% near the previous ten-session low and a rise of at least 2%.
- A flag candidate follows a ten-session rise of at least 12%, a pullback of up to 8% and a final five-close range of at most 6%.

### Intraday replay

```sh
python scripts/run.py sample --out fixtures
python scripts/run.py batch --manifest fixtures/manifest.csv --profiles fixtures/profiles.json --bars fixtures/bars.csv --synthetic --workers 2 --out batch-review
```

`profiles.json` maps an anonymous profile key (one to 48 letters, digits, underscores, dots or hyphens, beginning with a letter or digit) to the inner `profile` object in [the plan](../assets/example.json). Use separate profiles for venue, session, tick, FX, tax and brokerage. Export terms with [compare](FEES.md) if needed. The manifest requires `symbol,profile,date,at` and optionally all three `entry,stop,target`. One job per symbol. Supply the [bar format](FORMATS.md) grouped by symbol. Declare generated prices with `--synthetic` and historical input with `--historical`. Generated sample files also carry their own marker. For each symbol, only the complete sessions and current bars selected by the profile count, including on WAIT. Blanks without a declaration prevent a historical label. A synthetic marker keeps the exercise flag even if other rows are blank. Conflicting declarations are rejected. Use local licensed bulk inputs. Never turn the single-symbol adapter into a mass downloader.

The command streams one symbol group per task with bounded concurrency. Each manifest row yields BLOCK, REVIEW, PAPER, WAIT, MISSING or INVALID. The default 10,000 paths per valid setup use a symbol-derived seed, independent of file order and worker count. `batch.json` includes counts, unrequested symbols and input digests. `results.csv` preserves `synthetic`, `price_origin` and `assumption_origin` even for missing, invalid or waiting rows. A simulated row includes the symbol seed for reproduction, `guard_loss`, `guard_price`, conditional price metrics and the separate counts of assumed, missed and unconfirmed exits. A blank execution mean means no priced exit was supported. Batch defaults to `--validation 0` for throughput. Rerun finalists individually with nonzero validation and timestamped evidence. The batch omits the evidence feed and cannot finalize a paper decision by itself. Inspect `basis_status`, `calendar_status`, `missing_sessions`, `feed_status`, the savings fields and the stress columns prefixed by the five [scenario names](METHOD.md). A blank stress may be inapplicable or unpriced. Inspect the matching `priced` and `reason` fields. Use `volume_only_exits` and `volume_only_mean_net` solely as a sensitivity check. They ignore declared capacity and can include a fallback after a missed target. The supported sample requires both capacity and compatible volumes.

An 11,000-name load test is a throughput check. It cannot certify 11,000 tradable signals or data rights. Before selecting candidates, account for multiple testing, liquidity, cross-stock correlation, adverse fills, survivorship and any independent holdout.

### Limited company pilot

[Company cards](EXTENSIONS.md) cover one to ten explicitly authorised local cases. Count companies, distinct securities and listings separately, including removed duplicates and missing currency or series. The examples describe ten fictional companies, nine declared series and zero verified intraday histories. Check the right to use each source before any expansion. A larger pilot requires explicit review and approval.
