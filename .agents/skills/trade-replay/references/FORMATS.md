# Input guide

Use the working directory in the command examples as a placeholder. Write results to a new **private** directory outside the skill. Python 3.10+ suffices for CSV and the offline example. For Yahoo timestamps and RSS, Python must be able to read the IANA time zone database. On Windows, `py -3 -m pip install tzdata` is one option if the zone database is missing. Do not install dependencies without the operator's consent.

## Optional anonymous purchase CSV

To run the example without reading a file, use `python -B scripts/run.py frais --demo-releve --details` from the extracted skill. The fictional CSV is:

```csv
date;sens;quantite;prix_unitaire;devise;courtage;taxes;autres_frais;tarif
2026-12-21;ACHAT;10;50,00;EUR;2,00;0,00;1,00;SAXO-BE-BRU-BRONZE
```

For a local anonymous extract, `python -B scripts/run.py frais --releve "path/sample.csv" --ligne 2 --details`. English `fee-check --statement "path/sample.csv" --row 2 --details` also accepts `date,side,quantity,unit_price,currency,commission,taxes,other_fees,tariff`. Never transmit a statement or use an account identifier. Local UTF-8 CSV only, optional BOM, semicolon or comma delimiter. Header row 1. Explicit row for multiple purchases. At most 200 purchases and 128 KiB. Keep the nine columns in order. Non-future ISO date, ACHAT or BUY, positive whole shares, EUR price and account. Record all three purchase charges separately in EUR, to cents, no percentages, no blanks. If a cost is unknown, stop. Enter the matching [dated fee ID](FEES.md) only for the hypothetical online resale. The fictional extra €1 above is an expense on the receipt, never a provider tariff. No implicit sale taxes. No portfolio tracking or sale matching.

## Decision card and paper journal

For the built-in FICT exercise run `python -B scripts/run.py example` or `python -B scripts/run.py example --lang fr`. Use `python -B scripts/run.py example --json` for exactly the same `trade-card/1` data as the explicit FICT card below. The exercise accepts no file arguments and makes no reservation. A successful command can return a BLOCK verdict. Read [the first steps](../SKILL.md#start-with-the-question) before supplying an anonymous paper case.

Read [the local journal guide](JOURNAL.md) before registering a decision or following a paper scenario. `card --plan plan.json` requires explicit levels. `card --profile assets/example.json --symbol FICT --entry 101.50 --stop 100.20 --target 103.45 --qty 5` accepts a saved profile and five values. `card --report folder/report.json` preserves replay vetoes. Adding `--journal` checks the existing envelope read-only. Optional `--out` writes `card.json` and `card.html` in a fresh directory. `coach` uses the same inputs to produce a controlled French answer. `rehearse` is an isolated in-memory test.

The local ledger retains the event chain. `rejected` contains initial refusals, `variants` includes retrospective notes, and `unresolved` identifies administratively closed cases with no booked exit. `close-unknown` and `resolve-unknown` are separate explicit writes. Both take the current `--expect-head` and full `--id`. The latter also requires `--bars`. Keep `locked_cash` and `locked_loss` inside the holds. A newly recognized prior loss appears under `prior_loss`.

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
- In a cost case or a card's `sizing`, `session.status` is `within_hours`, `unverified` or `outside_session`. The last status vetoes the case. Its reason is `market_closed`, `weekday_closed`, `early_close`, `session_break` or `off_session`. An unverified date gets a calendar warning. An estimate outside session cannot start a replay.
- `until` is the final bar close. `opening_bars` sets the initial range. `reward` is the gross target multiple of risk. `block` is the number of consecutive five-minute returns per draw. `lookback` selects the most recent 15 to 500 complete training days.
- Optional `levels` contains `entry`, `stop` and `target`. Each must be on tick with stop below entry below target. For a replay the entry must agree with the known close to half a tick. Without levels, the last closed bar must be the **first** close above the opening range. For a proposed future price use `cost`.
- `limits` uses account currency. `cash` is available cash, `reserve` is protected cash, `max_investment` caps a single purchase, `risk` limits the modeled loss per scenario, `daily_remaining` is the remaining daily loss budget, and `quantity` is a whole share count. The worst loss from the lower quoted tick of the 5% stress to the last tick below the limit target must fit both limits. Read `guard_exit` (`gap`, `stop`, `time`), `guard_loss`, `guard_price`, `guard_overshoot` and `daily_guard_overshoot` for the whole range. `gap_guard_loss`, `gap_overshoot` and `daily_gap_overshoot` cover only the gap through the stop. If a time exit is worse and breaches a limit, `time_budget` or `daily_time_budget` explains the veto. If the reference worst exit is at expiry the card includes `lines.time` at the declared conversion. If this row loses money above the first market break-even, `break_even_after_time` gives the first subsequent nonnegative market tick at that conversion. Null means no recovery before the separate limit exit. Further fee jumps can still create losses. Larger losses remain possible.
- Read [fees and levies](FEES.md) before choosing `costs`. Never imply that a generic profile matches the actual account.
- The stock engines reject unknown fee or limit fields. Use finite JSON numbers for monetary amounts, rates and counts. Use null only for permitted optional values such as `exit_per_base`, `sell_bps` or `max_fill_quantity`. A named commission schedule must match the installed terms. A per-side sale levy uses `sell_levy_bps`.

## Dated declarations

The optional `profile.basis` records the authority and time for each assumption. Omitting it allows conditional arithmetic and prevents acceptance. See the [synthetic profile](../assets/example.json) for the nesting. A local declaration is never external verification.

| Field | Content |
|---|---|
| `capital_base` | Optional nonnegative fictional capital in the account currency, at the profile root. Restricts spending. A positive capital and session-dated limits enable the risk percentage. Otherwise the percentage remains null. |
| `market.price_unit` | Declare the same major currency as `market.quote` and `costs.quote`. Missing declarations require review. GBp, GBX and other minor units must first be reconciled in the local inputs, including tick, prices and fees. |
| `market.adjustment`, `market.calendar` | See [coverage and sessions](COVERAGE.md). The optional CSV columns `price_unit` and `adjustment` must match this profile at the cut. |
| `basis.fees` and `basis.tax` | Each has its own public HTTPS `source`, `version`, uppercase `scope` code, inclusive `effective_from` and `effective_until`, `consulted_on`, `next_review` and `excluded`. All dates are ISO. The tax record also needs a two-letter `jurisdiction` explicitly declared for this scenario. Personal taxation is outside the return calculation. |
| `basis.fx_entry`, `basis.fx_exit` | Each records a dated `as_of` and `source` for the corresponding rate. Use rates known or assumed at the cut. The sale rate must be explicitly supplied for a documented cross-currency case. Matching currencies require the identity conversion. |
| `basis.limits`, `basis.execution` | Each has an `as_of` date for the paper budget or execution assumptions. A quantity override requires a fresh capacity check. |

Use anonymous scenario labels only. Sources are public HTTPS references without usernames, secrets, parameters or fragments. `SYNTHETIC` identifies fictional examples. For exclusions use an explicit list of applicable codes from `tax`, `fx`, `market_fees`, `regulatory`, `custody`, `withholding`, `gains`, `withdrawal`, `network`, `rounding`, `clearing` and `other`. An unknown list or a material exclusion keeps the assessment conditional. Do not clear exclusions to change a verdict.

## Optional paper controls

The following fields extend a profile. Omitted values retain the original arithmetic. The stricter gap check still applies.

| Field | Meaning |
|---|---|
| `costs.exit_per_base` | Positive quote units per account unit on sale. Defaults to `per_base`. The fixed-scenario view uses this assumption. Dated history uses its own snapshot. The budget checks the complete credit at each applicable rate. Never insert a future observed FX rate into a historical decision. |
| `costs.spread_bps` | Full spread in basis points, 0 to 1,000. Defaults to zero. See [execution assumptions](FEES.md). |
| `limits.committed_risk` | Risk already reserved for other open paper scenarios, default zero. Deducted once from `daily_remaining`. Do not enter it twice if already deducted. |
| `limits.max_fill_quantity` | Smaller hypothetical full-fill capacity of the two legs. Zero blocks any positive size. Omission means unknown liquidity and triggers review. |
| `fees_checked_for` | Day-specific operator declaration for the custom schedule, required in addition to the dated records. Presets retain review status. |
| `savings` | Optional dated gross annual savings assumption in the account currency, as below. |

Example from the synthetic profile, for illustration only.

```json
{
  "annual_pct": 2,
  "as_of": "2025-03-03",
  "source": "SYNTHETIC",
  "currency": "EUR",
  "tax_pct": 0,
  "fees_base": 0,
  "valid_until": "2025-03-03",
  "accrual": "linear_minutes"
}
```

Use an annual percentage (2 means 2%), `as_of` and the public source. The interest model compares the unrounded debit from `at` through `until` on the same local date even when a path exits earlier. For `linear_minutes`, gross interest = debit × annual_pct / 100 × elapsed minutes / 525600. For `next_day`, value begins at the following midnight. Same-day withdrawal earns zero gross interest. The result states both value dates and accrued minutes. Net interest = gross interest × (1 − tax_pct / 100) − fees_base. Charges are for this horizon in the account currency.

Provide `currency` and a two-letter `jurisdiction` for a non-fictional net comparison. State even zero tax and fees explicitly. For older observations document coverage with `valid_until`. When costs or tax scope are unknown only gross interest can be shown. An absent source, rate, date or convention, a future or expired rate, or incompatible currency yields `savings: null` with an `unavailable` reason and the unremunerated cash comparator. No rate is fetched. Loyalty bonuses, compounding and product-specific eligibility are outside this model.

Read `cases[].passive` from cost and comparison or `sizing.passive` from a report. `cash_net` is always the zero-interest cash scenario. `savings: null` means unavailable. `break_even_win_rate` and `gap_break_even_win_rate` are fractions. Null means the target is negative. See [method and exceptions](METHOD.md).

### Shared loss budget

Run `python scripts/run.py basket --plans a.json b.json` with local paper plans. Use distinct symbols with explicit levels, identical date, time, time zone, exit time, synthetic flag, account currency, cash, reserve, remaining daily budget and committed risk. Use fictitious amounts only. Each position keeps its own exposure, risk and execution limits. Reserve existing outside risk only once, excluding the rows in this basket. The basket checks shared funding and sums each position's worst budgeted loss. It can only return BLOCK or REVIEW. It never writes a position record. Use the same fictional capital on each line. `reservation` sums each line’s largest cash requirement and largest adverse loss across the modeled shocks. In each row, `cash_required` = `entry_cost` + `exit_debit`. The capital ceiling also applies to the shared cash pool. The consolidated projection is distinct from a recorded decision. `cash_limit` is the lower of the declared ceiling and cash after reserve, floored at zero. Inspect `blocks` for all applicable collective vetoes, including a commitment already above the daily limit.

In batch results, `signals` counts valid price signals. `history_priced` + `history_unpriced` = `signals`. `fundable_considered` covers the same signals. `fundable_signals` counts those admitted by the dated assumptions and `fundable_priced` counts the subset with priced exits. `fundable_assumed` and `fundable_unconfirmed` partition `fundable_signals`. Read `fundable_missed_target`, `fundable_execution_positive`, `fundable_execution_mean_net` and `fundable_unsupported_price_losses` separately from the price-only results. For presets, `fee_due` is the earliest reminder. `fee_due_sources`, `fee_policy_due` and `fee_next_review` show its origin, internal deadline and catalogue date.

## Five-minute CSV

Use UTF-8 comma-separated CSV or CSV gzip. The first seven columns are required. The optional `volume` field uses units traded per bar. A missing column or blank means volume unknown. Zero means no reported volume. The optional `synthetic` field takes `true` for generated prices or `false` for declared historical prices. Each time is the **start** of a completed regular bar on the local exchange clock. At 10:15 use 10:10 as the final start. Include the prior sessions. These two rows just show the format.

```csv
symbol,date,time,open,high,low,close,volume,synthetic
FICT,2025-03-03,09:30,100,101,99,100.60,500,true
FICT,2025-03-03,09:35,100.60,100.90,99,100,400,true
```

Use consistent price units, split handling and session boundaries. Avoid duplicate dates, delayed partial bars and prices warped by corporate actions. The loader omits incomplete prior sessions and rejects holes in today's opening data. It cannot detect a day absent in its entirety without an independent calendar. A CSV cannot prove its own publication time. Check provider timestamps.

`--chart` accepts the saved JSON or gzip response of the single-symbol Yahoo chart adapter. For other feeds use CSV. A profile containing only the inner `profile` object works with `quick --profile`. The Yahoo adapter requires matching currency, clock and 5-minute equity bars. If a breakout is absent, `quick` writes `wait.json` and returns WAIT. A dated early close before `until` is rejected. An earlier horizon requires an explicit new calculation.

### Origin and freshness

`provenance.prices` is `synthetic`, `historical` (declared) or `unknown`. `provenance.assumptions` distinguishes illustrative terms from declared terms. A synthetic source on either side keeps the top-level `synthetic` flag true. Synthetic or unknown inputs preclude PAPER. No flag certifies a source independently.

Resolve provenance after selecting the current closed bars and the most recent complete sessions requested. A marker on another symbol, an excluded session, an older date or a later bar cannot cover the selection. Contradictions fail. One known synthetic price makes the selection an exercise. An otherwise historical file with blanks remains unknown unless an explicit global declaration covers them. The assumption flag alone cannot certify or fill price provenance.

- In `test`, the plan's top-level `synthetic` value supplies the fallback origin for unmarked prices. A generated CSV carries its own marker. Set `profile.synthetic` to true for fictitious budgets or cost assumptions, even when the prices are historical. The two example profiles carry that flag. A synthetic savings example also marks assumptions as illustrative.
- In `quick`, an example profile marks the assumptions only. For a saved chart, use `--synthetic` or `--historical` to declare the prices separately. An unmarked file without such a declaration stays unknown. Contradictory chart markers or conflicting price declarations are rejected.
- `data.last_closed` and `data.timing` describe the exchange-local decision cut. `historical` is an explicit retrospective cut. `at_cut` refers to the latest completed signal bar at calculation time. `stale` preserves an older signal for research. The decision command checks an `at_cut` report's age again.

## Outputs and interoperability

Use a new, non-existing output folder for each calculation. A user-requested journal is a separate append-only local SQLite event log. Keep inputs anonymous. `python scripts/run.py redact --report run1/report.json --out public-summary` writes only `summary.json` in a new local folder. Its eight fields are schema, release, paper-only and synthetic flags, verdict, basis status, target sign and budget status. Nothing is sent. The report, tape, input history and journal remain private.

`report.json` is the research record (`trade-replay/12`). `report.html` is a French, printable card. `--json-only` skips HTML. `--tape` also creates `bars.json`, a data-only exchange format called `trade-bars/4`. Its clock lists the ends of the five-minute bars. `prior` contains pairs of date and flattened open/high/low/close arrays, and `current` is a flattened array only through `at`. `prior_volume` and `current_volume` hold one number or null per bar in the same order. The file carries provenance, timing, levels, model settings and the cost profile. It omits cash, quantity, private limits, report IDs, journal data and evidence text. It still contains market data that can be sensitive or licensed. Keep it private.

Release 0.11.1 keeps schema 12 and checks the application version as well. Regenerate reports from the original inputs, including those from 0.11.0. Loss and cash reservations can change for earlier versions. Do not edit the schema to reuse an old file. The report freezes the visible [news and collection times](EVIDENCE.md) and `evidence.calendar` at the cutoff. It also freezes the available paper envelope, entry convention and full-precision holds under `funding`. The Python card and journal use `trade-card/1` and `trade-journal/1`. Decisions created before 0.4.0 stay separate.

The report and card expose `method_evidence`. Its `signals` count is the common denominator for `theoretical_priced` and `fundable`. Only `fundable_priced` has both dated capacity and a priced result under those dated assumptions. `fundable_assumed`, `fundable_unconfirmed`, `fundable_missed_target` and `unsupported_price_losses` summarize the separate [subsequent volume check](METHOD.md). The detailed data stays in `history.fundable_execution.cases` in the private report. Historical amounts retain full precision outside the numerical tie interval. `positive_net`, `negative_net` and `zero_net` cover priced results before display rounding. `validation_n` counts expanding-window observations on the theoretical series. `favorable` stays false. For pretrade and manual levels, these counts are null. A dated profile marked synthetic makes the report and its portable copy illustrative. Editing counts or interpretation invalidates the report even if the ID is recalculated.

### Dated history and private tests

See [local protocols](VALIDATION.md). For ORB, `--history-profiles` takes an object keyed by local ISO date, each value containing only `known_at` (same-day local time with minute precision) and a complete `profile`. The replay includes assumptions, all theoretical entries, omissions, dated financial checks and unresolved exits. Manual-level reports have `history: null`. A portable tape never carries dated profiles. Funding evidence belongs to Python only.

`study-plan` records a `trade-study-plan/1` in a separate private SQLite file. The report is `trade-study/1` and is a one-time evaluation of price observations only. `pilot` creates a `trade-pilot/1` benchmark in memory. An explicit `--out` writes exercises and a separate correction. `pilot-score` takes only coded anonymous rows and returns aggregates. Compare `balanced_median_ms` across modes only when `complete` is true. Each case contributes one median. The response counts remain visible even if `equal_counts` is false. Never distribute these inputs, registries or reports.

Read the [private review guide](REVIEW.md) for `replay-reject`, `weekly` and `annual`. A 0.4.0 journal can be read without rewriting it. Appending a `replay_reject` event makes the journal incompatible with the older reader. Keep a separate copy before the first change. Period statements use `trade-review/1`. They contain private case IDs and amounts, and are separate from the categorical `redact` export.

A browser can import `validateTape`, `replay`, `pricePlan`, `withTariff`, `spotExact`, `spotPlan` and `priceBands` from [the local ES module](../scripts/replay.mjs). Use a runtime supporting JSON import attributes and keep [the fee catalogue](../assets/fee-book.json) at its relative path. See [type declarations](../scripts/replay.d.mts). Supply local limits via `replay(tape, {quantity, limits})` or the fifth argument of `pricePlan`. For a local capital ceiling pass `limits.capital_base` in account currency. The effective cash is the lower of this ceiling and cash after reserve, floored at zero.

- `trade-bars/4` includes `source_decision`. A linked export carries `seed`, `paths` and public blocking categories only. Cash, exposure and capital use `funding_limit`, stop and gap budgets use `loss_limit`. Other supported codes are `liquidity`, `stress_budget`, `stress_unpriced`, `costs_exceed_target`, `entry_volume`, `negative_net`, `halt` and `other_veto`. A null source or an older `trade-bars/3` tape supplies no source verdict. Keep the tape private. These fields do not authenticate the file.
- A `trade-scenario/6` result has `scope: portable_only`. Display `notice`, `mode`, `state` and the separate `source_blocks` and `local_blocks`. Null source blocks mean no linked report. An empty list means no source veto was supplied for that report. Local checks cover target costs, entry volume and simulated mean even without limits. `budget_checked` shows if local limits were supplied. `sizing.blocks` is only the optional sizing check. Read the top-level `blocks` for the union. Any known veto means BLOCK. Otherwise the result remains REVIEW.
- `mode` is `standalone` without a source or `unverified` when private inputs cannot be compared. A linked scenario with explicit quantity, limits, levels, costs, reward, or changed seed or path count is a `variant`. A variant retains source vetoes. Both `full_verdict_available` and `eligible` are always false. A complete recalculation in Python is necessary before any paper decision. Dated funding, validation, savings, fee evidence, events and journal checks remain local to Python.

```sh
python scripts/run.py check --report run1/report.json --bars later.csv
python scripts/run.py decide --report run1/report.json --id FULL_ID --action reject --reason risk --journal LOCAL_FOLDER
```

`check` observes a local CSV once. A price touch is recorded under `touch`. A target without sufficient volume or capacity returns `unfilled` and a null net. `without_target` follows the stop and scheduled exit independently and can still be `waiting`. An uncertain stop or time exit also has a null net. `assumed_fill` requires sufficient declared capacity, entry volume and exit volume. `fill_status` names the first unsupported condition. `full_fill.net` is a separate arithmetic hypothesis at the original rate. It can be null outside the fee schedule. `followup_origin` describes the later file independently of the original report.

In both languages, `execution.basis` is `paper_supported`. Its conditional mean is null if `assumed` is zero. `execution.volume_only` ignores the capacity limit and can continue past a missed target. Only that hypothesis can use a subsequent fallback exit. The two samples overlap. Never add their counts. See [the method](METHOD.md).

Only record a requested decision after checking the exact full `id`. A repeated decision is rejected. The journal adds events and never edits previous records. Keep an independent copy of the last trusted `head` for a later `ledger --expect-head` check. A local hash chain has no signing authority. No command places an order.

## Optional private formats

The [extension guide](EXTENSIONS.md) provides executable fixtures and limits. `fee-review` accepts a candidate `trade-fees/2` and produces `trade-fee-review/1`. `calendar` filters `trade-calendar/1` into `trade-agenda/1`. `companies` filters `trade-companies/1` into `trade-company-pilot/1`. `spot-demo` produces `trade-spot-example/1`. Use `spotExact` for exact numeric strings and `spotPlan` only for approximate display. None of these standalone documents is a decision, tape or journal.
