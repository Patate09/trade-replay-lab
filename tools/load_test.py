"""Stress the actual CSV ingestion, simulation, accounting and coverage paths."""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".agents/skills/trade-replay/scripts"))
from sample import files
from batch import run
from common import integer


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("out", type=Path)
    a.add_argument("--instruments", type=int, default=25)
    a.add_argument("--days", type=int, default=24)
    a.add_argument("--paths", type=int, default=10000)
    a.add_argument("--workers", type=int, default=1)
    args = a.parse_args()
    o = args.out
    n = integer(args.instruments, "instruments", 1, 200000)
    d = integer(args.days, "days", 15, 60)
    t = time.perf_counter()
    files(o, n, d)
    start = time.perf_counter()
    print(f"{n} synthetic symbols generated in {start - t:.2f} s", flush=True)
    data = run(
        o / "bars.csv",
        o / "manifest.csv",
        o / "profiles.json",
        o / "output",
        paths=args.paths,
        workers=args.workers,
        synthetic=True,
    )
    duration = time.perf_counter() - start
    if data["simulated"] != n or data["paths"] != n * args.paths:
        raise SystemExit("Some scenarios are missing")
    print(json.dumps({**data, "seconds": round(duration, 3), "days": d, "workers": args.workers}))


if __name__ == "__main__":
    main()
