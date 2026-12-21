# From a directory to a replay

Always give a count for each step. A global directory, a valid company record, a setup, a complete replay and a viable net target are different observations.

### Directory

```sh
python scripts/run.py universe --download --watch NVDA SONY --out directory
python scripts/run.py universe --companies companies.csv --date 2026-12-21 --sales sales.csv --earnings earnings.csv --pe pe.csv --extra additions.csv --out local-directory
```

The first command explicitly requests four [CompaniesMarketCap](https://companiesmarketcap.com/) CSV snapshots. Access may change. The second uses local, authorized files. Do not mix collection dates or publish source data without permission. Historical testing requires point-in-time listings including delistings. Today's directory alone creates survivorship bias.

The main table and additions require `Symbol,Name,country,price (USD),marketcap`. Use a single instrument key per listing, with a suffix if needed. Optional `kind` can be `equity`, `stock`, `common`, `ordinary`, `adr` or `preferred`. Keep depositary receipts and different listings distinct. The supplements use the first four fields plus their own `revenue_ttm`, `earnings_ttm` or `pe_ratio_ttm` column. Keep currencies consistent. A name/country conflict or price difference greater than 2% blocks the join. Empty prices and nonpositive market capitalizations remain in exclusions. The provider does not certify security type. A positive multiple alone does not establish quality.

Read `coverage.json` and `universe.csv`. Report observed date, counts, flags, missing watch symbols and exclusions. `intraday` stays zero in this stage. Directory prices in USD are indicative. Always obtain the actual listing currency, native price, tick and hours independently.

### Daily watchlist

```sh
python scripts/run.py daily --bars closing.csv.gz --through 2026-12-18 --out daily-review
```

Group rows of `symbol,date,open,high,low,close,volume` by symbol. Use properly adjusted bars, at least 24 completed sessions and an exchange-specific last completed date. Verify holidays and missing dates. `daily.csv` and `daily.json` separate WATCH, NONE, INVALID, STALE and SHORT. The three filters are exploratory.

- A breakout closes above the preceding 20 highs on at least 1.5 times the prior 20-volume median.
- A rebound follows a drawdown of at least 15% near the previous ten-session low and a rise of at least 2%.
- A flag candidate follows a ten-session rise of at least 12%, a pullback of up to 8% and a final five-close range of at most 6%.

### Intraday replay

```sh
python scripts/run.py sample --out fixtures
python scripts/run.py batch --manifest fixtures/manifest.csv --profiles fixtures/profiles.json --bars fixtures/bars.csv --synthetic --workers 2 --out batch-review
```

`profiles.json` maps a profile key to the inner `profile` object in [the plan](../assets/example.json). Use separate profiles for venue, session, tick, FX, tax and brokerage. Export terms with [compare](FEES.md) if needed. The manifest requires `symbol,profile,date,at` and optionally all three `entry,stop,target`. One job per symbol. Supply the [bar format](FORMATS.md) grouped by symbol. Omit `--synthetic` only for real histories. Use local licensed bulk inputs. Never turn the single-symbol adapter into a mass downloader.

The command streams one symbol group per task with bounded concurrency. Each manifest row yields BLOCK, REVIEW, PAPER, WAIT, MISSING or INVALID. The default 10,000 paths per valid setup use a symbol-derived seed, independent of file order and worker count. `batch.json` includes counts, unrequested symbols and input digests. `results.csv` contains the symbol seed for individual reproduction. Batch defaults to `--validation 0` for throughput. Rerun finalists individually with nonzero validation and timestamped evidence. The batch omits the evidence feed and cannot finalize a paper decision by itself.

An 11,000-name load test is a throughput check. It cannot certify 11,000 tradable signals or data rights. Before selecting candidates, account for multiple testing, liquidity, cross-stock correlation, adverse fills, survivorship and any independent holdout.
