# Comparing costs

**Does a profitable gross move survive the round trip?** Test with your tariff before running a simulation. All amounts are estimates. Check the original source for the account entity, plan, instrument, exchange, routing, eligibility, turnover, taxes and date. The fixed catalogue carries an inherited consultation date of 21 December 2026. A current web page can differ from this snapshot.

### Brokerage before purchase · `frais` / `fee-check`

Only cash shares in EUR on an EUR account. Of 81 EUR entries in the [fee book](../assets/fee-book.json), 49 have both a consultation date and a dated schedule. No missing rate is filled with a default. Never infer the investor's tax country from the broker.

- [Saxo Belgium, online cash equities](https://www.home.saxo/-/media/documents/regional/fr-be/liste-des-tarifs-negocier.pdf?revision=0e03e61d-fc44-405b-b811-b7d62c5b9205), effective 2025-10-01, pp. 2–3 and 5. For Brussels Bronze (`SAXO-BE-BRU-BRONZE`), each commission is `max(€2, gross EUR × 8 / 10,000)`. The €500 fictional example uses €2 at entry and €2 at an unchanged price.
- [Bolero Belgium, online stocks](https://www.bolero.be/uploads/media/667ecf16b9522/101-tarifs-fr.pdf), S101, January 2026, p. 2. Only the edition month is known. The bands depend on the venue and order size. Check the original terms, particularly for amounts above €250,000.

The brief, ticket, series, cadence and robustness examples use the same dated entries. Each ticket is assumed to be a separately billed online order. Do not equate partial fills with distinct commissions. The [public Belgian account tiers](https://www.home.saxo/fr-be/accounts/account-levels) also showed the Euronext Bronze minimum and rate on 2026-12-22. This cross-check does not establish a new effective date or verify account eligibility.

The [portfolio shock](SHOCK.md) uses the same sale schedules. Its two positions are already paid for. At the example Brussels Bronze prices, `max(€2, €3,000 × 0.0008) + max(€2, €500 × 0.0008) = €4.40`. At the alternative €2,400 and €400 sale values it is €4.00. The online rate and minimum were checked against the public tiers page on 2026-12-22. For the fee-step test, S101 p. 2 shows €5 on a €1,000 German-market sale and €15 at €1,000.01. A €0.01 price decline can leave €9.99 **more** after this change of bracket. The market value still fell. Do not mix the separate ETF playlist or Expert Market fee with this example.

The 2026-12-22 document review confirmed the Belgian Bronze EUR example, the online scope and the dated Bolero edition. A telephone order incurs additional costs under the Saxo document (p. 5). Bolero's Expert Market uses a separate fee (p. 2). Neither is covered. On a repeat check on 2026-12-22 the Saxo PDF did not reopen. The public tiers page still showed the example commission. The dated PDF reference and the catalogue date are retained. The end date and other schedules require separate verification. [Saxo's educational example dated 2026-06-10](https://www.help.saxo/hc/fr-be/articles/24133119654557-Commencez-vous-%C3%A0-investir-sans-pi%C3%A8ges) also illustrates the minimum in Brussels.

The separate [Belgian TOB exercise](TOB.md) adds a transaction tax **only after an explicit scope declaration**. [Code des droits et taxes divers, articles 120–124 and 204/2](https://www.ejustice.just.fgov.be/eli/loi/1927/03/02/1927030201/justel) and [SPF Finances](https://finances.belgium.be/fr/entreprises/autres-taxes/pour-organismes-financiers-et-compagnies-assurance/taxe-sur-les-operations-de-bourse), checked 2026-12-22. For this qualifying case only, each purchase and sale uses 0.35% of the gross consideration before brokerage (from 2018-01-08), capped at €1,600 per transaction (from 2017-01-01), rounded per collection to cents with half a cent rounded up. This is separate from any tax or withholding on capital gains. Recheck the instrument, parties and rules for the date in question. Never add this tax a second time to recorded costs.

Both catalogue consultation dates are 2026-12-21 (inherited). No end date is known. These are conditional estimates. Confirm eligibility, current fees, rounding, duties and exchange charges separately. Never apply the snapshot to an earlier date. Taxes, spreads, FX, execution losses and other costs fall outside the brokerage calculation.

### Dates and source limits in 0.11.4

The bundled [fee book](../assets/fee-book.json) contains 209 equity schedules and 185 spot tiers grouped into 37 source families. The 21 December 2026 consultation date is inherited from the earlier catalogue. It is not a new source check. The offline comparison against 0.6.0, 0.7.0, 0.7.1, 0.7.2, 0.7.3, 0.7.4, 0.7.5, 0.7.6, 0.7.7, 0.7.8, 0.7.9, 0.8.0, 0.9.0, 0.10.0, 0.11.0, 0.11.1, 0.11.2 and 0.11.3 on 22 December 2026 confirmed all 394 numeric schedules and all 37 source records are unchanged. Any rate can be out of date. The EUR 25 step above EUR 100 used to test time exits is a fictional CUSTOM input. It does not describe any listed provider. Rereading a saved report does not extend its review window.

Local snapshot `2026-12-21.1` has the following `active_digest` in the private review.

```text
2be4f875e045da34175f1e1c88a09bb5e749da7fab7098b8fe962154a25f6dac
```

This is the SHA-256 of the UTF-8 compact JSON produced by `common.packed` with sorted keys. Compare it with the local source records before interpreting a change. It identifies this copy only. Human checks of the provider, publication date, scope, exclusions and terms remain necessary. The default internal policy places 22 families with spot schedules on the 20 January 2027 list and 15 other families on the 21 March 2027 list.

The [dated history](VALIDATION.md) accepts a complete CUSTOM cost declaration known on each signal date. Never copy a catalogue row into the past without independent evidence. The six fictional pilot cases use flat EUR commissions only, EUR/EUR at 1, no tax on transactions and no modeled personal tax. These are arithmetic exercises. The local example savings assumption is 2% for 3 March 2025 and has no current rate status.

| Field in each family | Reading |
|---|---|
| `url`, `scope`, `note`, `excluded` | Original reference, instrument and fee scope, exceptions and examples of charges outside the quote. Model separate levies and FX explicitly. |
| `consulted_on`, `consultation_basis` | Inherited catalogue date. A later consultation cannot establish what was known at an earlier cut. |
| `effective_from`, `effective_until` | Inclusive bounds only where documented. A null value means unknown. The Saxo Belgium note identifies 2025-10-01. The other 36 start dates and all end dates are unknown. |
| `version`, `snapshot_version` | Source edition where identified. Bolero S101 is dated January 2026 without an exact day. The local snapshot identifier belongs to the project. |
| `next_review` | Local review reminder of 2027-03-21, 90 calendar days after the catalogue date. This is a maintenance assumption. It certifies no expiry date and runs no scheduled action. |
| `policy_due`, `cadence_days`, `policy_origin` | Internal reminder = consultation + calendar days. Default 30 days for a family containing spot tiers, 90 otherwise. Only a separate local review may override this interval. |
| `due`, `due_source`, `due_sources` | First of the internal reminder, catalogue reminder and known end date. Read all origins in `due_sources` for ties. `due_source` is the first of those origins in that order. |
| `deadline_as_of`, `days_left`, `status` | At the scenario date, or the local day if undated, compare the earliest reminder with that date. Zero or fewer days yields `due`, one to seven days `soon`, otherwise `pending`. `fee-review` uses its explicit review date. |

The FICT card uses local illustrative inputs only. Its 8 basis points, USD 1 minimum per side and 25 basis points of FX conversion match the stored SAXO-BE-NASDAQ-BRONZE example. The printed start date of 1 October 2025 is **after** the fictitious 3 March 2025 session. This comparison cannot validate those inputs for that date. The tax of 35 basis points per side, EUR 1,600 cap, fixed conversion of 1.10 USD per EUR and execution drag are independent hypotheses. Personal tax is outside the model. The card must preserve this distinction.

Read `schedule.issues` and `basis` before using a number. The engine checks effective dates against the paper session and review dates against the local day of evaluation. An unknown date, incomplete scope, expired or future terms, overdue review, synthetic example or unconfirmed tax jurisdiction precludes a documented assessment. Presets remain conditional even with an effective date. `compare --write-plan` removes earlier attestations. `spot --date YYYY-MM-DD` records the comparison date and always returns REVIEW. Without the date the scenario is undated. No external lookup occurs. The calculation also retains its local `review_as_of` day. An overdue date on either clock raises `review_due`. A past countdown cannot clear that warning today. `CUSTOM` has no inferred catalogue deadline.

For a private local diff use [fee-review](EXTENSIONS.md). The internal 30-day cadence for sources with spot tiers brings their first review to 2027-01-20. Other sources default to 90 days. The earlier of the cadence, an explicit review and a known end date wins. A review date is an internal reminder. The example doubles a minimum on a copy only. A change to fees, FX, scope, tiers or dates needs a human recheck of all affected plans.

The default comparison on 2027-01-19, 2027-01-20 and 2027-01-21 gives respectively +1, 0 and −1 day for all 185 spot tiers. The original catalogue reminder stays 2027-03-21. The 15 equity families share an internal and catalogue reminder on that later date. A reminder alone cannot establish that a fee applied or expired.

The [T13 review](REVIEW.md) uses a separate, deliberately invented flat EUR 0.50 per side, EUR/EUR, no transaction taxes and no other costs. No tariff or tax jurisdiction is assigned. Period statements preserve the sources frozen in each decision. Never apply the latest catalogue retrospectively. The yearly summary is a fictional simulation with no personal tax calculation.

### Find an equity tariff

```sh
python scripts/run.py fees --search Nasdaq --asset equity
python scripts/run.py fees --quote JPY --asset equity
python scripts/run.py compare --plan assets/price-check.json --tariff SAXO-BE-NASDAQ-BRONZE LIGHTYEAR-US
python scripts/run.py compare --plan assets/price-check.json --tariff IBKR-US --fx-bps 0 --write-plan research.json
```

Use `--fx-bps 0` only if no FX markup is appropriate for the scenario, e.g. pre-funded balances. The example changes only the modeled conversion cost. The plan's exchange rate, tax, tick, slippage and size remain. Before comparing actual accounts, correct all of those. If no conversion occurs and you need a pure local calculation, use the same currency for account and quote, `per_base=1` and `fx_bps=0`. Do not apply a EUR tax ceiling as a USD ceiling.

[fee-book.json](../assets/fee-book.json) contains 209 equity schedules in 27 quote currencies, plus 185 cash spot tiers across 17 platform names. Counts include routes, account levels and pair categories. The `sources` object provides a URL, scope, limitations and any indicative FX rate for each schedule family. Zero brokerage can still involve exchange and regulatory fees. No preset verifies eligibility or access to a venue. The outputs preserve input order and make no broker recommendation.

- Saxo Belgium Bronze, Silver and Gold include instrument-specific minima and the OTC/TSX Venture per-share rates with caps. The source lists a 25 bp conversion markup. The approximation applies it to the notional, with a fixed exchange rate. The actual broker may convert fees separately.
- Interactive Brokers includes Fixed, SmartRouting or direct schedules according to the market. US and Canadian dollar caps take priority over minimums. `IBKR-T1` covers only the initial monthly band on a few markets. Select a different tariff for subsequent volume. No aggregation of marginal tiers or automatic account routing.
- Bolero uses banded online brokerage and assumes a started additional block is charged in full. An exit at the next commission step can become unprofitable again. Check the actual target separately from the first break-even tick.
- On 22 December 2026 the Germany row of Bolero S101 (January 2026, p. 2) confirmed €5 for €250.01 through €1,000 and €15 for €1,000.01 through €2,500. These are online brokerage fees per side for the ordinary share example. The ETF playlist has a separate rate. The exact effective day and the end date remain unknown. Charges beyond the documented top band are refused.
- Lightyear EU, Nordnet FI and SE, XTB International, Swissquote CH, Zerodha and eligible online US retail schedules each have a restricted scope. Verify market data surcharges, minimum order, balance and monthly allowances. Check if a quoted price uses subunits. Convert UK pence into pounds and adjust the tick before applying a GBP schedule.
- `--write-plan` creates a new file with the chosen terms and retains the original market profile. It does not change exchange or currency automatically. A catalogue plan receives a review flag during replay. If an assigned price has changed, create a custom profile and document the reason.

Both engines check a named `tariff` against the installed catalogue. Quote currency, proportional rates on both sides, minimum, caps, fixed fee, per-share charge and every commission band must match. Unknown keys and conflicting terms are rejected. Use `CUSTOM` for explicitly documented alternative assumptions. Currency conversion and transaction levies remain separate inputs. A named preset cannot inherit a prior `fees_checked_for` confirmation.

Two regression examples use the catalogue dated 21 December 2026. Its Saxo Belgium source note cites 1 October 2025, pp. 2–3 and 5. The Nasdaq Bronze illustration uses 8 bp with a USD 1 minimum per side and a separate 25 bp FX markup. This schedule postdates the fictional March 2025 demo. The Bolero S101 note cites January 2026, p. 2. In the German equity example, brokerage moves from EUR 5 at EUR 1,000 to EUR 15 immediately above that consideration. Both examples verify arithmetic against stored terms. Their applicability to another date or account remains unverified.

### Units, sides and taxes

Use basis points. One bp is 0.01%. For example, 0.08% is **8 bp**. `per_base` gives quote units per account currency unit on entry. `exit_per_base` defaults to the same value and is a hypothetical rate in the same units on sale. Both rates must be 1 for matching currencies. All brokerage minima, caps and fee tiers denominated in quote currency still use each leg's quote consideration. The tax ceiling stays in account currency.

Enter the full bid-ask spread as `spread_bps` when starting from midpoint prices. Execution drag is `(slippage_bps + spread_bps / 2) / 10000`. It increases the entry price and reduces stop and time-exit prices. Keep the spread at zero if already included in the assumed fills or slippage. Entering both without separating them double-counts the spread. An executed limit target fills at its price. The separate missed-limit diagnostic keeps only stop and timed exits. No queue, partial-fill, variable-spread or market-impact model is inferred.

The [stress matrix](METHOD.md) separates +25 bp of entry slippage from +25 bp on both market legs. Multiply the exit conversion rate by 1.0025 for the FX-only and combined shocks. Limit sales do not receive market slippage. Reprice the affected legs including every commission step and cap. Same-currency scenarios omit FX shocks. If the stressed entry exceeds the last known commission band, affected sensitivity fields are null and the budget is blocked. A target that becomes nonpositive in isolation or under the combination gets a caution.

An unconfirmed fee date triggers review. Use `profile.fees_checked_for` only after independently checking the applicable terms for the scenario date. A catalogue date is a snapshot date. The tool flags a different observation date and preserves the source and limitations during comparison. Changing a tariff removes the previous confirmation. Catalogue presets always require review.

Per side, on the post-slippage consideration, the broker commission is the greater of `minimum_quote` and the sum of proportional `commission_bps` and `per_share_quote` times quantity. Optional `sell_bps` replaces the proportional rate on sale. Positive `maximum_quote` and `maximum_bps` cap the commission. Finally `fixed_quote` is added. A tiered schedule instead uses `brackets` as ascending triples of inclusive upper value in quote currency, floor in quote and rate in bp. Fees cannot decrease at the boundary. The first viable tick is found separately inside each interval.

`tax_bps` models a common per-side transaction tax, capped at `tax_cap_base` per order in account currency. A zero ceiling means uncapped. `buy_levy_bps` and `sell_levy_bps` model simple additional uncapped charges independently. Override them with `--buy-levy-bps` and `--sell-levy-bps` when appropriate. For example, a qualifying UK share may incur a [0.5% purchase duty](https://www.gov.uk/tax-buy-shares), or 50 bp. Venue alone cannot establish that it applies. Check exceptions, netting and all local rules.

The illustration uses 35 bp of Belgian TOB with a €1,600 ceiling for the assumed ordinary share. See [Wikifin](https://www.wikifin.be/fr/impots-emploi-et-revenus/declaration-dimpots/vos-revenus-mobiliers/les-taxes-sur-vos) and the [Saxo price list](https://www.home.saxo/fr-be/rates-and-conditions/stocks/commissions). Do not apply those settings to funds or another residence by default. Local stamp duties, rounded assessments, regulatory fees, exchange fees, tax on gains, custody, financing and real spreads require separate verification. **Net** always means after modeled inputs only.

### Crypto spot, fractional quantities

```sh
python scripts/run.py fees --asset spot --search Bitvavo
python scripts/run.py spot --tariff BITVAVO-A-1 --quote EUR --entry 80000 --exit 80400 --quantity 0.001 --tick 0.01 --buy maker --sell taker
python scripts/run.py spot --tariff CUSTOM --quote USDT --entry 100 --exit 102 --quantity 1.25 --tick 0.01 --maker-bps 8 --taker-bps 13 --slippage-bps 4 --extra 0.15
```

Each code refers to an explicit tier, **not** a volume recommendation. Check the pair and country on the linked schedule. A posted order that adds liquidity is a maker, and an immediately matched order is a taker, even if it is a limit. The default assumes taker on both sides. Partial matches can mix roles. Use a weighted custom rate if known. Negative maker rates model explicit rebates only.

[Fractional spot arithmetic](EXTENSIONS.md) handles `--buy-fee-asset` and `--sell-fee-asset` independently. Defaults use quote fees and the same quantity on each side. Base fees require `--quantity-step`. State the symbol with `--base-asset` when known. Set `--min-quantity` and `--min-notional` for each leg's checks. Missing constraints are unmodeled. `--extra` is an additional round-trip cost in quote units. Slippage is adverse on both sides.

`buy_fee` and `sell_fee` use the respective fee assets. Their quote equivalents use the scenario exit price for fees in the base asset. `net` measures cash only. `remaining_quantity` stays in inventory. `remaining_value` is its indicative value at the exit price. `friction` includes that non-cash difference. Use `costs_excluding_residual` to isolate modeled charges and slippage. Report all three separately. Use decimal strings with up to 18 fractional places. The first break-even tick must also satisfy the exit minimum. Withdrawal, conversion, personal tax, fee rounding and blockchain fees are never inferred. No leverage, derivative pricing or 24/7 candle replay.
