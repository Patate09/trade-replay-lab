# Did I earn it or deposit it? · Ai-je gagné ou versé cet argent ?

Use `apports` (French) or `flows` (English) with `--demo` or `--stdin` and optional `--json`. Only use anonymous fictional figures. No statement, name, broker, ticker, real balance or contact details. If the person only knows the opening, closing and dated cash movements, the money result may be calculable but the time-weighted return usually is not. Ask for the missing **pre-flow** valuations. Never guess them from the ending balance.

## Fictional example

```json
{"currency":"EUR","start":"2026-01-02","opening":"1000.00","rows":[
  {"date":"2026-01-30","value":"800.00","flow":"500.00"},
  {"date":"2026-02-27","value":"1430.00","flow":"0.00"}
]}
```

Le solde gagne 430 € et pourtant le portefeuille perd **70 €**. Le 30 janvier, les 800 € sont mesurés **avant** de verser 500 €. La deuxième période commence donc à 1 300 €. Le versement masque la perte dans la variation du solde. Il ne change pas le résultat.

| Step | Opening | Net value before flow | External flow | After flow | Money result |
|---|---:|---:|---:|---:|---:|
| 2 Jan → 30 Jan | 1,000 | 800 | +500 | 1,300 | −200 |
| 30 Jan → 27 Feb | 1,300 | 1,430 | 0 | 1,430 | +130 |

- **Money.** `1,430 − 1,000 − 500 = −70 EUR`. At the same dates, cash with the same flows and no interest or fees ends at €1,500. This is a bookkeeping reference. No sourced savings rate or investable benchmark is supplied. If these cash flows require an overdraft, report the first impossible withdrawal and suppress the cash comparison.
- **Restoring the nominal contributions.** With no more transfers, costs or taxes, the remaining €1,430 would need a further €70, or `70 / 1,430 × 100 ≈ 4.8951%`. This is a threshold, never a forecast. If nothing remains, no finite percentage recovers the loss.
- **Time-weighted return (TWR).** Each subperiod starts immediately after the previous flow. Multiply the ratios of value before flow to starting balance and subtract one. Here `(800 / 1,000) × (1,430 / 1,300) − 1 = −12%`. This describes the path of a unit invested throughout. Do not divide the money loss by all deposits or apply TWR to them. Money results and TWR can have opposite signs.
- **Drawdown.** Start a flow-neutral index at 1. Its levels are 1, 0.8 and 0.88. Maximum loss relative to any prior peak at the observation dates is `max(1 − level / peak) = 20%`. Regaining the old **index peak** from the last level requires `1 / 0.88 − 1 ≈ 13.6364%`. This is distinct from restoring the euros contributed. Intraperiod risk can be larger. A percentage can round to 100% in JSON. Check `total_loss` and `index_level` before declaring a full loss.

## Input and limits

- One currency throughout, no conversion. EUR, USD, GBP, CHF, CAD, AUD, NZD, HKD, SGD, INR, BRL, MXN, PLN, SEK, NOK, DKK and ZAR use the two-decimal exercise. No country or tax status is inferred.
- Positive opening value, ISO calendar dates in increasing order and 1–24 valuation rows. Amounts in major units up to one billion, at most two decimal places. One valuation immediately **before** each external deposit (positive) or withdrawal (negative). Give an explicit zero flow at a valuation without a transfer. End a series when the account reaches zero. Use another series for any restart.
- Include cash, holdings and retained distributions in `value` at consistent valuation times. Never treat charged fees, reinvested dividends, changes in price or internal purchases as external flows. No missing transfers. Include a withdrawal if cash leaves the measured portfolio. The final balance is the last value **plus** the final flow.
- Optional `costs` on **all** rows means charges already deducted during each period. Adding them back gives only the money result before the listed amounts. Never subtract them again or infer a fee schedule. Without this breakdown gross and costs are unknown. No adjustment for other charges, taxes, foreign exchange or a hypothetical liquidation.
- No annualization, money-weighted rate, cash-flow timing interpolation or risk limit. A stop, execution price and two-outcome win rate require a separate trade scenario. Ask for a dated savings source and matching value dates before making a real comparison.

[Method background, CFA Institute, GIPS Standards Handbook for Asset Owners](https://www.gipsstandards.org/standards/gips-standards-for-asset-owners/gips-standards-handbook-for-asset-owners/), calculation methodology for subperiod valuations and geometric linking, consulted 2026-12-22. This independent exercise makes no claim of compliance or certification.
