"""Replay at a fixed information boundary. All choices are local and deterministic."""

from __future__ import annotations

import math
from collections import Counter
from statistics import fmean

from common import Problem, clock
from economics import down, nearest, up, validate_levels

LABELS = ("target", "stop", "time")


def opening_signal(bars, n=3):
    """First close above the high of the opening range. Longs only."""
    if len(bars) <= n:
        return None
    h = max(x.h for x in bars[:n])
    low = min(x.low for x in bars[:n])
    for i in range(n, len(bars)):
        if bars[i].c > h:
            return i, h, low
    return None


def orb_levels(signal, entry, tick, reward):
    _, h, low = signal
    e = nearest(entry, tick)
    s = down((h + low) / 2.0, tick)
    if s <= 0 or e <= s:
        raise Problem("Plan caduc après écart de cours")
    return validate_levels((e, s, up(e + reward * (e - s), tick)), tick)


def resolve(open_, high, low, stop, target):
    """Open is known first. Then stop first on an ambiguous bar. A gap can pass a stop."""
    if open_ <= stop:
        return 1, open_
    if open_ >= target:
        return 0, target
    if low <= stop:
        return 1, stop
    if high >= target:
        return 0, target
    return None


def walk(bars, s, t):
    for b in bars:
        hit = resolve(b.o, b.h, b.low, s, t)
        if hit:
            return hit
    return 2, bars[-1].c


def make_blocks(past, k, last, block):
    """Cache per-block extrema. Scan constituent candles only when a boundary is hit."""
    result = []
    for a in range(k + 1, last + 1, block):
        end = min(last + 1, a + block)
        options = []
        for _, bars in past:
            prev = bars[a - 1].c
            sub = bars[a:end]
            options.append(
                (
                    min(b.low for b in sub) / prev,
                    max(b.h for b in sub) / prev,
                    sub[-1].c / prev,
                    tuple((b.o / prev, b.h / prev, b.low / prev) for b in sub),
                )
            )
        result.append(options)
    return result


def simulate(blocks, levels, paths, seed):
    """Sample same-clock contiguous pieces of previous sessions, independently per block."""
    e, s, t = levels
    n = len(blocks[0])
    # Park-Miller MINSTD, shared exactly with the portable ECMAScript implementation.
    state = int(seed) % 2147483646 + 1
    exits = []
    for _ in range(paths):
        p = e
        for pool in blocks:
            state = (state * 48271) % 2147483647
            lo, hi, close, inside = pool[(state * n) // 2147483647]
            if lo * p <= s or hi * p >= t:
                for o, h, low in inside:
                    hit = resolve(o * p, h * p, low * p, s, t)
                    if hit:
                        exits.append(hit)
                        break
                else:
                    raise RuntimeError("Le bloc de prix est incohérent")
                break
            p *= close
        else:
            exits.append((2, p))
    return exits


def tails(past, levels, k, last):
    """One entire remainder per day, with no stitching or pseudo-replication."""
    e, s, t = levels
    out = []
    for _, bars in past:
        factor = e / bars[k].c
        for b in bars[k + 1 : last + 1]:
            hit = resolve(factor * b.o, factor * b.h, factor * b.low, s, t)
            if hit:
                out.append(hit)
                break
        else:
            out.append((2, bars[last].c * factor))
    return out


def quantile(ordered, fraction):
    return ordered[min(len(ordered) - 1, max(0, math.ceil(len(ordered) * fraction) - 1))]


def summarize(exits, levels, costs, q):
    e, s, t = levels
    n = len(exits)
    debit = costs.amount(e, q, True)
    flat_stop = costs.amount(s, q, False) - debit
    flat_win = costs.amount(t, q, False, True) - debit
    counts, pnls, gross = [0, 0, 0], [], []
    gaps = 0
    for i, price in exits:
        counts[i] += 1
        gross.append((price - e) * q / costs.per_base)
        if i == 0:
            pnl = flat_win
        elif i == 1 and price == s:
            pnl = flat_stop
        else:
            if i == 1:
                gaps += 1
            pnl = costs.amount(price, q, False) - debit
        pnls.append(pnl)
    ordered = sorted(pnls)
    return {
        "n": n,
        "counts": dict(zip(LABELS, counts)),
        "gaps": gaps,
        "positive_gross": sum(x > 1e-10 for x in gross),
        "positive_net": sum(x > 1e-10 for x in pnls),
        "mean_gross": round(fmean(gross), 6),
        "mean_net": round(fmean(pnls), 6),
        "p05": round(quantile(ordered, 0.05), 6),
        "p50": round(quantile(ordered, 0.5), 6),
        "p95": round(quantile(ordered, 0.95), 6),
        "worst_five_mean": round(fmean(ordered[: max(1, math.ceil(n * 0.05))]), 6),
    }


def fan(past, k, last, block, entry, seed):
    """Unconstrained underlying price paths for display only. Not exit P&L."""
    state = int(seed + 151) % 2147483646 + 1
    n = len(past)
    matrix = [[] for _ in range(last - k + 1)]
    for _ in range(512):
        price = entry
        matrix[0].append(entry)
        for a in range(k + 1, last + 1, block):
            state = (state * 48271) % 2147483647
            bars = past[(state * n) // 2147483647][1]
            scale = price / bars[a - 1].c
            for b in range(a, min(a + block, last + 1)):
                price = scale * bars[b].c
                matrix[b - k].append(price)
    for row in matrix:
        row.sort()
    return [[round(quantile(row, x), 7) for x in (0.1, 0.5, 0.9)] for row in matrix]


def wilson(good, total):
    """Descriptive interval for independent Bernoulli observations. Trading days can correlate."""
    if not total:
        return None
    z = 1.959963985
    prob = good / total
    adj = z * z / total
    centre = prob + adj / 2
    radius = z * math.sqrt((prob * (1 - prob) + adj / 4) / total)
    return [
        round(max(0.0, (centre - radius) / (1 + adj)), 5),
        round(min(1.0, (centre + radius) / (1 + adj)), 5),
    ]


def historical(past, market, last, n, reward, costs, q, seed, block, validation=0):
    """Re-establish each ORB using only that morning. Fill at the next bar open.
    For the optional walk-forward diagnostic, fit only on dates before each entry."""
    trades, scored = [], []
    skips = Counter()
    feasible, wins = 0, 0
    for j, (date, bars) in enumerate(past):
        sig = opening_signal(bars[:last], n)
        if not sig:
            skips["no_signal"] += 1
            continue
        i = sig[0]
        if market.ends[i] != market.starts[i + 1]:
            skips["session_break"] += 1
            continue
        try:
            prices = orb_levels(sig, bars[i + 1].o, market.tick, reward)
        except Problem:
            skips["invalid_gap"] += 1
            continue
        e, s, t = prices
        which, price = walk(bars[i + 1 : last + 1], s, t)
        pnl = costs.profit(e, price, q, LABELS[which])
        gross = (price - e) * q / costs.per_base
        if validation and j >= 20 and len(trades) >= 5:
            # At the signal close, the next print is still unknown. Forecast from that close.
            try:
                at_close = orb_levels(sig, bars[i].c, market.tick, reward)
            except Problem:
                skips["forecast_unavailable"] += 1
            else:
                exits = simulate(make_blocks(past[:j], i, last, block), at_close, validation, seed + j)
                forecast = summarize(exits, at_close, costs, q)["positive_net"] / validation
                naive = (sum(x["net"] > 0 for x in trades) + 1) / (len(trades) + 2)
                # Two harder comparators: a zero-profit ceiling and full unstitched day tails.
                possible_now = costs.profit(at_close[0], at_close[2], q, "target") > 1e-10
                simple = (wins + 1) / (feasible + 2) if possible_now else 0.0
                intact = summarize(tails(past[:j], at_close, i, last), at_close, costs, q)
                scored.append(
                    {
                        "date": date,
                        "training_through": past[j - 1][0],
                        "predicted": round(forecast, 6),
                        "baseline": round(naive, 6),
                        "cost_rule": round(simple, 6),
                        "intact": round(intact["positive_net"] / j, 6),
                        "possible_at_close": possible_now,
                        "observed": int(pnl > 1e-10),
                    }
                )
        if costs.profit(e, t, q, "target") > 1e-10:
            feasible += 1
            wins += int(pnl > 1e-10)
        trades.append(
            {
                "date": date,
                "at": clock(market.ends[i]),
                "entry": e,
                "stop": s,
                "target": t,
                "exit": round(price, 8),
                "outcome": LABELS[which],
                "gross": round(gross, 6),
                "net": round(pnl, 6),
            }
        )
    count = len(trades)
    good = sum(x["net"] > 0 for x in trades)
    test = {"n": len(scored), "paths_per_case": validation, "observations": scored}
    if scored:
        for key in ("predicted", "baseline", "cost_rule", "intact"):
            test["brier_" + key] = round(fmean((r[key] - r["observed"]) ** 2 for r in scored), 7)
    return {
        "sessions": len(past),
        "n": count,
        "positive_net": good,
        "positive_interval": wilson(good, count),
        "mean_net": round(fmean(x["net"] for x in trades), 6) if count else None,
        "mean_gross": round(fmean(x["gross"] for x in trades), 6) if count else None,
        "counts": {name: sum(x["outcome"] == name for x in trades) for name in LABELS},
        "omitted": dict(skips),
        "trades": trades,
        "validation": test,
    }
