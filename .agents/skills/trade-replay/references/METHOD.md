# What a path measures

## Decision clock

A scenario starts at the last closed regular five-minute bar. All later prices on the decision date are excluded. Prior sessions must be complete, regular-length and strictly earlier. Missing or duplicate current-session bars block the replay. Missing days, data-vendor revisions, delistings and corporate actions require separate checks. The output window digest supports reconciliation. It cannot certify provenance.

Use the calendar known on the decision date. A declared closed date, excluded weekday, break at the cut or exit, time outside the regular grid, or exit after an early close prevents replay. A cut needs an immediately following bar. An exit at the last close before a break is permissible. Cost views can still show a blocked arithmetic estimate. A missing, future or out-of-range calendar leaves availability unverified. A weekend is valid if the applicable local calendar includes it.

The chart adapters use the earlier of the source clock and the evaluation clock to determine completed bars. Dated regular hours must agree with the session opening and cover the requested exit. The earlier close from the profile and source applies. An exit beyond it requires a new plan. A pause immediately after entry is invalid. The quick search can inspect later timestamps to label an expired signal, while the replay uses prices and volumes only through the signal close. An explicit historical cut stays historical. An `at_cut` signal expires at the next five-minute close, even if the feed stops updating.

For an opening-range scenario, take the highest high and lowest low of the first `opening_bars` completed bars. Use the first subsequent close strictly above that high. The illustrative entry is the nearest tick to the close. Round the midpoint down to a stop tick. Round entry plus `reward` times the price risk up to the target tick. All positions are cash, long and whole shares. A manual plan supplies its own prices.

## Economics before replay

The gross change in account currency equals `quantity × (exit / sale_rate − entry / per_base)`. Net subtracts round-trip commissions, modeled taxes, conversion markups, slippage and spread. Fees are recomputed for each side at the modeled fill. Break-even is the first quoted tick with nonnegative net for the selected order type. A subsequent fee step can turn net negative again.

For two outcomes only, let G be target net and L the positive amount lost at the stop. Solving `p × G − (1 − p) × L = 0` gives `p = L / (G + L)`. A zero target with a losing stop requires 100% just to break even. Two losses make equilibrium impossible. A negative target returns null even if the other outcome is positive, as the assumed win is then mislabelled. If both outcomes are nonnegative the minimum is zero. Repeat with the continuous 5% gap loss for the stressed rate. Neither figure estimates a probability. Never compare the threshold directly with simulated target frequency when there are timed exits.

The continuous `gap_5_net` uses 95% of the stop. `gap_5_tick_price` and `gap_5_tick_net` give the lower or equal quoted tick. The budget considers both prices, the stop and every intervening tradable tick. At zero recovery no sale is assumed. The first positive tick is tested separately because a fixed charge can exceed proceeds. A favourable exit FX assumption cannot increase a loss allowance.

For each quantity, `guard_loss` is the entry debit minus the lowest budgeted sale proceeds at `guard_price`. Within a commission band, sale proceeds increase with price under the supported rate limits. It suffices to check the endpoints and neighbouring ticks around each fee step. For a boundary B, divide B by `quantity × tick × (1 − execution drag)` to locate the transition in ticks. Reprice both sides. A lower quoted exit can incur a smaller commission and lose less. In a basket, sum each line's worst loss before comparing with the shared daily budget.

At any fixed exit in this interval, gross loss grows with quantity under flat or adverse FX. Each leg's charges are nondecreasing. Their sum and the maximum over these exits are therefore nondecreasing too. The binary search recomputes the relevant ticks at every quantity. The stop-only ceiling is `affordable_at_stop`. The stricter `affordable_with_risk` includes the interval stress, available cash, investment and known liquidity caps. These ceilings do not test whether a target is profitable. The 1% and 10% cases illustrate sensitivity only. Larger losses remain possible.

### Budget under simultaneous shocks

For every leg, add half the modeled spread and the applicable adverse slippage to purchases, and subtract them from market sales. Limit sales at the target retain the named price. The stress matrix reruns both fee legs, including moved bracket boundaries and taxes, for each quantity. Each cost shock adds **25 basis points** to the named market leg. Each FX shock multiplies the exit quote units per account unit by **1.0025**.

| Scenario | Entry | Market exit | Exit FX |
|---|---|---|---|
| `entry_slip` | +25 bp | unchanged | unchanged |
| `round_trip_slip` | +25 bp | +25 bp | unchanged |
| `fx` | unchanged | unchanged | × 1.0025 |
| `entry_slip_fx` | +25 bp | unchanged | × 1.0025 |
| `round_trip_slip_fx` | +25 bp | +25 bp | × 1.0025 |

Matching currencies use the first two cases only. The reported net uses the assumed exit rate. For each budgeted exit, compute the complete sale flow at the entry rate, the declared exit rate and, when applicable, the stressed exit rate. Keep the lowest credit. A negative credit costs more at a smaller divisor. `budget_exit_per_base` is the rate selected at the worst price. `exit_debit` = max(0, −lowest credit). `cash_required` = purchase debit + exit debit within that scenario. Only the purchase debit counts against the maximum investment. A positive sale debit prompts verification of the tariff. At each shock check available cash after reserve, the investment ceiling, stop and worst interval loss against the position limit and daily allowance after committed risk. Sum unrounded losses for a basket with no offsets. Apply each common shock simultaneously. Deduct existing commitments once. Test each fee band again when the drag changes.

An overrun equals max(0, modeled value − limit). Compare before rounding, allowing only eight machine epsilons scaled to the largest relevant operand, including the original debit for losses and the pre-deduction balance for positive remaining allowances. Display any positive sub-cent overrun explicitly. `base_blocks` explains the unshocked result. The decision uses `blocks` including `stress_budget` if any tested budget fails or `stress_unpriced` when an assumption exceeds the last fee band. `affordable_under_stress` is the largest integer quantity that meets every tested funding and risk limit. With a fixed fee and a smaller sale divisor, a smaller size can require more cash. The search first bounds monotone constraints and then checks lower exchange rates jointly. Within an unchanged commission band and floor segment at a fixed exit price, loss is affine plus capped charges. Its minimum on an interval is at an endpoint, so two failures of the same limit can exclude that interval. Always reprice the proposed quantity. This ceiling is a diagnostic only.

The [passive comparator](FORMATS.md) uses exactly the reference debit, currency and time horizon. Future or unusable observations are excluded. Data checks use the [local calendar](COVERAGE.md) where applicable. Always show unknown fees, coverage, units, FX and taxes before quoting a conditional result.

### Portfolio and reconciliation

Apply the same cash limit to each line, basket scenario, reservation and historical check. It equals max(0, cash − reserve), capped by declared capital, including zero. Hold each line’s highest unrounded cash requirement, including any sale debit, and greatest adverse loss over the base and stress cases. Add the lines without offsetting favorable moves. Deduct external commitments once. Closed losses reduce the day’s remaining cash and risk. Gains do not enlarge either envelope. Measure realized overrun against the daily allowance after external commitments. Measure total overrun as max(0, external commitments + realized losses + open risk − initial daily allowance) before flooring the remaining balance. Keep both separate from any single-line overrun. A positive, dated fictional capital is required to calculate 100 × reserved risk / capital. Only an explicit, admissible decision changes the journal.

Fix entry at the report's last closed price on its tick grid. On follow-up, the open takes precedence over intrabar touches. A below-stop open uses the open. When both thresholds could come first, assume a stop and leave the underlying hypothesis uncertain. The five-minute bar bounds the event time. The exact second is unknown. Unfilled touches and unpriced exits never settle the reservation. See [the journal guide](JOURNAL.md). Explicit administrative classification keeps both reserves across sessions. A later reconciliation requires fresh, compatible evidence on the original path. Charge a late loss to the original period and subtract it once from the cash available on the recognition day. Never impute the no-target variant.

For quantity Q, exit X, target C, planned exit conversion F and observed hypothetical conversion R, the price contribution is Q × (X − C) / F. The rate contribution is Q × X × (1/R − 1/F). Add the planned cost minus the modeled exit cost for each fee category. The sum reconciles the change in net to floating-point precision. Only a full modeled fill produces this reconciliation.

## Private period statements

See [review conventions and worked example](REVIEW.md). Week and year reports are two views of the same ledger. Recompute the two sides from the frozen assumptions and recorded exit conversion before booking any net. Use the final bar close in local exchange time. Cases are intraday only. An incomplete fill, unmatched rate or inconsistent debit is excluded. Treat a difference within eight machine epsilons times the larger absolute cash flow as numerical zero. Classify before cent rounding. Group priced closures by base currency and retain links to the original case IDs, dates and rules. Count each initial refusal once per price opportunity and rule. Save other calculations as variants or retrospective notes outside totals and incidence rates.

For a matched savings comparison sum active entry debits over half-open holding intervals. At coincident endpoints release the old principal before counting the next one. Use the peak concurrent sum and actual capital-minutes, never the cumulative deposits as a starting balance. For linear accrual, multiply the daily capital-minutes by the annual fraction and divide by 525,600. Deduct the declared savings tax and one fixed fee per currency and day. Next-day value earns zero intraday gross interest. Never sum a partial set of days into a full-period net.

The separate replay of a rejection uses the same cut, observation clock, execution checks and stop precedence. It cannot change a reservation or contribute to a return. A favorable result after a veto does not disprove a verified budget breach. Count one incident per case, rule and context, with explicit missing data. Two cases flag repetition for examination. No outcome establishes causation or automatically changes the rules.

## Three different experiments

1. **Blocks.** Starting just after the signal, draw a contiguous block of historical five-minute bars from the same clock interval on a random prior day. Multiply its original prices by the simulated price divided by the close before the block. If successive blocks share the same closing and starting reference, retain that scale. This preserves price contacts across long sequences without rounding each price to the tick. Draw the next block independently. The final block ends at `until`. Defaults are six bars, seed 19 and 10,000 paths. Python and the ES module share the Park–Miller 48271 generator. A 512-path display band shows illustrative 10th, 50th and 90th percentiles before exits.
2. **Intact sessions.** Use the remaining bars of each prior day exactly once after scaling to the scenario entry. This retains intraday dependence across blocks. These days did not necessarily exhibit the signal.
3. **Historical rule.** Rediscover the opening range on each training day. Recalculate levels using the next bar's **open** for the entry. Skip breaks, invalid gaps and days without a signal. A historical rule sample has far fewer observations than the path count. It is unavailable for arbitrary manual levels.

The first tradeable price in a bar is its open. A gap through the stop exits at the open. A gap above the target receives at most the target. Where intrabar ordering is unknown and both thresholds are touched, stop takes priority. With neither hit, exit at the last scheduled close. The fast block filter and the individual candles use the same threshold tolerance. It is at most eight times machine epsilon times the level, one eighth of a tick and one quarter of the distance between the two levels. Rescaled paths stay continuous. A genuine gap keeps its opening price.

The proportion `positive_net / n` includes profitable time exits, fees, taxes and modeled conversion. Target touches, gross profits and net profits are **different** counts. Show the simulated mean together with the stop, the 5%-below-stop stress and the intact comparison. The gap example is not a worst case. On common shares the entire investment can be lost.

The `intact_no_fill` sensitivity reruns the same intact sessions without any fills at the limit target. Only the stop and time exit remain. The result can improve or deteriorate. It provides no estimate of queue position or fill probability. A price outside the last supported fee band makes this sensitivity unavailable.

## What volume can establish

The three price experiments assume complete fills and carry `price_model_only` on their parent result. Shuffled blocks never supply evidence of actual volume. A separate `execution` calculation uses the current entry bar and the original volumes of intact sessions. Missing, zero and insufficient volumes are distinct. Only a declared capacity at least as large as the quantity, sufficient entry and exit volumes and a priced primary exit can contribute to `execution.assumed`. An unknown capacity gives zero supported observations and a null conditional mean. `check` and journal follow-up keep `touch` and the unbooked `full_fill` hypothesis separate from the supported net.

`execution.volume_only` is a distinct sensitivity check. It assumes capacity and keeps volume requirements. If a target touches without enough reported volume, remove the limit for that variant. Test the stop even on that candle, then continue to the scheduled exit. Such fallback outcomes stay outside the supported sample. Each series has its own `assumed`, `positive_net`, `mean_net` and `unconfirmed` counts or values, including `unpriced` exits beyond fee coverage. These exclusions can bias the mean. Sufficient aggregate volume at any price cannot establish queue position, executable size at the limit, market impact or partial fills. All amounts remain hypothetical.

## Which entries could have been funded?

Build `history.signals` from prices and session times before applying either tariff. The fixed-scenario view uses one cost and FX assumption. It retains losses, includes no budget filter and reports omissions separately. A fee ceiling can remove an entry from `trades` while the signal remains eligible for independent dated pricing. In the [dated analysis](VALIDATION.md), use a complete declaration known at each signal, full-size capacity, the observed signal volume and the worst debits and risks under all modeled shocks. Recheck using the next opening price before admitting an entry. Never use later volumes, the exit or its net sign to select a case. A profitable target is a separate decision constraint. Reprice the same exit with dated charges and FX assumptions. Count unresolved exits separately. Report the mean and positive fraction only over priced entries. This isolated per-day check never compounds or proves execution.

## Chronological diagnostic

After at least 20 eligible earlier sessions and five earlier signals, make a forecast from that signal's close using **only prior dates** for the draws. Score the next-open trade's realized net-positive indicator. Keep observations and training cutoffs. The difference between the assumed close and next open is a real part of this test. Fixed illustrative FX is a cost assumption. For investable research use contemporaneous terms.

The Brier score averages squared probability errors. Lower is better. Compare against (a) the past success frequency with one pseudo-win and one pseudo-loss, (b) a simple fee-aware rule, using zero if that target cannot cover costs and a smoothed historical proportion among viable setups otherwise, and (c) intact-session replays. In a stepped tariff a lower exit can sometimes do better than the target. Comparator (b) remains only a heuristic. A historical Wilson interval is descriptive under a binomial assumption. Serial dependence can make it optimistic.

`tools/evaluate.py` in the source distribution pools diagnostic observations and resamples five-date circular blocks together across symbols for paired differences. Overlapping windows, a small number of dates, selecting today's winners, repeated experimentation, rare outcomes and common macro shocks can distort inference. There is no independent proof of an edge. Never tune on a holdout and keep calling it untouched.

The optional registered evaluation freezes a single earlier training window. Both comparator frequencies, the session tails and the sampled blocks remain confined to that window. One observation represents one symbol and one test date. Disclose both classes, unknown inputs, omissions, the date count and uncertainty. Require both outcomes in development, at least 20 sessions with five signals, at least 30 scored dates and at least five distinct dates in each class in the reserved set. Require all three model-minus-reference differences and all upper 95% paired bounds to be strictly negative. The 5,000 circular five-date draws use seed 918. These are protocol choices. They cannot establish future performance. An expanding diagnostic cannot qualify as a reserved evaluation.

The register records access before the first read, even when parsing fails. In the same registry, a subsequent reserved window must start strictly after every opened window. No local record can exclude previous access to the data outside that registry. Keep prior failures and disclose any earlier use.

## Interpretation

- **BLOCK** covers inadequate cash, exposure, execution capacity or stop/gap budget, target at or below cost, a reported halt or a nonpositive simulated mean.
- **REVIEW** covers missing or illustrative assumptions, provisional costs, sensitivity to fills or FX, manual levels, sparse history, absent same-day evidence, weak diagnostics or nonpositive net on chronologically scored observations. `validation.mean_net` uses only the scored dates. It can differ from the full historical mean.
- **PAPER** permits a research note under the programmed conditions only. It never means send an order. The expanding-window diagnostic uses the theoretical series and keeps `favorable=false`. A paper case can have zero demonstrated fundable signals. Show `method_evidence`, including missing dated profiles, before interpreting a score. A synthetic profile used in this check makes the replay illustrative and prevents acceptance.
- **WAIT**, **MISSING** and **INVALID** describe missing setups and data failures. Do not rank them as investment opportunities.

Offline runs do not know the current exchange calendar, spread, portfolio exposure or broker permissions. A historical card has no live authorization. Use a new run for a changed price, quantity, fee, timestamp or data source.

## Separate cash spot model

See [fractional cash flows and break-even](EXTENSIONS.md) for fee assets, step rounding, inventory, and minimum quantities and amounts. The stock replay engine still uses whole shares. The cash spot path checks a specified entry and exit only. The first admissible exit tick covers the actual debit and extra costs using the quantity left to sell. A retained asset has an uncertain future liquidation price. Always show its units separately from the net cash and charges.
