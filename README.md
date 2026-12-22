# Trade Replay Lab

**Your trade hits its target. Did you actually make money?**

One share bought at $364.18 and sold at $370.04 looks like a win. In our [historical Tesla example](.agents/skills/trade-replay/references/ORIGIN.md), that is **€5.21 gross, €5.69 in costs and a €0.48 loss**. The first limit price that covers those costs is **$370.59**.

[Français](README.fr.md) · [Install the skill](docs/install.md) · [Compare fees](.agents/skills/trade-replay/references/FEES.md) · [Inspect the evidence](docs/validation.md) · [Verify a commit](docs/verification.md)

Trade Replay Lab is a small open-source Agent Skill, Python CLI and browser calculation module. Change the size, broker, currency or tax and see what the trade would have to earn. Compare 10,000 simulated paths with complete historical sessions. Keep private data local. **Paper research only.** No broker login, order API, paid model or Python packages required for the offline example.

From a clean Git checkout, `python3 -B tools/verify.py --revision HEAD` checks the commit, Python and Node tests, the fictional case, P0–P5 and both ZIPs. See [requirements, SHA-256 checks and exclusions](docs/verification.md). The optional migration check requires separate local archives.

### Try it in a minute

From an existing checkout run the offline example with Python 3.10 or later. On Windows use the appropriate local Python interpreter. No broker account or market download is needed.

```sh
python replay.py card --profile .agents/skills/trade-replay/assets/example.json --symbol FICT --entry 101.50 --stop 100.20 --target 103.45 --qty 5 --out card1
python replay.py rehearse
python replay.py demo --out run1
```

Open `card1/card.html` for a pre-replay decision card. `rehearse` walks a separate fictional case through its explanation, hypothetical reservation, closed-bar gap and reconciliation entirely in memory. Open `run1/report.html` for the larger research replay. Each saved calculation uses a fresh directory.

The offline demo is deliberately **BLOCK**. Its hypothetical target leaves €1.32 after modeled costs, yet an exit 5% below the stop loses €36.13 against a €35 budget. The two-outcome break-even rate of 91.12% excludes timed exits. It says nothing about the likelihood of success.

Version **0.7.7** rechecks cash, exposure, stop and the worst loss across fee steps under separate and combined execution and FX shocks. In the example, a 25 bp increase in entry slippage and a 0.25% higher exit rate take the target result to −€1.01. Adding 25 bp on the market sale puts the 5% downside stress at €39.44. The budget fails before any simulation. These are paper assumptions for a sensitivity test.

The budget also checks market closes between stop and target. In a [fictional stepped schedule](docs/validation.md), moving the close from €100 to €100.01 turns +€1 into −€23.99 after a €25 fee. The card blocks a €10 loss budget. Regenerate older reports before a new decision.

Cost checks, cards, coaching and baskets identify closed dates and times outside the local session. A blocked estimate remains visible for arithmetic checks. Every basket stress uses the shared capital ceiling and retains both cash and risk vetoes.

A case may fit its own limits and still exceed the shared budget. The [journal](.agents/skills/trade-replay/references/JOURNAL.md) freezes both verdicts and the shortfalls at refusal. Missing historical group context stays unknown. A refusal never contributes to the balance. Accepting the same opportunity and rule after a refusal requires an explicit `--replaces` with the initial refusal ID before observation. The journal and reviews show a cash deficit separately from any loss-budget overrun, even with no open positions.

The [daily filter](.agents/skills/trade-replay/references/COVERAGE.md) separates historical declarations, exercises and unknown prices across the 24 selected sessions. The [portable replay](.agents/skills/trade-replay/references/FORMATS.md) keeps source vetoes separate from local checks. It can never grant paper eligibility.

If the sale fees exceed proceeds, the cash requirement includes that debit. Each exit is checked at the stated, unchanged and applicable shocked FX rates. The journal and both periodic reviews separate realized daily overruns from line limits and open risk.

The hypothetical savings comparison is €465.180149 × 0.02 × 340 / 525600 ≈ €0.00601831. The 2% assumption comes from the [fictional plan](.agents/skills/trade-replay/assets/example.json) dated 3 March 2025, with zero fees and tax on savings. Next-day accrual gives zero gross interest. Compare only rates available for the relevant currency and date.

Review the sources, effective dates, coverage and exclusions before reading a conditional net. Unknown capacity or missing volume leaves the supported result unknown. The full-fill and volume-only scenarios stay outside the balance. Even sufficient volume cannot prove a fill. A discontinuous daily series cannot produce WATCH. Recompute older reports and tapes from their original inputs before follow-up. See the [regression cases](docs/validation.md).

Keep private files in a local directory outside version control and synchronization. Each calculation requires a new directory. The CLI refuses recognizable sync directories and explicit network shares before writing. Unknown sync providers may go undetected. To create a separate local summary containing only eight categorical fields, run `python replay.py redact --report run1/report.json --out summary-1`. There is no automatic upload. See [privacy](SECURITY.md).

### Follow an anonymous paper case

See the [local journal guide](.agents/skills/trade-replay/references/JOURNAL.md) for all six steps. Use `coach` for explanations, `card` for a read-only projection of the current budget and `ledger` for a verified history. A decision needs a separate request for that complete report ID. Only a documented PAPER report can reserve a budget. A rejected or fictitious case never becomes an accepted simulation. `track` checks closed local bars once and keeps incomplete exits unresolved. The journal requires SQLite support in Python and local IANA time zones. It must remain outside shared or synced folders.

**PAPER** permits a research note after explicit confirmation. Read the number of theoretical signals, the count priced at the scenario terms, then the fundable and priced counts under dated assumptions. The exploratory score concerns the theoretical series. It cannot establish the effectiveness of a method. The card and journal also report how many funded exits have compatible volumes.

At expiry, `close-unknown` can explicitly classify an unresolved case. Its cash and risk remain unavailable across sessions. A separate `resolve-unknown` requires compatible local evidence for the original outcome. Confirm each operation separately with the current journal head and full case ID.

### Review the week or year

```sh
python replay.py weekly --demo --week 2025-W10 --out week-demo
python replay.py annual --demo --year 2025 --out year-demo
```

Open `week-demo/weekly.html` or `year-demo/annual.html`. T13 is a separate fictional exercise on 3 March 2025. Two one-unit cases at EUR 100 have gross results of +10 and −10, with EUR 0.50 per side and no other charges. Their nets of +9 and −11 give **50% positive and EUR −2 overall**. The first break-even price is EUR 101. The target/stop threshold is 11 / (9 + 11) = 55%. A gap at 90 × 0.95 would leave EUR −15.50. It could be worse. The illustrative 2% assumption in the [dated profile](.agents/skills/trade-replay/assets/example.json) gives (201 × 5 + 100.50 × 5) × 0.02 / 525600 ≈ EUR 0.00005736 in matched savings. No personal tax is modeled.

The [private statement guide](.agents/skills/trade-replay/references/REVIEW.md) covers rejected cases, unknown exits, rate sources and repeated checks. A rejected case can be replayed on request with `replay-reject` and only saved using `--record`. A private statement uses `--journal LOCAL` instead of `--demo`. Without `--out` it only prints JSON. Never share exports automatically. This fictional research cannot serve as a tax return. Changing a simulation seed adds no independent observation. Variants and retrospective notes remain available outside counts and totals.

### Test the method before drawing conclusions

```sh
python replay.py study-demo --out study-example
python replay.py pilot --rounds 7 --out pilot-example
```

[Local protocols](.agents/skills/trade-replay/references/VALIDATION.md) explain the two history views. The example has 49 price signals. Both views start with the same signals. An exit outside the current fee table is counted separately and still tested with the dated profile. Without dated evidence there are zero demonstrated fundable cases and no success rate. With dated zero-cash profiles the same 49 entries fail the funding check. Use `--history-profiles` with a local ORB replay to disclose the actual reasons. A hypothetical funding check never establishes a fill.

A separate fictional control keeps all 49 funded cases, including 22 gains and 27 losses at dated terms. When later volumes are zero, **0 of 49** round trips have supporting volume. The conditional mean and frequency are unavailable. Both engines count signs before rounding for display, using a [numerical tolerance](.agents/skills/trade-replay/references/METHOD.md) for ties. See the [four regression checks](docs/validation.md).

The fixed-window study holds back 40 sessions after 20 development days. All 31 scored fictional outcomes are nonpositive. A Brier score of zero on this single class gives no evidence of an advantage. The six exercises compare software errors and technical latency, with zero human observations. Timing comparisons weight each of the six cases equally. See [offline upgrade and rollback](docs/install.md) for the new report format and checks on generated copies.

### Check the budget before replay

```sh
python replay.py cost --plan .agents/skills/trade-replay/assets/price-check.json
python replay.py basket --plans a.json b.json
```

The first command requires only the included example. The second takes two or more local paper scenarios with explicit levels and a shared time and budget. It sums debits and stressed losses without diversification credit. `batch` evaluates each case independently. See the [input guide](.agents/skills/trade-replay/references/FORMATS.md) for fee dates, FX, spread, full-fill constraints and the optional dated savings comparison. See the [method](.agents/skills/trade-replay/references/METHOD.md) for the loss budget and the missed-limit experiment.

**Try a real question in your assistant** after installing [trade-replay](.agents/skills/trade-replay/SKILL.md).

> Using the historical Tesla example, show the first sale price that covers all modeled costs for one share. Which assumption changes the answer most? Explain how much I could lose if the stop gaps.

### Three ways to use it

| Question | What the tool does |
|---|---|
| Can this stock trade cover its costs? | Computes the purchase debit, break-even tick, target, stop, downside gap and a cost breakdown. Compare 209 stock schedules in 27 quote currencies. |
| Does the idea survive history? | Tests contiguous blocks, entire sessions and a historical opening-range rule with a next-bar entry. Scores chronological forecasts against three simple baselines. |
| What if my order takes liquidity? | Compares maker and taker fees for **cash spot** with fractional quantities. Includes 185 fee tiers across 17 platform names and custom rates. |

### Reproduce the numbers

```sh
python replay.py compare --plan .agents/skills/trade-replay/assets/price-check.json --tariff SAXO-BE-NASDAQ-BRONZE LIGHTYEAR-US
python replay.py fees --search Bitvavo --asset spot
python replay.py spot --tariff BITVAVO-A-1 --quote EUR --entry 80000 --exit 80400 --quantity 0.001 --tick 0.01 --buy maker --sell taker
```

The stock example assumes an ordinary share, Belgian transaction tax, a EUR account, a fixed exchange rate and no slippage. Rates and eligibility vary. Check the [dated sources and limitations](.agents/skills/trade-replay/references/FEES.md). The spot command calculates a round trip separately from the stock simulator.

To reproduce the video comparison with an explicit fetch of the checksummed source fixture, subject to the data provider's terms, run the following.

```sh
python replay.py reference --download --out run2 --tape
```

### Four optional offline checks

```sh
python -B replay.py fee-review --as-of 2026-12-21 --demo --out revue
python -B replay.py calendar --demo --out agenda
python -B replay.py companies --demo --out fiches
python -B replay.py spot-demo --out comptant
```

- **Review a proposed minimum** in `revue/review.html`. Raising it from USD 1 to 2 on both legs of a fictional round trip reduces the net from USD 8 to 6. The active schedule stays unchanged. Source dates come from the [local fee book](.agents/skills/trade-replay/references/FEES.md) dated 21 December 2026. They may be stale. Without an account profile, the review explicitly leaves FX untested. The [anonymous case format](.agents/skills/trade-replay/references/EXTENSIONS.md) also supports comparing two conversion charges in the account currency and checking exact spot quantities. For the 22 families with spot schedules, both the internal review on 20 January 2027 and the catalogue reminder on 21 March 2027 are visible. Neither date certifies a rate.
- **See what was known at the cutoff** in `agenda/calendar.html`. A rescheduled release remains planned until it was published and collected. Missing sources mean unknown. The CSV feed also requires collection by the cutoff for a confirmed item. The replay schema remains `trade-replay/12`. Rebuild earlier reports from their inputs, even with the same schema.
- **Check the coverage of ten fictional companies** in `fiches/companies.html`. Each figure has a dated source or an explanation for its absence. Multiple listings, conflicting units and non-comparable periods are flagged. Both readers check the start and end dates of each period. No expansion is enabled.
- **Inspect fractional cash spot** in `comptant/spot.html`. A fictional 1% fee on one unit leaves 0.99 units. A 0.1 step leaves 0.90 sellable and 0.09 still held. The page separates modeled charges, remaining inventory, cash, stop and gap, then compares passive savings for the same capital and horizon.

See the [local data guide](.agents/skills/trade-replay/references/EXTENSIONS.md) and [offline checks](docs/validation.md). No fetch, account or order is needed.

### Research a market, one decision at a time

- [Scope and inputs](.agents/skills/trade-replay/references/COVERAGE.md) explain the difference between screening a company list, watching daily setups and replaying five-minute histories. A benchmark processed **11,000 synthetic instruments and 110 million paths**. Real market coverage depends on the histories you supply.
- [Company evidence](.agents/skills/trade-replay/references/EVIDENCE.md) works with SEC company facts, dated news and US House disclosure records. A transaction date is not its publication date.
- [Method](.agents/skills/trade-replay/references/METHOD.md) explains what the model can miss. [Validation](docs/validation.md) includes a case where intact sessions scored better. Simulation counts say nothing about a guaranteed return.
- [File formats](.agents/skills/trade-replay/references/FORMATS.md) cover local CSV, report JSON and the portable `bars.json` format. Use authorized data. Downloads are opt-in. The project never connects to a broker.

### Help make the next calculation more useful

**Missing your broker?** [Suggest a tariff](https://github.com/Patate09/trade-replay-lab/issues/new?template=fee-schedule.md) with its public source and a fictional order. A ticket that crosses a minimum or changes fee tier is especially useful. Never post account statements, holdings or credentials.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)

The pinned comparison credits Jake Schincariol's [day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill). Its [MIT notice](.agents/skills/trade-replay/references/LICENSE-UPSTREAM.txt) is included. Market data and third-party documents retain their own terms.
