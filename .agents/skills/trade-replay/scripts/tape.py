"""A small, data-only interchange format for in-browser what-if analysis."""

from __future__ import annotations

from dataclasses import asdict

from common import clock


def capsule(w, p, explicit=None, *, synthetic=False):
    """Exclude account cash and limits. Caller provides those locally at evaluation time."""

    def short(bars):
        return [v for b in bars for v in b[:4]]

    return {
        "schema": "trade-bars/1",
        "synthetic": bool(synthetic),
        "symbol": w.symbol,
        "date": w.date,
        "at": w.asof,
        "until": p.until,
        "clock": [clock(t) for t in w.market.ends],
        "quote": w.market.quote,
        "tick": w.market.tick,
        "timezone": w.market.timezone,
        "current": short(w.current),
        "prior": [[day, short(bars)] for day, bars in w.prior],
        "levels": list(explicit) if explicit is not None else None,
        "costs": asdict(p.costs),
        "block": p.block,
        "opening_bars": p.opening_bars,
        "reward": p.reward,
        "skipped": len(w.skipped),
    }
