"""Passive comparison of actual intraday holding periods, from frozen dated assumptions."""

from collections import defaultdict
from datetime import date, timedelta
from math import fsum

from common import Problem, minutes, packed
from economics import excess
from engine import Savings


def assumption(row):
    saved = row["savings"]
    if not saved:
        return None
    return {k: saved.get(k) for k in Savings.__annotations__}


def rate_issues(raw, day, base):
    if not raw:
        return ["savings_missing"]
    try:
        rate = Savings.parse(raw)
    except Problem:
        return ["savings_invalid"]
    issues = []
    if not rate.source or not rate.as_of or rate.annual_pct is None or not rate.accrual:
        issues.append("savings_missing")
    if rate.currency != base:
        issues.append("savings_currency")
    if rate.as_of and rate.as_of > day:
        issues.append("savings_future")
    if rate.valid_until and rate.valid_until < day:
        issues.append("savings_expired")
    if rate.tax_pct is None or rate.fees_base is None or (rate.source != "SYNTHETIC" and (
            not rate.jurisdiction or (not rate.valid_until and rate.as_of != day))):
        issues.append("savings_partial")
    return issues


def day_reference(day, rows):
    """Sweep half-open time intervals. A same-time exit frees capital before the next entry."""
    changes = defaultdict(list)
    rates, zones, flows = {}, set(), []
    base = rows[0]["base"]
    issues = []
    for row in rows:
        rate = assumption(row)
        rates[packed(rate)] = rate
        zones.add(row["timezone"])
        for leg in ("entry", "exit"):
            stamp = row["opened_at" if leg == "entry" else "closed_at"]
            changes[stamp].append((leg, row))
            flows.append({"id": row["id"], "at": stamp, "leg": leg,
                          "amount": -row["debit"] if leg == "entry" else row["credit"]})
    flows.sort(key=lambda f: (f["at"], f["leg"] == "entry", f["id"]))
    active, segments = {}, []
    times = sorted(changes)
    for n, stamp in enumerate(times):
        for leg, row in changes[stamp]:
            if leg == "entry":
                active[row["id"]] = row
            else:
                active.pop(row["id"])
        if not active or n == len(times) - 1:
            continue
        end = times[n+1]
        capital = fsum(x["debit"] for x in active.values())
        capacity = min(x["cash_limit"] for x in active.values())
        if excess(capital, capacity):
            issues.append("cash_inconsistent")
        segments.append({"start": stamp, "end": end, "minutes": minutes(end[-5:]) - minutes(stamp[-5:]),
                         "capital": capital, "ids": sorted(active)})
    if len(zones) != 1:
        issues.append("timezone_conflict")
    if len(rates) != 1:
        issues.append("conflicting_rates")
    for raw in rates.values():
        issues.extend(rate_issues(raw, day, base))
    rate = next(iter(rates.values())) if len(rates) == 1 else None
    exposure = fsum(x["capital"] * x["minutes"] for x in segments)
    gross = tax = fees = net = value_from = None
    if not issues or set(issues) == {"savings_partial"}:
        if rate["accrual"] == "next_day":
            gross = 0.0
            value_from = (date.fromisoformat(day) + timedelta(days=1)).isoformat() + "T00:00"
        else:
            gross = exposure * rate["annual_pct"] / 100 / 525600
            value_from = times[0]
        if not issues:
            fees = rate["fees_base"]
            tax = gross * rate["tax_pct"] / 100
            net = gross - tax - fees
    return {
        "date": day, "base": base, "timezones": sorted(zones), "flows": flows, "segments": segments,
        "rate": rate, "value_from": value_from, "value_through": times[-1], "issues": sorted(set(issues)),
        "capital_minutes": exposure, "peak_capital": max(x["capital"] for x in segments),
        "gross_interest": gross, "fees_base": fees, "tax_base": tax, "net_interest": net,
    }


def passive(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["date"]].append(row)
    days = [day_reference(k, groups[k]) for k in sorted(groups)]

    def total(field):
        if any(day[field] is None for day in days):
            return None
        return fsum(day[field] for day in days)

    net = total("net_interest")
    return {
        "days": days, "peak_capital": max(day["peak_capital"] for day in days),
        "capital_minutes": total("capital_minutes"), "cash_net": 0.0, "net_interest": net,
        "gross_interest": total("gross_interest"), "fees_base": total("fees_base"), "tax_base": total("tax_base"),
        "net_minus_savings": fsum(x["net"] for x in rows) - net if net is not None else None,
        "formula": "Somme des débits actifs × minutes × taux annuel en % ÷ 100 ÷ 525 600. "
                   "Si la date de valeur tombe le lendemain, l’intérêt brut est nul. "
                   "Taxe d’épargne et frais fixes déduits une fois par journée et devise.",
    }
