"""Offline, commission-only entry point for first-time users."""
from __future__ import annotations

import argparse
import re
import sys
from decimal import Decimal, ROUND_CEILING

from common import RELEASE, Problem
from fee_question import EXAMPLE, MESSAGES, QuestionError, read_question, resolve


class SingleValue(argparse.Action):
    """Do not silently replace a path, line number, tariff or valuation date."""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error("Option répétée / Duplicate option")
        setattr(namespace, self.dest, values)


def register(sub):
    for name, lang, label in (("frais", "fr", "Vérifier les frais avant achat, en français et hors ligne"),
                              ("fee-check", "en", "Check fees before a paper purchase in plain English")):
        p = sub.add_parser(name, allow_abbrev=False, help=label, description=label,
                           epilog=f'{name} "{EXAMPLE[lang]}"')
        p.set_defaults(language=lang)
        p.add_argument("question", nargs="?", help="Une question entre guillemets / Quoted question")
        p.add_argument("--tarif", "--tariff", dest="tariff", action=SingleValue, help="Code du barème / Schedule ID")
        p.add_argument("--date", action=SingleValue, help="Date de calcul AAAA-MM-JJ / As of YYYY-MM-DD")
        p.add_argument("--demo", action="store_true", help="Exemple hors ligne / Offline example")
        p.add_argument("--releve", "--statement", dest="statement", action=SingleValue, metavar="CSV",
                       help="Achats anonymisés, CSV local uniquement / Local anonymous purchases CSV only")
        p.add_argument("--ligne", "--row", dest="line", action=SingleValue, metavar="N",
                       help="Ligne du fichier, 2 pour le premier achat / CSV row, 2 for the first purchase")
        p.add_argument("--demo-releve", "--statement-demo", dest="demo_statement", action="store_true",
                       help="Lire un relevé fictif intégré / Parse a built-in mock statement")
        output = p.add_mutually_exclusive_group()
        output.add_argument("--details", action="store_true", help="Calcul et source / Show working and source")
        output.add_argument("--json", action="store_true", help="Résultat structuré / Machine-readable result")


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
            print(exc.message(lang), file=sys.stderr)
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


def quote_outcome(purchase, costs, entry_charges, price):
    """One resale at this price. Zero means no recovery and no resale, never a free sell order."""
    q = purchase.quantity or 1
    value = q * price
    gross = value - purchase.amount
    sell = commission(costs, value, q, False) if price else Decimal(0)
    charges = entry_charges + sell
    return dict(unit_price=float(price) if purchase.quantity else None, value=float(value),
                gross=float(gross), exit_commission=float(sell), costs=float(charges),
                net=float(gross - charges))


def first_covered(start, ends, step, debit, sale_cost, outcome):
    """First non-losing cent tick from start, with inclusive band ends in ticks.

    Higher prices within a band cannot reduce the charges. Skip only ticks that
    fail even at the current charges, then reprice at every new band. A rounded
    tax can reduce net proceeds on the very next tick, so never bisect the net.
    """
    def ceiling(value):
        return int((value / step).to_integral_value(rounding=ROUND_CEILING))

    tick = max(start, ceiling(debit))
    for end in ends:
        while tick <= end:
            price = tick * TICK
            needed = debit + sale_cost(price)
            if tick * step >= needed:
                row = outcome(price)
                previous = outcome(price - TICK) if tick > 1 else None
                if row["net"] < 0 or (previous and previous["net"] >= 0):
                    raise QuestionError("range")
                return tick, row, previous
            tick = min(end + 1, ceiling(needed))
    return None, None, None


def threshold(purchase, costs, entry_charges):
    """Recover the entry debit, recomputing each exit. Never double the entry fee."""
    q = purchase.quantity or 1
    entry = purchase.amount

    def outcome(price):
        return quote_outcome(purchase, costs, entry_charges, price)

    # The common engine searches each band separately. Check its proposed crossing
    # in decimal money as an extra guard against rounding at an exact grid point.
    first = costs.break_even(float(purchase.price), q, float(TICK), entry_debit=float(entry + entry_charges))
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
    later_loss = recovery = None
    step = q * TICK
    ends = [int(Decimal(str(upper)) // step) for upper, _, _ in costs.brackets]
    for end in ends[:-1]:
        tick = end + 1
        if tick * TICK <= price:
            continue
        if tick > ends[-1]:
            break
        jump = outcome(tick * TICK)
        if jump["net"] < 0:
            later_loss = jump
            _, recovery, _ = first_covered(tick + 1, ends, step, entry + entry_charges,
                                           lambda p: commission(costs, q * p, q, False), outcome)
            break
    increase = q * (price - purchase.price)
    return dict(grid="per_share" if purchase.quantity else "position", tick=float(TICK),
                break_even_price=at["unit_price"], break_even_value=at["value"],
                rise_per_share=float(price - purchase.price) if purchase.quantity else None,
                rise_eur=float(increase), rise_pct=float(increase * 100 / entry),
                at_break_even=at, previous_tick=previous, later_loss=later_loss, recovery=recovery)


def calculate(purchase, recorded=None):
    costs, source = resolve(purchase)
    q = purchase.quantity or 1
    sell = commission(costs, purchase.amount, q, False)
    extra = {}
    if recorded is None:
        buy = charges = commission(costs, purchase.amount, q, True)
        scope = "brokerage_only"
    else:
        if purchase.quantity is None or recorded.day > source["as_of"]:
            raise QuestionError("when")
        buy, charges = recorded.brokerage, recorded.total
        scope = "recorded_entry_and_exit_brokerage"
        extra["statement"] = dict(date=recorded.day, line=recorded.line, source="local_csv",
                                  taxes=float(recorded.taxes), other_fees=float(recorded.other),
                                  total_charges=float(charges), exit_taxes_included=False)
    return dict(state="ESTIMATE", tariff=source, scope=scope, currency="EUR",
                quantity=purchase.quantity, unit_price=float(purchase.price) if purchase.quantity else None,
                gross_entry=float(purchase.amount), entry_commission=float(buy),
                exit_commission_unchanged=float(sell), debit=float(purchase.amount + charges),
                unchanged_credit=float(purchase.amount - sell),
                unchanged_net=float(-charges - sell), zero_value_net=float(-purchase.amount - charges),
                **extra, **threshold(purchase, costs, charges))


def check(args):
    envelope = dict(version=RELEASE, paper_only=True, synthetic=args.demo or args.demo_statement)
    try:
        if args.statement is not None or args.demo_statement or args.line is not None:
            from fee_statement import request_statement
            purchase, observed = request_statement(args)
            return {**envelope, **calculate(purchase, recorded=observed)}
        return {**envelope, **calculate(request(args))}
    except QuestionError as error:
        return {**envelope, "state": "INCOMPLETE", "reason": error.reason,
                "message": error.message(args.language),
                **({"missing": list(error.missing)} if error.missing else {})}
    except (Problem, OSError, TypeError, KeyError, ValueError, ArithmeticError, EOFError):
        # A local path, malformed input or exception detail must never become part of the reply.
        return {**envelope, "state": "INCOMPLETE", "reason": "range",
                "message": MESSAGES["range"][args.language == "en"]}
