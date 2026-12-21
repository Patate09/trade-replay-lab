"""Read local public filings. Never equate a period end or a transaction date with publication."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, is_zipfile, BadZipFile

from common import Problem, iso, number, strictly_json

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


def days_between(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def growth(x, prev):
    if prev is None or prev <= 0 or x is None:
        return None
    return round(100 * (x / prev - 1), 3)


def statements(path, before, annual=False):
    """Use only quarterly or annual durations actually reported. No reconstructed quarters."""
    d = strictly_json(path, max_bytes=80_000_000)
    cutoff = iso(before)
    us = d.get("facts", {}).get("us-gaap", {})
    by_date = defaultdict(dict)
    for metric, (unit, fields) in METRICS.items():
        for priority, key in enumerate(fields):
            for row in us.get(key, {}).get("units", {}).get(unit, []):
                if row.get("form") not in {"10-Q", "10-Q/A", "10-K", "10-K/A"} or not row.get("start"):
                    continue
                start, end, filed = [iso(row[k]) for k in ("start", "end", "filed")]
                length = days_between(start, end) + 1
                eligible = 330 <= length <= 390 if annual else 77 <= length <= 105
                if filed >= cutoff or end > filed or not eligible:
                    continue
                entry = {
                    "value": number(row["val"]),
                    "filed": filed,
                    "accession": str(row["accn"]),
                    "tag": key,
                    "form": row["form"],
                    "unit": unit,
                }
                prev = by_date[start, end].get(metric)
                if not prev or (filed, -priority) > (prev["filed"], -fields.index(prev["tag"])):
                    by_date[start, end][metric] = entry
    periods = []
    for (start, end), facts in sorted(by_date.items(), key=lambda p: p[0][1]):
        if "sales" not in facts:
            continue
        vals = {k: x["value"] for k, x in facts.items()}
        for name in ("operating_profit", "gross_profit", "net_profit"):
            if name in vals and vals["sales"] > 0:
                vals[name + "_margin_pct"] = round(100 * vals[name] / vals["sales"], 3)
        if {"cash_from_operations", "capex"} <= vals.keys():
            vals["free_cash_flow"] = vals["cash_from_operations"] - vals["capex"]
        prior = [
            p
            for p in periods
            if 347 <= days_between(p["end"], end) <= 383
            and abs(days_between(start, end) - days_between(p["start"], p["end"])) <= 10
        ]
        comp = min(prior, key=lambda p: abs(365 - days_between(p["end"], end))) if prior else None
        yoy = (
            {k: growth(v, comp["values"].get(k)) for k, v in vals.items() if not k.endswith("pct")}
            if comp
            else {}
        )
        periods.append(
            {
                "start": start,
                "end": end,
                "values": vals,
                "previous_end": comp["end"] if comp else None,
                "yoy_pct": yoy,
                "facts": facts,
            }
        )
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
