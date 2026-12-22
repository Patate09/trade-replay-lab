"""Stateless paper scenarios for agents. The only inputs are anonymous fields, never an order or a file."""
from __future__ import annotations

import json
import re
import sys
from dataclasses import replace
from decimal import Decimal, ROUND_FLOOR

from before_buy import TICK, SingleValue, calculate, commission, first_covered, quote_outcome, threshold
from common import RELEASE, Problem
from fee_question import Purchase, QuestionError, checked_day, number, resolve
from passive_days import compare as compare_days


KEYS = frozenset("""
quantity unit_price gross_entry tariff account quote target stop gap exit move_pct budget
loss_limit compare_tariff parts start end savings
""".split())
DEMO = dict(quantity=10, unit_price="50", account="EUR", quote="EUR", tariff="SAXO-BE-BRU-BRONZE")
EXERCISES = {
    "challenge": {**DEMO, "quantity": 2, "move_pct": "1"},
    "risk": {**DEMO, "target": "51", "stop": "49", "gap": "47", "budget": "501", "loss_limit": "20"},
    "compare": {**DEMO, "compare_tariff": "BOLERO-BRU", "parts": 10, "move_pct": "1"},
    "step": {**DEMO, "quantity": 1, "unit_price": "990", "tariff": "BOLERO-DE", "exit": "1000.01"},
    "rebound": {**DEMO, "move_pct": "-20"},
}
ALIASES = {"defi": "challenge", "risque": "risk", "comparer": "compare", "palier": "step", "rebond": "rebound"}
LIMIT = Decimal("1000000000")
MAX_BYTES = 8192


def register(sub):
    for name, lang, label in (("bilan", "fr", "Mesurer les coûts, le risque de gap et les écarts entre hypothèses"),
                              ("brief", "en", "Check fees, hypothetical exits, risk limits and alternatives")):
        p = sub.add_parser(name, allow_abbrev=False, help=label, description=label)
        p.set_defaults(language=lang)
        mode = p.add_mutually_exclusive_group(required=True)
        mode.add_argument("--demo", action=SingleValue, choices=(*EXERCISES, *ALIASES), help="Exercice fictif / Fictional case")
        mode.add_argument("--stdin", action="store_true", help="Un objet JSON anonyme / One anonymous JSON object")
        mode.add_argument("--question", action=SingleValue, help="Achat et variation fictifs / Paper purchase and move")
        p.add_argument("--json", action="store_true", help="Réponse JSON / JSON response")


def read_input(stream):
    def pairs(items):
        data = dict(items)
        if len(data) != len(items):
            raise QuestionError("conflict")
        return data

    def reject(_):
        raise QuestionError("input")

    if stream is None or stream.isatty():
        raise QuestionError("brief_input")
    raw = stream.buffer.read(MAX_BYTES + 1)
    if not raw or len(raw) > MAX_BYTES:
        raise QuestionError("brief_input")

    def amount(token):
        if "e" in token.lower():
            raise QuestionError("input")
        return Decimal(token)

    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=pairs, parse_float=amount, parse_constant=reject)


def decimal(value):
    return Decimal(str(value))


def numeric(value, *, whole=False, zero=False):
    if type(value) not in (str, int, float, Decimal):
        raise QuestionError("input")
    text = str(value)
    if zero and re.fullmatch(r"0(?:[.,]0{1,2})?", text):
        return Decimal(0)
    return number(text, quantity=whole)


def tariff_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9]+(?:-[a-zA-Z0-9]+)+", value) or len(value) > 48:
        raise QuestionError("unknown")
    return value.upper()


def parse_purchase(data):
    if not isinstance(data, dict) or set(data) - KEYS:
        raise QuestionError("brief_input")
    if data.get("account") != "EUR" or data.get("quote") != "EUR":
        raise QuestionError("currency")
    if "tariff" not in data:
        raise QuestionError("tariff")
    if "gross_entry" in data:
        if set(data).intersection(("quantity", "unit_price")):
            raise QuestionError("conflict")
        if set(data).intersection(("exit", "target", "stop", "gap", "parts")):
            raise QuestionError("units_required")
        q, price = None, numeric(data["gross_entry"])
    else:
        if "quantity" not in data or "unit_price" not in data:
            raise QuestionError("units_required")
        q, price = numeric(data["quantity"], whole=True), numeric(data["unit_price"])
    start = checked_day(data["start"]) if "start" in data else None
    if ("end" in data or "savings" in data) and (not start or "end" not in data):
        raise QuestionError("horizon")
    if "end" in data and checked_day(data["end"]) <= start:
        raise QuestionError("horizon")
    return Purchase(q, price, tariff_id(data["tariff"]), start)


def scenario_prices(data, entry):
    """Use a separate quoted tick for every exit. Never use a target as a fill or a prediction."""
    prices, details = {}, {}
    for key in ("target", "stop", "gap", "exit"):
        if key in data:
            prices[key] = numeric(data[key], zero=key == "exit")
    if ("target" in prices and prices["target"] <= entry.price
            or "stop" in prices and prices["stop"] >= entry.price
            or "gap" in prices and ("stop" not in prices or prices["gap"] >= prices["stop"])):
        raise QuestionError("levels")
    if "stop" in prices and "gap" not in prices:
        raw = prices["stop"] * Decimal("0.95")
        details["gap"] = dict(assumed=True, below_stop_pct=5, before_tick=float(raw))
        if raw < TICK:
            details["gap"]["unavailable"] = "below_tick"
        else:
            prices["gap"] = raw.quantize(TICK, rounding=ROUND_FLOOR)
    elif "gap" in prices:
        details["gap"] = dict(assumed=False)
    if "move_pct" in data:
        value = str(data["move_pct"]).replace(",", ".")
        if not re.fullmatch(r"[+-]?[0-9]{1,6}(?:\.[0-9]{1,4})?", value) or Decimal(value) < -100:
            raise QuestionError("move")
        pct = Decimal(value)
        raw = entry.price * (1 + pct / 100)
        price = raw.quantize(TICK, rounding=ROUND_FLOOR)
        if 0 < raw < TICK:
            raise QuestionError("move")
        prices["move"] = price
        details["move"] = dict(requested_pct=float(pct), before_tick=float(raw),
                               rounded_down=raw != price, effective_pct=float((price / entry.price - 1) * 100))
    if any((entry.quantity or 1) * p > LIMIT for p in prices.values()):
        raise QuestionError("range")
    return prices, details


def two_outcomes(exits):
    if not {"target", "stop"} <= exits.keys():
        return None
    gain, loss = decimal(exits["target"]["net"]), -decimal(exits["stop"]["net"])
    if loss <= 0:
        raise QuestionError("levels")
    status = "conditional" if gain > 0 else "flat_target" if gain == 0 else "impossible"
    return dict(status=status, rate=float(loss / (gain + loss)) if gain > 0 else None,
                gain=float(gain), loss=float(loss), assumes_only=["target", "stop"])


def limits(data, debit, exits):
    result = {}
    if "budget" in data:
        cash = numeric(data["budget"], zero=True)
        extra = {key: max(Decimal(0), decimal(row["exit_commission"]) - decimal(row["value"]))
                 for key, row in exits.items()}
        required = debit + max(extra.values(), default=Decimal(0))
        result["cash"] = dict(budget=float(cash), entry_shortfall=float(max(0, debit - cash)),
                              required_for_shown_exits=float(required), shortfall=float(max(0, required - cash)))
    if "loss_limit" in data:
        ceiling = numeric(data["loss_limit"], zero=True)
        excess = {key: float(-decimal(row["net"]) - ceiling) for key, row in exits.items()
                  if -decimal(row["net"]) > ceiling}
        result["loss"] = dict(limit=float(ceiling), exceeded_by=excess, covers_unmodeled_risk=False)
    return result


def _rebound(entry, costs, buy, price, net):
    """Reprice one alternative resale of the original position, starting at an explicit exit."""
    result = dict(state="zero" if not price else "unavailable", from_price=float(price),
                  to_price=None, rise_eur=None, rise_pct=None, at_price=None, prior_net=None)
    if not price:
        return result
    if net >= 0:
        return dict(result, state="covered", to_price=float(price), rise_eur=0, rise_pct=0, at_price=net)

    quantity = entry.quantity or 1
    step = quantity * TICK
    last = int(LIMIT // step)
    ends = [min(last, int(decimal(upper) // step)) for upper, _, _ in costs.brackets] or [last]
    # The first threshold from entry may be below today's losing price after a fee jump.
    tick, covered, prior = first_covered(
        int(price // TICK) + 1, ends, step, entry.amount + buy,
        lambda p: commission(costs, quantity * p, quantity, False),
        lambda p: quote_outcome(entry, costs, buy, p),
    )
    if covered is None:
        return result
    level = tick * TICK
    rise = quantity * (level - price)
    return dict(result, state="below", to_price=float(level), rise_eur=float(rise),
                rise_pct=float(rise * 100 / (quantity * price)), at_price=covered["net"], prior_net=prior["net"])


def _summarize(entry, data, prices, *, parts=1, with_rebound=False):
    """Same quantity and entry price, one resale. Separate cash envelopes for alternatives."""
    try:
        costs, source = resolve(entry)
    except QuestionError:
        raise
    except Problem:
        raise QuestionError("unknown") from None
    if "end" in data:
        # A later sale must also be covered. A future valid-until not documented is never guaranteed.
        _, sale_source = resolve(replace(entry, day=data["end"]))
        source = {**source, "sale_as_of": data["end"],
                  "issues": sorted(set(source["issues"] + sale_source["issues"]))}
    if parts == 1:
        base = calculate(entry)
        buy = decimal(base["entry_commission"])
    else:
        size = entry.quantity // parts
        per_order = commission(costs, size * entry.price, size, True)
        buy = per_order * parts
        flat = quote_outcome(entry, costs, buy, entry.price)
        base = dict(parts=parts, shares_per_order=size, commission_per_order=float(per_order),
                    quantity=entry.quantity, unit_price=float(entry.price), gross_entry=float(entry.amount),
                    entry_commission=float(buy), debit=float(entry.amount + buy),
                    exit_commission_unchanged=flat["exit_commission"], unchanged_net=flat["net"],
                    zero_value_net=float(-entry.amount - buy), **threshold(entry, costs, buy))
    base["tariff"] = source
    exits = {"flat": quote_outcome(entry, costs, buy, entry.price)}
    exits.update({key: quote_outcome(entry, costs, buy, price) for key, price in prices.items()})
    debit = entry.amount + buy
    passive = {"capital": float(debit), "currency": "EUR", "cash_net": 0, "savings": None,
               "unavailable": "missing_horizon"}
    if "end" in data:
        try:
            passive = compare_days(debit, data["start"], data["end"], data.get("savings"))
        except Problem:
            raise QuestionError("horizon") from None
        if passive["savings"] is not None:
            passive["provenance"] = "user_declared_not_live_verified"
            interest = decimal(passive["savings"]["net"])
            passive["exit_minus_savings"] = {key: float(decimal(x["net"]) - interest) for key, x in exits.items()}
    facts = dict(exits=exits, two_outcomes=two_outcomes(exits), limits=limits(data, debit, exits), passive=passive)
    # A quoted exit takes precedence over a distinct percentage exercise. Keep both exits intact.
    key = "exit" if "exit" in prices else "move"
    if with_rebound and key in prices:
        facts["rebound"] = _rebound(entry, costs, buy, prices[key], exits[key]["net"])
    return base, facts


def calculate_brief(data):
    entry = parse_purchase(data)
    prices, assumptions = scenario_prices(data, entry)
    base, facts = _summarize(entry, data, prices, with_rebound=True)
    result = dict(state="ESTIMATE", version=RELEASE, paper_only=True, synthetic=False,
                  scope="online_equity_brokerage_only", currency="EUR", base=base, assumptions=assumptions, **facts)
    if "parts" in data:
        count = numeric(data["parts"], whole=True)
        if count < 2 or entry.quantity % count:
            raise QuestionError("parts")
        split, other = _summarize(entry, data, prices, parts=count)
        result["split"] = {**split, **other, "extra_entry_cost": float(
            decimal(split["entry_commission"]) - decimal(base["entry_commission"]))}
    if "compare_tariff" in data:
        second = replace(entry, tariff=tariff_id(data["compare_tariff"]))
        if second.tariff == entry.tariff:
            raise QuestionError("alternative")
        comparison, other = _summarize(second, data, prices)
        if comparison["tariff"]["market"] != base["tariff"]["market"]:
            raise QuestionError("alternative")
        result["alternative"] = {**comparison, **other, "flat_net_difference": float(
            decimal(comparison["unchanged_net"]) - decimal(base["unchanged_net"]))}
    return result


def command(args):
    from brief_view import message
    demo = args.demo
    try:
        if demo:
            data = EXERCISES[ALIASES.get(demo, demo)]
        elif getattr(args, "question", None) is not None:
            from fee_question import read_move_question

            data = read_move_question(args.question)
        else:
            data = read_input(sys.stdin)
        return {**calculate_brief(data), "synthetic": bool(demo)}
    except QuestionError as exc:
        if exc.missing:
            return dict(state="INCOMPLETE", paper_only=True, version=RELEASE, synthetic=bool(demo),
                        reason=exc.reason, missing=list(exc.missing), message=exc.message(args.language))
        reason = exc.reason
    except Problem:
        reason = "range"
    except (OSError, ValueError, UnicodeError, IndexError, KeyError, TypeError, RecursionError,
            ArithmeticError, AttributeError):
        reason = "brief_input"
    return dict(state="INCOMPLETE", paper_only=True, version=RELEASE, synthetic=bool(demo),
                reason=reason, message=message(reason, args.language))
