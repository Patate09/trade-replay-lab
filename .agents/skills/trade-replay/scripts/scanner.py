"""Daily watch filters for grouped, split-adjusted local data. No implied order."""

from __future__ import annotations

from itertools import groupby
from statistics import median

from common import Problem, RELEASE, code, csv_out, iso, pretty_counter, rows, save
from market import bar
from pathlib import Path


def setups(days, expected):
    if not days or days[-1][0] != expected:
        return {"status": "STALE"}
    if len(days) < 24:
        return {"status": "SHORT"}
    bars = [v for _, v in days[-24:]]
    p = [b.c for b in bars]
    p0, p1 = p[-1], p[-2]
    base = median(b.v for b in bars[-21:-1])
    relative = bars[-1].v / base if base > 0 else None
    h20 = max(b.h for b in bars[-21:-1])
    # One-day rebound after a drawdown, or a tight pullback after a rise.
    low10 = min(p[-11:-1])
    drawdown = p1 / max(p[-21:-1]) - 1
    impulse = p[-6] / p[-16] - 1
    retreat = p0 / p[-6] - 1
    width = max(p[-5:]) / min(p[-5:]) - 1
    tests = {
        "breakout": p0 > h20 and relative is not None and relative >= 1.5,
        "oversold_bounce": drawdown <= -0.15 and p1 <= 1.02 * low10 and p0 >= p1 * 1.02,
        "flag_candidate": impulse >= 0.12 and -0.08 <= retreat <= 0 and width <= 0.06,
    }
    return {
        "status": "WATCH" if any(tests.values()) else "NONE",
        "patterns": "|".join(s for s, v in tests.items() if v),
        "close": p0,
        "prior_high_20": h20,
        "volume_ratio": round(relative, 3) if relative is not None else None,
        "return_20_pct": round((p0 / p[-21] - 1) * 100, 3),
    }


def daily(path, through, out):
    """Supply closed regular sessions of one or more exchanges that share the requested date."""
    cutoff = iso(through)
    result = []
    closed = set()
    for symbol, group in groupby(
        rows(path, ["symbol", "date", "open", "high", "low", "close", "volume"]), lambda r: code(r["symbol"])
    ):
        if symbol in closed:
            raise Problem("Regrouper les dates de chaque symbole")
        closed.add(symbol)
        values = {}
        fail = False
        for r in group:
            d = iso(r["date"])
            if d > cutoff:
                continue
            if d in values:
                fail = True
            try:
                values[d] = bar(*(r[k] for k in ("open", "high", "low", "close", "volume")))
            except Problem:
                fail = True
        stats = {"status": "INVALID"} if fail else setups(sorted(values.items()), cutoff)
        result.append({"symbol": symbol, **stats})
    if not result:
        raise Problem("Aucun titre dans le fichier")
    csv_out(
        Path(out) / "daily.csv",
        ["symbol", "status", "patterns", "close", "prior_high_20", "volume_ratio", "return_20_pct"],
        result,
    )
    report = {
        "version": RELEASE,
        "through": cutoff,
        "symbols": len(result),
        "status": pretty_counter(r["status"] for r in result),
        "orders": 0,
    }
    save(Path(out) / "daily.json", report)
    return report
