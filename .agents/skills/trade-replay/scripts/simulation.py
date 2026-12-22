"""Replay at a fixed information boundary. All choices are local and deterministic."""

from __future__ import annotations

import math
from collections import Counter
from statistics import fmean

from common import Problem, clock
from economics import NET_EPSILON, down, nearest, up, validate_levels
from market import volume_state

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
    s = down((h + low) / 2.0, tick)
    return from_stop(entry, s, tick, reward)


def from_stop(entry, s, tick, reward):
    e = nearest(entry, tick)
    if s <= 0 or e <= s:
        raise Problem("Plan caduc après écart de cours")
    return validate_levels((e, s, up(e + reward * (e - s), tick)), tick)


def contact_edges(stop, target, tick=math.inf):
    """Absorb scale/divide roundoff only. Never round a synthetic path to its price grid."""
    tol = min(tick / 8, (target - stop) / 4)
    ds = min(tol, stop * (8 * math.ulp(1.0)))
    dt = min(tol, target * (8 * math.ulp(1.0))) if math.isfinite(target) else 0
    return stop - ds, stop + ds, target - dt


def resolve(open_, high, low, stop, target, edges=None):
    """Open is known first. Then stop first on an ambiguous bar. A gap can pass a stop."""
    gap_below, stop_edge, target_edge = edges or contact_edges(stop, target)
    if open_ <= stop_edge:
        return 1, open_ if open_ < gap_below else stop
    if open_ >= target_edge:
        return 0, target
    if low <= stop_edge:
        return 1, stop
    if high >= target_edge:
        return 0, target
    return None


def walk_with_index(bars, s, t, tick=math.inf):
    """Keep the original contact and its bar, irrespective of later volume."""
    edges = contact_edges(s, t, tick)
    for offset, b in enumerate(bars):
        hit = resolve(b.o, b.h, b.low, s, t, edges)
        if hit:
            return hit[0], hit[1], offset
    return 2, bars[-1].c, len(bars) - 1


def walk(bars, s, t, tick=math.inf):
    return walk_with_index(bars, s, t, tick)[:2]


def make_blocks(past, k, last, block):
    """Cache per-block extrema. Scan constituent candles only when a boundary is hit."""
    result = []
    for a in range(k + 1, last + 1, block):
        end = min(last + 1, a + block)
        options = []
        for _, bars in past:
            prev = bars[a - 1].c
            sub = bars[a:end]
            # Retain original prices so an uninterrupted sequence needs only one rescaling.
            options.append((prev, min(b.low for b in sub), max(b.h for b in sub), sub[-1].c, sub))
        result.append(options)
    return result


def simulate(blocks, levels, paths, seed, tick=math.inf):
    """Sample same-clock contiguous pieces of previous sessions, independently per block."""
    e, s, t = levels
    edges = contact_edges(s, t, tick)
    n = len(blocks[0])
    # Park-Miller MINSTD, shared exactly with the portable ECMAScript implementation.
    state = int(seed) % 2147483646 + 1
    exits = []
    for _ in range(paths):
        p = anchor = e
        scale = 1.0
        for pool in blocks:
            state = (state * 48271) % 2147483647
            prev, lo, hi, close, inside = pool[(state * n) // 2147483647]
            if prev != anchor:
                scale = p / prev
            if lo * scale <= edges[1] or hi * scale >= edges[2]:
                for b in inside:
                    hit = resolve(b.o * scale, b.h * scale, b.low * scale, s, t, edges)
                    if hit:
                        exits.append(hit)
                        break
                else:
                    raise RuntimeError("Le bloc de prix est incohérent")
                break
            anchor = close
            p = close * scale
        else:
            exits.append((2, p))
    return exits


def tails(past, levels, k, last, tick=math.inf):
    """One entire remainder per day, with no stitching or pseudo-replication."""
    e, s, t = levels
    edges = contact_edges(s, t, tick)
    out = []
    for _, bars in past:
        factor = e / bars[k].c
        for b in bars[k + 1 : last + 1]:
            hit = resolve(factor * b.o, factor * b.h, factor * b.low, s, t, edges)
            if hit:
                out.append(hit)
                break
        else:
            out.append((2, bars[last].c * factor))
    return out


def quantile(ordered, fraction):
    return ordered[min(len(ordered) - 1, max(0, math.ceil(len(ordered) * fraction) - 1))]


def displayed_mean(values):
    """Match the portable six-decimal presentation, including signed zero."""
    return round(fmean(values), 6) or 0.0


def execution_sample(w, levels, last, costs, q, capacity):
    """Conditional execution on intact days only. Never transfer volume between shuffled blocks."""
    e, s, t = levels
    k = len(w.current) - 1
    entry = volume_state(w.current[-1].v, q)
    capacity_state = "unknown" if capacity is None else ("insufficient" if q > capacity else "sufficient")
    eligible = entry == "sufficient"
    edges = contact_edges(s, t, w.market.tick)
    stop_edges = contact_edges(s, math.inf, w.market.tick)
    volumes, supported = [], []
    debit = costs.amount(e, q, True)
    missed = unpriced = unsupported_price = 0
    for _, bars in w.prior:
        if not eligible:
            break
        scale = e / bars[k].c
        ignore_target = False
        exit_ = (2, scale * bars[last].c)
        for b in bars[k + 1:last + 1]:
            o, h, low = scale * b.o, scale * b.h, scale * b.low
            hit = None if ignore_target else resolve(o, h, low, s, t, edges)
            if hit and hit[0] == 0 and volume_state(b.v, q) != "sufficient":
                missed += 1
                ignore_target = True
            if ignore_target:
                # The opening can reach the limit before a stop on the very same bar.
                hit = resolve(o, h, low, s, math.inf, stop_edges)
            if hit:
                exit_ = hit
                break
        if volume_state(b.v, q) != "sufficient":
            continue
        which, price = exit_
        if costs.brackets and price * q * (1 if which == 0 else 1 - costs.execution_drag) > costs.brackets[-1][0] + 1e-9:
            unpriced += 1
            if capacity_state == "sufficient" and not ignore_target:
                unsupported_price += 1
            continue
        point = (LABELS[which], costs.profit(e, price, q, LABELS[which]))
        volumes.append(point)
        if capacity_state == "sufficient" and not ignore_target:
            supported.append(point)

    def summary(points, basis, unknown_price):
        counts = Counter(k for k, _ in points)
        return {
            "basis": basis, "sessions": len(w.prior), "assumed": len(points),
            "counts": {label: counts[label] for label in LABELS},
            "unconfirmed": len(w.prior) - len(points), "unpriced": unknown_price,
            **sign_counts([x for _, x in points], debit),
            "mean_net": displayed_mean(x for _, x in points) if points else None,
        }

    return {
        "entry_volume_state": entry, "capacity": capacity_state, "missed_target": missed,
        **summary(supported, "paper_supported", unsupported_price),
        "volume_only": summary(volumes, "volume_only", unpriced),
    }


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
        gross.append(costs.gross_profit(e, price, q))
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
        "positive_gross": sum(x > NET_EPSILON for x in gross),
        **sign_counts(pnls, debit),
        "mean_gross": displayed_mean(gross),
        "mean_net": displayed_mean(pnls),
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
        price = anchor = entry
        scale = 1.0
        matrix[0].append(entry)
        for a in range(k + 1, last + 1, block):
            state = (state * 48271) % 2147483647
            bars = past[(state * n) // 2147483647][1]
            if bars[a - 1].c != anchor:
                scale = price / bars[a - 1].c
            for b in range(a, min(a + block, last + 1)):
                anchor = bars[b].c
                price = scale * anchor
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


def sign_tolerance(debit):
    """Allow for subtraction noise at the scale of the debit, as in the cash controls."""
    return NET_EPSILON + 8 * math.ulp(1.0) * abs(debit)


def observed_value(value, debit=0):
    """Suppress numerical ties only. Never round a trade before counting or averaging it."""
    return 0.0 if abs(value) <= sign_tolerance(debit) else value


def sign_counts(values, debit=0):
    tolerance = sign_tolerance(debit)
    positive = sum(x > tolerance for x in values)
    negative = sum(x < -tolerance for x in values)
    return {"positive_net": positive, "negative_net": negative, "zero_net": len(values) - positive - negative}


def history_totals(trades):
    count = len(trades)
    values = [x["net"] for x in trades]
    signs = sign_counts(values)
    return {
        "n": count, **signs, "positive_interval": wilson(signs["positive_net"], count),
        "mean_net": displayed_mean(values) if count else None,
        "mean_gross": displayed_mean(x["gross"] for x in trades) if count else None,
        "counts": {name: sum(x["outcome"] == name for x in trades) for name in LABELS},
    }


def historical(past, market, last, n, reward, costs, q, seed, block, validation=0, *,
               profile=None, history_profiles=None, price_origin=None, training_count=None):
    """Re-establish each ORB using only that morning. Fill at the next bar open.
    For the optional walk-forward diagnostic, fit only on dates before each entry."""
    from validation import POLICY, assess

    dates = [d for d, _ in past]
    if dates != sorted(set(dates)):
        raise Problem("Séances historiques non ordonnées ou dupliquées")
    if training_count is not None and not 0 < training_count < len(past):
        raise Problem("Périodes de mise au point et de validation distinctes requises")
    signals, trades, scored, omissions = [], [], [], []
    exit_indices = {}
    skips = Counter()
    feasible = wins = train_n = train_good = 0
    for j, (date, bars) in enumerate(past):
        def omit(reason):
            skips[reason] += 1
            omissions.append({"date": date, "reason": reason})

        sig = opening_signal(bars[:last], n)
        if not sig:
            omit("no_signal")
            continue
        i = sig[0]
        if market.ends[i] != market.starts[i + 1]:
            omit("session_break")
            continue
        try:
            prices = orb_levels(sig, bars[i + 1].o, market.tick, reward)
        except Problem:
            omit("invalid_gap")
            continue
        e, s, t = prices
        which, price, offset = walk_with_index(bars[i + 1 : last + 1], s, t, market.tick)
        exit_indices[date] = i + 1 + offset
        # Record the price-only opportunity before either tariff can exclude it.
        signal = dict(date=date, at=clock(market.ends[i]), entry=e, stop=s, target=t,
                      exit=price, outcome=LABELS[which])
        signals.append(signal)
        try:
            debit = costs.amount(e, q, True)
            pnl = observed_value(costs.amount(price, q, False, which == 0) - debit, debit)
            target_positive = costs.amount(t, q, False, True) - debit > sign_tolerance(debit)
        except Problem:
            omit("unpriced")
            continue
        gross = costs.gross_profit(e, price, q)
        cutoff = training_count if training_count is not None else j
        if (validation and j >= cutoff >= POLICY["min_development"]
                and train_n >= POLICY["min_training_signals"]):
            # At the signal close, the next print is still unknown. Forecast from that close.
            try:
                at_close = orb_levels(sig, bars[i].c, market.tick, reward)
            except Problem:
                omit("forecast_unavailable")
            else:
                training = past[:cutoff]
                try:
                    exits = simulate(make_blocks(training, i, last, block), at_close, validation, seed + j, market.tick)
                    forecast = summarize(exits, at_close, costs, q)["positive_net"] / validation
                    entry_cost = costs.amount(at_close[0], q, True)
                    possible_now = costs.amount(at_close[2], q, False, True) - entry_cost > sign_tolerance(entry_cost)
                    intact = summarize(tails(training, at_close, i, last, market.tick), at_close, costs, q)
                except Problem:
                    omit("forecast_unavailable")
                else:
                    scored.append({
                        "date": date, "training_through": training[-1][0],
                        "predicted": round(forecast, 6),
                        "baseline": round((train_good + 1) / (train_n + 2), 6),
                        "cost_rule": round((wins + 1) / (feasible + 2), 6) if possible_now else 0.0,
                        "intact": round(intact["positive_net"] / cutoff, 6),
                        "possible_at_close": possible_now, "observed": int(pnl > NET_EPSILON),
                        "observed_net": pnl,
                    })
        if training_count is None or j < training_count:
            train_n += 1
            train_good += int(pnl > NET_EPSILON)
            if target_positive:
                feasible += 1
                wins += int(pnl > NET_EPSILON)
        trades.append({**signal, "gross": gross, "net": pnl})
    test = {"n": len(scored), "paths_per_case": validation, "observations": scored,
            "assessment": assess(scored)}
    if scored:
        test["mean_net"] = displayed_mean(r["observed_net"] for r in scored)
        for key in ("predicted", "baseline", "cost_rule", "intact"):
            test["brier_" + key] = round(fmean((r[key] - r["observed"]) ** 2 for r in scored), 7)
    result = {
        "sessions": len(past),
        **history_totals(trades),
        "omitted": dict(skips),
        "omissions": omissions,
        "signals": signals,
        "trades": trades,
        "validation": test,
    }
    if profile is not None:
        from financing import enrich
        enrich(result, past, profile, price_origin or "unknown", history_profiles, exit_indices=exit_indices)
    return result
