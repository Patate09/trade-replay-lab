"""Explicit, read-only public data downloads. No secrets, redirects, cookies or trading APIs."""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

from basis import public_source
from common import VERSION, Problem, code, csv_out, fresh_folder, new_file, save, write_file
from reference import FIXTURE, URL

RANKINGS = {
    "companies.csv": "https://companiesmarketcap.com/?download=csv",
    "sales.csv": "https://companiesmarketcap.com/largest-companies-by-revenue/?download=csv",
    "earnings.csv": "https://companiesmarketcap.com/most-profitable-companies/?download=csv",
    "pe.csv": "https://companiesmarketcap.com/top-companies-by-pe-ratio/?download=csv",
}


class DirectOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise Problem("Redirection refusée. Contrôlez la source et importez un fichier local.")


def read_url(url, cap):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Trade Replay Lab, noncommercial research / " + VERSION,
            "Accept-Encoding": "identity",
        },
    )
    try:
        with urllib.request.build_opener(DirectOnly()).open(req, timeout=30) as resp:
            body = resp.read(cap + 1)
    except urllib.error.HTTPError as err:
        if err.code in {429, 403}:
            raise Problem(
                f"Accès refusé (HTTP {err.code}). Respecter les limites ou utiliser un export autorisé."
            ) from err
        raise Problem(f"Source indisponible (HTTP {err.code})") from err
    except (OSError, TimeoutError) as err:
        raise Problem("Source inaccessible, utiliser un export local") from err
    if not body or len(body) > cap:
        raise Problem("Taille de réponse inattendue")
    return body


def get_reference(path):
    new_file(path)
    body = read_url(URL, 200_000)
    if hashlib.sha256(body).hexdigest() != FIXTURE:
        raise Problem("Empreinte de référence incorrecte")
    write_file(path, body)


def get_snapshots(folder):
    folder = fresh_folder(folder)
    infos = []
    for name, url in RANKINGS.items():
        data = read_url(url, 20_000_000)
        if b"Symbol" not in data[:300] or b"price (USD)" not in data[:300]:
            raise Problem("Le fournisseur a changé son format CSV")
        write_file(folder / name, data)
        infos.append(
            {
                "file": name,
                "source": url,
                "time": datetime.now(timezone.utc).isoformat(),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    save(folder / "sources.json", infos)
    return infos


def get_chart(symbol, path):
    new_file(path)
    key = code(symbol)
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        + urllib.parse.quote(key, safe="")
        + "?range=60d&interval=5m"
    )
    raw = read_url(url, 12_000_000)
    try:
        meta = json.loads(raw)["chart"]["result"][0]["meta"]
        if meta["symbol"] != key or meta["dataGranularity"] != "5m" or meta["instrumentType"] != "EQUITY":
            raise Problem("Seules les actions identifiées en cinq minutes sont admises par cet adaptateur")
    except (KeyError, TypeError, IndexError) as err:
        raise Problem("Données de marché absentes") from err
    write_file(path, raw)
    return {
        "symbol": key,
        "source": url,
        "time": datetime.now(timezone.utc).isoformat(),
        "currency": meta.get("currency"),
        "timezone": meta.get("exchangeTimezoneName"),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "live": False,
    }


def get_news(symbol, zone, path):
    new_file(path)
    key = code(symbol)
    tz = ZoneInfo(zone)
    url = "https://feeds.finance.yahoo.com/rss/2.0/headline?" + urllib.parse.urlencode(
        {"s": key, "region": "US", "lang": "en-US"}
    )
    data = read_url(url, 2_000_000)
    received = datetime.now(timezone.utc)
    rounded = received.replace(second=0, microsecond=0)
    if rounded < received:
        rounded += timedelta(minutes=1)
    collected = rounded.astimezone(tz).isoformat(timespec="minutes")
    if b"\x00" in data or b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise Problem("XML non pris en charge")
    parsed = []
    try:
        for i in ElementTree.fromstring(data).findall("./channel/item"):
            text, source, pub = (i.findtext(k) or "" for k in ("title", "link", "pubDate"))
            if not (text and source.startswith("https://") and pub):
                continue
            public_source(source)
            d = parsedate_to_datetime(pub)
            if d.tzinfo is None:
                continue
            # Conservatively round publication UP to the next minute, avoiding look-ahead.
            t = (d.astimezone(timezone.utc) + timedelta(seconds=59)).astimezone(tz)
            parsed.append(
                {
                    "symbol": key,
                    "published": t.isoformat(timespec="minutes"),
                    "collected_at": collected,
                    "timezone": zone,
                    "source": source,
                    "kind": "news",
                    "title": " ".join(text.split())[:320],
                }
            )
    except (ElementTree.ParseError, ValueError, TypeError) as err:
        raise Problem("Flux d’actualité invalide") from err
    if not parsed:
        raise Problem("Aucun titre exploitable dans ce flux")
    csv_out(path, ["symbol", "published", "collected_at", "timezone", "kind", "title", "source"], parsed)
    return {
        "items": len(parsed),
        "timezone": zone,
        "source": url,
        "time": datetime.now(timezone.utc).isoformat(),
    }
