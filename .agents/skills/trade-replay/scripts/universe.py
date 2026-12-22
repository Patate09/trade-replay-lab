"""Bulk snapshots. Never conflate a USD reference price and a local tradable quote."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from statistics import median

from common import RELEASE, Problem, code, csv_out, file_digest, iso, new_file, number, pretty_counter, rows, save


COLUMNS = [
    "symbol",
    "name",
    "country",
    "kind",
    "status",
    "reason",
    "observed_date",
    "freshness",
    "usd_reference",
    "market_cap_usd",
    "revenue_ttm_usd",
    "earnings_ttm_usd",
    "pe_ttm",
    "price_to_sales",
    "flags",
    "watch",
]
ALLOWED = {"equity", "stock", "common", "ordinary", "adr", "preferred"}
FIELDS = ["Symbol", "Name", "country", "price (USD)"]


def opt(value):
    if value is None or value.strip().lower() in {"", "na", "n/a", "null", "-"}:
        return None
    return number(value)


def companion(path, key):
    if not path:
        return {}
    result = {}
    for r in rows(path, FIELDS + [key]):
        k = code(r["Symbol"])
        if k in result:
            raise Problem(f"Doublon dans {key} pour {k}")
        result[k] = (r["Name"].strip(), r["country"].strip(), opt(r[key]), opt(r["price (USD)"]))
    return result


def raw_records(snapshot, extra, supplements):
    paths = [(snapshot, "company_unverified")] + [(p, "unknown") for p in extra]
    for path, default_kind in paths:
        for r in rows(path, FIELDS + ["marketcap"]):
            s = code(r["Symbol"])
            name = " ".join(r["Name"].split())
            country = r["country"].strip()
            if len(name) > 240 or len(country) > 90:
                raise Problem(f"Champ texte trop long pour {s}")
            info = []
            price, cap = opt(r["price (USD)"]), opt(r["marketcap"])
            kind = (r.get("kind") or default_kind).strip().lower()
            if kind == "company_unverified" and re.search(r"\b(?:ETF|ETN|UCITS|WARRANTS?)\b", name, re.I):
                kind = "other"
            metrics = {}
            for key, values in supplements.items():
                metric = opt(r.get(key))
                if s in values:
                    n, c, val, px = values[s]
                    if " ".join(n.split()) != name or c != country:
                        info.append("identity_mismatch")
                    elif price and px and abs(px / price - 1) > 0.02:
                        info.append("price_mismatch")
                    else:
                        metric = val
                metrics[key] = metric
            rev, ear, pe = [metrics[k] for k in ("revenue_ttm", "earnings_ttm", "pe_ratio_ttm")]
            valid = True
            if kind not in ALLOWED | {"company_unverified"}:
                why = "other_or_unknown"
            elif not price or price < 0:
                why = "price_unusable"
            elif not cap or cap < 0:
                why = "cap_unusable"
            elif "identity_mismatch" in info or "price_mismatch" in info or not name:
                why = "conflict"
            else:
                why = "snapshot_only"
            if why != "snapshot_only":
                valid = False
            if kind == "company_unverified":
                info.append("type_unverified")
            if rev is None or rev <= 0:
                info.append("no_positive_sales")
            if ear is None or ear == 0:
                info.append("earnings_missing_or_zero")
            elif ear < 0:
                info.append("negative_earnings")
            if pe is None or pe <= 0:
                info.append("no_positive_pe")
            if cap and 0 < cap < 300e6:
                info.append("small_cap")
            if s.startswith("0") and s[1:2].isdigit():
                info.append("preserve_leading_zeros")
            yield {
                "symbol": s,
                "name": name,
                "country": country,
                "kind": kind,
                "usd_reference": price,
                "market_cap_usd": cap,
                "revenue_ttm_usd": rev,
                "earnings_ttm_usd": ear,
                "pe_ttm": pe,
                "price_to_sales": round(cap / rev, 4) if valid and rev and rev > 0 else None,
                "flags": "|".join(sorted(set(info))),
                "status": "snapshot" if valid else "excluded",
                "reason": why,
            }


def screen(snapshot, date, out, *, extra=(), sales=None, earnings=None, pe=None, watch=(), through=None):
    """Account for every symbol, separate explicitly tagged stocks, preserve provider keys."""
    date = iso(date)
    new_file(Path(out) / "coverage.json")
    new_file(Path(out) / "universe.csv")
    cutoff = iso(through) if through is not None else None
    freshness = ("not_compared" if not cutoff else "as_of" if date == cutoff
                 else "stale" if date < cutoff else "future")
    wanted = {code(x) for x in watch}
    supp = {
        k: companion(f, k)
        for k, f in (("revenue_ttm", sales), ("earnings_ttm", earnings), ("pe_ratio_ttm", pe))
    }
    data = {}
    for row in raw_records(snapshot, extra, supp):
        key = row["symbol"]
        if key in data:
            raise Problem(f"Symbole répété {key}. Utiliser un identifiant par place de cotation.")
        row["watch"] = int(key in wanted)
        row.update(observed_date=date, freshness=freshness)
        if freshness in ("stale", "future"):
            row.update(status="excluded", reason="snapshot_" + freshness)
            for name in ("usd_reference", "market_cap_usd", "revenue_ttm_usd", "earnings_ttm_usd",
                         "pe_ttm", "price_to_sales"):
                row[name] = None
            row["flags"] = "snapshot_" + freshness
        data[key] = row
    if not data:
        raise Problem("Univers vide")
    records = list(data.values())
    clean = [r for r in records if r["status"] == "snapshot"]
    declared = [r for r in clean if r["kind"] in ALLOWED]
    ratios = [r["pe_ttm"] for r in clean if (r["pe_ttm"] or 0) > 0]
    out = Path(out)
    paths = [snapshot, *extra, sales, earnings, pe]
    summary = {
        "version": RELEASE,
        "kind": "snapshot",
        "observed_date": date,
        "through": cutoff,
        "freshness": freshness,
        "adjustment": "unknown",
        "reference_only": True,
        "price_unit": "USD",
        "rows": len(data),
        "symbols": len(data),
        "countries": len(set(r["country"] for r in records) - {""}),
        "usable": len(clean),
        "excluded": len(records) - len(clean),
        "declared_equities": len(declared),
        "unverified_types": len(clean) - len(declared),
        "by_reason": pretty_counter(r["reason"] for r in records),
        "by_country": pretty_counter(r["country"] for r in records),
        "by_type": pretty_counter(r["kind"] for r in records),
        "flags": dict(Counter(x for r in records for x in r["flags"].split("|") if x)),
        "trailing_positive_pe_count": len(ratios),
        "trailing_positive_pe_median": round(median(ratios), 4) if ratios else None,
        "watch_found": sorted(wanted & data.keys()),
        "watch_missing": sorted(wanted - data.keys()),
        "digests": [file_digest(f) for f in paths if f],
        "intraday": 0,
        "live": False,
    }
    csv_out(out / "universe.csv", COLUMNS, records)
    save(out / "coverage.json", summary)
    return summary, records
