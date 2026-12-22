"""Known-at-cut publications. All third-party text remains untrusted data."""
from __future__ import annotations

from collections import Counter
from contextlib import closing
from datetime import date as dt

from basis import public_source
from common import Problem, code, digest, iso, number, rows
from observation import boundary, instant, stamp, zone

REQUIRED = ("symbol", "published", "kind", "title", "source")
OPTIONAL = ("collected_at", "timezone", "event_date", "current", "prior")
KINDS = {"news", "earnings", "disclosure", "halt"}


def local_instant(value, tz):
    """Old minute stamps use the declared zone, or the exchange when no zone is given."""
    if len(value) == 16 and value[10] in (" ", "T"):
        return boundary(value[:10], value[11:], tz)
    return instant(value, tz)


def publication(row, published, market, source_zone):
    kind = row["kind"]
    if kind not in KINDS:
        raise Problem("Type de publication inconnu")
    link = row["source"].strip()
    if not public_source(link) or link == "SYNTHETIC":
        raise Problem("Source HTTPS publique attendue")
    title = " ".join(row["title"].split())
    if not title or len(title) > 320:
        raise Problem("Titre absent ou trop long")
    item = {
        "published": stamp(published, market)[:16].replace("T", " "),
        "published_at": stamp(published, source_zone), "kind": kind, "title": title, "source": link,
    }
    if kind == "disclosure":
        day = iso(row.get("event_date"))
        pub = item["published_at"][:10]
        if day > pub:
            raise Problem("Transaction postérieure à la publication")
        item.update(event_date=day, delay_days=(dt.fromisoformat(pub) - dt.fromisoformat(day)).days)
    if kind == "earnings" and any(row.get(k) not in (None, "") for k in ("current", "prior")):
        current, prior = number(row.get("current")), number(row.get("prior"))
        item.update(current=current, prior=prior, delta=round(current - prior, 6),
                    growth_pct=round(100 * (current / prior - 1), 3) if prior > 0 else None)
    return item


def select_events(records, symbol, date, time, timezone, *, diagnostics=False):
    """Filter before deduplicating. Unknown collection never supplies a confirmed event."""
    empty = {"provided": records is not None, "status": "not_provided", "halt_on_date": None,
             "by_kind": {}, "items": [], "last_publication": None, "collection_unknown": False,
             "excluded_future": 0 if diagnostics else None, "halt_proof": None}
    if records is None:
        return empty
    market = zone(timezone)
    cut = boundary(date, time, market)
    selected, future, unknown = {}, 0, False
    for row in records:
        if code(row["symbol"]) != symbol:
            continue
        name = row.get("timezone") or timezone
        tz = zone(name)
        published = local_instant(row["published"], tz)
        if published > cut:
            future += 1
            continue
        value = row.get("collected_at", "").strip()
        collected = local_instant(value, tz) if value else None
        if collected is not None and collected > cut:
            future += 1
            continue
        item = publication(row, published, market, tz)
        if collected is None:
            unknown = True
            continue
        if collected < published:
            raise Problem("Collecte antérieure à la publication")
        item.update(timezone=name, collected_at=stamp(collected, tz))
        # Repeated sightings retain the first known copy, independent of input order.
        key = (published, item["kind"], item["source"], item["title"])
        candidate = (collected, digest(item), item)
        if key not in selected or candidate[:2] < selected[key][:2]:
            selected[key] = candidate
    kept = [selected[key][2] for key in sorted(selected, reverse=True)]
    last = kept[0]["published"] if kept else None
    status = ("available" if last and last[:10] == date else "stale" if last
              else "collection_unknown" if unknown else "future_only" if diagnostics and future else "no_matching")
    halt = next((i for i in kept if i["kind"] == "halt" and i["published"][:10] == date), None)
    return {
        **empty, "status": status, "last_publication": last, "collection_unknown": unknown,
        "by_kind": dict(Counter(x["kind"] for x in kept)), "items": kept[:20],
        "excluded_future": future if diagnostics else None,
        "halt_on_date": True if halt else False if status == "available" and not unknown else None,
        "halt_proof": halt if halt and halt not in kept[:20] else None,
    }


def events(path, symbol, date, time, timezone="UTC", *, diagnostics=True):
    if path is None:
        return select_events(None, symbol, date, time, timezone, diagnostics=diagnostics)
    with closing(rows(path, REQUIRED, optional=OPTIONAL)) as records:
        return select_events(records, symbol, date, time, timezone, diagnostics=diagnostics)


def verify_events(doc):
    """Recheck the sealed timestamps, including a veto outside the twenty displayed titles."""
    data = {k: v for k, v in doc["evidence"].items() if k != "calendar"}
    if data["excluded_future"] is not None or type(data["collection_unknown"]) is not bool:
        raise Problem("Métadonnées de collecte incompatibles")
    if not data["provided"]:
        if data != select_events(None, doc["symbol"], doc["date"], doc["at"], doc["timezone"]):
            raise Problem("Flux absent mais données présentes")
        return
    items, counts, proof = data["items"], data["by_kind"], data["halt_proof"]
    if (data["provided"] is not True or not isinstance(items, list) or not isinstance(counts, dict)
            or set(counts) - KINDS or any(type(n) is not int or n <= 0 for n in counts.values())
            or len(items) != min(20, sum(counts.values()))
            or (proof is not None and (len(items) != 20 or proof["kind"] != "halt"
                                       or proof["published"][:10] != doc["date"]))):
        raise Problem("Couverture des publications incohérente")
    visible = items + ([proof] if proof else [])
    records = [{**x, "symbol": doc["symbol"], "published": x["published_at"]} for x in visible]
    expected = select_events(records, doc["symbol"], doc["date"], doc["at"], doc["timezone"])
    if any(n > counts.get(k, 0) for k, n in expected["by_kind"].items()):
        raise Problem("Décompte de publications incohérent")
    expected["by_kind"] = counts
    if data["collection_unknown"]:
        expected["collection_unknown"] = True
        if expected["halt_on_date"] is False:
            expected["halt_on_date"] = None
        if not items:
            expected["status"] = "collection_unknown"
    if digest(data) != digest(expected):
        raise Problem("Publications incompatibles avec la coupe")
