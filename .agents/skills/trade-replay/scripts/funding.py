"""One cash and risk envelope per paper day. No margin, offsets or recycling gains."""

from math import fsum

from common import RELEASE, Problem, number
from economics import Costs, Limits, cash_limit, excess, risk_matrix, validate_levels


def percentage(loss, capital):
    return 100 * loss / capital if capital and loss is not None else None


def required_funds(matrix):
    """Reserve entry and any concurrent sale debit within the same shock, once."""
    if any(x is None for x in matrix.values()):
        return None, None
    return tuple(max(x[k] for x in matrix.values()) for k in ("cash_required", "guard_loss"))


def active_funding(plan):
    """Raise legacy open holds if needed, without changing frozen journal events."""
    old = plan["funding"]
    if plan["version"] == RELEASE:
        return old
    try:
        frozen = plan["costs"]
        costs = Costs.from_dict(frozen, frozen["quote"])
        tick = number(plan["model"]["tick"], "tick", minimum=1e-8, maximum=1e5)
        prices = validate_levels(tuple(plan["levels"][k] for k in ("entry", "stop", "target")), tick)
        cash, loss = required_funds(risk_matrix(prices, costs, old["quantity"], tick))
    except (KeyError, Problem):
        cash = loss = None
    if None in (cash, loss, old["held_cash"], old["held_loss"]):
        return {**old, "held_cash": None, "held_loss": None, "risk_pct": None}
    loss = max(loss, old["held_loss"])
    return {**old, "held_cash": max(cash, old["held_cash"]), "held_loss": loss,
            "risk_pct": percentage(loss, old["capital_base"])}


def funding(profile, levels, day, matrix=None):
    """Hold the greatest cash need and loss over the supported shocks, before rounding."""
    caps, costs = profile.limits, profile.costs
    if matrix is None:
        matrix = risk_matrix(levels, costs, caps.quantity, profile.market.tick)
    cash, loss = required_funds(matrix)
    dated = (profile.basis or {}).get("limits", {}).get("as_of") == day
    capital = profile.capital_base if dated else None
    return {
        "entry_convention": "cut_close", "quantity": caps.quantity, "max_fill_quantity": caps.max_fill_quantity,
        "cash_after_reserve": cash_limit(caps.cash, caps.reserve), "max_investment": caps.max_investment,
        "risk_budget": caps.risk, "daily_remaining": caps.daily_remaining, "committed_risk": caps.committed_risk,
        "capital_base": capital, "capital_ceiling": profile.capital_base,
        "held_cash": cash, "held_loss": loss, "risk_pct": percentage(loss, capital),
    }


SHARED = ("cash_after_reserve", "daily_remaining", "committed_risk", "capital_base", "capital_ceiling")


def daily_risk(daily, committed, realized_loss, held_loss, scale=0):
    """Keep actual losses, external commitments and still-open risk distinct."""
    limit = max(0, daily - committed)
    remaining = max(0, fsum((daily, -committed, -realized_loss)))
    result = {
        "daily_remaining": daily, "committed_risk": committed, "daily_limit": limit,
        "realized_loss": realized_loss, "held_loss": held_loss,
        "committed_overshoot": excess(committed, daily),
        "realized_overshoot": excess(realized_loss, limit, daily if limit else 0),
        "reserved_overshoot": None, "daily_overshoot": None, "available_loss": None,
    }
    if held_loss is not None:
        # Compare the total to the original limit before clamping unspent funds.
        total = fsum((committed, realized_loss, held_loss, -daily))
        reserved = excess(held_loss, remaining, max(scale, daily) if remaining else scale)
        used = max(scale, daily) if remaining else daily
        result.update(reserved_overshoot=reserved, daily_overshoot=excess(total, 0, used),
                      available_loss=max(0, remaining - held_loss))
    return result


def locked_on(entry, day):
    """The original day books its own exit. Intermediate days retain the outstanding reservation."""
    start = entry["plan"]["date"]
    if entry["status"] == "unresolved":
        return start <= day
    return "resolution" in entry and start < day < entry["resolution"]["recognized_on"]


def retained_funding(entry):
    """Preserve at least the lock recorded at administrative closure, even after an upgrade."""
    hold = active_funding(entry["plan"])
    previous = entry.get("administrative")
    if not previous:
        return hold
    values = {}
    for key in ("held_cash", "held_loss"):
        pair = (previous[key], hold[key])
        values[key] = None if None in pair else max(pair)
    return {**hold, **values, "risk_pct": percentage(values["held_loss"], hold["capital_base"])}


def cash_usage(cash, realized_loss, debit, prior_loss=0):
    """Subtract realized and late losses once, before flooring the spendable balance."""
    spent = fsum((realized_loss, prior_loss, -cash))
    total = None if debit is None else fsum((realized_loss, prior_loss, debit, -cash))
    return {
        "cash_limit": cash, "prior_loss": prior_loss, "held_cash": debit,
        "realized_cash_shortfall": excess(spent, 0, cash),
        "cash_shortfall": None if total is None else excess(total, 0, cash),
        "available_cash": None if total is None else max(0, -total),
    }


def envelope(wallet, holds, realized_loss=0, *, locked=(), prior_loss=0):
    """External risk is separate from holds in this journal. Never add wins to the day's limits."""
    if any(any(h[k] != wallet[k] for k in SHARED) for h in holds):
        raise Problem("Enveloppes communes différentes. Vérifier capital, disponible et budget de séance.")
    shared = {k: wallet[k] for k in SHARED}
    capital = shared["capital_base"]
    cash = cash_limit(shared["cash_after_reserve"], capital=shared["capital_ceiling"])
    daily, committed = shared["daily_remaining"], shared["committed_risk"]
    # Past envelopes may differ. Only their outstanding amounts are carried into today's limits.
    lock_priced = all(h["held_cash"] is not None and h["held_loss"] is not None for h in locked)
    holds = [*holds, *locked]
    priced = all(h["held_cash"] is not None and h["held_loss"] is not None for h in holds)
    debit = fsum(h["held_cash"] for h in holds) if priced else None
    risk = fsum(h["held_loss"] for h in holds) if priced else None
    liquidity = cash_usage(cash, realized_loss, debit, prior_loss)
    usage = daily_risk(daily, committed, realized_loss, risk, debit)
    blocks = [] if priced else ["stress_unpriced"]
    if liquidity["cash_shortfall"] or liquidity["realized_cash_shortfall"]:
        blocks.append("basket_cash")
    if usage["daily_overshoot"] or usage["realized_overshoot"] or usage["committed_overshoot"]:
        blocks.append("basket_daily_budget")
    return {
        **shared, **usage, **liquidity, "priced": priced, "count": len(holds),
        "risk_pct": percentage(risk, capital), "locked_count": len(locked),
        "locked_cash": fsum(h["held_cash"] for h in locked) if lock_priced else None,
        "locked_loss": fsum(h["held_loss"] for h in locked) if lock_priced else None,
        "blocks": blocks,
    }


def verify_funding(doc, costs):
    """An ID is an integrity hint, never a substitute for rechecking the debit and loss."""
    hold, plan = doc["funding"], doc["sizing"]
    tick = number(doc["model"]["tick"], "tick", minimum=1e-8, maximum=1e5)
    prices = validate_levels(tuple(doc["levels"][k] for k in ("entry", "stop", "target")), tick)
    if hold["entry_convention"] != "cut_close" or hold["quantity"] != plan["quantity"]:
        raise Problem("Entrée ou quantité incompatible avec la réservation")
    capital = hold["capital_base"]
    cash = hold["cash_after_reserve"]
    dated = plan["basis"]["limits"].get("as_of") == doc["date"]
    if capital != (hold["capital_ceiling"] if dated else None):
        raise Problem("Capital fictif non confirmé")
    if hold["capital_ceiling"] is not None:
        ceiling = number(hold["capital_ceiling"], "capital_base", minimum=0, maximum=1e11)
        cash = cash_limit(number(cash, "cash_after_reserve", minimum=0, maximum=1e11), capital=ceiling)
    limits = Limits.from_dict({
        "cash": cash, "reserve": 0, "max_investment": hold["max_investment"],
        "quantity": hold["quantity"], "max_fill_quantity": hold["max_fill_quantity"],
        "daily_remaining": hold["daily_remaining"], "risk": hold["risk_budget"],
        "committed_risk": hold["committed_risk"],
    })
    matrix = risk_matrix(prices, costs, limits.quantity, tick)
    debit, loss = required_funds(matrix)
    if (hold["held_cash"] != debit or hold["held_loss"] != loss or hold["risk_pct"] != percentage(loss, capital)
            or plan["risk_budget"] != limits.risk or plan["daily_available"] != round(limits.daily_available, 6)):
        raise Problem("Réservation incohérente. Refaire le calcul.")
    recomputed = limits.check(prices, costs, tick)
    if any(plan.get(k) != v for k, v in recomputed.items()):
        raise Problem("Budget ou calcul incompatible avec la version enregistrée")
