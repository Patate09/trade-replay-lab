# Reproducing the Tesla example

The example comes from Jake Schincariol's MIT-licensed [day-trader-skill at commit 3d0f4ef](https://github.com/Jakeschincariol/day-trader-skill/tree/3d0f4ef6986f4984b7c6bd46f7ff4f87744c3abd). Its original [MIT notice](LICENSE-UPSTREAM.txt) is retained. The independent compatibility calculation in `reference.py` is isolated from the default cost-aware engine. Neither project endorses the other. The third-party price history is not in this package.

If the fixture is accessible and its terms permit use, request it explicitly or supply your own authorized copy of the exact [compressed fixture](https://github.com/Jakeschincariol/day-trader-skill/blob/3d0f4ef6986f4984b7c6bd46f7ff4f87744c3abd/tests/fixtures/trader-timemachine/TSLA-60d5m.json.gz).

```sh
python scripts/run.py reference --download --out comparison --tape
python scripts/run.py reference --chart TSLA-60d5m.json.gz --out local-comparison
```

The expected SHA-256 of the compressed bytes is `b326efd64aa807e93325cff52770976e0820610a9cb9442f17dcfc5cffc9ef9f`. A changed input is rejected. Without the data, test the arithmetic only with `python scripts/run.py cost --plan assets/price-check.json --quantities 1 2 5`.

## Why the target can be a loss

At 10:15 New York time on 19 October 2026 the hypothetical TSLA setup had a $364.18 entry, a $358.32 stop and a $370.04 target. The original calculation draws from 59 prior sessions, moves a bar by up to two five-minute slots and uses seed 19. Here is the reconciliation, with **10,000 paths per row**.

| Rule | Target first | Stop first | Neither by exit |
|---|---:|---:|---:|
| Original default to 16:00 | 2,938 | 2,548 | 4,514 |
| Same model to the plan's 15:55 | 2,917 | 2,420 | 4,663 |
| Same-clock 30-minute blocks to 15:55 | 2,717 | 2,391 | 4,892 |

The original rule found 33 historical entries, including 13 targets, 15 stops and 5 time exits. These counts are separate from the draws above. In the new block run 5,249 paths were gross positive. With **one share and the following assumptions**, zero were positive after costs.

| Conditional sale exactly at $370.04 | EUR |
|---|---:|
| Gross move | +5.2075 |
| Brokerage, both sides | −1.7773 |
| Transaction tax | −2.2836 |
| FX markup | −1.6312 |
| Result | **−0.4846** |

This uses a hypothetical EUR account with the Belgian Bronze illustration, one USD minimum and 8 bp per side, 35 bp tax per side with a €1,600 ceiling, 25 bp FX per side, no slippage and a fixed 1.1253 USD/EUR from the 16 October [ECB file](https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip). See [fee assumptions](FEES.md). The limit break-even is **$370.59**. The stop result is −€10.84. A sale 5% below the stop would lose €26.66. The block mean was −€5.45.

This example is selected and historical. It asks what the exit would yield if filled. It does not assert a real fill, establish an individual tax bill, or estimate future Tesla returns. Even a perfectly simulated target touch cannot repair negative economics. Increasing size also increases exposure.

### Offline budget check

The continuous stress gives 358.32 × 0.95 = 340.404 USD. At the lower quoted tick of 340.40 USD the one-share loss is €26.67. The original €26.66 continuous figure remains in the output. The budget test covers this lower tick, the stop and any intervening commission steps. For the fictional €35 per-position cap, two shares would lose €51.56 there and three would lose €76.44. The latter also exceeds the €60 daily budget. The stop alone would have admitted three shares. No whole quantity meets the €1,250 exposure cap, the gap budget and a positive net target together.
