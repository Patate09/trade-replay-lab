"""Compare unremunerated EUR cash and a declared simple rate. No clock or network access."""

import math
import re
from datetime import date
from decimal import Context, Decimal, localcontext
from urllib.parse import urlsplit

from basis import public_source
from common import Problem, iso


_DATES = ("published", "valid_from", "valid_until", "value_from", "value_until")
_FIELDS = frozenset((*_DATES, "currency", "source", "annual_pct", "tax_pct", "fees_eur"))
_NONPUBLIC = {"arpa", "corp", "example", "home", "internal", "intranet", "invalid", "lan", "local",
              "localdomain", "localhost", "onion", "private", "test"}


def _day(value):
    return date.fromisoformat(iso(value))


def _number(value, *, capital=False, percent=False):
    if type(value) is str and not capital:
        if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", value):
            raise ValueError
    elif type(value) not in (Decimal, int, float):
        raise ValueError
    number = Decimal(str(value)) if type(value) is float else Decimal(value)
    if not number.is_finite() or number < 0 or (capital and not number) or (percent and number > 100):
        raise ValueError
    return number or Decimal(0)


def _json_number(value):
    result = float(value)
    if not math.isfinite(result) or (value and not result):
        raise ValueError
    return result


def _source(value):
    """Validate a public-looking DNS name syntactically. Never resolve it or fetch the document."""
    if not isinstance(value, str) or not public_source(value) or value == "SYNTHETIC":
        raise ValueError
    host = urlsplit(value).hostname
    labels = host.split(".")
    if (len(host) > 253 or not re.fullmatch(r"[a-z]{2,63}", labels[-1]) or labels[-1] in _NONPUBLIC
            or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)
            or re.search(r'[?#<>"\x7f\ud800-\udfff]|%(?![0-9a-fA-F]{2})', value)):
        raise ValueError
    return value


def _savings(capital, start, end, rate):
    if rate is None:
        return None, "missing_rate"
    if type(rate) is not dict or rate.keys() - _FIELDS:
        return None, "invalid_rate"
    if any(rate.get(key) in (None, "") for key in _FIELDS):
        return None, "incomplete_rate"
    if rate["currency"] != "EUR":
        return None, "invalid_rate"

    source = _source(rate["source"])
    annual = _number(rate["annual_pct"], percent=True)
    tax = _number(rate["tax_pct"], percent=True)
    fees = _number(rate["fees_eur"])
    published, first, last, value_from, value_until = (_day(rate[key]) for key in _DATES)
    if first > last or value_from > value_until:
        return None, "invalid_rate"
    # Rate validity dates are inclusive. End and value_until are exclusive.
    if (published > start or first > start or (end - last).days > 1
            or value_from < start or value_until > end):
        return None, "out_of_date"

    days = (value_until - value_from).days
    with localcontext(Context(prec=50)):
        # A common denominator keeps an exact tie at zero even when interest repeats in decimal.
        divisor = 365 * 100
        gross = capital * annual * days
        withheld = gross * tax / 100
        net = (gross - withheld - fees * divisor) / divisor
        interest, tax_eur = gross / divisor, withheld / divisor
    return {
        "currency": "EUR", "source": source, **{key: rate[key] for key in _DATES},
        "annual_pct": _json_number(annual), "tax_pct": _json_number(tax), "fees_eur": _json_number(fees),
        "days": days, "convention": "ACT/365 simple", "interest": _json_number(interest),
        "tax_eur": _json_number(tax_eur), "net": _json_number(net),
    }, None


def compare(capital, start, end, rate=None):
    """Compare [start, end) for 1–366 days. Missing or unusable rates leave only cash priced."""
    try:
        principal = _number(capital, capital=True)
        amount = _json_number(principal)
        first, stop = _day(start), _day(end)
        days = (stop - first).days
        if not 1 <= days <= 366:
            raise ValueError
    except (ValueError, ArithmeticError):
        raise Problem("Capital EUR positif et période de 1 à 366 jours attendus") from None
    try:
        savings, unavailable = _savings(principal, first, stop, rate)
    except (ValueError, ArithmeticError):
        savings, unavailable = None, "invalid_rate"
    return {
        "capital": amount, "currency": "EUR", "start": start, "end": end, "days": days,
        "cash_net": 0, "savings": savings, "unavailable": unavailable,
    }
