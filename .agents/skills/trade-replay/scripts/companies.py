"""Small, explicitly authorised offline pilot. Statements and listings are distinct evidence."""

from pathlib import Path
import unicodedata

from basis import public_source
from common import RELEASE, Problem, code, fresh_folder, iso, save, strictly_json, verify_keys, write_file
from company_accounts import currency, metrics, statement
from observation import UTC, instant, zone

SOURCE = ("url", "timezone", "published_at", "collected_at")
SERIES = ("source", "through", "observations", "currency", "adjustment")
LISTING = ("security_id", "symbol", "venue", "currency", "source", "series")


def register(sub):
    p = sub.add_parser("companies", help="Une à dix fiches locales et couverture des sources")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--file", type=Path)
    p.add_argument("--as-of", help="Coupe UTC explicite à la minute, par exemple 2025-03-03T15:15Z")
    p.add_argument("--out", type=Path)
    p.add_argument("--summary", "--resume", choices=("fr", "en"), help="Texte court / Short text")
    p.add_argument("--issuer", help="Un identifiant de société pour le résumé / Show one issuer in a summary")


def identifier(name):
    if not isinstance(name, str) or name != code(name):
        raise Problem("Identifiant public explicite en majuscules attendu")
    return name


def known_source(book, key, cut, synthetic):
    if key is None:
        return None
    row = book.get(identifier(key))
    if row is None:
        return None
    verify_keys(row, SOURCE, SOURCE)
    tz = zone(row["timezone"])
    if not row["published_at"] or not row["collected_at"]:
        return None
    collected = instant(row["collected_at"], tz)
    if collected > cut:
        return None
    published = instant(row["published_at"], tz)
    if published > cut:
        return None
    origin = public_source(row["url"])
    if not origin:
        return None
    if published > collected or (origin == "SYNTHETIC") != synthetic:
        raise Problem("Nature de la source ou chronologie des comptes incohérente")
    return dict(row)


def series(row, quote, lookup):
    if row is None:
        return None
    verify_keys(row, SERIES, SERIES)
    source = lookup(row["source"])
    if not source or not quote or currency(row["currency"]) != quote:
        return None
    if iso(row["through"]) > source["published_at"][:10]:
        return None
    if type(row["observations"]) is not int or not 1 <= row["observations"] <= 10000000:
        raise Problem("Nombre d’observations invalide")
    if row["adjustment"] not in ("raw", "split_adjusted", "total_return"):
        return None
    return dict(row)


def listings(rows, issuer, lookup, security_owners, tickets, flags):
    if not isinstance(rows, list) or len(rows) > 20:
        raise Problem("Une fiche accepte au plus vingt lignes de cotation")
    kept, seen, duplicates = [], {}, 0
    for row in rows:
        verify_keys(row, LISTING, LISTING)
        if not lookup(row["source"]):
            flags.add("listing_unknown")
            continue
        security, symbol, venue = (identifier(row[k]) for k in LISTING[:3])
        if security_owners.setdefault(security, issuer) != issuer:
            raise Problem("Titre rattaché à deux sociétés différentes")
        pair = (venue, symbol)
        if tickets.setdefault(pair, security) != security:
            raise Problem("Même symbole sur une place pour deux titres différents")
        quote = currency(row["currency"])
        if not quote:
            flags.add("quote_unknown")
        details = series(row["series"], quote, lookup)
        if not details:
            flags.add("series_unknown")
        item = dict(row, series=details)
        key = (security, venue, symbol)
        if key in seen:
            if seen[key] != item:
                raise Problem("Deux versions incompatibles d’une même cotation")
            flags.add("duplicate_listing")
            duplicates += 1
            continue
        seen[key] = item
        kept.append(item)
    unique = {item["security_id"] for item in kept}
    if not kept:
        flags.add("listing_unknown")
    if len(kept) > len(unique):
        flags.add("multiple_listings")
    if len(unique) > 1:
        flags.add("multiple_securities")
    return kept, duplicates


def study(raw, as_of):
    cut = instant(as_of, UTC)
    fields = ("schema", "synthetic", "use", "sources", "cards")
    verify_keys(raw, fields, fields)
    if (raw["schema"] != "trade-companies/1" or type(raw["synthetic"]) is not bool
            or raw["use"] != "local_paper" or not isinstance(raw["sources"], dict)
            or not isinstance(raw["cards"], list) or not 1 <= len(raw["cards"]) <= 10):
        raise Problem("Pilote limité à une à dix fiches autorisées en recherche locale sur papier")
    cards, issuers, securities, tickets = [], set(), {}, {}
    duplicates = 0
    for row in raw["cards"]:
        refs, flags = {}, set()

        def lookup(key):
            return known_source(raw["sources"], key, cut, raw["synthetic"])

        fields = ("issuer", "listings", "current", "prior")
        verify_keys(row, fields, fields)
        issuer = row["issuer"]
        fields = ("id", "name", "source")
        verify_keys(issuer, fields, fields)
        if not lookup(issuer["source"]):
            continue
        owner = identifier(issuer["id"])
        name = issuer["name"]
        if (owner in issuers or not isinstance(name, str) or not name.strip() or len(name) > 100
                or any(unicodedata.category(c).startswith("C") for c in name)):
            raise Problem("Identité publique de société manquante, dupliquée ou invalide")
        issuers.add(owner)
        quotes, extra = listings(row["listings"], owner, lookup, securities, tickets, flags)
        duplicates += extra
        current = statement(row["current"], lookup)
        prior = statement(row["prior"], lookup)
        values = metrics(current, prior, as_of, flags)
        for record in [issuer, *quotes, *(x["series"] for x in quotes), current, prior]:
            if record:
                ref = record["source"]
                refs[ref] = lookup(ref)
        cards.append(dict(issuer=dict(issuer), listings=quotes, current=current, prior=prior,
                          metrics=values, flags=sorted(flags), sources=refs))

    all_quotes = [q for card in cards for q in card["listings"]]
    coverage = dict(issuers=len(cards), securities=len(securities), listings=len(all_quotes),
                    duplicates=duplicates, series_declared=sum(q["series"] is not None for q in all_quotes),
                    intraday_verified=0, metrics_available=sum(m["value"] is not None
                        for card in cards for m in card["metrics"].values()), metric_slots=4*len(cards))
    return dict(schema="trade-company-pilot/1", version=RELEASE, paper_only=True, private=True,
                use=raw["use"], synthetic=raw["synthetic"], as_of=as_of, expansion_approved=False,
                coverage=coverage, cards=cards)


def command(a):
    from company_html import index, note
    from company_sample import CUT, example
    focus = getattr(a, "issuer", None)
    if focus is not None and (not getattr(a, "summary", None) or a.out is not None):
        raise Problem("Use --issuer with --summary and no export / --issuer exige un résumé sans export")
    if a.demo and a.as_of:
        raise Problem("La démonstration utilise une date de coupe fixe")
    if not a.demo and not a.as_of:
        raise Problem("Date de coupe UTC obligatoire pour un fichier local")
    data = study(example() if a.demo else strictly_json(a.file), CUT if a.demo else a.as_of)
    if focus is not None and not any(card["issuer"]["id"] == focus for card in data["cards"]):
        raise Problem("Unknown issuer at cutoff / Société absente à la date de coupe")
    if a.out:
        folder = fresh_folder(a.out)
        save(folder/"companies.json", data)
        write_file(folder/"companies.html", index(data))
        for i, card in enumerate(data["cards"], 1):
            write_file(folder/"cards"/f"{i:02}.html", note(data, card))
    return data
