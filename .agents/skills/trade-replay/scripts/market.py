"""Exchange-local, start-stamped five-minute OHLC bars. Point-in-time input gates."""

from __future__ import annotations

import gzip
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import cached_property
from itertools import groupby
from typing import NamedTuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from common import CSVFormatError, Problem, clock, code, integer, iso, minutes, number, rows, verify_keys
from sessions import Calendar, adjustment_mode, price_unit


SESSION_MESSAGES = {
    "market_closed": "Calcul hors séance. Marché fermé à cette date selon le calendrier local.",
    "weekday_closed": "Calcul hors séance. Jour de la semaine exclu du calendrier local.",
    "early_close": "Calcul hors séance. Horaire postérieur à la clôture anticipée.",
    "session_break": "Calcul hors séance. Pause de marché à la coupe ou à la sortie.",
    "off_session": "Calcul hors séance. Heure située hors des plages de cotation.",
}


class Bar(NamedTuple):
    o: float
    h: float
    low: float
    c: float
    v: float | None = None


def bar(o, h, low, c, v=None):
    try:
        if isinstance(v, bool):
            raise TypeError
        values = (float(o), float(h), float(low), float(c), None if v in ("", None) else float(v))
    except (TypeError, ValueError, OverflowError) as err:
        raise Problem("Bougie non numérique") from err
    o, h, low, c, v = values
    if not (0 < low <= o <= h <= 1e10 and low <= c <= h and (v is None or 0 <= v <= 1e19)):
        raise Problem("Bougie OHLCV incohérente")
    return Bar(*values)


def volume_state(volume, quantity):
    """A sufficient aggregate volume is necessary but never proves a fill."""
    if volume is None:
        return "missing"
    if volume == 0:
        return "zero"
    return "insufficient" if volume < quantity else "sufficient"


@dataclass(frozen=True)
class Market:
    quote: str
    timezone: str
    hours: tuple
    tick: float
    early: tuple = ()
    price_unit: str | None = None
    adjustment: str = "unknown"
    calendar: Calendar | None = None

    @classmethod
    def from_dict(cls, data):
        keys = ("quote", "timezone", "hours", "tick")
        verify_keys(data, [*keys, "early", "price_unit", "adjustment", "calendar"], keys)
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
        if data.get("price_unit", data["quote"]) != price_unit(data["quote"]):
            raise Problem("Devise principale et unité du cours incompatibles. Contrôler les sous-unités.")
        if not isinstance(data["timezone"], str) or not re.fullmatch(r"[A-Za-z0-9_+/-]{1,90}", data["timezone"]):
            raise Problem("Nom de fuseau de marché attendu")
        m = cls(
            code(data["quote"]),
            str(data["timezone"]),
            tuple(intervals),
            number(data["tick"], "tick", minimum=1e-8, maximum=1e5),
            tuple(sorted((iso(d), minutes(t)) for d, t in early.items())),
            data.get("price_unit"),
            adjustment_mode(data.get("adjustment", "unknown")),
            Calendar.parse(data.get("calendar")),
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

    def on_grid(self, at):
        """Keep malformed times out even when only arithmetic is requested."""
        t = minutes(at)
        if t not in self.ends:
            interval = next((a for a, b in self.hours if a <= t <= b), None)
            if (t - (interval if interval is not None else self.starts[0])) % 5:
                raise Problem("Heure hors de la grille de cinq minutes")
        return t

    def issue(self, day, at, until=None):
        """A cut needs a following bar immediately. An exit may end just before a break."""
        day = iso(day)
        start = self.on_grid(at)
        stop = self.on_grid(until) if until is not None else start
        closed = self.calendar.day_issue(day) if self.calendar else None
        if closed:
            return closed
        if self.end(day) < self.ends[-1] and max(start, stop) > self.end(day):
            return "early_close"
        for t in (start, stop):
            if t not in self.ends:
                return "off_session" if t <= self.starts[0] or t > self.ends[-1] else "session_break"
        if until is not None and start not in self.index:
            return "session_break" if start < self.ends[-1] else "off_session"
        return None

    def session(self, day, at, until):
        reason = self.issue(day, at, until)
        cal = self.calendar
        if reason:
            status, notice = "outside_session", SESSION_MESSAGES[reason]
        elif not cal or not cal.covers(day):
            status, notice = "unverified", "Calendrier non confirmé pour la séance. Disponibilité inconnue."
        else:
            status, notice = "within_hours", "Horaires compatibles avec le calendrier local déclaré."
        return {"status": status, "reason": reason, "notice": notice,
                "source": cal.source if cal else None, "as_of": cal.as_of if cal else None}

    def slot(self, at, day):
        reason = self.issue(day, at)
        if reason:
            raise Problem(SESSION_MESSAGES[reason])
        return self.ends.index(minutes(at))

    def json(self):
        return {
            "quote": self.quote,
            "timezone": self.timezone,
            "tick": self.tick,
            "hours": [[clock(a), clock(b)] for a, b in self.hours],
            "early": {d: clock(t) for d, t in self.early},
            **({"price_unit": self.price_unit} if self.price_unit else {}),
            "adjustment": self.adjustment,
            **({"calendar": self.calendar.json()} if self.calendar else {}),
        }


@dataclass
class Window:
    symbol: str
    market: Market
    date: str
    prior: list
    current: list
    skipped: dict
    price_origin: str | None = None
    last_closed: str | None = None
    timing: str = "historical"

    @property
    def stale(self):
        return self.timing == "stale" or (self.last_closed is not None and self.last_closed > self.asof)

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


class OriginConflict(Problem):
    """Contradictory declarations cannot be resolved by a fallback."""


def mark_origin(row, marks):
    flag = row.get("synthetic", "").strip().lower()
    if flag not in ("", "true", "false"):
        raise Problem("Colonne synthetic attendue à true ou false")
    marks.add({"true": "synthetic", "false": "historical", "": "unknown"}[flag])


def validate_row_units(row, market):
    if market and row.get("price_unit") and price_unit(row["price_unit"]) != market.quote:
        raise Problem("Unité de cotation CSV incompatible avec le marché")
    if market and row.get("adjustment") and adjustment_mode(row["adjustment"]) != market.adjustment:
        raise Problem("Ajustement CSV incompatible avec le marché")


def csv_origin(marks, declared=None):
    known = marks - {"unknown"}
    if declared is not None:
        if type(declared) is not bool:
            raise Problem("Indicateur synthetic invalide")
        known.add("synthetic" if declared else "historical")
    if len(known) > 1:
        raise OriginConflict("Origines des cours CSV contradictoires")
    # Any explicitly fictitious input makes this an exercise. Historical
    # status requires every selected row or a compatible global declaration.
    if "synthetic" in known:
        return "synthetic"
    if declared is None and "unknown" in marks:
        return None
    return next(iter(known), None)


def row_metadata(row):
    return row.get("synthetic", ""), row.get("price_unit"), row.get("adjustment")


def selected_metadata(metadata, dates, market):
    """Validate origin and basis only for prices that survived session selection."""
    marks, missing_basis = set(), False
    for d in dates:
        for flag, unit, adjustment in sorted(metadata[d], key=repr):
            mark_origin({"synthetic": flag}, marks)
            validate_row_units({"price_unit": unit, "adjustment": adjustment}, market)
            if not unit or not adjustment:
                missing_basis = True
    return marks, missing_basis


def selected_window(records, symbol, market, day, at, lookback, declared=None):
    """Keep row metadata with its session until the actual price window is known."""
    metadata = defaultdict(set)

    def inputs():
        for row in records:
            d, t = row["date"], row["time"]
            if t in market.start_labels and (d < day or (d == day and t < at)):
                metadata[d].add(row_metadata(row))
            yield tuple(row[k] for k in BAR_COLS[1:]) + (row.get("volume"),)

    window = prepare(symbol, market, day, at, inputs(), lookback)
    marks, _ = selected_metadata(metadata, [d for d, _ in window.prior] + [day], market)
    window.price_origin = csv_origin(marks, declared)
    return window


def csv_window(path, symbol, market, day, at, lookback=60, *, declared=None):
    records = (r for r in rows(path, BAR_COLS) if code(r["symbol"]) == code(symbol))
    return selected_window(records, symbol, market, day, at, lookback, declared)


def grouped(path):
    """Bound memory by one instrument. Reject a return to a closed group."""
    def group_key(row):
        # A bad key can surface while the previous group is still being consumed.
        try:
            return code(row["symbol"])
        except Problem as ex:
            raise CSVFormatError("Symbole CSV invalide pour le regroupement") from ex

    completed = set()
    for symbol, group in groupby(rows(path, BAR_COLS), group_key):
        if symbol in completed:
            raise Problem("Les lignes de chaque titre doivent être contiguës")
        completed.add(symbol)
        yield symbol, group


def read_chart(path):
    opener = gzip.open if str(path).lower().endswith(".gz") else open
    with opener(path, "rb") as f:
        raw = f.read(12_000_001)
    if len(raw) > 12_000_000:
        raise Problem("Historique JSON trop grand")
    try:
        payload = json.loads(raw)
        chart = payload["chart"]
        record = chart["result"][0]
        if not isinstance(record, dict) or not isinstance(record.get("meta"), dict):
            raise Problem("Métadonnées de marché absentes")
        flags = [node["synthetic"] for node in (payload, chart, record, record["meta"]) if "synthetic" in node]
        if any(type(x) is not bool for x in flags) or len(set(flags)) > 1:
            raise Problem("Origine des cours incohérente")
        if flags:
            record["synthetic"] = flags[0]
        return record
    except (KeyError, IndexError, TypeError) as err:
        raise Problem("Historique Yahoo v8 illisible") from err


def chart_origin(record, declared=None):
    flag = record.get("synthetic")
    if flag is None:
        return declared
    observed = "synthetic" if flag else "historical"
    if declared is not None and observed != declared:
        raise Problem("Le fichier et la déclaration d’origine des cours se contredisent")
    return observed


def chart_session(meta, market, day, tz, until):
    """Reconcile the dated regular session only. A different day's metadata cannot change history."""
    market.slot(until, day)
    close = market.end(day)
    period = meta.get("currentTradingPeriod", {})
    if not isinstance(period, dict):
        raise Problem("Horaires de marché illisibles")
    if "regular" not in period:
        return close
    regular = period["regular"]
    if not isinstance(regular, dict):
        raise Problem("Horaires de séance illisibles")

    def boundary(key):
        if type(regular.get(key)) is not int:
            raise Problem("Limite horaire invalide " + key)
        stamp = integer(regular[key], key, 1, 253402300799)
        dt = datetime.fromtimestamp(stamp, timezone.utc).astimezone(tz)
        if dt.second or dt.minute % 5:
            raise Problem("Limite de séance hors grille")
        return dt.date().isoformat(), dt.hour * 60 + dt.minute

    end_day, end = boundary("end")
    start = boundary("start") if "start" in regular else None
    if start and (start[0] != end_day or start[1] >= end):
        raise Problem("Bornes de séance incompatibles")
    if end_day != day:
        return close
    if start and start[1] != market.starts[0]:
        raise Problem("Ouverture annoncée incompatible avec le profil de marché")
    if end not in market.ends or minutes(until) > end:
        raise Problem("Séance raccourcie ou incohérente. Vérifier l’heure de sortie.")
    return min(close, end)


def yahoo_window(path, symbol, market, day, at, lookback=60, *, until=None, chart=None, now=None):
    """Only for files the user already has. Uses the IANA database for historical DST."""
    r = chart if chart is not None else read_chart(path)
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
    close = chart_session(meta, market, day, tz, until or at)
    q = r["indicators"]["quote"][0]
    stamps = r["timestamp"]
    if not isinstance(q, dict) or not isinstance(stamps, list) or not all(
        isinstance(q.get(k), list) and len(q[k]) == len(stamps) for k in ("open", "high", "low", "close")
    ):
        raise Problem("Longueurs de colonnes incohérentes")
    cutoff = min(number(meta.get("regularMarketTime"), "regularMarketTime", minimum=1),
                 (now or datetime.now(timezone.utc)).timestamp())
    volumes = q.get("volume")
    if volumes is None:
        volumes = [None] * len(stamps)
    if not isinstance(volumes, list) or len(volumes) != len(stamps):
        raise Problem("Nombre de volumes incohérent")

    def raw():
        for i, ts in enumerate(stamps):
            if not isinstance(ts, int) or ts % 300 or ts + 300 > cutoff:
                continue
            t = datetime.fromtimestamp(ts, timezone.utc).astimezone(tz)
            if t.date().isoformat() == day and t.hour * 60 + t.minute >= close:
                continue
            yield (
                t.date().isoformat(),
                t.strftime("%H:%M"),
                q["open"][i],
                q["high"][i],
                q["low"][i],
                q["close"][i],
                volumes[i],
            )

    w = prepare(symbol, market, day, at, raw(), lookback)
    w.price_origin = chart_origin(r)
    return w
