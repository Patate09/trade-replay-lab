"""Daily watch filters for grouped, split-adjusted local data. No implied order."""

from __future__ import annotations

from collections import Counter
from itertools import groupby
from pathlib import Path
from statistics import median

from common import Problem, RELEASE, code, csv_out, fresh_folder, iso, pretty_counter, rows, save
from market import OriginConflict, bar, csv_origin, mark_origin
from sessions import Calendar, adjustment_mode, coverage, price_unit


def setups(days, expected, *, calendar=None, unit=None, adjustment="unknown", price_origin="unknown"):
    calendar = Calendar.parse(calendar)
    recent = days[-24:]
    meta = coverage([d for d, _ in recent], expected, calendar)
    meta.update(price_unit=price_unit(unit) if unit is not None else None,
                adjustment=adjustment_mode(adjustment), older_sessions=len(days) - len(recent))
    documented = bool(unit and adjustment == "split_adjusted" and meta["calendar_status"] == "documented")
    assumptions = ("synthetic" if calendar and calendar.source == "SYNTHETIC" else
                   "declared" if documented else "unknown")
    meta.update(price_origin=price_origin, assumption_origin=assumptions,
                synthetic="synthetic" in (price_origin, assumptions))
    if not days or days[-1][0] != expected:
        return {**meta, "status": "STALE"}
    if len(days) < 24:
        return {**meta, "status": "SHORT"}
    if meta["missing_sessions"] or (meta["unexpected_sessions"] and
                                    meta["calendar_status"] in ("documented", "synthetic")):
        return {**meta, "status": "DISCONTINUOUS"}
    watch = ("EXERCISE" if meta["synthetic"] else
             "WATCH" if documented and price_origin == "historical" else "REVIEW")
    bars = [v for _, v in days[-24:]]
    p = [b.c for b in bars]
    p0, p1 = p[-1], p[-2]
    volumes = [b.v for b in bars[-21:-1]]
    base = median(volumes) if None not in volumes else None
    relative = bars[-1].v / base if base and bars[-1].v is not None else None
    h20 = max(b.h for b in bars[-21:-1])
    # One-day rebound after a drawdown, or a tight pullback after a rise.
    low10 = min(p[-11:-1])
    drawdown = p1 / max(p[-21:-1]) - 1
    impulse = p[-6] / p[-16] - 1
    retreat = p0 / p[-6] - 1
    width = max(p[-5:]) / min(p[-5:]) - 1
    tests = {
        "breakout": p0 > h20 and relative is not None and relative >= 1.5,
        "oversold_bounce": drawdown <= -0.15 and p1 <= 1.02 * low10 and p0 >= p1 * 1.02,
        "flag_candidate": impulse >= 0.12 and -0.08 <= retreat <= 0 and width <= 0.06,
    }
    return {
        **meta,
        "status": watch if any(tests.values()) else "NONE",
        "patterns": "|".join(s for s, v in tests.items() if v),
        "close": p0,
        "prior_high_20": h20,
        "volume_ratio": round(relative, 3) if relative is not None else None,
        "return_20_pct": round((p0 / p[-21] - 1) * 100, 3),
    }


def daily(path, through, out, *, calendar=None, unit=None, adjustment=None, synthetic=None):
    """Supply closed regular sessions of one or more exchanges that share the requested date."""
    cutoff = iso(through)
    csv_origin(set(), synthetic)
    out = fresh_folder(out)
    calendar = Calendar.parse(calendar)
    if unit is not None:
        price_unit(unit)
    if adjustment is not None:
        adjustment_mode(adjustment)
    excluded = Counter()
    result = []
    closed = set()
    for symbol, group in groupby(
        rows(path, ["symbol", "date", "open", "high", "low", "close", "volume"]), lambda r: code(r["symbol"])
    ):
        if symbol in closed:
            raise Problem("Regrouper les dates de chaque symbole")
        closed.add(symbol)
        values, units, adjustments = {}, set(), set()
        if unit is not None:
            units.add(unit)
        if adjustment is not None:
            adjustments.add(adjustment)
        reasons, duplicates, marks = Counter(), set(), set()
        missing_unit = missing_adjustment = False
        for r in group:
            d = iso(r["date"])
            if d > cutoff:
                excluded["future"] += 1
                continue
            if d in values:
                duplicates.add(d)
            values[d] = r
        # Select dates before reading metadata. A bad recent row cannot be
        # silently replaced by the 25th most recent bar.
        recent = []
        for d in sorted(values)[-24:]:
            r = values[d]
            if d in duplicates:
                reasons["duplicate"] += 1
            try:
                mark_origin(r, marks)
                if r.get("price_unit"):
                    units.add(price_unit(r["price_unit"]))
                elif not unit:
                    missing_unit = True
                if r.get("adjustment"):
                    adjustments.add(adjustment_mode(r["adjustment"]))
                elif not adjustment:
                    missing_adjustment = True
            except Problem:
                reasons["invalid_metadata"] += 1
                continue
            try:
                recent.append((d, bar(*(r[k] for k in ("open", "high", "low", "close", "volume")))))
            except Problem:
                reasons["invalid_bar"] += 1
        if len(units) > 1 or len(adjustments) > 1:
            reasons["metadata_conflict"] += 1
        try:
            origin = csv_origin(marks, synthetic) or "unknown"
        except OriginConflict:
            origin = "conflict"
            reasons["origin_conflict"] += 1
        excluded.update(reasons)
        if reasons:
            stats = {"status": "INVALID", "reason": "|".join(sorted(reasons)),
                     "price_origin": origin,
                     "assumption_origin": "synthetic" if calendar and calendar.source == "SYNTHETIC" else "unknown",
                     "synthetic": bool("synthetic" in marks or synthetic or (calendar and calendar.source == "SYNTHETIC")),
                     "sessions_used": 0}
        else:
            stats = setups(recent, cutoff, calendar=calendar, price_origin=origin,
                           unit=None if missing_unit else next(iter(units), None),
                           adjustment="unknown" if missing_adjustment else next(iter(adjustments), "unknown"))
            stats["missing_dates"] = "|".join(stats["missing_dates"])
        stats.update(source_rows=len(values), older_sessions=max(0, len(values) - 24))
        result.append({"symbol": symbol, **stats})
    if not result:
        raise Problem("Aucun titre dans le fichier")
    csv_out(
        Path(out) / "daily.csv",
        ["symbol", "status", "reason", "price_origin", "assumption_origin", "synthetic",
         "calendar_status", "calendar_as_of", "price_unit", "adjustment",
         "source_rows", "older_sessions", "from", "through", "span_days", "sessions_used", "expected_sessions",
         "missing_sessions", "missing_dates", "unexpected_sessions", "documented_closures", "max_gap_days",
         "patterns", "close", "prior_high_20", "volume_ratio", "return_20_pct"],
        result,
    )
    report = {
        "version": RELEASE,
        "through": cutoff, "paper_only": True, "synthetic": any(r["synthetic"] for r in result),
        "price_origins": pretty_counter(r["price_origin"] for r in result),
        "assumption_origins": pretty_counter(r["assumption_origin"] for r in result),
        "symbols": len(result),
        "status": pretty_counter(r["status"] for r in result),
        "calendar": calendar.json() if calendar else None,
        "calendar_status": pretty_counter(r.get("calendar_status", "not_assessed") for r in result),
        "excluded_rows": dict(excluded),
        "notice": "Calendrier absent ou hors période, estimation du lundi au vendredi. "
                  "WATCH exige des cours déclarés historiques. EXERCISE signale des données fictives. "
                  "Recherche sur papier uniquement.",
        "orders": 0,
    }
    save(Path(out) / "daily.json", report)
    return report
