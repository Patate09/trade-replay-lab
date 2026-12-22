"""Coverage of local sessions. A weekday estimate is never a certified exchange calendar."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from basis import public_source
from common import Problem, iso, pretty_counter, verify_keys

ADJUSTMENTS = ("unknown", "raw", "split_adjusted", "total_return")


def price_unit(value):
    if (not isinstance(value, str) or not value.isascii() or not value.isalpha() or not value.isupper()
            or len(value) != 3 or value in ("GBX", "ZAC", "ILA")):
        raise Problem("Unité de prix incompatible, utiliser la devise principale")
    return value


def adjustment_mode(value):
    if value not in ADJUSTMENTS:
        raise Problem("Ajustement des cours non reconnu")
    return value


@dataclass(frozen=True)
class Calendar:
    source: str
    as_of: str
    start: str
    through: str
    closed: frozenset
    weekdays: tuple

    @classmethod
    def parse(cls, raw):
        if raw is None or isinstance(raw, cls):
            return raw
        fields = ("source", "as_of", "start", "through", "closed")
        verify_keys(raw, (*fields, "weekdays"), fields)
        source = public_source(raw["source"])
        start, end = iso(raw["start"]), iso(raw["through"])
        weekdays = raw.get("weekdays", [0, 1, 2, 3, 4])
        if (not source or start > end or not isinstance(weekdays, list) or not 1 <= len(weekdays) <= 7
                or any(type(x) is not int or not 0 <= x <= 6 for x in weekdays)
                or len(set(weekdays)) != len(weekdays)):
            raise Problem("Périmètre du calendrier invalide")
        days = raw["closed"]
        if not isinstance(days, list) or len(days) > 5000:
            raise Problem("Liste locale de jours fermés attendue")
        closed = frozenset(iso(d) for d in days)
        if len(closed) != len(days) or any(not start <= d <= end for d in closed):
            raise Problem("Fermeture répétée ou hors calendrier")
        return cls(source, iso(raw["as_of"]), start, end, closed, tuple(sorted(weekdays)))

    def covers(self, day):
        return self.as_of <= day and self.start <= day <= self.through

    def day_issue(self, day):
        if self.covers(day):
            if day in self.closed:
                return "market_closed"
            if date.fromisoformat(day).weekday() not in self.weekdays:
                return "weekday_closed"
        return None

    def json(self):
        return dict(source=self.source, as_of=self.as_of, start=self.start, through=self.through,
                    closed=sorted(self.closed), weekdays=list(self.weekdays))


def coverage(dates, cutoff, calendar=None):
    """Count in whole weeks, so even extreme gaps require only a bounded sample of dates."""
    end = date.fromisoformat(iso(cutoff)).toordinal()
    days = [date.fromisoformat(iso(d)).toordinal() for d in dates]
    if days != sorted(set(days)) or (days and days[-1] > end):
        raise Problem("Dates de séance incohérentes")
    start = days[0] if days else end
    calendar = Calendar.parse(calendar)
    if not calendar:
        status = "unknown"
    elif calendar.as_of > cutoff:
        status = "future"
    elif not days or calendar.start > dates[0] or calendar.through < cutoff:
        status = "partial"
    else:
        status = "synthetic" if calendar.source == "SYNTHETIC" else "documented"
    usable = status in ("documented", "synthetic")
    week = calendar.weekdays if usable else (0, 1, 2, 3, 4)
    closed = {date.fromisoformat(d).toordinal() for d in calendar.closed
              if dates[0] <= d <= cutoff and date.fromisoformat(d).weekday() in week} if usable else set()
    length = end - start + 1 if days else 0
    full, extra = divmod(length, 7)
    count = full * len(week) + sum((start - 1 + j) % 7 in week for j in range(extra)) - len(closed)

    def is_open(n):
        return (n - 1) % 7 in week and n not in closed

    unexpected = [d for d in days if not is_open(d)]
    missing = count - len(days) + len(unexpected)
    sample = []
    if missing:
        observed = set(days)
        for day in range(start, end + 1):
            if is_open(day) and day not in observed:
                sample.append(date.fromordinal(day).isoformat())
                if len(sample) >= min(missing, 5):
                    break
    return {
        "from": dates[0] if dates else None, "through": dates[-1] if dates else None,
        "span_days": length, "sessions_used": len(days), "calendar_status": status,
        "calendar_as_of": calendar.as_of if calendar else None,
        "expected_sessions": count, "missing_sessions": missing, "missing_dates": sample,
        "unexpected_sessions": len(unexpected), "documented_closures": len(closed),
        "max_gap_days": max((b - a - 1 for a, b in zip(days, days[1:] + [end])), default=0),
    }


def window_coverage(w):
    result = coverage([d for d, _ in w.prior] + [w.date], w.date, w.market.calendar)
    return {
        **result, "exclusions": pretty_counter(w.skipped.values()),
        "adjustment": w.market.adjustment, "price_unit": w.market.price_unit,
        "calendar_source": w.market.calendar.source if w.market.calendar else None,
    }
