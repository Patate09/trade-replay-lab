"""A small, data-only interchange format for in-browser what-if analysis."""

from __future__ import annotations

from dataclasses import asdict

from common import Problem, clock, digest

# Closed vocabulary only. Never copy a report identifier, free text, event, amount or size.
PUBLIC_BLOCKS = {
    "cash": "funding_limit", "capital": "funding_limit", "exposure": "funding_limit",
    "stop_budget": "loss_limit", "daily_budget": "loss_limit", "gap_budget": "loss_limit",
    "daily_gap_budget": "loss_limit", "time_budget": "loss_limit", "daily_time_budget": "loss_limit",
    "stress_budget": "stress_budget",
    "stress_unpriced": "stress_unpriced", "liquidity": "liquidity",
    "costs_exceed_target": "costs_exceed_target", "entry_volume": "entry_volume",
    "negative_net": "negative_net", "halt": "halt",
}


def source_decision(report, w, p, explicit, provenance):
    from engine import auto_levels, verify_report
    from funding import funding
    from history_check import replay_origins
    from sessions import window_coverage

    verify_report(report)
    levels = auto_levels(w, p) if explicit is None else explicit
    model, data = report["model"], report["data"]
    provenance = replay_origins(provenance, report["evidence"], report["history"])
    if (report["window_hash"] != digest([w.market.json(), w.symbol, w.date, w.prior, w.current])
            or data["timing"] != w.timing or data["last_closed"] != (w.last_closed or w.asof)
            or data["skipped"] != len(w.skipped) or data["coverage"] != window_coverage(w)
            or report["provenance"] != provenance or report["until"] != p.until
            or report["symbol"] != w.symbol or report["date"] != w.date or report["at"] != w.asof
            or report["timezone"] != w.market.timezone or p.market != w.market
            or report["method"] != ("orb" if explicit is None else "manual")
            or report["levels"] != dict(zip(("entry", "stop", "target"), levels))
            or model["tick"] != w.market.tick or model["block"] != p.block
            or model["opening_bars"] != p.opening_bars or (explicit is None and model["reward"] != p.reward)
            or digest(report["costs"]) != digest(asdict(p.costs))
            or report["funding"] != funding(p, levels, w.date)):
        raise Problem("La décision fournie ne correspond pas à ce scénario portable")
    blocks = list(dict.fromkeys(PUBLIC_BLOCKS.get(key, "other_veto") for key in report["blocks"]))
    return {"blocks": blocks, "seed": model["seed"], "paths": model["paths"]}, provenance


def capsule(w, p, explicit=None, *, synthetic=None, example_fees=False, report=None):
    """Exclude account cash and limits. Caller provides those locally at evaluation time."""

    def short(bars):
        return [v for b in bars for v in b[:4]]

    p.costs.verify_tariff()
    provenance = p.origins(synthetic, prices=w.price_origin, example=example_fees)
    decision = None
    if report is not None:
        decision, provenance = source_decision(report, w, p, explicit, provenance)
    return {
        "schema": "trade-bars/4",
        "source_decision": decision,
        "basis_status": "conditional",
        "price_unit": w.market.price_unit,
        "adjustment": w.market.adjustment,
        "synthetic": "synthetic" in provenance.values(),
        "provenance": provenance,
        "last_closed": w.last_closed or w.asof,
        "timing": w.timing,
        "symbol": w.symbol,
        "date": w.date,
        "at": w.asof,
        "until": p.until,
        "clock": [clock(t) for t in w.market.ends],
        "quote": w.market.quote,
        "tick": w.market.tick,
        "timezone": w.market.timezone,
        "current": short(w.current),
        "current_volume": [b.v for b in w.current],
        "prior": [[day, short(bars)] for day, bars in w.prior],
        "prior_volume": [[b.v for b in bars] for _, bars in w.prior],
        "levels": list(explicit) if explicit is not None else None,
        "costs": asdict(p.costs),
        "block": p.block,
        "opening_bars": p.opening_bars,
        "reward": p.reward,
        "skipped": len(w.skipped),
    }
