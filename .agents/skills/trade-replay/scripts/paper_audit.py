"""Descriptive checks on anonymous, sequential paper closes. No file or journal input."""
from __future__ import annotations

import re
import sys
from decimal import Decimal, localcontext

from common import RELEASE, Problem
from fee_question import MESSAGES, QuestionError
from fee_receipt import digits
from paper_series import DEMO as SERIES_DEMO, ERRORS as SERIES_ERRORS, FIELDS, calculate_series
from trade_brief import LIMIT, decimal, read_input


DEMO = {**SERIES_DEMO, "split_after": 2}
OPTIONS = {"split_after", "extra_cost_per_close"}
CURRENCIES = ("EUR", "USD", "GBP", "CHF", "CAD")
SMALL_SAMPLE = 30  # Display reminder only. It never makes a larger sample conclusive.
ERRORS = {
    **MESSAGES, **SERIES_ERRORS,
    "audit_input": ("Donne une série fictive EUR ou currency et closes dans un seul objet JSON anonyme. "
                    "Voir robustesse --demo.",
                    "Provide a fictional EUR series or currency and closes in one anonymous JSON object. "
                    "See robustness --demo."),
    "unit": ("Indique une seule devise commune au compte et aux cours parmi EUR, USD, GBP, CHF et CAD.",
             "Use one account and quote currency from EUR, USD, GBP, CHF and CAD."),
    "close": ("Chaque clôture exige gross et soit costs, soit les deux montants entry_costs et exit_costs.",
              "Each close needs gross and either costs or both entry_costs and exit_costs."),
    "amount": ("Montants en unités de la devise, six décimales au plus avec un point, sans exposant. "
               "Maximum absolu 1 000 000 000. Seul gross peut être négatif.",
               "Use currency units with up to six decimal places, a decimal point and no exponent. "
               "Maximum absolute amount 1,000,000,000. Only gross may be negative."),
    "split": ("Fixe split_after avant l’analyse. Donne un entier laissant au moins une clôture de chaque côté.",
              "Set split_after before analysis. Use an integer leaving at least one close on each side."),
}


def register(sub):
    for name, lang, label in (("robustesse", "fr", "Mesurer la dépendance au meilleur résultat sur papier"),
                              ("robustness", "en", "Check reliance on the best paper close")):
        p = sub.add_parser(name, allow_abbrev=False, help=label, description=label)
        p.set_defaults(language=lang)
        mode = p.add_mutually_exclusive_group(required=True)
        mode.add_argument("--demo", action="store_true", help="Exemple fictif / Fictional example")
        mode.add_argument("--stdin", action="store_true", help="Un objet JSON anonyme / One anonymous JSON object")
        p.add_argument("--json", action="store_true", help="Résultat JSON / JSON output")


def _amount(value, *, signed=False):
    if type(value) not in (str, int, float, Decimal):
        raise QuestionError("amount")
    # A Python float may stringify a millionth in scientific notation. JSON exponents
    # have already been rejected by read_input, and strings must use fixed point.
    text = format(decimal(value), "f") if type(value) is float else str(value)
    if not re.fullmatch(r"-?[0-9]{1,10}(?:\.[0-9]{1,6})?", text):
        raise QuestionError("amount")
    amount = Decimal(text)
    if abs(amount) > LIMIT or (amount < 0 and not signed):
        raise QuestionError("amount")
    return amount or Decimal(0)


def _declared(close):
    if not isinstance(close, dict):
        raise QuestionError("close")
    if close.keys() == {"gross", "costs"}:
        fees = dict(cost_basis="declared_total", costs=_amount(close["costs"]))
    elif close.keys() == {"gross", "entry_costs", "exit_costs"}:
        entry, exit_ = _amount(close["entry_costs"]), _amount(close["exit_costs"])
        fees = dict(cost_basis="declared_by_side", entry_costs=entry, exit_costs=exit_, costs=entry + exit_)
    else:
        raise QuestionError("close")
    return dict(gross=_amount(close["gross"], signed=True), **fees)


def _measure(rows, extra, *, trace=False):
    """Rebase each segment at zero. Never select a split, reorder closes or round a sign."""
    n = len(rows)
    gross = costs = total = peak = drawdown = run_loss = largest_run_loss = Decimal(0)
    run = longest = 0
    nets = []
    for row in rows:
        before, charges = decimal(row["gross"]), decimal(row["costs"]) + extra
        net = before - charges
        nets.append(net)
        gross += before
        costs += charges
        total += net
        peak = max(peak, total)
        drawdown = max(drawdown, peak - total)
        if trace:
            row.update(net=net, cumulative_net=total, drawdown=peak - total)
        if net < 0:
            run += 1
            run_loss -= net
            longest = max(longest, run)
            largest_run_loss = max(largest_run_loss, run_loss)
        else:
            run, run_loss = 0, Decimal(0)

    gains = sum((x for x in nets if x > 0), Decimal(0))
    losses = gains - total
    best = max(nets)
    mean = total / n
    # Descriptive population deviation. The numerator is exact even for near-identical large closes.
    variance = (n * sum(x * x for x in nets) - total * total) / (n * n)
    return dict(count=n, gross=gross, costs=costs, net=total,
                positive_gross=sum(r["gross"] > 0 for r in rows),
                positive_net=sum(x > 0 for x in nets), ties=nets.count(0), losses=sum(x < 0 for x in nets),
                gross_winners_not_positive_net=sum(r["gross"] > 0 and x <= 0 for r, x in zip(rows, nets)),
                mean_net=mean, net_stddev=variance.sqrt(), max_drawdown=drawdown,
                longest_loss_streak=longest, largest_streak_loss=largest_run_loss,
                best_net=best, best_count=nets.count(best), net_without_best=total - best,
                depends_on_best=total - best <= 0 if total > 0 else None,
                sum_net_gains=gains, sum_net_losses_abs=losses,
                profit_factor=gains / losses if losses else None,
                extra_cost_to_erase_per_close=mean if total > 0 else None, small_sample=n < SMALL_SAMPLE)


def _comparison(rows, after, extra):
    if after is None:
        return None
    initial = _measure(rows[:after], extra)
    control = _measure(rows[after:], extra)
    change = control["max_drawdown"] - initial["max_drawdown"]
    return dict(after=after, initial=initial, control=control, drawdown_change=change, drawdown_worsened=change > 0)


def _numbers(data):
    """Keep JSON numeric fields and preserve exact monetary sums too if a float loses a decimal."""
    if isinstance(data, list):
        return [_numbers(item) for item in data]
    if not isinstance(data, dict):
        return data
    out = {}
    for key, value in data.items():
        if isinstance(value, Decimal):
            out[key] = float(value)
            if value.as_tuple().exponent >= -6 and decimal(out[key]) != value:
                out.setdefault("exact_amounts", {})[key] = format(value, "f")
        else:
            out[key] = _numbers(value)
    return out


def calculate_audit(data):
    if not isinstance(data, dict):
        raise QuestionError("audit_input")
    fields = data.keys() - OPTIONS
    if fields == FIELDS:
        series = calculate_series({key: data[key] for key in FIELDS})
        rows, currency = series["rows"], series["currency"]
        source = dict(mode="series", scope=series["scope"], tariff=series["tariff"])
    elif fields == {"currency", "closes"}:
        currency, closes = data["currency"], data["closes"]
        if currency not in CURRENCIES:
            raise QuestionError("unit")
        if not isinstance(closes, list) or not 1 <= len(closes) <= 100:
            raise QuestionError("count")
        rows = [_declared(close) for close in closes]
        source = dict(mode="declared", scope="declared_costs_only", tariff=None)
    else:
        raise QuestionError("audit_input")

    after = data.get("split_after")
    if "split_after" in data and (type(after) is not int or not 1 <= after < len(rows)):
        raise QuestionError("split")
    with localcontext() as ctx:
        ctx.prec = 48
        base = _measure(rows, Decimal(0), trace=True)
        split = _comparison(rows, after, Decimal(0))
        stress = None
        if "extra_cost_per_close" in data:
            extra = _amount(data["extra_cost_per_close"])
            stress = dict(extra_cost_per_close=extra, additional_costs=extra * len(rows),
                          split=_comparison(rows, after, extra), **_measure(rows, extra))
        return _numbers(dict(state="ESTIMATE", version=RELEASE, paper_only=True, synthetic=False,
                             currency=currency, account=currency, quote=currency, per_base=1,
                             sequential=True, compounded=False, forecast=False,
                             rows=rows, split=split, stress=stress, **source, **base))


def command(args):
    data = None
    try:
        data = DEMO if args.demo else read_input(sys.stdin)
        return {**calculate_audit(data), "synthetic": bool(args.demo)}
    except QuestionError as exc:
        reason = exc.reason
        if reason == "input" and isinstance(data, dict) and "trades" in data:
            reason = "trade"
        elif reason in ("input", "brief_input", "series_input"):
            reason = "audit_input"
    except Problem:
        reason = "range"
    except (OSError, ValueError, TypeError, RecursionError, ArithmeticError, AttributeError):
        reason = "audit_input"
    message = ERRORS.get(reason, ERRORS["audit_input"])[args.language == "en"]
    return dict(state="INCOMPLETE", version=RELEASE, paper_only=True, synthetic=bool(args.demo),
                reason=reason, message=message)


def answer(result, lang):
    if result["state"] != "ESTIMATE":
        return result["message"]
    fr = lang == "fr"
    currency = result["currency"]

    def tr(french, english):
        return french if fr else english

    def amount(key, row=result):
        value = decimal(row.get("exact_amounts", {}).get(key, row[key]))
        precision = 2 if key == "net_stddev" and abs(value) >= 1 else 8
        raw = digits(value, fr, precision=precision)
        if currency == "EUR":
            raw = raw + " €" if fr else "€" + raw
        else:
            raw += " " + currency
        return ("−" if value < 0 else "") + raw

    def totals(row):
        return (f"{amount('gross', row)} " + tr("brut", "gross") + f" − {amount('costs', row)} "
                + tr("de coûts", "costs") + f" = {amount('net', row)} net")

    if result["depends_on_best"] is None:
        verdict = tr("La série ne dégage aucun excédent net.", "The series has no net surplus.")
    elif result["depends_on_best"]:
        verdict = tr("Le retrait d’une seule clôture suffit à effacer l’excédent net.",
                     "Removing a single close would wipe out the net surplus.")
    else:
        verdict = tr("Le net reste positif sans le meilleur résultat.",
                     "The net stays positive after removing one best close.")
    factor = result["profit_factor"]
    ratio = (tr("indéfini sans perte nette", "undefined without net losses") if factor is None
             else "≈ " + format(factor, ".8g").replace(".", "," if fr else "."))
    n = result["count"]
    lines = [
        tr("Sur papier", "On paper") + " · " + verdict,
        f"{n} " + (tr("clôture", "close") if n == 1 else tr("clôtures", "closes")) + " · " + totals(result),
        tr("Gains bruts", "Gross wins") + f" {result['positive_gross']}/{n} · "
        + tr("gains nets", "net wins") + f" {result['positive_net']}/{n} · "
        + tr("nets nuls", "net ties") + f" {result['ties']} · " + tr("pertes nettes", "net losses")
        + f" {result['losses']} · " + tr("gains bruts effacés", "gross wins erased")
        + f" {result['gross_winners_not_positive_net']}",
        tr("Meilleur net", "Best net") + f" {amount('best_net')} × {result['best_count']} · "
        + tr("net après retrait d’une seule occurrence", "net after removing just one occurrence")
        + f" {amount('net_without_best')}",
        tr("Net moyen", "Mean net") + f" ≈ {amount('mean_net')} · "
        + tr("écart-type", "standard deviation") + f" ≈ {amount('net_stddev')} · "
        + tr("facteur de profit", "profit factor") + f" {ratio}",
        tr("Recul maximal du net cumulé aux clôtures", "Maximum cumulative net drawdown at closes")
        + f" {amount('max_drawdown')} · " + tr("pertes en cours de position inconnues", "intratrade losses unknown"),
        tr("Pertes consécutives · nombre maximal", "Losing streaks · longest run") + f" {result['longest_loss_streak']} · "
        + tr("montant maximal", "largest loss") + f" {amount('largest_streak_loss')}",
    ]
    if result["extra_cost_to_erase_per_close"] is not None:
        lines.append(tr("Surcoût moyen par clôture qui annulerait l’excédent",
                        "Average extra cost per close that would erase the surplus")
                     + f" ≈ {amount('extra_cost_to_erase_per_close')}")
    split = result["split"]
    if split:
        for label, row in ((tr("Début", "Initial"), split["initial"]), (tr("Contrôle", "Control"), split["control"])):
            lines.append(f"{label} (n={row['count']}) · " + totals(row) + " · "
                         + tr("recul maximal", "max drawdown") + f" {amount('max_drawdown', row)}")
        change = split["drawdown_change"]
        trend = (tr("augmente", "increases") if change > 0 else tr("diminue", "decreases") if change < 0
                 else tr("reste identique", "is unchanged"))
        lines.append(tr("Le recul maximal en contrôle ", "Control drawdown ") + trend + ". "
                     + tr("Chaque segment repart de zéro.", "Each segment starts at zero."))
    else:
        lines.append(tr("Aucune coupure fixée avant l’analyse. Pas de comparaison chronologique.",
                        "No preset split. No chronological comparison."))
    stress = result["stress"]
    if stress:
        lines.append(tr("Surcoût fictif", "Hypothetical extra cost") + f" {amount('extra_cost_per_close', stress)} "
                     + tr("par clôture", "per close") + " · " + totals(stress) + " · "
                     + tr("gains nets", "net wins") + f" {stress['positive_net']}/{n} · "
                     + tr("recul maximal", "max drawdown") + f" {amount('max_drawdown', stress)}")
    if result["small_sample"] or (split and (split["initial"]["small_sample"] or split["control"]["small_sample"])):
        lines.append(tr("Petit échantillon dans la série ou un segment. Interprétation fragile.",
                        "Small sample in the series or a segment. Interpret with caution."))
    lines.append(tr("Clôtures successives sans capitalisation. Aucune prévision. Compte et cours en ",
                    "Consecutive closes without compounding. No forecast. Account and quotes in ")
                 + currency + tr(", sans change.", ", no FX."))
    tariff = result["tariff"]
    if tariff:
        stamp = tr("Effet", "Effective") if tariff["effective_from"] else tr("Édition", "Edition")
        lines.extend([
            tr("Courtage en ligne seul. Taxes, écart de prix, glissement et autres frais exclus.",
               "Online brokerage only. Taxes, spread, slippage and other fees excluded."),
            f"{tariff['id']} · {stamp} {tariff['dated']} · " + tr("Consultation", "Consulted")
            + f" {tariff['consulted_on']} · " + tr("révision prévue", "review due") + f" {tariff['review_due']} · "
            + tr("tarif à vérifier", "verify terms") + f" · {tariff['url']}",
        ])
        if set(tariff["issues"]) & {"review_due", "review_missing", "retrospective", "expired"}:
            lines.append(tr("Révision du barème nécessaire avant toute interprétation.",
                            "Review the dated terms before interpreting these amounts."))
        if any(r["exit"] == 0 for r in result["rows"]):
            lines.append(tr("À zéro, aucune récupération ni revente.", "At zero, no recovery or resale."))
    else:
        lines.append(tr("Coûts déclarés par hypothèse, sans barème. Taxes et glissement uniquement si déjà inclus.",
                        "Assumed declared costs, no tariff. Taxes and slippage only if already included."))
    lines.append(tr("Fiscalité personnelle inconnue. Comparaison passive indisponible sans horizon ni taux daté.",
                    "Personal taxation unknown. No passive comparison without a horizon and dated rate."))
    return "\n".join(lines)
