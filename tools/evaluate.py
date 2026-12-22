"""Chronological diagnostics on user-supplied 5-minute files. No cross-ticker optimization."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".agents/skills/trade-replay/scripts"))
from common import RELEASE, Problem, clock, code, csv_out, file_digest, fresh_folder, save, strictly_json
from engine import Profile
from market import chart_origin, read_chart, yahoo_window
from sessions import window_coverage
from simulation import historical
from validation import assess, paired


def aggregate(test, reference="baseline"):
    """Keep the original API and use the same paired comparison as the reserved study."""
    return paired(test, reference)


def evaluate(items, reps, out):
    out = fresh_folder(out)
    metrics, skipped, raw = [], [], []
    for sym, file, params, day, *flags in items:
        sym = code(sym)
        p = Profile.parse(params)
        synthetic = flags[0] if flags else None
        origins = p.origins(synthetic)
        try:
            chart = read_chart(file)
            origins = p.origins(synthetic, prices=chart_origin(chart))
            # Use only the first closed bar to locate the anchor date.
            # Historical scoring is strictly prior to it, even for an incomplete current session.
            w = yahoo_window(file, sym, p.market, day, clock(p.market.ends[0]), p.lookback, chart=chart)
        except Problem as ex:
            skipped.append({"symbol": sym, "reason": str(ex), "provenance": origins,
                            "synthetic": "synthetic" in origins.values()})
            continue
        last = p.market.slot(p.until, day)
        h = historical(
            w.prior, p.market, last, p.opening_bars, p.reward, p.costs, p.limits.quantity, 19, p.block, reps,
            profile=p, history_profiles=flags[1] if len(flags) > 1 else None, price_origin=origins["prices"]
        )
        check = h["validation"]
        quality = window_coverage(w)
        tags = {"synthetic": "synthetic" in origins.values(), "price_origin": origins["prices"],
                "scenario_date": day, "basis_status": "conditional", "constant_scenario_costs": True,
                "calendar_status": quality["calendar_status"], "missing_sessions": quality["missing_sessions"],
                "price_unit": quality["price_unit"], "adjustment": quality["adjustment"],
                "assumption_origin": origins["assumptions"], "price_model_only": True}
        cases = {r["date"]: r for r in h["fundable"]["cases"]}
        executions = {r["date"]: r for r in h["fundable_execution"]["cases"]}
        for r in check["observations"]:
            x = executions.get(r["date"], {})
            item = cases[r["date"]]
            raw.append({"symbol": sym, "currency": p.costs.base, **tags, **r, "fundable": item["included"],
                        "fundable_synthetic": h["fundable"]["synthetic"],
                        "entry_volume_state": x.get("entry_volume_state"),
                        "exit_volume_state": x.get("exit_volume_state"),
                        "fundable_assumed": x.get("assumed"), "fundable_missed_target": x.get("missed_target"),
                        "fundable_execution_net": x.get("net"),
                        "fundable_net": item["net"], "funding_exclusions": "|".join(item["reasons"])})
        metrics.append(
            {
                "symbol": sym,
                **tags,
                "provenance": origins,
                "coverage": quality,
                "sha256": file_digest(file),
                "day": day,
                "full": len(w.prior),
                "omitted": len(w.skipped),
                "trades": h["n"],
                "signals": len(h["signals"]),
                "unpriced": h["omitted"].get("unpriced", 0),
                "signal_omissions": h["omissions"],
                "assessment": check["assessment"],
                "assumptions": h["assumptions"],
                "fundable": h["fundable"],
                "fundable_execution": h["fundable_execution"],
                "net_positive": h["positive_net"],
                "quantity": p.limits.quantity,
                "net_mean": h["mean_net"],
                "currency": p.costs.base,
                "test_n": check["n"],
                "test_mean_net": check.get("mean_net"),
                "model": check.get("brier_predicted"),
                "baseline": check.get("brier_baseline"),
            }
        )
    data = {
        "version": RELEASE,
        "paper_only": True,
        "price_model_only": True,
        "basis_status": "conditional",
        "constant_scenario_costs": True,
        "synthetic": any(x["synthetic"] for x in metrics + skipped),
        "assessment": assess(raw, failures=["skipped_inputs"] if skipped else []),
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
            "synthetic",
            "price_origin",
            "assumption_origin",
            "price_model_only",
            "scenario_date",
            "basis_status",
            "constant_scenario_costs",
            "calendar_status",
            "missing_sessions",
            "price_unit",
            "adjustment",
            "date",
            "training_through",
            "observed",
            "observed_net",
            "fundable",
            "fundable_synthetic",
            "fundable_net",
            "funding_exclusions",
            "entry_volume_state",
            "exit_volume_state",
            "fundable_assumed",
            "fundable_missed_target",
            "fundable_execution_net",
            "currency",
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
        cases = [(params["symbol"], opt.reference, params["profile"], params["date"], params.get("synthetic"))]
    else:
        cases = [
            (v["symbol"], opt.cases.parent / v["chart"], v["profile"], v["date"], v.get("synthetic"),
             strictly_json(opt.cases.parent / v["history_profiles"]) if "history_profiles" in v else None)
            for v in strictly_json(opt.cases)
        ]
    result = evaluate(cases, opt.replays, opt.out)
    print(json.dumps({k: v for k, v in result.items() if k != "metrics"}, indent=2))
    if not result["summary"]["rows"]:
        raise SystemExit("No usable holdouts. See walk.json for omissions.")
