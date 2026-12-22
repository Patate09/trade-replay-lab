# Trade Replay Lab

[**Try it in a minute**](https://patate09.github.io/trade-replay-lab/lab-en.html#rebound) · [Français](README.fr.md) · [Use in Codex](docs/install.md#codex) · [Print the lesson](docs/classroom.md#english) · [Verify the math](docs/verification.md)

**After a 20% drop, is a 25% rise enough?** A fictional price falls from €50 to €40. Getting back to €50 would still leave a **€4 loss**. [Switch from ten shares to two](https://patate09.github.io/trade-replay-lab/lab-en.html#rebound) to see how the same fees change the break-even price. EUR brokerage only, tax excluded. [Schedule, dates and calculations](docs/validation.md#skill-0113).

Trade Replay Lab is an open-source Codex skill and a set of offline calculators. Pick a question and try the fictional numbers. **No account, price feed or upload.** Experimental paper research only. No live orders, stock picks or financial advice.

With the [working branch open in Codex](docs/install.md#codex), try this question.

> $trade-replay Check the project launcher version, then run the fictional rebound demo without writing a file. Why is a 25% rise insufficient? Recalculate with two shares instead of ten.

To practise with different numbers, try `$trade-replay Quiz me on fees after a drop. Wait for my answer.` You can also ask about deposits or fee thresholds. [How to try it](docs/install.md#optional-practice)

| Open a calculator | What this example reveals | Reproduce it from the lab |
|---|---|---|
| [After a 20% drop, what rise covers fees?](https://patate09.github.io/trade-replay-lab/lab-en.html#rebound) | From €40, ten shares would require +26% and two would require +30%. The minimum fees are €4 either way. | `python -B replay.py brief --demo rebound` |
| [Did I earn it or deposit it?](https://patate09.github.io/trade-replay-lab/lab-en.html#flows) | A €500 deposit explains a €430 increase. The balance already reflects charges of unknown size. `1,430 − 1,000 − 500 = −€70`. | `python -B replay.py flows --demo` |
| [What if the price gaps through my stop?](https://patate09.github.io/trade-replay-lab/lab-en.html#trade) | In the eligible Belgian case, tick the tax option. A €48 stop and a €45 fill lose €27.43 and €57.33 respectively. | `python -B replay.py belgian-tax --demo` |
| [How much does billing frequency cost?](https://patate09.github.io/trade-replay-lab/lab-en.html#cadence) | Twelve buys cost €26 including one sale. Four grouped buys cost €10, delaying some purchases by up to two months. | `python -B replay.py cadence --demo` |
| [Do three gross wins out of four cover costs?](https://patate09.github.io/trade-replay-lab/lab-en.html#audit) | €6 gross − €16 costs = **−€10 net**. Removing one best close leaves −€16. | `python -B replay.py robustness --demo` |
| [What if several holdings fall together?](https://patate09.github.io/trade-replay-lab/lab-en.html#shock) | A 20% shock leaves €3,296 after fees. Loss of **€699.60** from current net or **€704** from the displayed gross balance. | `python -B replay.py shock --demo` |

**[One cent higher, €9.99 less](https://patate09.github.io/trade-replay-lab/lab-en.html#cent)**. Try **+1 cent** on a fictional €990 share. At €1,000 the €10 rise covers €10 of brokerage. At €1,000.01 the sale fee jumps from €5 to €15 and the net drops to **−€9.99**. It reaches zero again at €1,010. [Check the arithmetic and Bolero Standard Germany schedule from January 2026](docs/validation.md#skill-0111). EUR account and quote, excluding taxes, spread and slippage.

In the [deposits workshop](https://patate09.github.io/trade-replay-lab/lab-en.html#flows) on mobile, tap **Change exercise**. Undo a removed row, a reset or a series currency switch before editing again or leaving the exercise. The page keeps no saved history.

**Teaching a group?** [Print three exercises on one page](https://patate09.github.io/trade-replay-lab/lab-en.html#worksheet) · [Check the separate answer key](docs/classroom.md#english). The handout only contains fixed fictional figures. Each workshop also has a question for the skill and the initial result to check.

In Codex, try **“$trade-replay Walk me through the deposit example. Why are the cash loss and the drawdown different?”** The skill can also review a fictional trading journal, compare dated company statements and replay a local price history. [Examples and limitations](docs/validation.md#skill-0110).

The balance exercise supports 17 currencies, one at a time. The review accepts declared costs in five. The price, frequency and portfolio shock exercises use [dated EUR schedules](.agents/skills/trade-replay/references/FEES.md). They assume online, fully paid whole shares. The [Belgian tax case](.agents/skills/trade-replay/references/TOB.md) has strict conditions. For recurring purchases the price stays fixed and 12 deposits of €102 cover two shares a month at €50 plus commission. Changing purchase dates also changes exposure. These examples cannot predict savings or returns.

## If I sell at the same price, how much do I lose?

[Try the 1% challenge in French](https://patate09.github.io/trade-replay-lab/#defi) · [French quick calculator](https://patate09.github.io/trade-replay-lab/) · [Standalone page in this checkout](docs/index.html)

No setup or account needed. On the page, choose “Garder hors ligne” to keep a single HTML file. The calculator processes amounts in the browser. No financial advice.

**A €4 loss on a fictional €500 purchase.** Ten shares at €50 cost €502 including brokerage. Selling at the same price returns just €498. Recovering €502 takes a **€4 total rise, or 0.80%, equivalent to €0.40 per share**.

| Share price | Gross rise, all shares | Round-trip brokerage | Result |
|---|---:|---:|---:|
| €50.00 | €0.00 | €4.00 | **−€4.00** |
| €50.39 | +€3.90 | €4.00 | −€0.10 |
| **€50.40** | +€4.00 | €4.00 | **€0.00** |

**€50.40 is the first price that covers brokerage.** Given a €0.01 step, one cent less still loses money. The percentage is `4 ÷ 500 × 100 = 0.80%`. It is a threshold with no forecast attached. If the shares become worthless without resale or recovery, the loss in this example is **€502**.

**[What if the price falls 20%?](https://patate09.github.io/trade-replay-lab/lab-en.html#rebound)** At €40 a share, a hypothetical sale would leave a **€104 net loss**. A rise of 25% from €40 would restore the €50 entry price with €4 still lost. Reaching €50.40 from €40 requires a gross rise of `10 × (50.40 − 40) = €104`, or `104 ÷ 400 × 100 = 26%`. These are alternative sales of the same purchase, with no repurchase. [Check each cent](docs/validation.md#skill-0112).

> $trade-replay 10 shares at €50 with Saxo Belgium Bronze in Brussels, down 20%, how much to break even after fees?

[Who can use it](docs/public.md) · [Check the math](docs/fict.md#english) · [Find the test](tests/test_first_minute.py).

**Brokerage-only case.** Whole cash shares, one online purchase and one online resale, both account and quote in EUR. [Saxo Belgium Bronze, Brussels, p. 2](https://www.home.saxo/-/media/documents/regional/fr-be/liste-des-tarifs-negocier.pdf?revision=0e03e61d-fc44-405b-b811-b7d62c5b9205), effective 1 October 2025, catalogue consultation 21 December 2026. On each transaction take the larger of €2 or 0.08% of the value. Recalculate at resale. Check applicable terms. Personal tax status unknown. Tax, spreads, slippage and other costs excluded. No orders or financial advice.

### What can I ask the skill?

With the [project open in Codex](docs/install.md#codex), try this question. The assistant runs the calculation. On the French web page, expand **Et si le cours bouge ?** to change the hypothetical resale price.

> $trade-replay On paper, I buy ten ordinary shares at €50 each, online with Saxo Belgium Bronze in Brussels, fully paid, account and quote in EUR. What if I resell five at €51 and five at €50 in separately charged transactions?

**I sell for €5 more in total and lose €1.** The gross proceeds are `5 × 51 + 5 × 50 = €505`. I paid €502. Two sale commissions reduce my proceeds to €501. Net = `5 − (2 + 2 + 2) = −€1`. If both sales have the same price, the first break-even is **€50.60** per share, a €6 rise in total (+1.20%). A single hypothetical sale at the same gross proceeds would leave €1 net. Such a price is never guaranteed. The calculation excludes partial fills of a single order.

| Try asking `$trade-replay` | What you can check |
|---|---|
| “Let me guess the result of the 1% challenge.” | Two €50 shares. The answer follows your guess. [Try it in French](https://patate09.github.io/trade-replay-lab/#defi). |
| “Show the average price in the two-purchase exercise.” | €49.60 before fees, €50 paid and €50.20 to recover resale costs too. |
| “In the risk exercise, what if the price gaps through the stop?” | The entry exceeds the budget by €1. The gap loss exceeds the tolerance by €14. |
| “Compare ten small purchases with one at the same price.” | Minimum commissions add €18 in this example. |
| “Explain the paper series with three price rises out of four.” | €6 gross minus €16 in commissions leaves a €10 loss. |
| “What is missing for a savings comparison?” | Same debit and dates, a dated source and rate, value dates, taxes and charges. |
| “Did PAPER-E’s revenue grow?” | The two sample statements cover a quarter and a full year. They cannot establish growth. |

These brokerage examples use the EUR assumptions above. Other schedules have [their own dates and limitations](.agents/skills/trade-replay/references/FEES.md). [Reproduce the exercises](docs/validation.md#skill-090) · [Anonymous inputs](.agents/skills/trade-replay/references/BRIEF.md). No personal positions or documents are needed.

### Ask a question offline

Version **0.11.4** uses Python 3.10+ without extra packages. From the lab folder, run `python -B replay.py fee-check` to answer prompts or type a single question.

```console
$ python -B replay.py fee-check "If I buy 10 shares at €50 with Saxo Belgium Bronze in Brussels, what rise covers the fees?"
Brokerage only · minimum rise +0.80% (+€4.00 total) · threshold €50.40 per share · unchanged price −€4.00 · zero value without resale −€502.00 · SAXO-BE-BRU-BRONZE, effective 2025-10-01
```

Use `python -B replay.py fee-check --demo --details` for the working and source. If you only know the amount before fees, try “€500 worth with Saxo Belgium Bronze in Brussels”. The result is a theoretical **€504 resale value for the whole position**, without inventing a quantity or a unit price. The check stops when the plan, venue or dated terms are missing. [Schedules and limitations](.agents/skills/trade-replay/references/FEES.md) · [Example test](tests/test_fee_receipt.py).

## Read a fictional purchase locally

Try `python -B replay.py fee-check --statement-demo --details`. The built-in fixture is exactly this CSV.

```csv
date;sens;quantite;prix_unitaire;devise;courtage;taxes;autres_frais;tarif
2026-12-21;ACHAT;10;50,00;EUR;2,00;0,00;1,00;SAXO-BE-BRU-BRONZE
```

The example records a €2 purchase commission, €0 tax and €1 of other fictional costs. The last amount is a test input with no associated rate. The debit is `500 + 2 + 0 + 1 = €503`. At an unchanged price the resale returns `500 − 2 = €498`, a **€5 loss**. Only the hypothetical exit uses the [dated Brussels schedule](.agents/skills/trade-replay/references/FEES.md). The first price covering these costs is **€50.50 per share, up €5 total or 1%**. Zero recovery without a resale would lose €503. Exit tax and personal taxation are excluded.

For a matching local file use `python -B replay.py fee-check --statement "path/sample.csv" --row 2 --details`. Only use an anonymous extract in the [local format](docs/releve.md) outside the checkout and synced folders. Never send a statement to the website, an assistant or an issue. Raw bank statements and PDFs are unsupported.

## Check the risk of loss too

**BLOCK · The target covers costs, but the risk exceeds the budget by €1.13.**

Trade Replay Lab checks the cost and risk of a paper trade offline, before any simulation. In the fictional FICT example, the target would leave **€1.32 net**. If the price drops straight to 5% below the stop, that means a **€36.13 loss on a €35 budget**.

Try the complete fictional card offline, without creating files.

```sh
python -B replay.py example
```

| Fictional exit | Gross | Round-trip costs | Net |
|---|---:|---:|---:|
| Limit target at USD 103.45 | +€8.86 | €7.55 | **+€1.32** |
| Stop at USD 100.20 | −€5.91 | €7.59 | −€13.50 |
| Gap at USD 95.19 | −€28.68 | €7.45 | **−€36.13** |

**Break-even** is USD 103.16 for a limit exit and USD 103.19 at market. Before rounding, `€8.863636… − €7.546966… ≈ €1.316670`. With worse execution and currency conversion, the target leaves **−€1.01** and the gap costs **€39.44**. Losses can be greater.

[Work through the numbers](docs/fict.md#english) · [Fictional profile](.agents/skills/trade-replay/assets/example.json) · [Python launcher](docs/fict.md#python) · [Use the skill](docs/install.md)

## Read the result

- **Cost.** Five units at USD 101.50 tie up €465.180149 including entry costs. At 1.10 USD per EUR, gross is `5 × (exit − 101.50) / 1.10`. Net deducts commissions, a fictional transaction tax, conversion fees and slippage. Personal tax is unknown and excluded. [Dated fee schedules](.agents/skills/trade-replay/references/FEES.md) may be stale.
- **Break-even rate.** With only a target and a stop, `loss / (gain + loss) = 91.12%` of exits would need to hit the target to break even. This threshold gives no forecast. A timed exit changes the calculation.
- **Savings.** The [3 March 2025 profile](.agents/skills/trade-replay/assets/example.json) assumes a fictional 2% yearly rate for the same 340 minutes, with no savings fees or tax. That gives `€465.180149 × 0.02 × 340 / 525600 ≈ €0.00601831`. Interest starting the next day would be zero.

## Verify or reuse the calculation

This explicit command produces the same full JSON card as `python -B replay.py example --json`. If you have the [v0.7.7 lab](https://github.com/Patate09/trade-replay-lab/releases/tag/v0.7.7), use this longer command.

```sh
python -B replay.py card --profile .agents/skills/trade-replay/assets/example.json --symbol FICT --entry 101.50 --stop 100.20 --target 103.45 --qty 5
```

Both standalone examples read the same profile. Run either one from the lab root.

| Engine | Command | Function |
|---|---|---|
| [Python 3.10+](examples/costs.py) | `python -B examples/costs.py` | `Profile.assess` |
| [JavaScript with Node 22+](examples/costs.mjs) | `node examples/costs.mjs` | `pricePlan` |

Both return the same eight fields, including `target_net = 1.31667`, `gap_5_net = -36.132538` and the two vetoes `gap_budget` and `stress_budget`. The JavaScript module cannot authorize a paper decision. [Compare both results](tests/portable.test.mjs) or [run the focused test](docs/fict.md#tests).

[Try three offline exercises](docs/reuse.md#english) to reproduce the result, reuse the eight fields in a lesson or check a commission boundary. The lesson works with either example above.

## With an assistant

> Use $trade-replay to run FICT offline. Why is the loss budget exceeded if the target covers costs? Compare savings over the same period. Do not write files.

The [skill](.agents/skills/trade-replay/SKILL.md) is for paper research only. No orders, broker connections, stock recommendations or promised returns. Simulated paths are research. A price touch cannot establish a fill.

| Explore further | Guide |
|---|---|
| Try other assumptions, a shared budget or fractional cash spot | [Inputs and formats](.agents/skills/trade-replay/references/FORMATS.md) · [Fees](.agents/skills/trade-replay/references/FEES.md) |
| Track an anonymous paper case or review a week | [Local journal](.agents/skills/trade-replay/references/JOURNAL.md) · [Reviews](.agents/skills/trade-replay/references/REVIEW.md) |
| Examine price histories and simulation limits | [Method](.agents/skills/trade-replay/references/METHOD.md) · [Coverage](.agents/skills/trade-replay/references/COVERAGE.md) · [Validation](docs/validation.md) |
| Check a calendar, company profiles or a fee change | [Four exercises](.agents/skills/trade-replay/references/EXTENSIONS.md) · [Evidence](.agents/skills/trade-replay/references/EVIDENCE.md) |

[Verify a revision](docs/verification.md) · [Upgrade](docs/install.md) · [Contribute](CONTRIBUTING.md) · [Privacy](SECURITY.md)

Keep private data outside the repository and synced folders. Never share statements or credentials. Installation, data collection and publication each require separate permission.

[MIT license](LICENSE) · The [historical example](.agents/skills/trade-replay/references/ORIGIN.md) credits Jake Schincariol and [day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill). [Upstream notice](.agents/skills/trade-replay/references/LICENSE-UPSTREAM.txt).
