# Comparing costs

**Does a profitable gross move survive the round trip?** Test with your tariff before running a simulation. All amounts are estimates. Check the original source for the account entity, plan, instrument, exchange, routing, eligibility, turnover, taxes and date. This is a fixed catalogue checked on 21 December 2026. A current web page can differ from this snapshot.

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
- Bolero uses banded online brokerage and assumes a started additional block is charged in full. An exit at the next commission step can become unprofitable again. Check the actual target separately from the first break-even tick. Charges beyond the documented top band are refused.
- Lightyear EU, Nordnet FI and SE, XTB International, Swissquote CH, Zerodha and eligible online US retail schedules each have a restricted scope. Verify market data surcharges, minimum order, balance and monthly allowances. Check if a quoted price uses subunits. Convert UK pence into pounds and adjust the tick before applying a GBP schedule.
- `--write-plan` creates a new file with the chosen terms and retains the original market profile. It does not change exchange or currency automatically. A catalogue plan receives a review flag during replay. If an assigned price has changed, create a custom profile and document the reason.

### Units, sides and taxes

Use basis points. One bp is 0.01%. For example, 0.08% is **8 bp**. `per_base` is units of quote per one account currency unit. The order model assumes a single execution per side, the same FX rate both ways and full fills. Adverse `slippage_bps` applies on entry, stop and time exit. The target assumes an executed limit at its price. No unfilled order model.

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

Results are decimal strings in the quote asset. `--extra` is an optional additional round-trip cost in the same unit. Slippage is adverse on both sides. The buy and sell quantities are equal. A fee paid in the asset acquired can reduce sellable units. Withdrawal, conversion, tax, funding, blockchain fees and minimum quantities are not inferred. No leverage, derivative pricing or 24/7 candle replay. Generic profiles do not certify legal availability, custodial safety or service quality.
