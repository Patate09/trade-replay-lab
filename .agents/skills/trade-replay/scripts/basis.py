"""Dated declarations. No online verification, no automatic inference of tax residence."""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import urlsplit

from common import Problem, iso, verify_keys


DECLARATIONS = ("fees", "tax", "fx_entry", "fx_exit", "limits", "execution")
DATES = ("effective_from", "effective_until", "consulted_on", "next_review")
EXCLUSIONS = {"tax", "fx", "market_fees", "regulatory", "custody", "withholding", "gains",
              "withdrawal", "network", "rounding", "clearing", "other"}


def public_source(value):
    """Allow a public reference, never credentials, tracking parameters or free text."""
    if value in ("", None, "SYNTHETIC"):
        return value or None
    if (not isinstance(value, str) or len(value) > 512 or "\\" in value or "@" in value
            or any(c.isspace() or ord(c) < 32 for c in value)):
        raise Problem("Source publique invalide")
    try:
        parts = urlsplit(value)
        if (parts.scheme == "https" and parts.hostname and "." in parts.hostname
                and parts.netloc.lower() == parts.hostname and not parts.query and not parts.fragment):
            return value
    except ValueError:
        pass
    raise Problem("Source publique HTTPS sans paramètres attendue")


def validate_dates(item):
    for k in DATES:
        if item.get(k) is not None:
            iso(item[k])
    for start, end in (("effective_from", "effective_until"), ("consulted_on", "next_review")):
        if item.get(start) and item.get(end) and item[start] > item[end]:
            raise Problem("Période de validité ou de revue inversée")


def declarations(raw):
    verify_keys(raw, DECLARATIONS)
    for name, item in raw.items():
        if name in ("fees", "tax"):
            fields = (*DATES, "source", "scope", "version", "excluded")
            verify_keys(item, (*fields, "jurisdiction") if name == "tax" else fields)
            validate_dates(item)
            for key, pattern in (("scope", r"[A-Z][A-Z_0-9-]{1,39}"), ("version", r"[A-Za-z0-9_.-]{1,32}"),
                                 ("jurisdiction", r"[A-Z]{2}")):
                if item.get(key) is not None and (
                    not isinstance(item[key], str) or not re.fullmatch(pattern, item[key])
                ):
                    raise Problem(f"Déclaration {key} invalide")
            xs = item.get("excluded", [])
            if not isinstance(xs, list) or not all(isinstance(x, str) and x in EXCLUSIONS for x in xs):
                raise Problem("Catégorie de frais exclus invalide")
        else:
            verify_keys(item, ("as_of", "source") if name.startswith("fx_") else ("as_of",))
            if item.get("as_of") is not None:
                iso(item["as_of"])
        public_source(item.get("source"))
    return raw


def terms(item, day, *, today=None):
    """Consultation, applicability and local maintenance have distinct clocks."""
    checked = item.get("consulted_on")
    today = today or date.today().isoformat()
    first, last = item.get("effective_from"), item.get("effective_until")
    review = item.get("next_review")
    issues = []
    if not day:
        issues.append("scenario_undated")
    if not first:
        issues.append("unknown_effect")
    elif day and day < first:
        issues.append("future")
    if not last:
        issues.append("unknown_end")
    elif day and day > last:
        issues.append("expired")
    if not checked:
        issues.append("consultation_missing")
    elif checked > today or (day and checked > day):
        issues.append("retrospective")
    if not review:
        issues.append("review_missing")
    elif today >= review or (day and day >= review):
        issues.append("review_due")
    source = item.get("source") or item.get("url")
    if not source or not item.get("version") or not item.get("scope"):
        issues.append("reference_incomplete")
    if source == "SYNTHETIC":
        issues.append("synthetic")
    if "excluded" not in item or item.get("excluded"):
        issues.append("incomplete_coverage")
    return {
        "source": source, "checked": checked, "review_as_of": today if checked or review else None,
        **{k: item.get(k) for k in (*DATES, "version", "scope", "excluded")},
        "issues": issues,
    }


def dated(item, day, require_source=False):
    issues = []
    stamp = item.get("as_of")
    if stamp != day:
        issues.append("missing" if not stamp else ("future" if stamp > day else "stale"))
    if require_source and not item.get("source"):
        issues.append("source_missing")
    if item.get("source") == "SYNTHETIC":
        issues.append("synthetic")
    return {**item, "issues": issues}


def assess_basis(raw, day, market, costs, schedule, checked_for):
    cautions = []
    fees = schedule or terms(raw.get("fees", {}), day)
    if schedule or fees["issues"] or checked_for != day:
        cautions.append("terms_unconfirmed")
    declaration = raw.get("tax", {})
    tax = terms(declaration, day)
    jurisdiction = declaration.get("jurisdiction")
    if not jurisdiction or jurisdiction in ("XX", "ZZ"):
        tax["issues"].append("jurisdiction_unknown")
    if tax["issues"]:
        cautions.append("tax_unconfirmed")
    if not market.price_unit:
        cautions.append("unit_unknown")
    fx = {}
    for key, rate in (("fx_entry", costs.per_base), ("fx_exit", costs.sale_rate)):
        if costs.quote == costs.base:
            detail = {"source": "IDENTITY", "as_of": day, "issues": []}
        else:
            detail = dated(raw.get(key, {}), day, True)
            if key == "fx_exit" and costs.exit_per_base is None:
                detail["issues"].append("constant_assumed")
        fx[key] = {**detail, "per_base": rate}
    if any(p["issues"] for p in fx.values()):
        cautions.append("fx_unconfirmed")
    assumptions = {k: dated(raw.get(k, {}), day) for k in ("limits", "execution")}
    cautions.extend(k + "_undated" for k, v in assumptions.items() if v["issues"])
    return {
        "status": "conditional" if cautions else "documented",
        "date": day, "base": costs.base, "quote": costs.quote, "price_unit": market.price_unit,
        "fees": fees, **fx, "conversion_bps": costs.fx_bps,
        "tax": {**tax, "jurisdiction": jurisdiction, "per_leg_bps": costs.tax_bps,
                "cap_per_leg_base": costs.tax_cap_base, "buy_levy_bps": costs.buy_levy_bps,
                "sell_levy_bps": costs.sell_levy_bps, "personal_tax_modelled": False},
        **assumptions,
    }, cautions
