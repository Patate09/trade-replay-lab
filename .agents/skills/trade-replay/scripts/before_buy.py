"""Offline, commission-only entry point for first-time users."""
from __future__ import annotations

import re
import sys
from decimal import Decimal

from common import RELEASE, Problem
from fee_question import EXAMPLE, MESSAGES, QuestionError, read_question, resolve


def register(sub):
    for name, lang, label in (("frais", "fr", "Vérifier les frais avant achat, en français et hors ligne"),
                              ("fee-check", "en", "Check fees before a paper purchase in plain English")):
        p = sub.add_parser(name, allow_abbrev=False, help=label, description=label,
                           epilog=f'{name} "{EXAMPLE[lang]}"')
        p.set_defaults(language=lang)
        p.add_argument("question", nargs="?", help="Une question entre guillemets / Quoted question")
        p.add_argument("--tarif", "--tariff", dest="tariff", help="Code du barème / Schedule ID")
        p.add_argument("--date", help="Date de calcul AAAA-MM-JJ / As of YYYY-MM-DD")
        p.add_argument("--demo", action="store_true", help="Exemple hors ligne / Offline example")
        p.add_argument("--json", action="store_true", help="Résultat structuré / Machine-readable result")


def request(args):
    lang = args.language
    if args.demo:
        if args.question is not None or args.tariff is not None or args.date is not None:
            raise QuestionError("conflict")
        return read_question(EXAMPLE[lang])
    question = args.question
    interactive = question is None and not args.json and sys.stdin is not None and sys.stdin.isatty()
    if interactive:
        print(MESSAGES["question"][lang == "en"], file=sys.stderr)
        question = input()
    asked = set()
    while True:
        try:
            return read_question(question or "", args.tariff, args.date)
        except QuestionError as exc:
            reason = exc.reason
            if (not interactive or reason not in ("price", "quantity", "tariff") or reason in asked
                    or (reason == "tariff" and args.tariff is not None)):
                raise
            asked.add(reason)
            print(MESSAGES[reason][lang == "en"], file=sys.stderr)
            reply = input().strip()
            if not reply:
                raise
            if reason == "price":
                if re.fullmatch(r"[0-9]+(?:[.,][0-9]+)?", reply):
                    reply += " EUR"
                question += " à " + reply + " par action"
            elif reason == "quantity":
                question = reply + " actions à " + question
            else:
                question += " " + reply


TICK = Decimal("0.01")


def commission(costs, total, quantity, buy):
    # Price grids are whole cents. The supported schedules have whole basis points
    # and cent floors, so the exact fee has at most six fractional EUR digits.
    raw = Decimal(str(costs.brokerage(float(total), quantity, buy)))
    fee = raw.quantize(Decimal("0.000001"))
    if abs(raw - fee) > Decimal("0.00000001"):
        raise QuestionError("range")
    return fee


def threshold(purchase, costs, entry_charges):
    """Recover the entry debit, recomputing each exit. Never double the entry fee."""
    q = purchase.quantity or 1
    entry = purchase.amount

    def outcome(price):
        value = q * price
        gross = value - entry
        sell = commission(costs, value, q, False)
        charges = entry_charges + sell
        return dict(unit_price=float(price) if purchase.quantity else None, value=float(value),
                    gross=float(gross), exit_commission=float(sell), costs=float(charges),
                    net=float(gross - charges))

    # The common engine searches each band separately. Check its proposed crossing
    # in decimal money as an extra guard against rounding at an exact grid point.
    first = costs.break_even(float(purchase.price), q, float(TICK))
    price = Decimal(str(first)).quantize(TICK)
    if outcome(price)["net"] < 0:
        price += TICK
    elif price > TICK and outcome(price - TICK)["net"] >= 0:
        price -= TICK
    at = outcome(price)
    previous = outcome(price - TICK) if price > TICK else None
    if at["net"] < 0 or (previous and previous["net"] >= 0):
        raise QuestionError("range")
    # At a higher bracket a previously recovered fee may become a loss again.
    later_loss = None
    for upper, _, _ in costs.brackets[:-1]:
        next_tick = (Decimal(str(upper)) // (q * TICK) + 1) * TICK
        if next_tick <= price:
            continue
        if q * next_tick > Decimal(str(costs.brackets[-1][0])):
            break
        jump = outcome(next_tick)
        if jump["net"] < 0:
            later_loss = jump
            break
    increase = q * (price - purchase.price)
    return dict(grid="per_share" if purchase.quantity else "position", tick=float(TICK),
                break_even_price=at["unit_price"], break_even_value=at["value"],
                rise_per_share=float(price - purchase.price) if purchase.quantity else None,
                rise_eur=float(increase), rise_pct=float(increase * 100 / entry),
                at_break_even=at, previous_tick=previous, later_loss=later_loss)


def calculate(purchase):
    costs, source = resolve(purchase)
    q = purchase.quantity or 1
    buy = commission(costs, purchase.amount, q, True)
    sell = commission(costs, purchase.amount, q, False)
    return dict(state="ESTIMATE", tariff=source, scope="brokerage_only", currency="EUR",
                quantity=purchase.quantity, unit_price=float(purchase.price) if purchase.quantity else None,
                gross_entry=float(purchase.amount), entry_commission=float(buy),
                exit_commission_unchanged=float(sell), debit=float(purchase.amount + buy),
                unchanged_net=float(-buy - sell), zero_value_net=float(-purchase.amount - buy), **threshold(purchase, costs, buy))


def check(args):
    envelope = dict(version=RELEASE, paper_only=True, synthetic=args.demo)
    try:
        return {**envelope, **calculate(request(args))}
    except QuestionError as error:
        return {**envelope, "state": "INCOMPLETE", "reason": error.reason,
                "message": MESSAGES[error.reason][args.language == "en"]}
    except (Problem, OSError, TypeError, KeyError, ValueError, ArithmeticError, EOFError):
        # A local path, malformed input or exception detail must never become part of the reply.
        return {**envelope, "state": "INCOMPLETE", "reason": "range",
                "message": MESSAGES["range"][args.language == "en"]}


def answer(result, lang):
    if result["state"] != "ESTIMATE":
        return result["message"]
    source = result["tariff"]
    amount = -result["unchanged_net"]
    if lang == "fr":
        line = f"Courtage seul à prix inchangé · {amount:.2f} € aller-retour".replace(".", ",")
    else:
        line = f"Brokerage only at unchanged price · €{amount:.2f} round trip"
    return f"{line} · {source['id']} · {source['dated']}"
