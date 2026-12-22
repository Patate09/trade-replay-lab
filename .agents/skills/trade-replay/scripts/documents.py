"""Read local public filings. Never equate a period end or a transaction date with publication."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, is_zipfile, BadZipFile

from common import Problem, iso, number, strictly_json
from company_accounts import CURRENCIES, days_between, period_comparison, sales_growth, valid_period

METRICS = {
    "sales": ("USD", ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet")),
    "gross_profit": ("USD", ("GrossProfit",)),
    "operating_profit": ("USD", ("OperatingIncomeLoss",)),
    "net_profit": ("USD", ("NetIncomeLoss", "ProfitLoss")),
    "diluted_eps": ("USD/shares", ("EarningsPerShareDiluted",)),
    "diluted_shares": ("shares", ("WeightedAverageNumberOfDilutedSharesOutstanding",)),
    "research": ("USD", ("ResearchAndDevelopmentExpense",)),
    "cash_from_operations": ("USD", ("NetCashProvidedByUsedInOperatingActivities",)),
    "capex": ("USD", ("PaymentsToAcquirePropertyPlantAndEquipment",)),
}


def growth(x, prev):
    if prev is None or prev <= 0 or x is None:
        return None
    return round(100 * (x / prev - 1), 3)


def statements(path, before, annual=False):
    """Use only quarterly or annual durations actually reported. No reconstructed quarters."""
    d = strictly_json(path, max_bytes=80_000_000)
    cutoff = iso(before)
    us = d.get("facts", {}).get("us-gaap", {})
    frequency = "annual" if annual else "quarter"
    by_date = defaultdict(dict)
    for metric, (unit, fields) in METRICS.items():
        for priority, key in enumerate(fields):
            for reported, series in us.get(key, {}).get("units", {}).items():
                # Keep each supported currency separate. Shares have no monetary denomination.
                currency = reported.split("/")[0] if unit != "shares" else None
                if unit == "shares":
                    if reported != unit:
                        continue
                elif currency not in CURRENCIES or reported != unit.replace("USD", currency):
                    continue
                for row in series:
                    if row.get("form") not in {"10-Q", "10-Q/A", "10-K", "10-K/A"} or not row.get("start"):
                        continue
                    start, end, filed = [iso(row[k]) for k in ("start", "end", "filed")]
                    if filed >= cutoff or end > filed or not valid_period(frequency, start, end):
                        continue
                    if type(row.get("scale", 1)) is not int or row.get("scale", 1) != 1:
                        raise Problem("Montants US GAAP attendus dans l’unité publiée, sans multiplicateur")
                    value = number(row["val"])
                    entry = {
                        "value": row["val"] if type(row["val"]) is int else value,
                        "filed": filed, "accession": str(row["accn"]), "tag": key,
                        "form": row["form"], "unit": reported,
                    }
                    group = by_date[start, end, currency]
                    prev = group.get(metric)
                    if not prev or (filed, -priority) > (prev["filed"], -fields.index(prev["tag"])):
                        group[metric] = entry
    periods = []
    for (start, end, currency), facts in sorted(by_date.items(), key=lambda p: (p[0][1], p[0][0], p[0][2] or "")):
        if "sales" not in facts:
            continue
        facts = {**facts, **by_date.get((start, end, None), {})}
        vals = {k: x["value"] for k, x in facts.items()}
        for name in ("operating_profit", "gross_profit", "net_profit"):
            if name in vals and vals["sales"] > 0:
                vals[name + "_margin_pct"] = round(100 * vals[name] / vals["sales"], 3)
        if {"cash_from_operations", "capex"} <= vals.keys():
            vals["free_cash_flow"] = vals["cash_from_operations"] - vals["capex"]
        current = dict(start=start, end=end, currency=currency, frequency=frequency, scale=1)
        # Prefer an admissible pair. Only use the nearest failed match to explain missing growth.
        candidates = []
        for prior in reversed(periods):
            gap = days_between(prior["end"], end)
            if candidates and gap > 383:
                break
            if gap > 0:
                check = period_comparison(current, prior)
                rank = (bool(check["reason"]), abs(gap-365), abs(check["start_distance"]-365))
                candidates.append((rank, prior, check))
        if candidates:
            _, candidate, comparison = min(candidates, key=lambda row: row[0])
        else:
            candidate, comparison = None, period_comparison(current, None)
        comp = candidate if comparison["reason"] is None else None
        yoy = {k: growth(value, comp["values"].get(k)) if comp else None
               for k, value in vals.items() if not k.endswith("pct") and k != "sales"}
        change, reason = sales_growth(vals["sales"], comp["values"]["sales"] if comp else None, comparison)
        yoy["sales"] = float(change) if change is not None else None
        periods.append({
            **current, "values": vals, "facts": facts, "yoy_pct": yoy, "growth_reason": reason,
            "previous_end": comp["end"] if comp else None,
            "comparison": {**comparison, "candidate": {k: candidate[k] for k in current} if candidate else None},
        })
    if not periods:
        raise Problem("Aucune période US GAAP comparable déclarée avant la date limite")
    return {
        "company": d.get("entityName"),
        "cik": d.get("cik"),
        "before": cutoff,
        "annual": annual,
        "reported_periods": len(periods),
        "recent": periods[-8:][::-1],
    }


def disclosures(path, before, member=None):
    """US House Clerk Financial Disclosure XML, or the official ZIP containing a single XML."""
    cutoff = iso(before)
    if Path(path).stat().st_size > 30_000_000:
        raise Problem("Fichier trop volumineux")
    if is_zipfile(path):
        try:
            with ZipFile(path) as z:
                eligible = [f for f in z.infolist() if re.fullmatch(r"[0-9]{4}FD\.xml", f.filename, re.I)]
                if len(eligible) != 1 or eligible[0].file_size > 28_000_000:
                    raise Problem("Index annuel XML unique attendu")
                data = z.read(eligible[0])
        except BadZipFile as ex:
            raise Problem("Archive de déclarations endommagée") from ex
    else:
        data = Path(path).read_bytes()
    if b"\x00" in data or b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise Problem("Format XML non pris en charge")
    try:
        tree = ET.fromstring(data)
    except ET.ParseError as ex:
        raise Problem("XML de la Chambre illisible") from ex
    out = []
    if tree.tag != "FinancialDisclosure":
        raise Problem("Index de la Chambre des représentants attendu")
    for item in tree.iterfind("Member"):
        if item.findtext("FilingType") != "P":
            continue
        name = " ".join(" ".join((item.findtext(key) or "") for key in ("First", "Last", "Suffix")).split())
        if member and member.casefold() not in name.casefold():
            continue
        doc = (item.findtext("DocID") or "").strip()
        year = (item.findtext("Year") or "").strip()
        if not (re.fullmatch(r"[0-9]{4,12}", doc) and re.fullmatch(r"[0-9]{4}", year)):
            raise Problem("Référence de déclaration incorrecte")
        m, d, y = map(int, (item.findtext("FilingDate") or "").split("/"))
        filed = date(y, m, d).isoformat()
        if filed < cutoff:
            out.append(
                {
                    "name": name,
                    "filed": filed,
                    "document": doc,
                    "source": f"https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/{year}/{doc}.pdf",
                }
            )
    return {
        "before": cutoff,
        "filings": sorted(out, key=lambda r: r["filed"], reverse=True),
        "note": "Le fichier indique la date de dépôt. Vérifier la mise en ligne et chaque PDF. Aucun prix exact déduit.",
    }
