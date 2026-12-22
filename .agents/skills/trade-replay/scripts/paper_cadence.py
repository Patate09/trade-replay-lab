"""Compare two fixed, fully funded purchase schedules at a constant hypothetical share price."""
from __future__ import annotations

import sys
from decimal import Decimal

from common import RELEASE, Problem
from fee_question import MESSAGES, QuestionError
from fee_receipt import money, percent, rule
from paper_tickets import TERMS, calculate_tickets
from trade_brief import LIMIT, decimal, numeric, read_input


DEMO = dict(**TERMS, months=12, monthly_quantity=2, unit_price="50.00", monthly_budget="102.00", group_months=3)
FIELDS = frozenset(DEMO)
ERRORS = {
    "cadence_input": ("Indique les apports, quantités, prix, durée, regroupement, devises et tarif "
                      "dans un objet JSON anonyme. Voir rythme --demo.",
                      "Supply contributions, shares, price, duration, grouping, currencies and tariff "
                      "in one anonymous JSON object. See cadence --demo."),
    "periods": ("Donne 2 à 20 mois et des blocs entiers d’au moins deux mois divisant la durée.",
                "Use 2 to 20 months and complete blocks of at least two months dividing the horizon."),
    "amounts": ("Quantité mensuelle entière positive, prix unitaire positif et apport mensuel explicite "
                "en euros au centime, frais compris.",
                "Use a positive whole monthly share count, a positive unit price and an explicit monthly "
                "contribution including fees. Use euros to cents."),
    "range": ("Montant, quantité ou opération hors des limites ou du barème documenté.",
              "Amount, quantity or order outside calculation limits or documented terms."),
    "conflict": ("Chaque champ JSON ne peut apparaître qu’une fois.",
                 "Each JSON field must occur only once."),
}


def register(sub):
    for name, lang, label in (("rythme", "fr", "Comparer achats mensuels et achats groupés sur papier"),
                              ("cadence", "en", "Compare monthly and grouped paper purchases")):
        p = sub.add_parser(name, allow_abbrev=False, help=label, description=label)
        p.set_defaults(language=lang)
        mode = p.add_mutually_exclusive_group(required=True)
        mode.add_argument("--demo", action="store_true", help="Exemple fictif / Fictional example")
        mode.add_argument("--stdin", action="store_true", help="Un objet JSON anonyme / One anonymous JSON object")
        p.add_argument("--json", action="store_true", help="Résultat JSON / JSON output")


class FundingError(QuestionError):
    def __init__(self, plan, month, stage, available, required):
        super().__init__("budget")
        self.details = dict(plan=plan, month=month, stage=stage, available=float(available),
                            required=float(required), shortfall=float(required - available))

    def message(self, lang):
        row = self.details
        fr = lang == "fr"
        monthly, sale = row["plan"] == "monthly", row["stage"] == "sale"
        available, required, gap = (money(row[k], fr) for k in ("available", "required", "shortfall"))
        if fr:
            plan = "mensuel" if monthly else "groupé"
            step = "revente" if sale else "achat"
            return (f"Comparaison impossible au mois {row['month']} · rythme {plan} · {step}. "
                    f"Solde disponible {available}, débit requis {required}. Il manque {gap}.")
        plan = "monthly" if monthly else "grouped"
        step = "resale" if sale else "purchase"
        return (f"Cannot compare in month {row['month']} · {plan} plan · {step}. "
                f"Available {available}, required debit {required}. Shortfall {gap}.")


def _plan(terms, months, block, count, price):
    """Keep the ticket engine's dated terms, per-order charges, price grid and band checks."""
    buy = dict(quantity=count * block, unit_price=price)
    sale = dict(quantity=count * months, unit_price=price)
    tickets = calculate_tickets(dict(**terms, buys=[buy] * (months // block), sales=[sale]))
    plan = {key: tickets[key] for key in (
        "gross_entry", "entry_commission", "debit", "exit_commission", "credit", "gross", "costs",
        "net", "zero_value_net", "break_even_price", "previous_tick", "at_break_even", "later_loss",
        "rise_eur", "rise_pct",
    )}
    plan.update(orders=len(tickets["buys"]), shares_per_order=buy["quantity"], interval=block,
                commission_per_order=tickets["buys"][0]["commission"], schedule=[], share_months=0)
    return plan, tickets["tariff"]


def _fund(plans, months, budget, price):
    """Each alternative starts empty. No future contribution or sale can fund today's order."""
    cash = {name: Decimal(0) for name in plans}
    for month in range(1, months + 1):
        for name, plan in plans.items():
            available = cash[name] + budget
            due = month % plan["interval"] == 0
            shares = plan["shares_per_order"] if due else 0
            fee = decimal(plan["commission_per_order"]) if due else Decimal(0)
            debit = shares * price + fee
            if debit > available:
                raise FundingError(name, month, "purchase", available, debit)
            cash[name] = available - debit
            held = month // plan["interval"] * plan["shares_per_order"]
            plan["share_months"] += shares * (months - month)
            plan["schedule"].append(dict(month=month, available=float(available), quantity=shares,
                                         commission=float(fee), debit=float(debit), cash_left=float(cash[name]),
                                         shares_held=held))

    for name, plan in plans.items():
        # A tiny position can cost more to resell than its gross proceeds.
        credit = decimal(plan["credit"])
        if cash[name] + credit < 0:
            raise FundingError(name, months, "sale", cash[name], -credit)
        plan.update(cash_left=float(cash[name]), final_cash=float(cash[name] + credit))


def calculate_cadence(data):
    if not isinstance(data, dict) or set(data) - FIELDS:
        raise QuestionError("cadence_input")
    if data.keys() != FIELDS:
        raise QuestionError("cadence_input", missing=sorted(FIELDS - data.keys()))
    months = numeric(data["months"], whole=True)
    block = numeric(data["group_months"], whole=True)
    if not 2 <= block <= months <= 20 or months % block:
        raise QuestionError("periods")
    count = numeric(data["monthly_quantity"], whole=True)
    price = numeric(data["unit_price"])
    budget = numeric(data["monthly_budget"], zero=True)
    if count * months > 999999999 or count * months * price > LIMIT or budget * months > LIMIT:
        raise QuestionError("range")
    terms = {key: data[key] for key in ("account", "quote", "tariff")}
    monthly, source = _plan(terms, months, 1, count, price)
    grouped, _ = _plan(terms, months, block, count, price)
    _fund({"monthly": monthly, "grouped": grouped}, months, budget, price)
    difference = decimal(monthly["costs"]) - decimal(grouped["costs"])
    passive = dict(currency="EUR", months=months, monthly_budget=float(budget), capital=float(months * budget),
                   cash_net=0, savings=None, unavailable="missing_dates_and_sourced_rate")
    return dict(state="ESTIMATE", version=RELEASE, paper_only=True, synthetic=False, forecast=False,
                currency="EUR", scope="online_equity_brokerage_only", tariff=source, months=months,
                monthly_quantity=count, unit_price=float(price), monthly_budget=float(budget),
                group_months=block, max_wait_months=block - 1, quantity=count * months,
                total_budget=passive["capital"], gross_entry=monthly["gross_entry"], passive=passive,
                monthly=monthly, grouped=grouped, cost_difference=float(difference))


def command(args):
    extra = {}
    try:
        data = DEMO if args.demo else read_input(sys.stdin)
        return {**calculate_cadence(data), "synthetic": bool(args.demo)}
    except FundingError as exc:
        reason, message, extra = exc.reason, exc.message(args.language), exc.details
    except QuestionError as exc:
        reason = {"brief_input": "cadence_input", "input": "amounts", "tickets": "range"}.get(exc.reason, exc.reason)
        message = ERRORS.get(reason, MESSAGES.get(reason, ERRORS["cadence_input"]))[args.language == "en"]
        if exc.missing:
            extra["missing"] = list(exc.missing)
            message = ("Champs manquants · " if args.language == "fr" else "Missing fields · ") + ", ".join(exc.missing)
    except Problem:
        reason, message = "range", ERRORS["range"][args.language == "en"]
    except (OSError, ValueError, TypeError, RecursionError, ArithmeticError, AttributeError):
        reason, message = "cadence_input", ERRORS["cadence_input"][args.language == "en"]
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

    source = result["tariff"]
    label = tr("Exemple fictif", "Fictional example") if result["synthetic"] else tr("Sur papier", "On paper")
    lines = [
        label + tr(" · courtage mensuel − groupé ", " · monthly − grouped brokerage ")
        + eur(result["cost_difference"]) + tr(" à cours constant.", " at a constant price."),
        f"{result['months']} " + tr("mois", "months") + f" × {eur(result['monthly_budget'])} = "
        + eur(result["total_budget"]) + tr(" apportés. ", " contributed. ")
        + f"{result['quantity']} × {eur(result['unit_price'])} = {eur(result['gross_entry'])} "
        + tr("hors frais. Une revente à la fin.", "before fees. One resale at the end."),
        tr("Apport avant chaque fin de mois. Achat mensuel ou en fin de bloc de ",
           "Contribution just before each month end. Buy monthly or at the end of each block of ")
        + str(result["group_months"]) + tr(" mois. Attente de 0 à ", " months. Wait of 0 to ")
        + str(result["max_wait_months"]) + tr(" mois. L’exposition change si le cours bouge.",
                                              " months. Exposure differs if prices move."),
    ]
    for key, title in (("monthly", tr("Mensuel", "Monthly")), ("grouped", tr("Groupé", "Grouped"))):
        p = result[key]
        lines.append(f"{title} · {p['orders']} × {p['shares_per_order']} " + tr("actions", "shares")
                     + tr(" · débit total ", " · total debit ") + eur(p["debit"])
                     + tr(" · solde avant revente ", " · cash before resale ") + eur(p["cash_left"]))
        lines.append(tr("Courtage par achat ", "Brokerage per purchase ")
                     + rule(source["fee"], p["shares_per_order"] * decimal(result["unit_price"]), fr)
                     + " → " + eur(p["commission_per_order"]))
        lines.append(tr("Brut − courtage (achats + revente) = net", "Gross − brokerage (buys + resale) = net")
                     + f" · {eur(p['gross'])} − ({eur(p['entry_commission'])} + {eur(p['exit_commission'])})"
                     + f" = {eur(p['net'])} · " + tr("solde final ", "final cash ") + eur(p["final_cash"])
                     + tr(" · à zéro sans revente ", " · zero without resale ") + eur(p["zero_value_net"]))
        at, prev = p["at_break_even"], p["previous_tick"]
        if at:
            lines.append(tr("Premier seuil par action ", "First threshold per share ") + eur(at["unit_price"])
                         + " · +" + eur(p["rise_eur"]) + tr(" au total", " total") + " · " + percent(p, fr)
                         + tr(" · revente ", " · exit fee ") + eur(at["exit_commission"])
                         + f" · {eur(at['gross'])} − {eur(at['costs'])} = {eur(at['net'])} net")
            if prev:
                lines.append(tr("Pas précédent ", "Previous tick ") + eur(prev["unit_price"])
                             + f" → {eur(prev['net'])} net")
        else:
            lines.append(tr("Seuil hors des limites documentées.", "Threshold outside documented limits."))
        if p["later_loss"]:
            jump = p["later_loss"]
            lines.append(tr("Retour en perte au palier ", "Loss returns at fee step ")
                         + eur(jump["unit_price"]) + f" → {eur(jump['net'])} net")
    stamp = tr("effet", "effective") if source["effective_from"] else tr(
        "édition, début exact inconnu", "edition, exact start unknown")
    lines += [
        tr("Mêmes apports en espèces non rémunérées, hypothèse de net nul. Pour une épargne réelle, "
           "dates de valeur, taux sourcé et daté, frais et fiscalité manquent.",
           "Same contributions in idle cash, assumed zero net. For actual savings we lack value dates, "
           "a dated rate with a source, fees and taxes."),
        f"{source['id']} · {stamp} {source['dated']} · " + tr("consultation ", "consulted ")
        + source["consulted_on"] + tr(" · barème supposé constant, à vérifier · ",
                                      " · assumed constant terms, verify · ") + source["url"],
        tr("Actions au comptant en ligne, EUR/EUR, sans change. Pas supposé de 0,01 €. Fiscalité inconnue. "
           "Taxes, spread, glissement et autres frais exclus. Aucune prévision ni recommandation.",
           "Online cash shares, EUR/EUR, no FX. Assumed €0.01 tick. Tax status unknown. Tax, spread, "
           "slippage and other costs excluded. No forecast or recommendation."),
    ]
    return "\n".join(lines)
