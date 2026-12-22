# Belgian stock exchange tax · TOB belge

Use this **optional** paper calculation only after the user explicitly confirms all the assumptions below. Never assign a country, a tax rate or an exemption from the language, broker or exchange. For an unknown jurisdiction or a commission-only question, use [the ordinary brief](BRIEF.md) and identify the missing tax facts.

## One hypothetical purchase and one sale

From the skill folder, use `python -B scripts/run.py tob --demo` for the requested French exercise or `python -B scripts/run.py belgian-tax --demo` for English. For anonymous input use `--stdin` instead of `--demo`. Either mode accepts `--json`. Supply a single UTF-8 object of up to 8 KiB. No account number, ticker, identity, statement or live order. The complete fictional example follows.

```json
{
  "scope": {
    "resident": "BE_private_individual",
    "instrument": "direct_ordinary_share",
    "market": "Brussels_secondary",
    "intermediary": "BE_professional",
    "execution": "online_cash_one_fill_per_side",
    "tob": "standard"
  },
  "tariff": "SAXO-BE-BRU-BRONZE",
  "account": "EUR",
  "quote": "EUR",
  "quantity": 10,
  "unit_price": "50",
  "target": "51",
  "stop": "48",
  "gap": "45"
}
```

All six `scope` fields must match exactly. They describe a private individual habitually resident in Belgium, holding the eligible ordinary shares of an operating company directly, subject to the standard 0.35% TOB. One online cash purchase through a Belgian professional intermediary and one separate sale are assumed on the Brussels secondary market. Each is a single fill and a single tax collection. The online channel affects the brokerage schedule.

Do not apply this profile to issues or subscriptions, funds, ETFs, regulated real estate companies (SIR/GVV), certificates, non-residents, foreign intermediaries, exempt trades or split executions. Their treatment must be checked separately. Do not combine a tax already charged by the intermediary with this estimate.

- Require whole positive `quantity`, unit price **in euros** to cents, EUR `account` and `quote` (conversion 1), and an explicit `tariff`. The [dated fee book](FEES.md) covers `SAXO-BE-BRU-BRONZE`, `SAXO-BE-BRU-SILVER`, `SAXO-BE-BRU-GOLD` and `BOLERO-BRU` for this calculation. No fee overrides. Saxo Belgium is dated 2025-10-01. Bolero S101 is the January 2026 edition with exact start unknown. Both consultations are inherited from 2026-12-21. End dates are unknown. Check eligibility, current terms and `base.tariff.issues`.
- Optional fields follow the [brief](BRIEF.md) for `target`, `stop`, `gap`, `exit`, `move_pct`, `budget` and `loss_limit`. A gap is a positive price below the stop. With only a stop, disclose the assumed 5% gap rounded down to cents, or its unavailability below the first tick. An `exit` of zero or `move_pct` of −100 means no recovery and **no resale**, with no second commission or TOB. The initial debit is lost.
- Optional `start` sets the scenario date, defaulting to the tax review on 2026-12-22. This snapshot rejects earlier dates. An `end` requires a start and a 1–366 day horizon. The same charge assumptions are used for each exit. For future dates these remain conditional. No automatic revalidation occurs. If supplied, [dated savings](BRIEF.md#dated-savings) use the full debit including entry TOB, the same horizon and currency. Show dates, declared tax and fees, and any `passive.unavailable` reason.

## Read the result

**The first non-losing price in this fictional case is €50.76 per share**, a gross rise of €7.60 in total (+1.52%). Entry debit = 10 × €50 + €2 commission + €1.75 TOB = €503.75. With this Saxo Bronze schedule each commission is the greater of €2 and 0.08% of the relevant consideration.

| Exit price | Gross | Both commissions | Both TOBs | Total costs | Net |
|---|---:|---:|---:|---:|---:|
| Unchanged €50 | €0 | €4 | €3.50 | €7.50 | −€7.50 |
| Prior tick €50.75 | €7.50 | €4 | €3.53 | €7.53 | −€0.03 |
| First crossing €50.76 | €7.60 | €4 | €3.53 | €7.53 | €0.07 |
| Target €51 | €10 | €4 | €3.54 | €7.54 | €2.46 |
| Stop €48 | −€20 | €4 | €3.43 | €7.43 | −€27.43 |
| Gap €45 | −€50 | €4 | €3.33 | €7.33 | −€57.33 |

The assumed fill matters. A gap does not bound the loss. For only the target and stop, the no-loss frequency is 27.43 / (2.46 + 27.43) ≈ 91.77%. It excludes gaps and time exits and provides no forecast. Both losing outcomes make break-even impossible. If the target nets exactly zero, only target exits avoid a loss. With no dates here a matched passive comparison is unavailable.

Gross = quantity × (exit − entry). Net subtracts both commissions and both TOBs. For each side, take quantity × assumed fill before brokerage, multiply by 0.0035, cap at €1,600 and round to the nearest cent, ties up. For example €510 × 0.0035 = €1.785 becomes €1.79. Commission rounding by the broker, spreads, slippage, other fees, other taxes, personal tax and withholding are excluded. Brokerage retains sub-cent precision.

On the assumed €0.01 price grid the solver works within each commission band. If the current proceeds are insufficient, it jumps to the first tick that could cover the debit plus the current sale charges. Both charges are nondecreasing within that band, so every skipped tick must still lose. Check the preceding tick, the next tick and later fee jumps. Always report `base.later_loss` when present. Its `base.recovery` gives the first subsequent nonnegative result if found. Test the actual grid even when the loss from rounding is less than a cent. The actual target is priced independently. A higher price can lose again even within a band when a TOB rounding step coincides with proportional brokerage.

## Official sources reviewed 2026-12-22

- [Belgian Code of Miscellaneous Duties and Taxes](https://www.ejustice.just.fgov.be/eli/loi/1927/03/02/1927030201/justel), consolidated through 2026-06-01. Articles 120–124 and 126/1–2 cover scope, separate sides, brokerage exclusion and liabilities. Rate 0.35% from 2018-01-08. Per-operation cap €1,600 from 2017-01-01. Article 204/2 rounds each collection to cents, with half a cent rounded up.
- [SPF Finances, TOB](https://finances.belgium.be/fr/entreprises/autres-taxes/pour-organismes-financiers-et-compagnies-assurance/taxe-sur-les-operations-de-bourse) lists €457,142.85 as the last cent of taxable consideration before applying the cap. [FSMA/Wikifin, 2026-12-18](https://www.wikifin.be/fr/impots-emploi-et-revenus/declaration-dimpots/vos-revenus-mobiliers/les-taxes-sur-vos) distinguishes security types and withholding on dividends.
- TOB applies even on a losing sale. Capital gains and their possible withholding are a separate calculation. The [law of 2026-04-06](https://www.ejustice.just.fgov.be/eli/loi/2026/04/06/2026002780/justel), published 2026-04-21, took effect on 2026-01-01, with the withholding covered by article 35 from 2026-06-01. Annual exemptions and losses may change final tax. See [FSMA/Wikifin, 2026-12-15](https://www.wikifin.be/fr/la-taxe-sur-les-plus-values). The model cannot determine the individual's liability.
