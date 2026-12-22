"""Second, point-in-time view of ORB history. No position, compounding or fill inferred."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from math import fsum

from basis import terms
from common import Problem, iso, minutes, verify_keys
from economics import cash_limit, excess, risk_matrix
from funding import funding
from market import volume_state
from reconcile import line
from simulation import from_stop

def profile_key(p):

    m = p.market
    return (p.opening_bars, p.reward, p.until, p.block, p.lookback, p.limits.quantity, p.costs.base,
            m.quote, m.timezone, m.hours, m.tick, m.adjustment, m.price_unit)

def snapshots(raw, template):

    """A full anonymous snapshot binds the whole declaration to an exchange-local instant."""
    from engine import Profile

    if raw is None:
        return {}
    if not isinstance(raw, dict) or len(raw) > 500:
        raise Problem("Dictionnaire de 500 profils datés au maximum attendu")
    available = {}
    for day, item in raw.items():
        iso(day)
        verify_keys(item, ("known_at", "profile"), ("known_at", "profile"))
        stamp = item["known_at"]
        if not isinstance(stamp, str) or not stamp.startswith(day + "T"):
            raise Problem("Date de connaissance du profil incohérente")
        minutes(stamp[11:])
        p = Profile.parse(item["profile"])
        if profile_key(p) != profile_key(template):
            raise Problem("Conserver règle, quantité, échéance, devise et convention de prix dans l’historique")
        available[day] = (stamp, p)
    return available

def cost_fields(costs):

    return {**asdict(costs), "brackets": [list(x) for x in costs.brackets]}

def assumptions(p, origin):

    market, limits = p.market, p.limits
    cal = market.calendar
    return {
        "entry": "next_open", "price_origin": origin, "timezone": market.timezone, "until": p.until,
        "price_unit": market.price_unit, "adjustment": market.adjustment, "tick": market.tick,
        "hours": market.json()["hours"], "lookback": p.lookback,
        "calendar_source": cal.source if cal else None, "calendar_as_of": cal.as_of if cal else None,
        "quantity": limits.quantity, "costs": cost_fields(p.costs), "basis": p.basis,
        "constant_scenario_costs": True, "budget_applied": False, "fees_checked_for": p.fees_checked_for,
        "scenario_zero_cash": cash_limit(limits.cash, limits.reserve, p.capital_base) == 0,
    }

def snapshot_issues(p, day):

    """Evaluate historical validity at the signal date, never against today's maintenance date."""
    basis, cal, c = p.basis or {}, p.market.calendar, p.costs
    issues = []
    if (not cal or not cal.covers(day) or cal.day_issue(day)
            or p.market.end(day) != p.market.ends[-1]):
        issues.append("calendar")
    if p.market.price_unit != c.quote or p.market.adjustment != "split_adjusted":
        issues.append("price_basis")
    for field in ("limits", "execution"):
        if basis.get(field, {}).get("as_of") != day:
            issues.append(field + "_date")
    if p.limits.max_fill_quantity is None:
        issues.append("capacity_unknown")
    elif p.limits.quantity > p.limits.max_fill_quantity:
        issues.append("liquidity")
    for field in ("fees", "tax"):
        ref = basis.get(field, {})
        flags = set(terms(ref, day, today=day)["issues"]) - {"synthetic"}
        if field == "fees" and (p.fees_checked_for != day or c.tariff != "CUSTOM"):
            flags.add("unconfirmed")
        if field == "tax" and ref.get("jurisdiction") in (None, "XX", "ZZ"):
            flags.add("unconfirmed")
        if flags:
            issues.append(field + "_date")
    if c.base != c.quote:
        for field in ("fx_entry", "fx_exit"):
            fx = basis.get(field, {})
            if (not fx.get("source") or fx.get("as_of") != day
                    or (field == "fx_exit" and c.exit_per_base is None)):
                issues.append(field + "_date")
    return issues

def budget(p, levels, day):

    """Check all modeled shocks. A negative target is disclosed, never used to remove losers."""
    try:
        matrix = risk_matrix(levels, p.costs, p.limits.quantity, p.market.tick)
    except Problem:
        return {"blocks": ["stress_unpriced"]}
    wallet = funding(p, levels, day, matrix)
    ceiling = cash_limit(p.limits.cash, p.limits.reserve, p.capital_base)
    failures = {}
    for name, row in matrix.items():
        reasons = p.limits.budget_check(row)["blocks"]
        if row and p.capital_base is not None and excess(row["cash_required"], p.capital_base):
            reasons.append("capital")
        failures[name] = reasons
    blocks = list(dict.fromkeys(reason for xs in failures.values() for reason in xs))
    raw = matrix["base"]
    return {
        "price": levels[0], "cash_limit": ceiling,
        "held_cash": wallet["held_cash"], "held_loss": wallet["held_loss"],
        "target_net": raw["target_net"] if raw else None,
        "failed_stresses": {k: v for k, v in failures.items() if v}, "blocks": blocks,
    }

def evaluate_day(trade, bars, item, template):

    d, at = trade["date"], trade["at"]
    row = dict(date=d, at=at, included=False, reasons=[], net=None)
    if not item:
        return {**row, "reasons": ["no_snapshot"]}
    stamp, p = item
    row.update(known_at=stamp, synthetic=p.origins()["assumptions"] == "synthetic")
    if stamp > d + "T" + at:
        return {**row, "reasons": ["future_snapshot"]}
    cal = p.market.calendar
    # The dated profile, never the current template, determines the historical session.
    i = template.market.ends.index(minutes(at))
    row.update(basis=p.basis, costs=cost_fields(p.costs), fees_checked_for=p.fees_checked_for,
               calendar={"source": cal.source, "as_of": cal.as_of, "start": cal.start,
                         "through": cal.through, "closed": d in cal.closed,
                         "weekdays": list(cal.weekdays), "end": p.market.end(d)} if cal else None,
               limits=asdict(p.limits), capital_base=p.capital_base)
    issues = snapshot_issues(p, d)
    volume = volume_state(bars[i].v, p.limits.quantity)
    row["signal_volume"] = volume
    if volume != "sufficient":
        issues.append("signal_volume_" + volume)
    if issues:
        return {**row, "reasons": issues}
    try:
        signal = from_stop(bars[i].c, trade["stop"], p.market.tick, p.reward)
    except Problem:
        return {**row, "reasons": ["signal_price"]}
    row["signal_close"] = bars[i].c
    row["signal_check"] = budget(p, signal, d)
    if row["signal_check"]["blocks"]:
        return {**row, "reasons": row["signal_check"]["blocks"]}
    # Only the opening print is known here. Never use volume or the exit of the next bar to select it.
    levels = trade["entry"], trade["stop"], trade["target"]
    row["open_check"] = budget(p, levels, d)
    if row["open_check"]["blocks"]:
        return {**row, "reasons": row["open_check"]["blocks"]}
    row["included"] = True
    price, outcome = trade["exit"], trade["outcome"]
    try:
        cash = line(p.costs, levels[0], price, p.limits.quantity, outcome)
    except Problem:
        return {**row, "unpriced": "exit_tariff"}
    return {**row, "exit": price, "outcome": outcome, "charges": cash["charges"],
            "gross": cash["gross"], "cost": cash["cost"], "net": cash["net"]}


def summarize_cases(rows):
    primary = Counter(r["reasons"][0] for r in rows if not r["included"])
    reasons = Counter(x for r in rows for x in r["reasons"])
    included = [r for r in rows if r["included"]]
    values = [r["net"] for r in included if r["net"] is not None]
    good = sum(x > 0 for x in values)
    return {
        "considered": len(rows), "n": len(included), "excluded": len(rows) - len(included),
        "primary": dict(primary), "reasons": dict(reasons), "priced": len(values),
        "unpriced": len(included) - len(values), "positive_net": good,
        "win_rate": good / len(values) if values else None,
        "mean_net": fsum(values) / len(values) if values else None,
    }


def enrich(history, past, p, source, raw=None):
    snapshots_by_day = snapshots(raw, p)
    by_day = dict(past)
    cases = [evaluate_day(t, by_day[t["date"]], snapshots_by_day.get(t["date"]), p)
             for t in history["signals"]]
    history["assumptions"] = assumptions(p, source)
    history["fundable"] = {
        **summarize_cases(cases), "cases": cases, "price_model_only": True, "basis": "dated_at_signal",
        "synthetic": source == "synthetic" or any(x.get("synthetic") for x in cases),
        "unused_snapshots": sorted(snapshots_by_day.keys() - {t["date"] for t in cases}),
        "entry": "next_open", "signal_check": "close", "base": p.costs.base, "quote": p.costs.quote,
        "quantity": p.limits.quantity, "timezone": p.market.timezone, "until": p.until,
        "price_unit": p.market.price_unit, "adjustment": p.market.adjustment,
    }
    return history
