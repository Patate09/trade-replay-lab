"""Synthetic data generator for offline smoke tests. No downloaded market data."""

from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

from common import clock, fresh_folder, save, strictly_json
from engine import Profile
from market import BAR_COLS, prepare

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def sample_plan():
    return strictly_json(ASSETS / "example.json")


def days_before(day, size):
    d = date.fromisoformat(day)
    ds = []
    while len(ds) < size:
        d -= timedelta(days=1)
        if d.weekday() < 5:
            ds.append(d.isoformat())
    return list(reversed(ds))


def sample_bars(series=0, size=60):
    """Deliberately put the first breakout on the last known bar to exercise all paths."""
    r = random.Random(12791 + series).random
    times = [clock(570 + i * 5) for i in range(78)]
    day = "2025-03-03"
    base = 100 + (series % 1001) / 10
    for d in days_before(day, size):
        p = base * (0.94 + 0.12 * r())
        vol = 0.003 + r() * 0.004
        for t in times:
            a = p * (0.9999 + 0.0002 * r())
            p = a * (1 + (r() - 0.496) * vol)
            h, low = max(a, p) * (1 + 0.0013 * r()), min(a, p) * (1 - 0.0013 * r())
            yield d, t, round(a, 4), round(h, 4), round(low, 4), round(p, 4), 5000
    p = base
    for t, offset in zip(times, [0.35, -0.31, 0.68, 0.47, 0.12, 0.48, 0.77, 0.8, 1.5]):
        end = round(base + offset, 2)
        yield day, t, p, round(max(p, end) + 0.28, 2), round(min(p, end) - 0.24, 2), end, 7800
        p = end


def example_window(index=0, days=60):
    plan = sample_plan()
    p = Profile.parse(plan["profile"])
    window = prepare(plan["symbol"], p.market, plan["date"], plan["at"], sample_bars(index, days))
    window.price_origin = "synthetic"
    return window, p


def files(out, count=1, days=60):
    out = fresh_folder(out)
    spec = sample_plan()
    save(out / "profiles.json", {"test": spec["profile"]})
    save(out / "plan.json", spec)
    with (
        (out / "bars.csv").open("x", newline="", encoding="utf-8") as f,
        (out / "manifest.csv").open("x", newline="", encoding="utf-8") as m,
    ):
        writer, manifest = csv.writer(f), csv.writer(m)
        writer.writerow(BAR_COLS + ["volume", "synthetic"])
        manifest.writerow(["symbol", "profile", "date", "at"])
        for i in range(count):
            symbol = "FICT" if i == 0 else f"FICT{i:06d}"
            manifest.writerow([symbol, "test", spec["date"], spec["at"]])
            writer.writerows((symbol, *b, "true") for b in sample_bars(i, days))
