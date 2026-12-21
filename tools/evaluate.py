"""Chronological diagnostics on user-supplied 5-minute files. No cross-ticker optimization."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path
from statistics import fmean

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".agents/skills/trade-replay/scripts"))
from common import Problem, clock, csv_out, file_digest, save, strictly_json
from engine import Profile
from market import yahoo_window
from simulation import historical


def aggregate(test, reference="baseline"):
    """Paired Brier difference, resampling whole dates to preserve same-day co-movement."""
    if not test:
        return {"rows": 0}
    groups = defaultdict(list)
    errors, naive = [], []
    for r in test:
        a = (r["predicted"] - r["observed"]) ** 2
        b = (r[reference] - r["observed"]) ** 2
        errors.append(a)
        naive.append(b)
        groups[r["date"]].append(a - b)
    dates = sorted(groups)
    n = len(dates)
    rng = random.Random(918)
    draws = []
    # Circular moving blocks of five observed dates. Descriptive, not a significance claim.
    for _ in range(5000):
        starts = [rng.randrange(n) for _ in range(math.ceil(n / 5))]
        rows = [groups[dates[(starts[j // 5] + j % 5) % n]] for j in range(n)]
        draws.append(fmean(x for vals in rows for x in vals))
    draws.sort()
    return dict(
        rows=len(errors),
        first=dates[0],
        last=dates[-1],
        dates=len(dates),
        positive=sum(x["observed"] for x in test),
        predicted=round(fmean(x["predicted"] for x in test), 6),
        model=round(fmean(errors), 7),
        baseline=round(fmean(naive), 7),
        difference=round(fmean(errors) - fmean(naive), 7),
        paired_block_interval=[round(draws[j], 7) for j in (124, 4874)],
    )


def evaluate(items, reps, out):
    metrics, skipped, raw = [], [], []
    for sym, file, params, day in items:
        p = Profile.parse(params)
        try:
            # Use only the first closed bar to locate the anchor date.
            # Historical scoring is strictly prior to it, even for an incomplete current session.
            w = yahoo_window(file, sym, p.market, day, clock(p.market.ends[0]), p.lookback)
        except Problem as ex:
            skipped.append({"symbol": sym, "reason": str(ex)})
            continue
        last = p.market.slot(p.until, day)
        h = historical(
            w.prior, p.market, last, p.opening_bars, p.reward, p.costs, p.limits.quantity, 19, p.block, reps
        )
        check = h["validation"]
        raw.extend({"symbol": sym, **row} for row in check["observations"])
        metrics.append(
            {
                "symbol": sym,
                "sha256": file_digest(file),
                "day": day,
                "full": len(w.prior),
                "omitted": len(w.skipped),
                "trades": h["n"],
                "net_positive": h["positive_net"],
                "quantity": p.limits.quantity,
                "net_mean": h["mean_net"],
                "currency": p.costs.base,
                "test_n": check["n"],
                "model": check.get("brier_predicted"),
                "baseline": check.get("brier_baseline"),
            }
        )
    data = {
        "summary": aggregate(raw),
        "vs_cost": aggregate(raw, "cost_rule"),
        "vs_intact": aggregate(raw, "intact"),
        "viable": aggregate([r for r in raw if r["possible_at_close"]], "cost_rule"),
        "replays": reps,
        "metrics": metrics,
        "skipped": skipped,
    }
    save(Path(out) / "walk.json", data)
    csv_out(
        Path(out) / "walk.csv",
        [
            "symbol",
            "date",
            "training_through",
            "observed",
            "predicted",
            "baseline",
            "cost_rule",
            "intact",
            "possible_at_close",
        ],
        raw,
    )
    return data


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    group = a.add_mutually_exclusive_group(required=True)
    group.add_argument("--reference", type=Path, help="Local copy of the exact historical TSLA example")
    group.add_argument(
        "--cases",
        type=Path,
        help="JSON array of objects with symbol, chart, date, profile (paths relative to JSON)",
    )
    a.add_argument("--replays", type=int, default=1000)
    a.add_argument("--out", type=Path, required=True)
    opt = a.parse_args()
    if not 100 <= opt.replays <= 5000:
        a.error("100 <= replays <= 5000")
    if opt.reference:
        from reference import source_window
        from sample import ASSETS

        source_window(opt.reference)
        params = strictly_json(ASSETS / "price-check.json")
        cases = [(params["symbol"], opt.reference, params["profile"], params["date"])]
    else:
        cases = [
            (v["symbol"], opt.cases.parent / v["chart"], v["profile"], v["date"])
            for v in strictly_json(opt.cases)
        ]
    result = evaluate(cases, opt.replays, opt.out)
    print(json.dumps({k: v for k, v in result.items() if k != "metrics"}, indent=2))
    if not result["summary"]["rows"]:
        raise SystemExit("No usable holdouts. See walk.json for omissions.")
