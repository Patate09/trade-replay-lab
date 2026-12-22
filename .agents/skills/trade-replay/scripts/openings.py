"""Find the first observed breakout without touching later prices, or abstain."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from common import Problem, clock, number
from market import bar, chart_session, read_chart, yahoo_window
from simulation import opening_signal


def first_cross(path, symbol, profile, now=None, *, chart=None):
    """Previous eligible sessions still come from the strict point-in-time loader."""
    r = chart if chart is not None else read_chart(path)
    meta = r["meta"]
    m = profile.market
    if (
        meta["symbol"] != symbol
        or meta.get("dataGranularity") != "5m"
        or meta.get("exchangeTimezoneName") != m.timezone
        or meta["currency"] != m.quote
        or meta.get("instrumentType") != "EQUITY"
    ):
        raise Problem("Confirmez l’action, la place, la devise et le fuseau du profil")
    zone = ZoneInfo(m.timezone)
    current = (now or datetime.now(timezone.utc)).astimezone(zone)
    limit = min(
        number(meta.get("regularMarketTime"), "regularMarketTime", minimum=1),
        current.timestamp(),
    )
    q = r["indicators"]["quote"][0]
    all_days = {}
    for j, ts in enumerate(r["timestamp"]):
        if not isinstance(ts, int) or ts % 300 or ts + 300 > limit:
            continue
        dt = datetime.fromtimestamp(ts, timezone.utc).astimezone(zone)
        idx = m.index.get(60 * dt.hour + dt.minute)
        if idx is not None:
            rows = all_days.setdefault(dt.date().isoformat(), {})
            rows[idx] = j if idx not in rows else None
    if not all_days:
        raise Problem("Aucune bougie clôturée")
    day = max(all_days)
    close = chart_session(meta, m, day, zone, profile.until)
    last = m.slot(profile.until, day)
    present = {i: j for i, j in all_days[day].items() if m.ends[i] <= close}
    if not present:
        raise Problem("Aucune bougie régulière clôturée")
    today = []
    for i in range(min(max(present) + 1, last)):
        j = present.get(i)
        if j is None:
            raise Problem("Bougie absente ou répétée avant le signal")
        today.append(bar(*(q[key][j] for key in ("open", "high", "low", "close"))))
        if opening_signal(today, profile.opening_bars):
            w = yahoo_window(path, symbol, m, day, clock(m.ends[i]), profile.lookback,
                             until=profile.until, chart=r, now=current)
            w.last_closed = clock(m.ends[max(present)])
            old = (max(present) > i or day != current.date().isoformat()
                   or current.hour * 60 + current.minute >= m.ends[i] + 5)
            w.timing = "stale" if old else "at_cut"
            return w
    return None
