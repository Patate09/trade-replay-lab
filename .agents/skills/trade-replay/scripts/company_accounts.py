"""Period and unit checks for company cards. Never infer a conversion or a missing value."""

import re
from datetime import date
from decimal import Decimal, localcontext

from common import Problem, iso, verify_keys
from local_html import fr

CURRENCIES = frozenset("EUR USD GBP CHF JPY CAD SEK NOK DKK AUD NZD HKD CNY SGD INR BRL PLN".split())
DURATIONS = {"annual": (330, 390, 450), "quarter": (77, 105, 135)}
FIELDS = ("source", "frequency", "start", "end", "currency", "scale", "revenue", "operating_profit")
FORMULAS = {
    "revenue": "Chiffre d’affaires déclaré × multiplicateur",
    "operating_profit": "Résultat d’exploitation déclaré × multiplicateur",
    "margin_pct": "100 × résultat d’exploitation / chiffre d’affaires",
    "growth_pct": "100 × (chiffre d’affaires actuel / chiffre d’affaires antérieur − 1), unités normalisées",
}


SCALES = (1, 1000, 1000000, 1000000000)
MISSING = "Comptes, unité, devise ou montant indisponibles à cette date."
PERIOD_REASON = "Période non comparable à celle de l’année précédente."


def days_between(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def valid_period(frequency, start, end):
    lo, hi, _ = DURATIONS[frequency]
    return lo <= days_between(start, end) + 1 <= hi


def period_comparison(current, previous):
    """The two readers share the same eligibility test before normalizing monetary amounts."""
    gaps = dict(start_distance=None, end_distance=None, duration_difference=None)
    issues = {}
    if current and previous:
        gaps = {key + "_distance": days_between(previous[key], current[key]) for key in ("start", "end")}
        gaps["duration_difference"] = abs(gaps["end_distance"] - gaps["start_distance"])
        if (current["frequency"] != previous["frequency"]
                or not all(valid_period(row["frequency"], row["start"], row["end"]) for row in (current, previous))
                or not 347 <= gaps["start_distance"] <= 383 or not 347 <= gaps["end_distance"] <= 383
                or gaps["duration_difference"] > 10):
            issues["noncomparable_period"] = PERIOD_REASON
        if current["currency"] and previous["currency"] and current["currency"] != previous["currency"]:
            issues["currency_change"] = "Devises différentes, aucune conversion."
    if any(row and (row["currency"] not in CURRENCIES or type(row["scale"]) is not int
                    or row["scale"] not in SCALES) for row in (current, previous)):
        issues["unit_unknown"] = MISSING
    default = None if current and previous else MISSING
    return dict(**gaps, issues=issues, reason=next(iter(issues.values()), default))


def sales_growth(current, previous, comparison):
    """Amounts must already be in the declared monetary unit, without any implicit FX."""
    if comparison["reason"] or current is None or previous is None:
        return None, comparison["reason"] or MISSING
    if previous <= 0:
        return None, "Chiffre d’affaires antérieur nul ou négatif."
    with localcontext() as ctx:
        ctx.prec = 100
        value = 100 * (Decimal(str(current)) - Decimal(str(previous))) / Decimal(str(previous))
        return value.quantize(Decimal("0.0001")), None


def currency(value):
    if value is not None and (not isinstance(value, str) or value not in CURRENCIES):
        raise Problem("Devise ou sous-unité non prise en charge. Indiquer null si incertaine.")
    return value


def amount(value):
    if value is None:
        return None
    if not re.fullmatch(r"-?[0-9]{1,24}(?:\.[0-9]{1,12})?", str(value)):
        raise Problem("Montant comptable décimal invalide")
    return Decimal(str(value))


def statement(row, lookup):
    if row is None:
        return None
    verify_keys(row, FIELDS, FIELDS)
    source = lookup(row["source"])
    if source is None:
        return None
    start, end = iso(row["start"]), iso(row["end"])
    scale = row["scale"]
    if scale is not None and (type(scale) is not int or scale not in SCALES):
        raise Problem("Multiplicateur comptable non pris en charge")
    if row["frequency"] not in ("annual", "quarter"):
        raise Problem("Fréquence comptable invalide")
    if not valid_period(row["frequency"], start, end) or end > source["published_at"][:10]:
        raise Problem("Période comptable incompatible avec la fréquence ou la date de publication")
    currency(row["currency"])
    for k in ("revenue", "operating_profit"):
        amount(row[k])
    return dict(row)


def metrics(current, prior, as_of, flags):
    def normalized(row, key):
        if not row or not row["currency"] or not row["scale"] or row[key] is None:
            return None
        return amount(row[key]) * row["scale"]

    def metric(key, value, reason=None):
        rows = (current, prior) if key == "growth_pct" else (current,)
        unit = "%" if key.endswith("_pct") else current["currency"] if current else None
        result = dict(as_of=as_of, formula=FORMULAS[key], value=None, unit=unit,
                      display="indisponible", reason=reason,
                      periods=[{k: row[k] for k in ("start", "end", "frequency")} for row in rows if row],
                      sources=[row["source"] for row in rows if row])
        if value is not None:
            if unit == "%":
                value = value.quantize(Decimal("0.0001"))
            number = format(value, "f")
            if "." in number:
                number = number.rstrip("0").rstrip(".")
            if not value:
                number = "0"
            result.update(value=number, display=fr(number)+" "+unit, reason=None)
        return result

    if current and days_between(current["end"], as_of[:10]) > DURATIONS[current["frequency"]][2]:
        flags.add("stale_accounts")
    if not current:
        flags.add("accounts_unknown")
    comparison = period_comparison(current, prior)
    flags.update(comparison["issues"])
    with localcontext() as ctx:
        ctx.prec = 100
        sales = normalized(current, "revenue")
        profit = normalized(current, "operating_profit")
        old = normalized(prior, "revenue")
        missing = MISSING
        margin = 100 * profit / sales if profit is not None and sales is not None and sales > 0 else None
        growth, reason = sales_growth(sales, old, comparison)
        result = {
            "revenue": metric("revenue", sales, missing),
            "operating_profit": metric("operating_profit", profit, missing),
            "margin_pct": metric("margin_pct", margin, "Chiffre d’affaires non positif, montant ou unité manquants."),
            "growth_pct": metric("growth_pct", growth, reason),
        }
    if any(x["value"] is None for x in result.values()):
        flags.add("incomplete_metrics")
    return result
