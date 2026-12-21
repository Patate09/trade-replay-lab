# What a path measures

## Decision clock

A scenario starts at the last closed regular five-minute bar. All later prices on the decision date are excluded. Prior sessions must be complete, regular-length and strictly earlier. Missing or duplicate current-session bars block the replay. Missing days, data-vendor revisions, delistings and corporate actions require separate checks. The output window digest supports reconciliation. It cannot certify provenance.

For an opening-range scenario, take the highest high and lowest low of the first `opening_bars` completed bars. Use the first subsequent close strictly above that high. The illustrative entry is the nearest tick to the close. Round the midpoint down to a stop tick. Round entry plus `reward` times the price risk up to the target tick. All positions are cash, long and whole shares. A manual plan supplies its own prices.

## Three different experiments

1. **Blocks.** Starting just after the signal, draw a contiguous block of historical five-minute bars from the same clock interval on a random prior day. Divide open, high, low and close by the close before the block. Rescale at the simulated price, then draw the next block independently. The final block ends at `until`. Defaults are six bars, seed 19 and 10,000 paths. Python and the ES module share the Park–Miller 48271 generator. A 512-path display band shows illustrative 10th, 50th and 90th percentiles before exits.
2. **Intact sessions.** Use the remaining bars of each prior day exactly once after scaling to the scenario entry. This retains intraday dependence across blocks. These days did not necessarily exhibit the signal.
3. **Historical rule.** Rediscover the opening range on each training day. Recalculate levels using the next bar's **open** for the entry. Skip breaks, invalid gaps and days without a signal. A historical rule sample has far fewer observations than the path count. It is unavailable for arbitrary manual levels.

The first tradeable price in a bar is its open. A gap through the stop exits at the open. A gap above the target receives at most the target. Where intrabar ordering is unknown and both thresholds are touched, stop takes priority. With neither hit, exit at the last scheduled close. This is a conservative convention for ambiguous OHLC bars. A limit fill is still hypothetical and may never execute. Liquidity, market impact and queue position are not modeled.

The proportion `positive_net / n` includes profitable time exits, fees, taxes and modeled conversion. Target touches, gross profits and net profits are **different** counts. Show the simulated mean together with the stop, the 5%-below-stop stress and the intact comparison. The gap example is not a worst case. On common shares the entire investment can be lost.

## Chronological diagnostic

After at least 20 eligible earlier sessions and five earlier signals, make a forecast from that signal's close using **only prior dates** for the draws. Score the next-open trade's realized net-positive indicator. Keep observations and training cutoffs. The difference between the assumed close and next open is a real part of this test. Fixed illustrative FX is a cost assumption. For investable research use contemporaneous terms.

The Brier score averages squared probability errors. Lower is better. Compare against (a) the past success frequency with one pseudo-win and one pseudo-loss, (b) a simple fee-aware rule, using zero if that target cannot cover costs and a smoothed historical proportion among viable setups otherwise, and (c) intact-session replays. In a stepped tariff a lower exit can sometimes do better than the target. Comparator (b) remains only a heuristic. A historical Wilson interval is descriptive under a binomial assumption. Serial dependence can make it optimistic.

`tools/evaluate.py` in the source distribution pools diagnostic observations and resamples five-date circular blocks together across symbols for paired differences. Overlapping windows, a small number of dates, selecting today's winners, repeated experimentation, rare outcomes and common macro shocks can distort inference. There is no independent proof of an edge. Never tune on a holdout and keep calling it untouched.

## Interpretation

- **BLOCK** covers inadequate funding or budget, target at or below cost, a reported halt or a nonpositive simulated mean.
- **REVIEW** covers a manual plan, a provisional fee preset, sparse history, absent same-day evidence, weak diagnostics or intact sessions that disagree.
- **PAPER** permits a research note under the programmed conditions only. It never means send an order.
- **WAIT**, **MISSING** and **INVALID** describe missing setups and data failures. Do not rank them as investment opportunities.

Offline runs do not know the current exchange calendar, spread, portfolio exposure or broker permissions. A historical card has no live authorization. Use a new run for a changed price, quantity, fee, timestamp or data source.
