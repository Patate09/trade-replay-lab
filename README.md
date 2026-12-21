# Trade Replay Lab

**Your trade hits its target. Did you actually make money?**

One share bought at $364.18 and sold at $370.04 looks like a win. In our [historical Tesla example](.agents/skills/trade-replay/references/ORIGIN.md), that is **€5.21 gross, €5.69 in costs and a €0.48 loss**. The first limit price that covers those costs is **$370.59**.

[Français](README.fr.md) · [Install the skill](docs/install.md) · [Compare fees](.agents/skills/trade-replay/references/FEES.md) · [Inspect the evidence](docs/validation.md)

Trade Replay Lab is a small open-source Agent Skill, Python CLI and browser calculation module. Change the size, broker, currency or tax and see what the trade would have to earn. Compare 10,000 simulated paths with complete historical sessions. Keep private data local. **Paper research only.** No broker login, order API, paid model or Python packages required for the offline example.

### Try it in a minute

Download the [source](https://github.com/Patate09/trade-replay-lab/archive/refs/heads/main.zip), extract it, and run from the project directory with Python 3.10 or later. On Windows, use `py -3` in place of `python` if needed.

```sh
python replay.py demo --out run1
```

Open `run1/report.html`. The sample uses generated data. The card is in French, and the same result is available as JSON. For a second run use a new directory.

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

### Research a market, one decision at a time

- [Scope and inputs](.agents/skills/trade-replay/references/COVERAGE.md) explain the difference between screening a company list, watching daily setups and replaying five-minute histories. A benchmark processed **11,000 synthetic instruments and 110 million paths**. Real market coverage depends on the histories you supply.
- [Company evidence](.agents/skills/trade-replay/references/EVIDENCE.md) works with SEC company facts, dated news and US House disclosure records. A transaction date is not its publication date.
- [Method](.agents/skills/trade-replay/references/METHOD.md) explains what the model can miss. [Validation](docs/validation.md) includes a case where intact sessions scored better. Simulation counts say nothing about a guaranteed return.
- [File formats](.agents/skills/trade-replay/references/FORMATS.md) cover local CSV, report JSON and the portable `bars.json` format. Use authorized data. Downloads are opt-in. The project never connects to a broker.

### Help make the next calculation more useful

**Missing your broker?** [Suggest a tariff](https://github.com/Patate09/trade-replay-lab/issues/new?template=fee-schedule.md) with its public source and a fictional order. A ticket that crosses a minimum or changes fee tier is especially useful. Never post account statements, holdings or credentials.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)

The pinned comparison credits Jake Schincariol's [day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill). Its [MIT notice](.agents/skills/trade-replay/references/LICENSE-UPSTREAM.txt) is included. Market data and third-party documents retain their own terms.
