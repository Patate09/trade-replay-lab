"""Separate changes in value from external deposits and withdrawals on paper."""
from __future__ import annotations

import re
import sys
from datetime import date
from decimal import Decimal
from fractions import Fraction

from common import RELEASE
from fee_question import QuestionError
from trade_brief import read_input


DEMO = dict(currency="EUR", opening="1000.00", start="2026-01-02", rows=[
    dict(date="2026-01-30", value="800.00", flow="500.00"),
    dict(date="2026-02-27", value="1430.00", flow="0.00"),
])
CURRENCIES = frozenset("EUR USD GBP CHF CAD AUD NZD HKD SGD INR BRL MXN PLN SEK NOK DKK ZAR".split())
ERRORS = {
    "format": ("Donne currency, start (date de départ), opening et rows (1 à 24 lignes date, value, flow).",
               "Supply currency, start (opening date), opening and rows (1–24 entries with date, value, flow)."),
    "currency": ("Une seule devise prise en charge, sans conversion. Voir FLOWS.md.",
                 "Use one supported currency, without conversion. See FLOWS.md."),
    "date": ("Dates AAAA-MM-JJ strictement croissantes, une valeur juste avant chaque flux.",
             "Use strictly increasing YYYY-MM-DD dates, one valuation immediately before each flow."),
    "amount": ("Montants en unités de compte au centime, maximum un milliard. Seuls les retraits sont négatifs.",
               "Use amounts in currency units to two decimals, at most one billion. Only withdrawals are negative."),
    "restart": ("Un retrait doit être couvert. Arrête la série au premier solde nul, puis repars séparément.",
                "Cover each withdrawal. End the series at the first zero balance, then start a separate series."),
    "costs": ("Indique les coûts déjà déduits pour chaque période ou omets-les partout.",
              "Give costs already deducted for every period, or omit them throughout."),
}


def register(sub):
    for name, lang, label in (("apports", "fr", "Distinguer nouveaux versements et résultat du portefeuille"),
                              ("flows", "en", "Separate new deposits from portfolio results")):
        parser = sub.add_parser(name, allow_abbrev=False, help=label, description=label)
        parser.set_defaults(language=lang)
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument("--demo", action="store_true", help="Exemple fictif / Fictional example")
        mode.add_argument("--stdin", action="store_true", help="Objet JSON fictif / Fictional JSON object")
        parser.add_argument("--json", action="store_true", help="Résultat JSON / JSON output")


def _day(raw):
    if isinstance(raw, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw):
        try:
            return date.fromisoformat(raw)
        except ValueError:
            pass
    raise QuestionError("date")


def _cents(raw, *, signed=False):
    if type(raw) not in (int, float, str, Decimal) or (type(raw) is int and abs(raw) > 10**9):
        raise QuestionError("amount")
    pattern = (r"-?" if signed else "") + r"(?:0|[1-9][0-9]{0,9})(?:[.,][0-9]{1,2})?"
    if not re.fullmatch(pattern, str(raw)):
        raise QuestionError("amount")
    value = int(Decimal(str(raw).replace(",", ".")) * 100)
    if abs(value) > 10**11:
        raise QuestionError("amount")
    return value


def calculate_flows(data):
    """Integer cents for amounts, exact rational factors until the JSON boundary."""
    if not isinstance(data, dict) or data.keys() != {"currency", "start", "opening", "rows"}:
        raise QuestionError("format")
    currency, rows = data["currency"], data["rows"]
    if not isinstance(currency, str) or currency not in CURRENCIES:
        raise QuestionError("currency")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 24 or not all(isinstance(r, dict) for r in rows):
        raise QuestionError("format")
    day = start = _day(data["start"])
    before = cash = opening = _cents(data["opening"])
    if not opening:
        raise QuestionError("amount")
    has_costs = "costs" in rows[0]
    net = costs = flows = 0
    index = peak = Fraction(1)
    worst = Fraction(0)
    unavailable = None
    periods = []
    for i, row in enumerate(rows):
        if ("costs" in row) != has_costs:
            raise QuestionError("costs")
        if row.keys() - {"costs"} != {"date", "value", "flow"}:
            raise QuestionError("format")
        end = _day(row["date"])
        if end <= day:
            raise QuestionError("date")
        value = _cents(row["value"])
        flow = _cents(row["flow"], signed=True)
        charge = _cents(row["costs"]) if has_costs else 0
        after = value + flow
        if after < 0 or (value == 0 and flow) or (i < len(rows)-1 and after == 0):
            raise QuestionError("restart")
        # 'value' includes every previously deducted charge. Never subtract it twice.
        movement = value - before
        net += movement
        costs += charge
        flows += flow
        cash += flow
        if cash < 0 and unavailable is None:
            unavailable = end.isoformat()
        factor = Fraction(value, before)
        index *= factor
        peak = max(index, peak)
        drawdown = 1 - index / peak
        worst = max(worst, drawdown)
        periods.append(dict(date=end.isoformat(), before=before/100, value=value/100, flow=flow/100,
                            closing=after/100, net=movement/100,
                            costs=charge/100 if has_costs else None,
                            gross=(movement + charge)/100 if has_costs else None,
                            index_level=float(index), total_loss=not index,
                            return_pct=float(100*(factor-1)), twr_pct=float(100*(index-1)),
                            drawdown_pct=float(100*drawdown)))
        day, before = end, after

    shortfall = max(-net, 0)
    cash_reference = dict(closing=cash/100 if unavailable is None else None,
                          net=0 if unavailable is None else None, unavailable_at=unavailable,
                          assumption="same_cash_flows_no_interest_or_cost", savings=None)
    return dict(state="ESTIMATE", version=RELEASE, paper_only=True, synthetic=False, forecast=False,
                currency=currency, opening=opening/100, start=start.isoformat(), end=day.isoformat(),
                days=(day-start).days, rows=periods, flows=flows/100, closing=before/100,
                change=(before-opening)/100, net=net/100, costs=costs/100 if has_costs else None,
                gross=(net+costs)/100 if has_costs else None, cash=cash_reference,
                net_contributions=(opening+flows)/100, shortfall=shortfall/100,
                recovery_pct=(0 if not shortfall else shortfall*100/before if before else None),
                index_level=float(index), total_loss=not index,
                twr_pct=float(100*(index-1)), max_drawdown_pct=float(100*worst),
                index_recovery_pct=float(100*(peak/index-1)) if index else None)


def command(args):
    try:
        data = DEMO if args.demo else read_input(sys.stdin)
        return {**calculate_flows(data), "synthetic": bool(args.demo)}
    except QuestionError as exc:
        reason = exc.reason if exc.reason in ERRORS else "format"
    except (OSError, ValueError, RecursionError, ArithmeticError, TypeError, AttributeError):
        reason = "format"
    return dict(state="INCOMPLETE", version=RELEASE, paper_only=True, synthetic=bool(args.demo),
                reason=reason, message=ERRORS[reason][args.language == "en"])


def answer(result, lang):
    if result["state"] != "ESTIMATE":
        return result["message"]
    r, fr = result, lang == "fr"

    def tr(french, english):
        return french if fr else english

    def number(x, places=2):
        digits = f"{x:.{places}f}".replace("-", "−")
        return digits.replace(".", ",") if fr else digits

    def amount(x):
        return number(x) + " " + r["currency"]

    def pct(x, *, bounded=False):
        if x is None:
            return tr("impossible à partir de zéro", "impossible from zero")
        # A tiny positive remaining value can round to a full loss even in JSON.
        if bounded and not r["total_loss"] and round(abs(x), 4) == 100 and -100 <= x < 0:
            return "> −100 %"
        if bounded and not r["total_loss"] and round(x, 4) == 100 and 0 < x <= 100:
            return "< 100 %"
        if x and (abs(x) < .0001 or abs(x) > 10**9):
            return f"≈ {x:.5e}".replace("-", "−") + " %"
        return ("≈ " if round(x, 4) != x else "") + number(x, 4) + " %"

    lines = [
        tr("Résultat hors versements et retraits", "Result excluding deposits and withdrawals")
        + " · " + amount(r["net"]) + " · " + tr("variation du solde", "balance change")
        + " " + amount(r["change"]),
        f"{r['start']} → {r['end']} · " + tr("solde final − départ − flux net", "closing − opening − net flows")
        + f" = {number(r['closing'])} − {number(r['opening'])} − ({number(r['flows'])}) = {amount(r['net'])}",
    ]
    if r["costs"] is None:
        lines.append(tr("Brut et coûts inconnus. Les valeurs sont déjà nettes des frais prélevés.",
                        "Gross result and costs unknown. Values already include deducted charges."))
    else:
        lines.append(tr("Avant les seuls coûts indiqués", "Before listed charges only")
                     + f" · {amount(r['gross'])} − {amount(r['costs'])} = {amount(r['net'])}")
    if r["shortfall"]:
        lines.append(tr("Pour combler la perte sans nouveau flux ni coût",
                        "To close the loss with no further cash flow or cost")
                     + f" · {amount(r['shortfall'])} · {pct(r['recovery_pct'])}")
    if r["cash"]["unavailable_at"]:
        lines.append(tr("Référence en espèces sans intérêts ni frais, retrait impossible le ",
                        "Cash comparison without interest or fees cannot fund the withdrawal on ")
                     + r["cash"]["unavailable_at"])
    else:
        lines.append(tr("Mêmes flux en espèces, sans intérêts ni frais", "Same flows in cash, no interest or fees")
                     + " · " + amount(r["cash"]["closing"]))
    lines += [
        tr("Aucun taux d’épargne daté. Change et fiscalité non recalculés.",
           "No dated savings rate. FX and taxes are not recalculated."),
        tr("Performance hors effet des flux", "Time-weighted return") + f" · {pct(r['twr_pct'], bounded=r['twr_pct'] < 0)} · "
        + tr("produit des rapports valeur avant flux / solde de début, moins 1",
             "product of pre-flow value / starting balance ratios, minus 1"),
        tr("Repli maximal de l’indice aux dates observées", "Index drawdown at observed dates")
        + f" · {pct(r['max_drawdown_pct'], bounded=True)} · " + tr("hausse du dernier niveau de l’indice au sommet", "rise from the last index level back to the peak")
        + f" · {pct(r['index_recovery_pct'])}",
        tr("Exercice fictif, sans prévision ni conseil financier.",
           "Paper exercise. No forecast or financial advice."),
    ]
    return "\n".join(lines)
