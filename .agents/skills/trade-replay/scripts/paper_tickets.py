"""Independent charges for one hypothetical position bought and closed in several orders."""
from __future__ import annotations

import sys
from collections import Counter
from dataclasses import replace
from decimal import Decimal

from before_buy import TICK, SingleValue, commission
from common import RELEASE, Problem
from fee_question import MESSAGES, QuestionError, resolve
from fee_receipt import money, percent, rule
from passive_days import compare as compare_days
from trade_brief import LIMIT, decimal, numeric, parse_purchase, read_input

TERMS = dict(account="EUR", quote="EUR", tariff="SAXO-BE-BRU-BRONZE")
EXERCISES = {
    "average": dict(**TERMS, buys=[dict(quantity=2, unit_price=60), dict(quantity=8, unit_price=47)],
                    sales=[dict(quantity=10, unit_price=50)]),
    "exits": dict(**TERMS, buys=[dict(quantity=10, unit_price=50)],
                  sales=[dict(quantity=5, unit_price=51), dict(quantity=5, unit_price=50)]),
}
ALIASES = {"moyenne": "average", "sorties": "exits"}
KEYS = {"account", "quote", "tariff", "buys", "sales", "start", "end", "savings"}
ERRORS = {
    "tickets": ("Une seule ligne fictive. De 1 à 20 achats et de 1 à 20 ventes facturés séparément. "
                "Pour chacun, quantité entière et prix positif au centime en EUR.",
                "One fictional position. Use 1 to 20 separately charged purchases and 1 to 20 sales. "
                "Give a whole share count and a positive price in euros, with at most two decimals "
                "(50.00 for €50)."),
    "balance": ("La somme des quantités achetées doit égaler celle des quantités revendues.",
                "Purchased and resold share counts must match."),
    "range": ("Montant hors des limites ou opération hors du barème documenté.",
              "Value outside calculation limits or transaction outside documented terms."),
    "horizon": ("Il faut deux dates espacées de 1 à 366 jours.", "Two dates 1 to 366 days apart are required."),
}


def register(sub):
    for name, lang, label in (("lots", "fr", "Mesurer le prix moyen et le coût de plusieurs opérations"),
                              ("tickets", "en", "Check weighted cost and separately charged resales")):
        p = sub.add_parser(name, allow_abbrev=False, help=label, description=label)
        p.set_defaults(language=lang)
        mode = p.add_mutually_exclusive_group(required=True)
        mode.add_argument("--demo", action=SingleValue, choices=(*EXERCISES, *ALIASES), help="Exercice / Exercise")
        mode.add_argument("--stdin", action="store_true", help="Un objet JSON anonyme / One anonymous JSON object")
        p.add_argument("--json", action="store_true", help="Réponse JSON / JSON response")


def _tickets(values):
    if not isinstance(values, list) or not 1 <= len(values) <= 20:
        raise QuestionError("tickets")
    result = []
    for row in values:
        if not isinstance(row, dict) or row.keys() != {"quantity", "unit_price"}:
            raise QuestionError("tickets")
        result.append((numeric(row["quantity"], whole=True), numeric(row["unit_price"])))
    if sum(q * p for q, p in result) > LIMIT or sum(q for q, _ in result) > 999999999:
        raise QuestionError("range")
    return result


def _total(rows, costs, buy):
    values = []
    amount = fees = Decimal(0)
    for count, price in rows:
        value = count * price
        charge = commission(costs, value, count, buy)
        amount += value
        fees += charge
        values.append(dict(quantity=count, unit_price=float(price), value=float(value), commission=float(charge)))
    return values, amount, fees


def _common_threshold(costs, sales, gross_entry, buy):
    """First common exit price. A fee step on even ONE sale ends a monotone interval."""
    sizes = Counter(q for q, _ in sales)
    quantity = sum(q * count for q, count in sizes.items())
    last = int(LIMIT // (quantity * TICK))
    starts = {1}
    if costs.brackets:
        cap = decimal(costs.brackets[-1][0])
        last = min(last, int(cap // (max(sizes) * TICK)))
        for through, _, _ in costs.brackets[:-1]:
            for q in sizes:
                after = int(decimal(through) // (q * TICK)) + 1
                if after <= last:
                    starts.add(after)

    def outcome(tick):
        price = tick * TICK
        fees = sum(n * commission(costs, q * price, q, False) for q, n in sizes.items())
        gross = quantity * price - gross_entry
        return dict(unit_price=float(price), gross=float(gross), exit_commission=float(fees),
                    costs=float(buy + fees), net=float(gross - buy - fees))

    bounds = sorted(starts) + [last + 1]
    first = later = None
    for low, end in zip(bounds, bounds[1:]):
        if first is not None:
            row = outcome(low)
            if row["net"] < 0:
                later = row
                break
            continue
        high = end - 1
        if outcome(high)["net"] < 0:
            continue
        while low < high:
            mid = (low + high) // 2
            if outcome(mid)["net"] >= 0:
                high = mid
            else:
                low = mid + 1
        first = low
    if first is None:
        return dict(break_even_price=None, at_break_even=None, previous_tick=None, later_loss=None,
                    rise_eur=None, rise_pct=None)
    at = outcome(first)
    previous = outcome(first - 1) if first > 1 else None
    if at["net"] < 0 or (previous and previous["net"] >= 0):
        raise QuestionError("range")
    increase = quantity * first * TICK - gross_entry
    return dict(break_even_price=at["unit_price"], at_break_even=at, previous_tick=previous, later_loss=later,
                rise_eur=float(increase), rise_pct=float(increase * 100 / gross_entry))


def calculate_tickets(data):
    if not isinstance(data, dict) or set(data) - KEYS:
        raise QuestionError("tickets")
    buys, sales = _tickets(data.get("buys")), _tickets(data.get("sales"))
    quantity = sum(q for q, _ in buys)
    if sum(q for q, _ in sales) != quantity:
        raise QuestionError("balance")
    terms = {k: v for k, v in data.items() if k not in ("buys", "sales")}
    case = parse_purchase(dict(terms, **data["buys"][0]))
    costs, source = resolve(case)
    if "end" in data:
        _, sale_source = resolve(replace(case, day=data["end"]))
        source = {**source, "sale_as_of": data["end"],
                  "issues": sorted(set(source["issues"] + sale_source["issues"]))}

    entries, gross_entry, buy = _total(buys, costs, True)
    exits, gross_exit, sell = _total(sales, costs, False)
    debit, credit = gross_entry + buy, gross_exit - sell
    common = _common_threshold(costs, sales, gross_entry, buy)
    # A comparison at the same gross proceeds only exists at a quoted tick under the same schedule.
    single = None
    unavailable = "average_between_ticks"
    if gross_exit % (quantity * TICK) == 0:
        if costs.brackets and gross_exit > decimal(costs.brackets[-1][0]):
            unavailable = "outside_schedule"
        else:
            fee = commission(costs, gross_exit, quantity, False)
            single = dict(unit_price=float(gross_exit / quantity), exit_commission=float(fee),
                          net=float(gross_exit - fee - debit), separate_fee_difference=float(sell - fee))
            unavailable = None

    passive = dict(capital=float(debit), currency="EUR", savings=None, unavailable="missing_horizon")
    if "end" in data:
        try:
            passive = compare_days(debit, data["start"], data["end"], data.get("savings"))
        except Problem:
            raise QuestionError("horizon") from None
        if passive["savings"] is not None:
            passive["provenance"] = "user_declared_not_live_verified"
            passive["net_minus_savings"] = float(credit - debit - decimal(passive["savings"]["net"]))
    return dict(state="ESTIMATE", version=RELEASE, paper_only=True, synthetic=False, currency="EUR",
                scope="separately_charged_online_equity_orders", tariff=source, quantity=quantity,
                buys=entries, sales=exits, gross_entry=float(gross_entry), entry_commission=float(buy),
                debit=float(debit), weighted_entry=float(gross_entry / quantity), paid_per_share=float(debit / quantity),
                gross_exit=float(gross_exit), exit_commission=float(sell), credit=float(credit),
                gross=float(gross_exit - gross_entry), costs=float(buy + sell), net=float(credit - debit),
                zero_value_net=float(-debit), single_sale=single, single_unavailable=unavailable,
                passive=passive, **common)


def command(args):
    try:
        if args.demo:
            data = EXERCISES[ALIASES.get(args.demo, args.demo)]
        else:
            data = read_input(sys.stdin)
        return {**calculate_tickets(data), "synthetic": bool(args.demo)}
    except QuestionError as exc:
        reason = exc.reason if exc.reason in ("currency", "when", "unknown", "tariff", "source", *ERRORS) else "tickets"
    except Problem:
        reason = "range"
    except (OSError, ValueError, UnicodeError, IndexError, KeyError, TypeError, RecursionError,
            ArithmeticError, AttributeError):
        reason = "tickets"
    return dict(state="INCOMPLETE", version=RELEASE, paper_only=True, synthetic=bool(args.demo),
                reason=reason, message=ERRORS.get(reason, MESSAGES.get(reason, ERRORS["tickets"]))[args.language == "en"])


def lines(data, fr):
    from brief_view import passive_lines

    def tr(french, english):
        return french if fr else english

    def eur(value):
        return money(value, fr)

    title = tr("Exemple fictif", "Fictional example") if data["synthetic"] else tr("Sur papier", "On paper")
    source = data["tariff"]
    threshold = data["break_even_price"]
    level = tr("seuil commun indisponible", "common threshold unavailable")
    if threshold is not None:
        level = (tr("seuil commun par action ", "common price per share ") + eur(threshold)
                 + " · " + percent(data, fr) + " (+" + eur(data["rise_eur"]) + tr(" au total)", " total)"))
    yield (title + tr(" · courtage seul · ", " · brokerage only · ") + eur(data["net"]) + " net · " + level
           + tr(" · à zéro sans revente ", " · zero without resale ") + eur(data["zero_value_net"]))
    yield tr("Une ligne. Chaque achat et vente est facturé séparément. Pas d’exécution partielle d’un même ordre.",
             "One position. Each purchase and sale is charged separately. Partial fills of one order are excluded.")
    count = data["quantity"]
    yield (tr("Prix moyen pondéré ", "Weighted average ") + f"{eur(data['gross_entry'])} / {count} ≈ "
           + eur(data["weighted_entry"]) + tr(" · payé par action ", " · paid per share ")
           + f"{eur(data['debit'])} / {count} ≈ {eur(data['paid_per_share'])}")
    for kind, label in (("buys", tr("Achat", "Purchase")), ("sales", tr("Revente", "Resale"))):
        for row in data[kind]:
            yield (f"{label} · {row['quantity']} × {eur(row['unit_price'])} = {eur(row['value'])} · "
                   + rule(source["fee"], row["value"], fr) + " → " + eur(row["commission"]))
    yield (tr("Débit ", "Debit ") + f"{eur(data['debit'])} · "
           + tr("solde des reventes ", "resale proceeds ") + eur(data["credit"]))
    yield (tr("Brut − courtage total = net", "Gross − total brokerage = net")
           + f" · {eur(data['gross'])} − {eur(data['costs'])} = {eur(data['net'])}")
    if threshold is not None:
        prev, at = data["previous_tick"], data["at_break_even"]
        yield tr("Seuil si toutes les reventes ont le même prix et gardent leurs quantités.",
                 "Threshold assuming the same resale price on all tickets, keeping their separate sizes.")
        yield (f"{eur(prev['unit_price'])} → {eur(prev['net'])} net · {eur(at['unit_price'])} → "
               + f"{eur(at['gross'])} − {eur(at['costs'])} = {eur(at['net'])} net")
    else:
        yield tr("Aucun seuil commun dans les tranches documentées et les limites de calcul.",
                 "No common threshold within documented bands and calculation limits.")
    if data["later_loss"]:
        jump = data["later_loss"]
        yield (tr("Retour en perte au palier ", "Loss returns at fee step ")
               + f"{eur(jump['unit_price'])} → {eur(jump['net'])} net")
    if len(data["sales"]) > 1:
        single = data["single_sale"]
        if single:
            yield (tr("Même brut en une revente théorique", "Same gross in one hypothetical resale")
                   + f" · {eur(single['unit_price'])} → {eur(single['net'])} net · "
                   + tr("écart de courtage séparé − unique ", "separate − single brokerage ")
                   + eur(single["separate_fee_difference"]))
        elif data["single_unavailable"] == "average_between_ticks":
            yield tr("Prix moyen entre deux centimes. Aucune revente unique au même brut sur cette grille.",
                     "Average between ticks. No single resale gives the same gross on this grid.")
        else:
            yield tr("Revente unique hors barème.", "Single resale outside documented terms.")
    yield from passive_lines(data["passive"], fr)
    yield (source["id"] + tr(" · effet " if source["effective_from"] else " · édition, effet exact inconnu ",
                             " · effective " if source["effective_from"] else " · edition, exact start unknown ")
           + source["dated"] + tr(" · consultation ", " · consulted ") + source["consulted_on"]
           + " · " + source["url"])
    if set(source["issues"]) & {"review_due", "review_missing", "retrospective", "expired"}:
        yield tr("Barème à revoir.", "Recheck terms.")
    yield tr("Barème à vérifier. EUR/EUR, pas supposé 0,01 €. Fiscalité inconnue. Taxes, spread, glissement "
             "et autres frais exclus. Aucune prévision ni conseil.",
             "Verify terms. EUR/EUR, assumed €0.01 tick. Tax status unknown. Tax, spread, slippage and other "
             "costs excluded. No forecast or advice.")


def answer(data, lang):
    return data["message"] if data["state"] != "ESTIMATE" else "\n".join(lines(data, lang == "fr"))
