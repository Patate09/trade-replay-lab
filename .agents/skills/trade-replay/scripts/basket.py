"""One offline stress across concurrent paper plans. No netting or inferred diversification."""

from math import fsum

from common import Problem
from economics import cash_limit, displayed_amounts, excess, risk_matrix
from engine import parse_case
from funding import daily_risk, envelope, funding


def aggregate(matrix, limits, capital=None):
    cash = cash_limit(limits.cash, limits.reserve, capital)
    if any(line is None for line in matrix):
        return {"priced": False, "entry_cost": None, "guard_loss": None, "cash_required": None,
                "cash_limit": cash, "cash_shortfall": None, "daily_overshoot": None,
                "exit_debit": None, "blocks": ["stress_unpriced"]}
    values = {k: fsum(line[k] for line in matrix)
              for k in ("entry_cost", "exit_debit", "cash_required", "stop_loss", "gap_5_loss",
                        "gap_guard_loss", "guard_loss")}
    def daily_overrun(loss):
        return daily_risk(limits.daily_remaining, limits.committed_risk, 0,
                          loss, values["cash_required"])["daily_overshoot"]

    funds = excess(values["cash_required"], cash, cash)
    day_loss = daily_overrun(values["guard_loss"])
    blocks = []
    if funds:
        blocks.append("basket_cash")
    if day_loss:
        blocks.append("basket_daily_budget")
    return {
        "priced": True, **displayed_amounts(values),
        "cash_limit": cash, "cash_shortfall": funds, "daily_overshoot": day_loss,
        "daily_stop_overshoot": daily_overrun(values["stop_loss"]), "blocks": blocks,
    }


def assess_basket(plans):
    if len(plans) < 2:
        raise Problem("Au moins deux plans simultanés sont requis")
    rows, seen, matrices, holds = [], set(), [], []
    shared = None
    for raw in plans:
        p, symbol, day, at, levels = parse_case(raw, arithmetic=True)
        if symbol in seen or levels is None:
            raise Problem("Chaque scénario doit avoir un symbole unique et trois prix explicites")
        seen.add(symbol)
        c, limits = p.costs, p.limits
        provenance = p.origins(raw.get("synthetic"))
        key = (day, at, p.until, p.market.timezone, c.base, limits.cash, limits.reserve,
               limits.daily_remaining, limits.committed_risk, p.capital_base, provenance)
        if shared is None:
            shared = key
        elif key != shared:
            raise Problem("Horaires, devise du compte, budgets communs et nature des données doivent coïncider")
        plan = p.assess(levels, day, at)
        rows.append({"symbol": symbol, "quote": c.quote, "provenance": provenance,
                     "synthetic": "synthetic" in provenance.values(), **plan})
        matrices.append(risk_matrix(levels, c, limits.quantity, p.market.tick))
        holds.append(funding(p, levels, day, matrices[-1]))
        rows[-1]["funding"] = holds[-1]

    daily = limits.daily_available
    base = aggregate([m["base"] for m in matrices], limits, p.capital_base)
    basic = base.pop("blocks")
    if any(row["base_blocks"] for row in rows):
        basic.insert(0, "individual_block")
    outside = [row for row in rows if row["session"]["reason"]]
    basic.extend(dict.fromkeys(row["session"]["reason"] for row in outside))
    notices = [f"{row['symbol']} · {row['session']['notice']}" for row in rows
               if row["session"]["status"] != "within_hours"]
    combined = list(basic)
    if any(row["blocks"] != row["base_blocks"] for row in rows):
        combined.append("individual_stress")
    # Apply one common shock to all lines. Domestic positions keep their own unchanged conversion.
    scenarios = {}
    for key in dict.fromkeys(k for m in matrices for k in m if k != "base"):
        fallback = "base" if key == "fx" else key.removesuffix("_fx")
        scenario = aggregate([m.get(key, m[fallback]) for m in matrices], limits, p.capital_base)
        scenarios[key] = scenario
        if scenario["blocks"]:
            reason = "basket_stress_budget" if scenario["priced"] else "stress_unpriced"
            if reason not in combined:
                combined.append(reason)
    reservation = envelope(holds[0], holds)
    for view in (*scenarios.values(), reservation):
        combined.extend(k for k in view["blocks"] if k not in combined)
    return {
        "reservation": reservation,
        "paper_only": True, "synthetic": "synthetic" in provenance.values(), "provenance": provenance,
        "state": "BLOCK" if combined else "REVIEW", "blocks": combined, "base_blocks": basic,
        "basis_status": ("documented" if all(r["basis"]["status"] == "documented" for r in rows)
                         else "conditional"),
        "date": day, "at": at, "until": p.until, "timezone": p.market.timezone, "base": c.base,
        "daily_available": round(daily, 6), **base, "budget_stress": scenarios, "cases": rows,
        "notice": " ".join([*notices, "Somme des pires pertes de chaque ligne pour chaque choc commun, avant arrondi. "
                           "Le risque déjà engagé est déduit une seule fois. Une perte supérieure reste possible."]),
    }
