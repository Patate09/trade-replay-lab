# Input guide

Use the working directory in the command examples as a placeholder. Write results to a new **private** directory outside the skill. Python 3.10+ suffices for CSV and the offline example. For Yahoo timestamps and RSS, Python must be able to read the IANA time zone database. On Windows, `py -3 -m pip install tzdata` is one option if the zone database is missing. Do not install dependencies without the operator's consent.

## Start with a complete synthetic case

```sh
python scripts/run.py sample --out fixtures
python scripts/run.py test --bars fixtures/bars.csv --plan fixtures/plan.json --out run1 --tape
```

`fixtures` now contains a plan, five-minute bars, a profile dictionary and a one-line job manifest. The same bars can be used with `batch`. The sample is synthetic. Output JSON uses decimal points. Date strings are ISO dates. Keep leading zeros on tickers.

## One company

Start with [the sample plan](../assets/example.json) or [a plan with all three prices](../assets/price-check.json). The latter uses historical prices and an **invented** budget. Use your own parameters on a copy.

- `symbol` is the unique instrument key for that data source. Use exchange suffixes where needed. `date` and `at` specify the exchange-local **close** of the last available bar. `synthetic` must be true for generated fixtures.
- `market.quote` is the price unit in three capital letters. `hours` is a list of continuous regular trading intervals. For example, `[["09:00","11:30"],["12:30","15:30"]]` preserves a lunch break. No overnight sessions. `early` can map dates to an early close. Use the actual exchange calendar, tick and timezone. Supply a constant tick for this price range. Variable tick ladders and lot rules need independent checking.
- `until` is the final bar close. `opening_bars` sets the initial range. `reward` is the gross target multiple of risk. `block` is the number of consecutive five-minute returns per draw. `lookback` selects the most recent 15 to 500 complete training days.
- Optional `levels` contains `entry`, `stop` and `target`. Each must be on tick with stop below entry below target. For a replay the entry must agree with the known close to half a tick. Without levels, the last closed bar must be the **first** close above the opening range. For a proposed future price use `cost`.
- `limits` uses account currency. `cash` is available cash, `reserve` is protected cash, `max_investment` caps a single purchase, `risk` limits the modeled stop loss, `daily_remaining` is the loss budget still available today, and `quantity` is a whole share count. The cash gate uses the smaller of max investment and cash after reserve. The stop gate uses the smaller risk limit. A gap can exceed both.
- Read [fees and levies](FEES.md) before choosing `costs`. Never imply that a generic profile matches the actual account.

## Five-minute CSV

Use UTF-8 comma-separated CSV or CSV gzip. Required columns are shown below, plus optional volume. Each time is the **start** of a completed regular bar on the local exchange clock. At 10:15 use 10:10 as the final start. Include the prior sessions. These two rows just show the format.

```csv
symbol,date,time,open,high,low,close,volume
FICT,2025-03-03,09:30,100,101,99,100.60,500
FICT,2025-03-03,09:35,100.60,100.90,99,100,400
```

Use consistent price units, split handling and session boundaries. Avoid duplicate dates, delayed partial bars and prices warped by corporate actions. The loader omits incomplete prior sessions and rejects holes in today's opening data. It cannot detect a day absent in its entirety without an independent calendar. A CSV cannot prove its own publication time. Check provider timestamps.

`--chart` accepts the saved JSON or gzip response of the single-symbol Yahoo chart adapter. For other feeds use CSV. A profile containing only the inner `profile` object works with `quick --profile`. The Yahoo adapter requires matching currency, clock and 5-minute equity bars. If a breakout is absent, `quick` writes `wait.json` and returns WAIT. A saved chart is a historical input.

## Outputs and interoperability

`report.json` is the research record. `report.html` is a French, printable card. `--json-only` skips HTML. `--tape` also creates `bars.json`, a data-only exchange format called `trade-bars/1`. Its clock lists the ends of the five-minute bars. `prior` contains pairs of date and flattened open/high/low/close arrays, and `current` is a flattened array only through `at`. The file carries levels, model settings and the cost profile. It omits cash, account identifiers and limits. It still contains market data that can be sensitive or licensed. Keep it private.

A browser can import `validateTape`, `replay`, `pricePlan`, `withTariff`, `spotPlan` and `priceBands` from [the local ES module](../scripts/replay.mjs). See [type declarations](../scripts/replay.d.mts). The portable replay recomputes price paths and fees. Validation diagnostics, limits, events and paper decisions remain with the Python engine. Passing a fee gate is never a brokerage authorization.

```sh
python scripts/run.py check --report run1/report.json --bars later.csv
python scripts/run.py decide --report run1/report.json --id FULL_ID --action reject --out journal
```

Only record a requested decision after checking the exact full `id`. Each record is exclusive-create. An altered report or second decision is rejected. An ID detects accidental changes. It is not a digital signature. No command places an order.
