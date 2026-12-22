"""Paper cash flows at full precision. Only the presentation layer rounds."""

from math import fsum

from economics import raw_excess

CHARGES = ("commission", "tax", "fx", "slippage", "spread")


def line(costs, entry, price, quantity, mode):
    buy = costs.components(entry, quantity, True)
    sell = costs.components(price, quantity, False, limit=mode == "target")
    fees = {k: fsum((buy[k], sell[k])) for k in CHARGES}
    credit, debit = sell["total"], buy["total"]
    net = raw_excess(credit, debit) - raw_excess(debit, credit)
    return {
        "price": price, "mode": mode, "quantity": quantity, "exit_per_base": costs.sale_rate,
        "entry": buy, "exit": sell, "charges": fees, "cost": fsum(fees.values()),
        "gross": costs.gross_profit(entry, price, quantity), "net": net,
    }


def conversion_known(plan, rate, bar_end):
    """Match both rates to their dated declarations. Never infer a replacement rate."""
    from basis import public_source
    from common import minutes, number

    try:
        raw, day = plan["costs"], plan["date"]
        refs = plan["sizing"]["basis"]
        start, end = refs["fx_entry"], refs["fx_exit"]
        x = number(rate["per_base"], minimum=1e-9, maximum=1e9)
        if raw["quote"] == raw["base"]:
            return (raw["per_base"] == x == 1 and rate["assumption"] == "frozen"
                    and rate["source"] == "IDENTITY" and rate["as_of"] == day)

        def dated(stamp, expected):
            source = public_source(stamp.get("source"))
            return (source and (source != "SYNTHETIC" or plan["synthetic"])
                    and stamp.get("as_of") == day and stamp.get("per_base") == expected)

        if not dated(start, raw["per_base"]):
            return False
        if rate["assumption"] == "frozen":
            return bool(dated(end, raw.get("exit_per_base") or raw["per_base"])
                        and all(rate[k] == end[k] for k in ("as_of", "source", "per_base")))
        when, _, at = rate["as_of"].partition("T")
        return (rate["assumption"] == "local" and public_source(rate["source"]) not in (None, "SYNTHETIC")
                and when == day and minutes(plan["at"]) <= minutes(at) <= minutes(bar_end))
    except (ValueError, KeyError, TypeError, ArithmeticError, AttributeError):
        return False


def compare(plan, actual, rate):
    """Attribute the difference once, using target FX for price and exit price for FX."""
    from economics import Costs

    c = Costs.from_dict(plan["costs"], plan["costs"]["quote"])
    entry, target, q = plan["levels"]["entry"], plan["levels"]["target"], plan["funding"]["quantity"]
    expected = line(c, entry, target, q, "target")
    effects = {
        "price": q * (actual["price"] - target) / c.sale_rate,
        "fx_rate": q * actual["price"] * (1 / actual["exit_per_base"] - 1 / c.sale_rate),
        **{k: expected["charges"][k] - actual["charges"][k] for k in CHARGES},
        "fill": 0.0,  # Only full model fills reach this function.
    }
    delta = actual["net"] - expected["net"]
    return {
        "target": expected, "actual": actual, "net_delta": delta, "effects": effects, "rate": rate,
        "residual": delta - fsum(effects.values()),
        "formula": "Net = crédit − débit. Écart à la cible = effet prix + effet du cours de change "
                   "+ coûts prévus − coûts de sortie simulée. Remplissage intégral supposé.",
    }


def settlement(plan, observation, hypothesis, fx=None):
    """An unrealized touch is not a cash flow. A model overrun is not a deviation from the rule."""
    from dataclasses import replace
    from basis import public_source
    from common import Problem, iso, minutes, number
    from economics import Costs, excess

    mode, level = observation["status"], plan["levels"]
    result = {**observation, "settled": False, "net": None, "reconciliation": None, "net_positive": None,
              "hypothesis_confirmed": None, "risk_overrun": None, "rule_status": "unknown", "target_exit": None}
    if not observation.get("assumed_fill") or not observation.get("priced") or mode not in ("target", "stop", "time"):
        if fx:
            raise Problem("Aucun change réalisable sans sortie simulée complète")
        return result
    c = Costs.from_dict(plan["costs"], plan["costs"]["quote"])
    stamp = plan["sizing"]["basis"]["fx_exit"]
    rate = {"source": stamp.get("source"), "as_of": stamp.get("as_of"), "per_base": c.sale_rate,
            "assumption": "frozen"}
    if fx:
        x, source, at = fx
        if not (x and source and at) or c.base == c.quote or public_source(source) == "SYNTHETIC":
            raise Problem("Date, source et taux de sortie requis pour un change distinct")
        day, _, instant = at.partition("T")
        if iso(day) != plan["date"] or not minutes(plan["at"]) <= minutes(instant) <= minutes(observation["bar_end"]):
            raise Problem("Change hors de la période d’observation")
        c = replace(c, exit_per_base=number(x, "exit_per_base", minimum=1e-9, maximum=1e9))
        rate = {"source": source, "as_of": at, "per_base": c.sale_rate, "assumption": "local"}
    quantity, price = plan["funding"]["quantity"], observation["price"]
    actual = line(c, level["entry"], price, quantity, mode)
    net = actual["net"]
    correct = mode == "target" if hypothesis == "target_before_stop" else price > level["entry"]
    if observation["cause"] == "both_stop_first" or hypothesis == "not_recorded":
        correct = None
    valid = ((mode == "target" and price == level["target"])
             or (mode == "stop" and (price == level["stop"] or (observation["cause"] == "gap" and price < level["stop"])))
             or (mode == "time" and observation["bar_end"] == plan["until"]))
    return {**result, "settled": True, "net": net, "net_positive": net > 0, "target_exit": mode == "target",
            "hypothesis_confirmed": correct, "rule_status": "respected" if valid else "violated",
            "risk_overrun": excess(-net, plan["funding"]["risk_budget"], actual["entry"]["total"]),
            "reconciliation": compare(plan, actual, rate)}
