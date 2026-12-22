"""An optional point-in-time event calendar, independent of trading sessions and news feeds."""

from pathlib import Path

from basis import public_source
from common import RELEASE, Problem, code, digest, iso, minutes, strictly_json, verify_keys
from local_html import clean, output, page, panel, table, timestamp
from observation import boundary, instant, stamp, zone

KINDS = {"earnings": "Résultats", "meeting": "Assemblée", "dividend": "Dividende",
         "halt": "Suspension", "disclosure": "Publication", "macro": "Indicateur économique"}
STATES = {"scheduled": "Prévu", "cancelled": "Annulé", "published": "Publié",
          "unconfirmed": "Publication non confirmée"}
FIELDS = ("id", "symbol", "revision", "kind", "status", "source", "timezone", "announced_at",
          "collected_at", "published_at", "scheduled_for")


def register(sub):
    p = sub.add_parser("calendar", help="Calendrier local des annonces connues à la coupe")
    choice = p.add_mutually_exclusive_group(required=True)
    choice.add_argument("--demo", action="store_true")
    choice.add_argument("--plan", type=Path)
    p.add_argument("--file", type=Path)
    p.add_argument("--out", type=Path)


def load_calendar(path):
    if path is None:
        return None
    data = strictly_json(path)
    if not isinstance(data, dict):
        raise Problem("Un fichier de calendrier explicite doit contenir un objet")
    return data


def visible(row, symbol, cut, synthetic):
    if not isinstance(row, dict):
        raise Problem("Événement invalide")
    if row.get("symbol") != symbol or not row.get("source"):
        return None
    tz = zone(row.get("timezone"))
    collected = instant(row.get("collected_at"), tz)
    if collected > cut:
        return None
    announced = instant(row.get("announced_at"), tz)
    published = instant(row["published_at"], tz) if row.get("published_at") is not None else None
    if announced > cut or (published is not None and published > cut):
        return None
    verify_keys(row, FIELDS, FIELDS)
    if (not isinstance(row["id"], str) or code(row["id"]) != row["id"]
            or type(row["revision"]) is not int or not 1 <= row["revision"] <= 1000
            or not isinstance(row["kind"], str) or row["kind"] not in KINDS
            or row["status"] not in ("scheduled", "published", "cancelled")):
        raise Problem("Identité, version ou état d’événement invalide")
    if public_source(row["source"]) == "SYNTHETIC" and not synthetic:
        raise Problem("Source fictive à déclarer comme telle")
    if ((published is not None) != (row["status"] == "published")
            or announced > collected or published and not announced <= published <= collected):
        raise Problem("Chronologie de l’annonce, de la publication ou de la collecte incohérente")
    if row["scheduled_for"] is not None:
        scheduled = instant(row["scheduled_for"], tz)
        if row["status"] == "scheduled" and scheduled < announced:
            raise Problem("Échéance antérieure à son annonce")
    elif row["status"] == "scheduled":
        raise Problem("Heure prévue requise pour un événement annoncé")
    return dict(row)


def event_item(row, cut, end, market):
    local = zone(row["timezone"])
    state = row["status"]
    time = row["published_at"] if state == "published" else row["scheduled_for"]
    when = instant(time, local) if time else None
    if state == "scheduled" and when <= cut:
        state = "unconfirmed"
    return {**row, "state": state, "market_time": stamp(when, market) if when else None,
            "in_window": bool(state == "scheduled" and cut < when <= end)}


def snapshot(raw, symbol, day, at, timezone, until):
    """Filter before deduplication. Never copy or count a later revision in the sealed report."""
    iso(day)
    minutes(at)
    minutes(until)
    result = dict(schema="trade-agenda/1", version=RELEASE, paper_only=True, private=True, symbol=symbol,
                  date=day, at=at, timezone=timezone, until=until, provided=raw is not None,
                  synthetic=None, status="unknown", complete=False, halt_on_date=None, items=[], revisions=[],
                  counts=dict.fromkeys(STATES, 0), needs_review=raw is not None)
    if raw is None:
        return result
    verify_keys(raw, ("schema", "synthetic", "events"), ("schema", "synthetic", "events"))
    if (raw["schema"] != "trade-calendar/1" or type(raw["synthetic"]) is not bool
            or not isinstance(raw["events"], list) or len(raw["events"]) > 5000):
        raise Problem("Calendrier local invalide ou trop volumineux")
    market = zone(timezone)
    cut, end = boundary(day, at, market), boundary(day, until, market)
    if cut >= end:
        raise Problem("Horizon du calendrier incohérent")
    result["synthetic"] = raw["synthetic"]
    revisions = {}
    for entry in raw["events"]:
        row = visible(entry, symbol, cut, raw["synthetic"])
        if row is None:
            continue
        key = (row["id"], row["revision"])
        if key in revisions and revisions[key] != row:
            raise Problem("Deux versions concurrentes du même événement")
        revisions[key] = row
    if not revisions:
        return result
    current = {}
    for key in sorted(revisions):
        row = revisions[key]
        previous = current.get(row["id"])
        if row["revision"] != (previous["revision"]+1 if previous else 1):
            raise Problem("Version intermédiaire du calendrier manquante")
        if previous:
            prev, new = zone(previous["timezone"]), zone(row["timezone"])
            if (previous["kind"] != row["kind"] or previous["status"] == "published"
                    or any(instant(row[k], new) < instant(previous[k], prev)
                           for k in ("announced_at", "collected_at"))):
                raise Problem("Révision de calendrier incohérente")
        current[row["id"]] = row
        result["revisions"].append(row)
    items = [event_item(r, cut, end, market) for r in current.values()]
    result["items"] = sorted(items, key=lambda x: (x["market_time"] or "", x["id"]))
    result["status"] = "partial"
    for r in items:
        result["counts"][r["state"]] += 1
        if r["kind"] == "halt" and r["state"] == "published" and r["market_time"][:10] == day:
            result["halt_on_date"] = True
    result["needs_review"] = raw["synthetic"] or any(
        x["in_window"] or x["state"] == "unconfirmed" or
        (x["state"] == "published" and x["market_time"][:10] == day) for x in items)
    return result


def verify(doc):
    calendar = doc["evidence"]["calendar"]
    raw = ({"schema": "trade-calendar/1", "synthetic": calendar["synthetic"], "events": calendar["revisions"]}
           if calendar["provided"] else None)
    expected = snapshot(raw, doc["symbol"], doc["date"], doc["at"], doc["timezone"], doc["until"])
    if (digest(expected) != digest(calendar)
            or expected["synthetic"] and doc["provenance"]["assumptions"] != "synthetic"):
        raise Problem("Calendrier incohérent avec le point de coupe")


def example():
    row = dict(id="RESULTS", symbol="FICT", revision=1, kind="earnings", source="SYNTHETIC",
               timezone="Europe/Brussels", status="scheduled", announced_at="2025-03-03T13:00+01:00",
               collected_at="2025-03-03T13:05+01:00", scheduled_for="2025-03-03T16:30+01:00",
               published_at=None)
    update = dict(row, revision=2, announced_at="2025-03-03T15:40+01:00",
                  collected_at="2025-03-03T15:45+01:00", scheduled_for="2025-03-03T17:00+01:00")
    future = dict(update, revision=3, status="published", published_at="2025-03-03T17:02+01:00",
                  collected_at="2025-03-03T17:03+01:00")
    past = dict(row, id="MEETING", kind="meeting", status="published", published_at="2025-03-03T14:00+01:00",
                scheduled_for="2025-03-03T14:00+01:00", collected_at="2025-03-03T14:01+01:00")
    return dict(schema="trade-calendar/1", synthetic=True, events=[row, update, future, past])


def summary(doc):
    heading = "Calendrier des annonces"
    if not doc["items"]:
        return panel(heading, "<p>Information inconnue. Aucune source vérifiable pour cet instrument à cette "
                     "heure. La présence d’un événement reste possible.</p>")
    items = []
    for row in doc["items"]:
        timing = " · pendant le scénario" if row["in_window"] else ""
        items.append(f"<li><b>{KINDS[row['kind']]} · {STATES[row['state']]}</b> · "
                     f"{clean(timestamp(row['market_time']))}{timing}<br><small>{clean(row['id'])} · "
                     f"version {row['revision']} · {clean(row['source'])}</small></li>")
    note = "Exercice fictif. " if doc["synthetic"] else ""
    return panel(heading, f"<p>{note}Couverture partielle. Heures du marché · {clean(doc['timezone'])}. "
                 "Un événement prévu ne confirme ni la publication ni son contenu.</p><ul>"+"".join(items)+"</ul>")


def render(doc):
    rows = [(r["id"]+" · v"+str(r["revision"])+" · "+STATES[r["status"]], r["timezone"],
             timestamp(r["announced_at"]), timestamp(r["scheduled_for"]), timestamp(r["published_at"]),
             timestamp(r["collected_at"]), r["source"]) for r in doc["revisions"]]
    history = table(("Événement", "Fuseau", "Annonce", "Prévu", "Publié", "Collecte", "Source"), rows)
    body = summary(doc) + panel("Historique connu à la coupe", history)
    tag = "FICTIF" if doc["synthetic"] else "DONNÉES LOCALES"
    return page(doc["symbol"]+" · Événements connus", tag,
                f"Coupe du {doc['date']} à {doc['at']} · {doc['timezone']}. "
                "Les changements ultérieurs et les informations reçues après la coupe sont exclus.", body)


def command(a):
    from engine import parse_case
    from sample import sample_plan
    if a.demo and a.file:
        raise Problem("Choisir la démo autonome ou un plan avec calendrier local")
    p, symbol, day, at, _ = parse_case(sample_plan() if a.demo else strictly_json(a.plan))
    raw = example() if a.demo else load_calendar(a.file)
    return output(snapshot(raw, symbol, day, at, p.market.timezone, p.until), a.out, "calendar", render)
