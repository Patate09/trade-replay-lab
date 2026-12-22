"""Sequential, hypothetical EUR trades. No journal, balance or order interface."""
from __future__ import annotations

import sys
from decimal import Decimal

from common import RELEASE, Problem
from fee_question import MESSAGES, QuestionError
from fee_receipt import money
from trade_brief import calculate_brief, decimal, read_input


DEMO = dict(tariff="SAXO-BE-BRU-BRONZE", account="EUR", quote="EUR",
            trades=[dict(quantity=10, unit_price="50", exit=p) for p in ("50.20", "51", "49", "50.40")])
FIELDS = {"tariff", "account", "quote", "trades"}
TRADE_FIELDS = {"quantity", "unit_price", "exit"}
ERRORS = {
    "series_input": ("Donne un objet JSON anonyme avec tariff, account, quote et trades. Voir serie --demo.",
                     "Use one anonymous JSON object with tariff, account, quote and trades. See series --demo."),
    "count": ("Indique de 1 à 100 opérations fictives successives.",
              "Provide 1 to 100 consecutive fictional trades."),
    "trade": ("Chaque opération exige seulement quantity, unit_price et exit. Utilise des actions entières "
              "et des prix en euros au centime.",
              "Each trade requires only quantity, unit_price and exit. Use whole shares and prices in euros, "
              "with at most two decimals (50.00 for €50)."),
    "range": ("Achat, sortie ou point mort hors du barème documenté ou des limites du calcul.",
              "Entry, exit or break-even outside documented terms or calculation limits."),
    "conflict": ("Chaque champ JSON doit apparaître une seule fois dans son objet.",
                 "Each JSON field must occur only once in its object."),
}


def register(sub):
    for name, lang, label in (("serie", "fr", "Mesurer le courtage sur une série fictive d’opérations"),
                              ("series", "en", "Measure brokerage on consecutive fictional trades")):
        p = sub.add_parser(name, allow_abbrev=False, help=label, description=label)
        p.set_defaults(language=lang)
        mode = p.add_mutually_exclusive_group(required=True)
        mode.add_argument("--demo", action="store_true", help="Exemple fictif / Fictional example")
        mode.add_argument("--stdin", action="store_true", help="Un objet JSON anonyme / One anonymous JSON object")
        p.add_argument("--json", action="store_true", help="Résultat JSON / JSON output")


def calculate_series(data):
    """Price each closing independently, then measure drawdown only at the supplied closes."""
    if not isinstance(data, dict) or data.keys() != FIELDS:
        raise QuestionError("series_input")
    trades = data["trades"]
    if not isinstance(trades, list) or not 1 <= len(trades) <= 100:
        raise QuestionError("count")
    if any(not isinstance(trade, dict) or trade.keys() != TRADE_FIELDS for trade in trades):
        raise QuestionError("trade")

    terms = {key: data[key] for key in ("tariff", "account", "quote")}
    rows = []
    gross = costs = net = peak = max_drawdown = Decimal(0)
    for trade in trades:
        # A fee jump can make an exit above the first break-even unprofitable.
        brief = calculate_brief({**terms, **trade})
        base, sale = brief["base"], brief["exits"]["exit"]
        gross += decimal(sale["gross"])
        costs += decimal(sale["costs"])
        net += decimal(sale["net"])
        peak = max(peak, net)
        drawdown = peak - net
        max_drawdown = max(max_drawdown, drawdown)
        rows.append(dict(quantity=base["quantity"], unit_price=base["unit_price"], exit=sale["unit_price"],
                         debit=base["debit"], entry_commission=base["entry_commission"],
                         exit_commission=sale["exit_commission"], break_even_price=base["break_even_price"],
                         gross=sale["gross"], costs=sale["costs"], net=sale["net"],
                         cumulative_net=float(net), drawdown=float(drawdown)))

    return dict(state="ESTIMATE", version=RELEASE, paper_only=True, synthetic=False, currency="EUR",
                scope="online_equity_brokerage_only", sequential=True, compounded=False, forecast=False,
                tariff=base["tariff"], count=len(rows), rows=rows,
                gross=float(gross), costs=float(costs), net=float(net), max_drawdown=float(max_drawdown),
                positive_gross=sum(r["gross"] > 0 for r in rows), positive_net=sum(r["net"] > 0 for r in rows),
                ties=sum(r["net"] == 0 for r in rows), losses=sum(r["net"] < 0 for r in rows),
                gross_winners_not_positive_net=sum(r["gross"] > 0 and r["net"] <= 0 for r in rows))


def command(args):
    try:
        data = DEMO if args.demo else read_input(sys.stdin)
        return {**calculate_series(data), "synthetic": bool(args.demo)}
    except QuestionError as exc:
        reason = "trade" if exc.reason == "input" else exc.reason
        if reason == "brief_input":
            reason = "series_input"
    except Problem:
        reason = "range"
    except (OSError, ValueError, TypeError, RecursionError, ArithmeticError, AttributeError):
        reason = "series_input"
    message = ERRORS.get(reason, MESSAGES.get(reason, ERRORS["series_input"]))[args.language == "en"]
    return dict(state="INCOMPLETE", version=RELEASE, paper_only=True, synthetic=bool(args.demo),
                reason=reason, message=message)


def answer(result, lang):
    if result["state"] != "ESTIMATE":
        return result["message"]
    fr = lang == "fr"

    def tr(french, english):
        return french if fr else english

    def eur(key):
        return money(result[key], fr)

    t = result["tariff"]
    stamp = tr("Effet", "Effective") if t["effective_from"] else tr("Édition", "Edition")
    lines = [
        tr("Série fictive", "Fictional series") + f" · {result['count']} "
        + tr("clôtures", "closes") + f" · {eur('gross')} " + tr("brut", "gross")
        + f" − {eur('costs')} " + tr("de courtage", "brokerage") + f" = {eur('net')} net",
        tr("Clôtures positives avant frais", "Positive closes before fees")
        + f" {result['positive_gross']}/{result['count']} · "
        + tr("après frais", "after fees") + f" {result['positive_net']}/{result['count']}",
        tr("Gains bruts annulés par les frais", "Gross gains erased by fees")
        + f" {result['gross_winners_not_positive_net']} · "
        + tr("équilibres nets", "net ties") + f" {result['ties']} · "
        + tr("pertes nettes", "net losses") + f" {result['losses']}",
        tr("Recul maximal du net cumulé depuis un sommet, aux clôtures seulement",
           "Maximum fall from a cumulative net peak, measured at closes only") + f" · {eur('max_drawdown')}",
        tr("Opérations successives sans chevauchement ni capitalisation. Aucune prévision.",
           "Consecutive trades with no overlap or compounding. No forecast."),
        tr("Courtage en ligne. Compte et cours EUR, sans change. Taxes, spread, glissement et autres frais exclus.",
           "Online brokerage. Account and prices in EUR, no FX. Taxes, spread, slippage and other fees excluded."),
        f"{t['id']} · {stamp} {t['dated']} · " + tr("Consultation", "Consulted") + f" {t['consulted_on']} · "
        + tr("tarif à vérifier", "verify terms") + f" · {t['url']}",
    ]
    if any(r["exit"] == 0 for r in result["rows"]):
        lines.append(tr("À zéro, aucune récupération ni revente.", "At zero, no recovery or resale."))
    return "\n".join(lines)
