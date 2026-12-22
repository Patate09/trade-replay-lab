"""Reprice already-held shares under two simultaneous, hypothetical liquidation scenarios."""
from __future__ import annotations

import sys
from decimal import Decimal

from before_buy import commission
from common import RELEASE, Problem
from fee_question import MESSAGES, QuestionError, resolve
from fee_receipt import money, rule
from paper_tickets import TERMS
from trade_brief import LIMIT, numeric, parse_purchase, read_input


DEMO = dict(**TERMS, cash="500.00", loss_limit="700.00", basis="liquidation", positions=[
    dict(quantity=30, current="100.00", shocked="80.00"),
    dict(quantity=10, current="50.00", shocked="40.00"),
])
FIELDS = frozenset((*TERMS, "cash", "positions"))
OPTIONS = {"loss_limit", "basis"}
ERRORS = {
    "shock_input": ("Donne les espèces déjà disponibles, les positions fictives, les devises et le tarif "
                    "dans un objet JSON anonyme. Voir choc --demo.",
                    "Give available cash, fictional positions, currencies and tariff in one anonymous JSON "
                    "object. See shock --demo."),
    "positions": ("Indique 1 à 12 lignes distinctes avec quantité entière positive, cours actuel positif "
                  "et cours après choc entre zéro et le cours actuel.",
                  "Give 1 to 12 separate positions with positive whole share counts, positive current prices "
                  "and shocked prices from zero to the current price."),
    "amounts": ("Montants en euros au centime, positifs ou nuls. Quantités entières positives.",
                "Use nonnegative amounts in euros to cents and positive whole share counts."),
    "basis": ("Avec loss_limit, précise basis. Choisis liquidation pour partir du net courant ou displayed "
              "pour partir du brut affiché. Sans limite, omets les deux champs.",
              "With loss_limit, specify basis. Use liquidation for current net or displayed for displayed gross. "
              "Without a limit omit both fields."),
    "range": ("Valeur brute avec espèces ou limite supérieure à un milliard d’euros, ou tarif hors barème.",
              "Gross value including cash or limit above one billion euros, or order outside documented terms."),
    "conflict": ("Chaque champ JSON ne peut apparaître qu’une fois.",
                 "Each JSON field must occur only once."),
}


def register(sub):
    for name, lang, label in (("choc", "fr", "Mesurer la perte sur des positions fictives déjà détenues"),
                              ("shock", "en", "Measure a simultaneous shock to existing paper holdings")):
        p = sub.add_parser(name, allow_abbrev=False, help=label, description=label)
        p.set_defaults(language=lang)
        mode = p.add_mutually_exclusive_group(required=True)
        mode.add_argument("--demo", action="store_true", help="Exemple fictif / Fictional example")
        mode.add_argument("--stdin", action="store_true", help="Un objet JSON anonyme / One anonymous JSON object")
        p.add_argument("--json", action="store_true", help="Résultat JSON / JSON output")


def _literal(value):
    # Keep string inputs on the same plain decimal grid as the offline workshop.
    if isinstance(value, str) and (not value.isascii() or value.startswith("0") and value[1:2].isdigit()):
        raise QuestionError("amounts")
    return value


def _holdings(data, cash):
    rows = data["positions"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 12:
        raise QuestionError("positions")
    terms = {key: data[key] for key in TERMS}
    holdings = []
    for row in rows:
        if not isinstance(row, dict) or row.keys() != {"quantity", "current", "shocked"}:
            raise QuestionError("positions")
        # Reuse the price grid and tariff checks, never the purchase debit.
        current = parse_purchase(dict(**terms, quantity=_literal(row["quantity"]),
                                      unit_price=_literal(row["current"])))
        shocked = numeric(_literal(row["shocked"]), zero=True)
        if shocked > current.price:
            raise QuestionError("positions")
        holdings.append((current, shocked))
    if cash + sum(case.amount for case, _ in holdings) > LIMIT:
        raise QuestionError("range")
    return holdings


def _sale(costs, quantity, price):
    value = quantity * price
    fee = commission(costs, value, quantity, False) if price else Decimal(0)
    credit = value - fee
    return dict(unit_price=price, value=value, commission=fee, credit=credit, exit_debit=max(0, -credit))


def _scenario(positions, key, cash):
    """Reserve debits before inflows, but charge each sale only once in the final balance."""
    sales = [row[key] for row in positions]
    gross = cash + sum(row["value"] for row in sales)
    fees = sum(row["commission"] for row in sales)
    net = gross - fees
    required = sum(row["exit_debit"] for row in sales)
    return dict(gross=gross, commission=fees, net=net, cash_required=required,
                cash_shortfall=max(0, required - cash), final_shortfall=max(0, -net))


def _numbers(value):
    """Convert exact micro-euro amounts only after all differences and comparisons."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, list):
        return [_numbers(row) for row in value]
    if isinstance(value, dict):
        return {key: _numbers(item) for key, item in value.items()}
    return value


def calculate_shock(data):
    if not isinstance(data, dict) or data.keys() - FIELDS - OPTIONS:
        raise QuestionError("shock_input")
    if FIELDS - data.keys():
        raise QuestionError("shock_input", missing=sorted(FIELDS - data.keys()))
    cash = numeric(_literal(data["cash"]), zero=True)
    ceiling = None
    if data.keys() & OPTIONS:
        if "loss_limit" not in data or data.get("basis") not in ("liquidation", "displayed"):
            raise QuestionError("basis")
        ceiling = numeric(_literal(data["loss_limit"]), zero=True)
        if ceiling > LIMIT:
            raise QuestionError("range")
    holdings = _holdings(data, cash)
    costs, source = resolve(holdings[0][0])
    positions = []
    for case, price in holdings:
        now = _sale(costs, case.quantity, case.price)
        after = _sale(costs, case.quantity, price)
        positions.append(dict(quantity=case.quantity, current=now, shocked=after,
                              liquidation_loss=now["credit"] - after["credit"],
                              displayed_loss=now["value"] - after["credit"]))

    current = _scenario(positions, "current", cash)
    shocked = _scenario(positions, "shocked", cash)
    # A lower fee band can increase the net credit despite a small price decline.
    liquidation = current["net"] - shocked["net"]
    displayed = current["gross"] - shocked["net"]
    limit = None
    if ceiling is not None:
        loss = liquidation if data["basis"] == "liquidation" else displayed
        limit = dict(basis=data["basis"], loss_limit=ceiling, loss=loss, excess=max(0, loss - ceiling),
                     remaining=max(0, ceiling - max(0, loss)))
    zero = dict(net=cash, liquidation_loss=current["net"] - cash, displayed_loss=current["gross"] - cash)
    passive = None
    if current["net"] >= 0:
        passive = dict(capital=current["net"], cash_net=0, final_cash=current["net"])
    return _numbers(dict(state="ESTIMATE", version=RELEASE, paper_only=True, synthetic=False, forecast=False,
                         currency="EUR", scope="online_equity_resale_brokerage_only", tariff=source,
                         cash=cash, positions=positions, current=current, shocked=shocked,
                         liquidation_loss=liquidation, displayed_loss=displayed,
                         zero=zero, limit=limit, passive=passive))


def command(args):
    extra = {}
    try:
        data = DEMO if args.demo else read_input(sys.stdin)
        return {**calculate_shock(data), "synthetic": bool(args.demo)}
    except QuestionError as exc:
        reason = {"brief_input": "shock_input", "input": "amounts"}.get(exc.reason, exc.reason)
        if exc.missing:
            extra["missing"] = list(exc.missing)
    except Problem:
        reason = "range"
    except (OSError, ValueError, TypeError, RecursionError, ArithmeticError, AttributeError):
        reason = "shock_input"
    message = ERRORS.get(reason, MESSAGES.get(reason, ERRORS["shock_input"]))[args.language == "en"]
    if extra:
        prefix = "Champs manquants · " if args.language == "fr" else "Missing fields · "
        message = prefix + ", ".join(extra["missing"])
    return dict(state="INCOMPLETE", version=RELEASE, paper_only=True, synthetic=bool(args.demo),
                reason=reason, message=message, **extra)


def answer(result, lang):
    if result["state"] != "ESTIMATE":
        return result["message"]
    fr = lang == "fr"

    def tr(french, english):
        return french if fr else english

    def eur(value):
        return money(value, fr)

    def losses(row):
        return (tr("depuis le net courant ", "from current net ") + eur(row["liquidation_loss"])
                + tr(" · depuis le brut affiché ", " · from displayed gross ") + eur(row["displayed_loss"]))

    source = result["tariff"]
    label = tr("Exemple fictif", "Fictional example") if result["synthetic"] else tr("Sur papier", "On paper")
    scenarios = (("current", tr("Actuel", "Current")), ("shocked", tr("Après choc", "Shocked")))
    lines = [
        label + tr(" · perte après choc ", " · loss after shock ") + losses(result) + ".",
        tr("Deux reventes alternatives de positions déjà détenues. Espèces disponibles ",
           "Two alternative resales of existing holdings. Available cash ") + eur(result["cash"])
        + tr(" incluses une fois par scénario. Aucun achat à déduire.",
             " included once per scenario. No purchase to deduct."),
    ]
    for key, title in scenarios:
        scenario = result[key]
        lines.append(title + tr(" · brut avec espèces − courtage = net", " · gross including cash − brokerage = net")
                     + f" · {eur(scenario['gross'])} − {eur(scenario['commission'])} = {eur(scenario['net'])}")
        if scenario["cash_required"]:
            lines.append(tr("Débits avant tout encaissement ", "Debits before any proceeds ")
                         + eur(scenario["cash_required"]) + tr(" · manque initial ", " · initial shortfall ")
                         + eur(scenario["cash_shortfall"]) + tr(" · déficit final ", " · final shortfall ")
                         + eur(scenario["final_shortfall"]))
    if any(result[key]["cash_shortfall"] for key, _ in scenarios):
        lines.append(tr("Espèces insuffisantes si les débits passent en premier. Soldes théoriques.",
                        "Insufficient cash if debits settle first. Balances are theoretical."))
    limit = result["limit"]
    if limit:
        basis = (tr("net courant", "current net") if limit["basis"] == "liquidation"
                 else tr("brut affiché", "displayed gross"))
        lines.append(tr("Limite de perte depuis le ", "Loss limit from ") + basis + " " + eur(limit["loss_limit"])
                     + tr(" · dépassement ", " · excess ") + eur(limit["excess"])
                     + tr(" · limite inutilisée ", " · unused limit ") + eur(limit["remaining"])
                     + tr(". Cette limite ne protège pas le capital.", ". This limit offers no protection."))
    lines.append(tr("Perte = base courante − net après choc. Un montant négatif indique un net supérieur, "
                    "possible si les frais baissent. Une vente par ligne et par scénario sauf à zéro.",
                    "Loss = current basis − shocked net. Negative means a higher net, possible if fees fall. "
                    "One sale per position per scenario except at zero."))
    for i, row in enumerate(result["positions"], 1):
        lines.append(tr("Ligne ", "Position ") + str(i) + " · " + losses(row))
        for key, title in scenarios:
            sale = row[key]
            if not sale["unit_price"]:
                lines.append(title + tr(" · zéro sans vente ni frais.", " · zero without sale or fees."))
                continue
            formula = rule(source["fee"], sale["value"], fr)
            # A flat fee band already ends with the charge for this order.
            if "%" in formula:
                formula += " → " + eur(sale["commission"])
            line = (f"{title} · {row['quantity']} × {eur(sale['unit_price'])} = {eur(sale['value'])}"
                    + tr(" · courtage ", " · brokerage ") + formula
                    + tr(" · crédit net ", " · net credit ") + eur(sale["credit"]))
            if sale["exit_debit"]:
                line += tr(" (débit ", " (debit ") + eur(sale["exit_debit"]) + ")"
            lines.append(line)
    zero = result["zero"]
    lines.append(tr("Tous les titres à zéro sans revente · reste ", "All shares lost without resale · cash left ")
                 + eur(zero["net"]) + tr(" · perte ", " · loss ") + losses(zero) + ".")
    if result["passive"]:
        lines.append(tr("Repère instantané, net courant conservé en espèces sans intérêt ni frais · ",
                        "Instant comparison, current net held as cash without interest or fees · ")
                     + eur(result["passive"]["capital"]) + tr(" inchangés.", " unchanged."))
    else:
        lines.append(tr("Repère en espèces indisponible, net courant négatif.",
                        "Cash comparison unavailable because current net is negative."))
    if any(result[key]["cash_required"] for key, _ in scenarios):
        lines.append(tr("Une vente dont les frais dépassent le produit peut coûter plus que la perte sans revente.",
                        "A sale that costs more than its proceeds can lose more than a write-off without resale."))
    stamp = tr("effet", "effective") if source["effective_from"] else tr(
        "édition, début exact inconnu", "edition, exact start unknown")
    lines += [
        f"{source['id']} · {stamp} {source['dated']} · " + tr("consultation ", "consulted ")
        + source["consulted_on"] + tr(" · barème à vérifier · ", " · verify terms · ") + source["url"],
        tr("Actions entières au comptant en ligne, EUR/EUR au taux 1. Fiscalité inconnue. TOB, autres taxes, "
           "écart achat-vente, glissement et autres frais exclus. Aucune prévision ni recommandation.",
           "Online whole cash shares, EUR/EUR at 1. Tax status unknown. Excludes TOB, other taxes, spread, "
           "slippage and other fees. No forecast or recommendation."),
    ]
    return "\n".join(lines)
