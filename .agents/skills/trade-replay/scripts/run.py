#!/usr/bin/env python3
"""Trade Replay Lab, one command for research and paper decisions. Python 3.10+."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

from common import RELEASE, Problem, code, integer, save, strictly_json
from engine import Profile, load_window, outcome, parse_case
from sample import example_window, files, sample_plan
from tape import capsule
from pricing import add_commands, run_pricing


def options(p):
    p.add_argument("--out", type=Path, required=True, help="Local output directory")
    p.add_argument("--paths", type=int, default=10000)
    p.add_argument("--seed", type=int, default=19)
    p.add_argument(
        "--validation", type=int, default=1000, help="Forecasts per eligible holdout date. 0 disables."
    )
    p.add_argument("--events", type=Path, help="Local point-in-time event CSV")
    p.add_argument("--tape", action="store_true", help="Also write bars.json for local what-if replay")
    p.add_argument("--json-only", action="store_true", help="Skip the local HTML card")


def inputs(p):
    p.add_argument("--plan", type=Path, required=True)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--bars", type=Path, help="Start-stamped exchange-local CSV[.gz]")
    source.add_argument("--chart", type=Path, help="Saved Yahoo 5m chart JSON[.gz]")


def parser():
    a = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    a.add_argument("--version", action="version", version=RELEASE)
    sub = a.add_subparsers(dest="cmd", required=True)
    add_commands(sub)
    options(sub.add_parser("demo", help="Run the deterministic offline example"))
    p = sub.add_parser("test", help="Replay a plan or the first opening-range breakout")
    inputs(p)
    options(p)
    p = sub.add_parser("quick", help="Find and replay the first breakout of the last available session")
    p.add_argument("--symbol", required=True)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--download", action="store_true", help="Request one public chart")
    source.add_argument("--chart", type=Path)
    p.add_argument(
        "--profile", type=Path, help="Local profile JSON. Default is an illustrative USD/EUR profile."
    )
    p.add_argument("--fx", type=float, help="Quote units per account currency unit")
    p.add_argument("--qty", type=int)
    options(p)
    p = sub.add_parser("cost", help="Cost and budget gate without any candles or network access")
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--quantities", type=int, nargs="+")
    p = sub.add_parser("sample", help="Make synthetic CSV and plan files for offline use")
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser(
        "reference", help="Verify the original TSLA video example and run a fee-aware alternative"
    )
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--chart", type=Path)
    source.add_argument("--download", action="store_true", help="Explicitly fetch a pinned GitHub fixture")
    options(p)
    p = sub.add_parser("daily", help="Screen grouped daily, split-adjusted OHLCV for watch patterns")
    p.add_argument("--bars", type=Path, required=True)
    p.add_argument("--through", required=True, help="Last completed local session")
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("universe", help="Screen a global snapshot. Does not simulate any price paths.")
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--companies", type=Path)
    source.add_argument("--download", action="store_true", help="Explicitly fetch 4 public ranking tables")
    for x in ("sales", "earnings", "pe"):
        p.add_argument("--" + x, type=Path)
    p.add_argument("--extra", type=Path, action="append", default=[])
    p.add_argument("--watch", nargs="*", default=[])
    p.add_argument("--date", help="Observation date of local snapshot, YYYY-MM-DD")
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("batch", help="Stream sorted CSV[.gz], one analysis per requested symbol")
    for x in ("manifest", "profiles", "bars", "out"):
        p.add_argument("--" + x, type=Path, required=True)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--paths", type=int, default=10000)
    p.add_argument("--seed", type=int, default=19)
    p.add_argument("--validation", type=int, default=0)
    p.add_argument("--synthetic", action="store_true")
    for what in ("chart", "news"):
        p = sub.add_parser(what, help="Explicit one-symbol public download. Delayed or unavailable.")
        p.add_argument("--symbol", required=True)
        p.add_argument("--file", type=Path, required=True)
        if what == "news":
            p.add_argument("--timezone", required=True, help="IANA exchange time zone")
    for kind in ("facts", "disclosures"):
        p = sub.add_parser(kind, help="Local SEC company facts or House Clerk disclosure index")
        p.add_argument("--file", type=Path, required=True)
        p.add_argument("--before", required=True, help="Exclusive day YYYY-MM-DD")
        if kind == "facts":
            p.add_argument("--annual", action="store_true")
        else:
            p.add_argument("--member")
    p = sub.add_parser("events", help="Filter local news, earnings and disclosures at the plan time")
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--events", type=Path, required=True)
    p = sub.add_parser("check", help="Check a previous paper scenario against completed CSV bars, once")
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--bars", type=Path, required=True)
    p = sub.add_parser("decide", help="Record an explicit, local paper decision. Never sends orders.")
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--action", choices=["accept", "reject"], required=True)
    p.add_argument("--out", type=Path, required=True)
    return a


def analyze(a):
    if any(
        (a.out / name).exists()
        for name in ("wait.json", "bars.json", "report.html", "report.json", "reference.json", "source.json")
    ):
        raise Problem("Résultats existants. Choisir un nouveau dossier --out.")
    explicit = None
    original = None
    simulated = a.cmd == "demo"
    if simulated:
        w, p = example_window()
        origin = "synthetic"
    elif a.cmd == "quick":
        from openings import first_cross

        s = code(a.symbol)
        if a.profile:
            params = strictly_json(a.profile)
            params = params.get("profile", params)
        else:
            params = sample_plan()["profile"]
            params["limits"]["quantity"] = 1
            if a.fx is None:
                raise Problem("Exemple USD/EUR. Fournir --fx en USD par EUR ou charger un profil.")
            print(
                "Frais et budget fictifs du profil USD/EUR. Les vérifier avant interprétation.",
                file=sys.stderr,
            )
        if a.fx is not None:
            params["costs"]["per_base"] = a.fx
        if a.qty is not None:
            params["limits"]["quantity"] = a.qty
        p = Profile.parse(params)
        if a.download:
            from sources import get_chart

            a.chart = a.out / "chart.json"
            info = get_chart(s, a.chart)
            save(a.out / "source.json", info)
        w = first_cross(a.chart, s, p)
        if w is None:
            no = {
                "symbol": s,
                "state": "WAIT",
                "paper_only": True,
                "reason": "Aucun signal confirmé sur la dernière séance disponible.",
            }
            save(a.out / "wait.json", no)
            return no
        origin = "chart" if a.profile else "chart-example-fees"
    elif a.cmd == "reference":
        from reference import source_window, reference

        if a.download:
            from sources import get_reference

            a.chart = a.out / "TSLA-60d5m.json.gz"
            get_reference(a.chart)
        w = source_window(a.chart)
        original = {"16:00": reference(w), "15:55": reference(w, 76)}
        if original["16:00"]["counts"] != [2938, 2548, 4514] or original["16:00"]["historical"] != [
            13,
            15,
            5,
        ]:
            raise Problem("Référence non reproduite")
        spec = sample_plan()["profile"]
        spec["limits"].update(quantity=1)
        spec["costs"].update(slippage_bps=0, per_base=1.1253)
        spec["reward"] = 1
        p = Profile.parse(spec)
        origin = "pinned-tsla"
    else:
        raw = strictly_json(a.plan)
        origin = "chart" if a.chart else "csv"
        w, p, explicit = load_window(raw, a.chart or a.bars, origin)
        simulated = raw.get("synthetic", False)
    doc = outcome(
        w,
        p,
        explicit,
        paths=a.paths,
        seed=a.seed,
        validation=a.validation,
        event_path=a.events,
        synthetic=simulated,
        origin=origin,
    )
    if original:
        save(a.out / "reference.json", original)
    if a.tape:
        save(a.out / "bars.json", capsule(w, p, explicit, synthetic=simulated))
    if not a.json_only:
        from report import html_report
        from common import write_file

        write_file(a.out / "report.html", html_report(doc, original))
    save(a.out / "report.json", doc)
    return {
        k: doc[k] for k in ("symbol", "date", "at", "id", "state", "messages", "sizing", "sim", "paper_only")
    }


def execute(a):
    if a.cmd in ("fees", "compare", "spot"):
        return run_pricing(a)
    if a.cmd in {"demo", "test", "reference", "quick"}:
        return analyze(a)
    if a.cmd == "cost":
        from dataclasses import replace

        p, symbol, day, at, levels = parse_case(strictly_json(a.plan))
        if levels is None:
            raise Problem("Fournir entry, stop et target dans levels pour le test de coût")
        return {
            "paper_only": True,
            "symbol": symbol,
            "date": day,
            "at": at,
            "base": p.costs.base,
            "quote": p.costs.quote,
            "prices": levels,
            "cases": [
                replace(p.limits, quantity=integer(q, "quantity", 1, 10**7)).check(
                    levels, p.costs, p.market.tick
                )
                for q in a.quantities or [p.limits.quantity]
            ],
        }
    if a.cmd == "sample":
        files(a.out)
        return {"synthetic": True, "folder": str(a.out)}
    if a.cmd == "daily":
        from scanner import daily

        return daily(a.bars, a.through, a.out)
    if a.cmd == "universe":
        from universe import screen

        if a.download:
            from sources import get_snapshots

            if a.date or a.pe or a.sales or a.earnings:
                raise Problem("Ne pas mélanger observation téléchargée et anciennes tables")
            d = a.out / "raw"
            info = get_snapshots(d)
            a.date = info[0]["time"][:10]
            a.companies, a.sales, a.earnings, a.pe = (d / item["file"] for item in info)
        if not a.date:
            raise Problem("Date de collecte requise (--date)")
        s, _ = screen(
            a.companies,
            a.date,
            a.out,
            extra=a.extra,
            sales=a.sales,
            earnings=a.earnings,
            pe=a.pe,
            watch=a.watch,
        )
        return {k: v for k, v in s.items() if k not in ("by_country", "digests")}
    if a.cmd == "batch":
        from batch import run

        return run(
            a.bars,
            a.manifest,
            a.profiles,
            a.out,
            paths=a.paths,
            seed=a.seed,
            validation=a.validation,
            workers=a.workers,
            synthetic=a.synthetic,
        )
    if a.cmd in ("news", "chart"):
        from sources import get_chart, get_news

        return get_chart(a.symbol, a.file) if a.cmd == "chart" else get_news(a.symbol, a.timezone, a.file)
    if a.cmd == "facts":
        from documents import statements

        return statements(a.file, a.before, a.annual)
    if a.cmd == "disclosures":
        from documents import disclosures

        return disclosures(a.file, a.before, a.member)
    if a.cmd == "events":
        from evidence import events

        _, s, day, at, _ = parse_case(strictly_json(a.plan))
        return events(a.events, s, day, at)
    if a.cmd == "check":
        from paper import check_after

        return check_after(strictly_json(a.report), a.bars)
    if a.cmd == "decide":
        from paper import decision

        return decision(a.report, a.id, a.action, a.out)
    raise Problem("Commande inconnue")


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    try:
        result = execute(parser().parse_args(argv))
        print(json.dumps(result, indent=2, allow_nan=False, ensure_ascii=False))
        return 0
    except (
        OSError,
        ValueError,
        ZoneInfoNotFoundError,
        TypeError,
        KeyError,
        IndexError,
        ArithmeticError,
        EOFError,
    ) as err:
        print("trade-replay · " + str(err)[:320], file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
