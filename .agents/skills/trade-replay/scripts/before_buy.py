"""Offline, commission-only entry point for first-time users."""
from __future__ import annotations

import re
import sys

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


def calculate(purchase):
    costs, source = resolve(purchase)
    q = purchase.quantity or 1
    entry = float(purchase.price)
    buy = costs.components(entry, q, True)["commission"]
    sell = costs.components(entry, q, False, limit=True)["commission"]
    return dict(state="ESTIMATE", tariff=source, scope="brokerage_only", currency="EUR",
                quantity=purchase.quantity, unit_price=entry if purchase.quantity else None,
                gross_entry=float(purchase.amount), entry_commission=buy, exit_commission_unchanged=sell,
                debit=float(purchase.amount)+buy, unchanged_net=-(buy+sell))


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
