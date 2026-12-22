# Portfolio shock · Choc sur plusieurs lignes

Use `choc --demo --json` or `shock --demo --json` after the skill launcher for a requested exercise. For a different **fictional** case use `--stdin --json` instead of `--demo --json`. Never ask for a real list of holdings. Use distinct anonymous positions, no issuer names or account references. Nothing is written.

Ask which quantity the person wants to test. “How much could the account drop?” can mean two different things. Show **both** comparisons. If a limit is supplied, first confirm whether it starts from the gross value displayed on the account (`displayed`) or the proceeds of a hypothetical immediate sale (`liquidation`). Without a choice, leave out both optional keys and explain the two numbers. Do not select whichever passes.

## Example input

```json
{
  "account": "EUR",
  "quote": "EUR",
  "tariff": "SAXO-BE-BRU-BRONZE",
  "cash": "500.00",
  "positions": [
    {"quantity": 30, "current": "100.00", "shocked": "80.00"},
    {"quantity": 10, "current": "50.00", "shocked": "40.00"}
  ],
  "basis": "liquidation",
  "loss_limit": "700.00"
}
```

- One confirmed [online fee schedule](FEES.md) and exchange for all lines. Fully paid whole shares. From 1 to 12 separate holdings, one sale each. Combine lots of the same holding if they would make up one sale. Do not split commissions by acquisition date.
- `cash` is nonnegative money left **after** past purchases. Give prices and balances in euros with at most two decimal places. Positive integer quantity up to 999,999,999. Current gross including cash and any loss limit must each be at most €1 billion. Respect any lower order cap in the fee book.
- Provide explicit unit prices under the shock, between zero and the current positive price. If a percentage would put a price between cents, ask for a price at the supported precision. Do not silently round to zero. Zero means no sale and no recovery. Any positive price models a sale, even when brokerage exceeds the proceeds.
- No TOB, income tax, capital gains tax, currency move, spread, slippage, settlement guarantee, leverage or forecast. No automatic tax jurisdiction. This instantaneous repricing cannot establish acquisition profit, a trade break-even price, a hit rate or the probability of a loss.

## Check the calculation

For each scenario separately, `gross = cash + sum(quantity × price)` and `net = gross − sum(sale brokerage)`. Each sale uses the price in **that** scenario. Do not add the two sets of costs. The dated Brussels Bronze example uses `max(€2, 0.0008 × sale value)` per positive line, effective 2025-10-01 according to the [source](FEES.md), catalogue checked 2026-12-21. Check for changes.

| Hypothesis | Gross including cash | Sale costs | Net |
|---|---:|---:|---:|
| Current prices | €4,000.00 | €2.40 + €2.00 | €3,995.60 |
| Both prices down 20% | €3,300.00 | €2.00 + €2.00 | €3,296.00 |
| Both worthless, no sale | €500.00 | €0.00 | €500.00 |

From current net the loss is `3,995.60 − 3,296 = 699.60`. Contributions are €599.60 and €100. From displayed gross it is `4,000 − 3,296 = 704`. A €700 limit therefore leaves €0.40 on the first basis and is exceeded by €4 on the second. A negative signed loss indicates a higher net receipt, possible at a commission step even when a price declines. Show the fee step. Do not treat it as a market gain or an invitation to trade.

`cash_required` adds each negative sale credit as a positive debit before inflows. `cash_shortfall` subtracts available cash with a floor at zero. `final_shortfall` is the deficit after all sales settle. Never deduct the required cash again from the net. If funding is missing in either scenario, label the balances theoretical and identify the shortfall before discussing any remaining limit.

For an instantaneous comparison the current net, if nonnegative, stays unchanged as idle cash. There is no elapsed time, accrued interest or dated savings rate. A longer horizon would require dates, costs and a sourced alternative. Neither the stress nor the zero case bounds every possible loss.
