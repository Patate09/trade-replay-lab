"""Exchange-local, start-stamped five-minute OHLC bars. Point-in-time input gates."""

from __future__ import annotations

import gzip
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import cached_property
from itertools import groupby
from typing import NamedTuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from common import Problem, clock, code, integer, iso, minutes, number, rows, verify_keys


class Bar(NamedTuple):
    o: float
    h: float
    low: float
    c: float
    v: float = 0


def bar(o, h, low, c, v=0):
    try:
        values = (float(o), float(h), float(low), float(c), float(v or 0))
    except (TypeError, ValueError, OverflowError) as err:
        raise Problem("Bougie non numérique") from err
    o, h, low, c, v = values
    if not (0 < low <= o <= h <= 1e10 and low <= c <= h and 0 <= v <= 1e19):
        raise Problem("Bougie OHLCV incohérente")
    return Bar(*values)


@dataclass(frozen=True)
class Market:
    quote: str
    timezone: str
    hours: tuple
    tick: float
    early: tuple = ()

    @classmethod
    def from_dict(cls, data):
        keys = ("quote", "timezone", "hours", "tick")
        verify_keys(data, [*keys, "early"], keys)
        hours = data["hours"]
        if not isinstance(hours, list) or not 1 <= len(hours) <= 6:
            raise Problem("Plages de négociation manquantes")
        intervals = []
        for pair in hours:
            if not isinstance(pair, list) or len(pair) != 2:
                raise Problem("Plage de négociation invalide")
            a, b = map(minutes, pair)
            if b <= a or (b - a) % 5 or (intervals and a < intervals[-1][1]):
                raise Problem("Vérifiez les plages de cinq minutes")
            intervals.append((a, b))
        early = data.get("early", {})
        if not isinstance(early, dict):
            raise Problem("Dictionnaire de clôtures anticipées attendu")
        if (
            not isinstance(data["quote"], str)
            or not data["quote"].isalpha()
            or not data["quote"].isupper()
            or len(data["quote"]) != 3
        ):
            raise Problem("Utiliser trois lettres majuscules pour la devise ou l’unité de prix")
        m = cls(
            code(data["quote"]),
            str(data["timezone"]),
            tuple(intervals),
            number(data["tick"], "tick", minimum=1e-8, maximum=1e5),
            tuple(sorted((iso(d), minutes(t)) for d, t in early.items())),
        )
        if not 6 <= len(m.starts) <= 240 or not m.timezone or len(m.timezone) > 90:
            raise Problem("Séance ou fuseau hors limites")
        if any(end not in m.ends for _, end in m.early):
            raise Problem("Clôture anticipée hors séance")
        return m

    @cached_property
    def starts(self):
        return tuple(v for a, b in self.hours for v in range(a, b, 5))

    @cached_property
    def ends(self):
        return tuple(t + 5 for t in self.starts)

    @cached_property
    def index(self):
        return {t: i for i, t in enumerate(self.starts)}

    @cached_property
    def start_labels(self):
        return {clock(t): i for i, t in enumerate(self.starts)}

    def end(self, day):
        return dict(self.early).get(day, self.ends[-1])

    def slot(self, at, day):
        t = minutes(at)
        if t not in self.ends or t > self.end(day):
            raise Problem("Heure de clôture de bougie hors séance")
        return self.ends.index(t)

    def json(self):
        return {
            "quote": self.quote,
            "timezone": self.timezone,
            "tick": self.tick,
            "hours": [[clock(a), clock(b)] for a, b in self.hours],
            "early": {d: clock(t) for d, t in self.early},
        }


@dataclass
class Window:
    symbol: str
    market: Market
    date: str
    prior: list
    current: list
    skipped: dict

    @property
    def asof(self):
        return clock(self.market.ends[len(self.current) - 1])


def prepare(symbol, market, day, at, raw, lookback=60, minimum=15):
    """No price or volume after the cut is consulted. Exclude entire gappy prior sessions."""
    symbol, day = code(symbol), iso(day)
    k = market.slot(at, day)
    days = defaultdict(dict)
    bad = {}
    seen = set()
    for d, t, o, h, low, c, v in raw:
        if d > day:
            continue
        if d not in seen:
            iso(d)
            seen.add(d)
        i = market.start_labels.get(t)
        if i is None:
            minutes(t)
            if d == day and minutes(t) >= market.ends[k]:
                continue
            if any(a <= minutes(t) < b for a, b in market.hours):
                bad[d] = "off_grid"
            continue
        if d == day and i > k:
            continue
        if i in days[d]:
            bad[d] = "duplicate"
            continue
        try:
            days[d][i] = bar(o, h, low, c, v)
        except Problem:
            bad[d] = "invalid_ohlc"
    if day in bad or len(days[day]) != k + 1:
        raise Problem("Séance de référence incomplète ou incohérente au point de coupe")
    prior = []
    for d in sorted(seen - {day}):
        if d in bad:
            continue
        if market.end(d) != market.ends[-1]:
            bad[d] = "short_day"
        elif len(days[d]) != len(market.starts):
            bad[d] = "incomplete"
        else:
            prior.append((d, [days[d][i] for i in range(len(days[d]))]))
    lookback = integer(lookback, "lookback", 1, 2000)
    if len(prior[-lookback:]) < minimum:
        raise Problem(
            f"Historique insuffisant ({len(prior[-lookback:])} séances complètes, {minimum} requises)"
        )
    return Window(symbol, market, day, prior[-lookback:], [days[day][i] for i in range(k + 1)], bad)


BAR_COLS = ["symbol", "date", "time", "open", "high", "low", "close"]


def to_tuple(row):
    return tuple(row[i] for i in BAR_COLS[1:]) + (row.get("volume") or 0,)


def csv_window(path, symbol, market, day, at, lookback=60):
    data = (to_tuple(r) for r in rows(path, BAR_COLS) if code(r["symbol"]) == code(symbol))
    return prepare(symbol, market, day, at, data, lookback)


def grouped(path):
    """Bound memory by one instrument. Reject a return to a closed group."""
    completed = set()
    for symbol, group in groupby(rows(path, BAR_COLS), lambda r: code(r["symbol"])):
        if symbol in completed:
            raise Problem("Les lignes de chaque titre doivent être contiguës")
        completed.add(symbol)
        yield symbol, (to_tuple(r) for r in group)


def read_chart(path):
    opener = gzip.open if str(path).lower().endswith(".gz") else open
    with opener(path, "rb") as f:
        raw = f.read(12_000_001)
    if len(raw) > 12_000_000:
        raise Problem("Historique JSON trop grand")
    try:
        return json.loads(raw)["chart"]["result"][0]
    except (KeyError, IndexError, TypeError) as err:
        raise Problem("Historique Yahoo v8 illisible") from err


def yahoo_window(path, symbol, market, day, at, lookback=60):
    """Only for files the user already has. Uses the IANA database for historical DST."""
    r = read_chart(path)
    meta = r["meta"]
    if str(meta.get("symbol", "")).upper() != code(symbol) or meta.get("dataGranularity") != "5m":
        raise Problem("Symbole ou intervalle différent du plan")
    if meta.get("instrumentType") != "EQUITY":
        raise Problem("Cet adaptateur ne prend en charge que les actions")
    if meta.get("currency") != market.quote or meta.get("exchangeTimezoneName") != market.timezone:
        raise Problem("Devise ou fuseau différent du plan")
    try:
        tz = ZoneInfo(market.timezone)
    except (ZoneInfoNotFoundError, ValueError) as err:
        raise Problem("Installez tzdata ou utilisez un CSV local") from err
    q = r["indicators"]["quote"][0]
    stamps = r["timestamp"]
    if not all(
        isinstance(q.get(k), list) and len(q[k]) == len(stamps) for k in ("open", "high", "low", "close")
    ):
        raise Problem("Longueurs de colonnes incohérentes")
    until = number(meta.get("regularMarketTime"), "regularMarketTime", minimum=1)
    volumes = q.get("volume") or [0] * len(stamps)
    if len(volumes) != len(stamps):
        raise Problem("Nombre de volumes incohérent")

    def raw():
        for i, ts in enumerate(stamps):
            if not isinstance(ts, int) or ts % 300 or ts + 300 > until:
                continue
            t = datetime.fromtimestamp(ts, timezone.utc).astimezone(tz)
            yield (
                t.date().isoformat(),
                t.strftime("%H:%M"),
                q["open"][i],
                q["high"][i],
                q["low"][i],
                q["close"][i],
                volumes[i],
            )

    return prepare(symbol, market, day, at, raw(), lookback)
