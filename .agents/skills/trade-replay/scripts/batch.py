"""Bounded-memory CSV job runner. One accounted outcome for every requested instrument."""

from __future__ import annotations

import hashlib
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from common import (
    RELEASE,
    Problem,
    code,
    csv_out,
    file_digest,
    integer,
    iso,
    pretty_counter,
    rows,
    save,
    strictly_json,
)
from economics import validate_levels
from engine import Profile, REASONS, check_params, outcome
from market import grouped, prepare

COLUMNS = [
    "symbol",
    "state",
    "reason",
    "profile",
    "date",
    "at",
    "until",
    "sessions",
    "signals",
    "currency",
    "entry",
    "stop",
    "target",
    "quantity",
    "base",
    "net_target",
    "net_stop",
    "break_even",
    "paths",
    "positive_net",
    "mean_net",
    "intact_net",
    "history_net",
    "test_cases",
    "brier",
    "baseline",
    "seed",
]


def specs(manifest, profiles):
    base = strictly_json(profiles)
    if not isinstance(base, dict) or not base:
        raise Problem("Profils de marché manquants")
    settings = {name: Profile.parse(v) for name, v in base.items()}
    manifest_rows = {}
    for r in rows(manifest, ("symbol", "profile", "date", "at")):
        s = code(r["symbol"])
        if s in manifest_rows:
            raise Problem(f"Symbole répété {s}")
        name = r["profile"]
        if name not in settings:
            raise Problem(f"Profil absent pour {s}")
        m = settings[name].market
        d, at = iso(r["date"]), r["at"]
        m.slot(at, d)
        levels = [r.get(k, "") for k in ("entry", "stop", "target")]
        explicit = validate_levels(levels, m.tick) if any(levels) else None
        manifest_rows[s] = (name, settings[name], d, at, explicit)
    if not manifest_rows:
        raise Problem("Liste de travail vide")
    return manifest_rows


def job_seed(seed, symbol):
    # Stable with respect to ordering and the number of workers, independent of Python's hash salt.
    return int.from_bytes(hashlib.sha256(f"{seed}/{symbol}".encode()).digest()[:4], "big")


def compact(doc, profile):
    sim, plan, hist = doc["sim"], doc["sizing"], doc["history"] or {}
    test = hist.get("validation", {})
    return {
        "symbol": doc["symbol"],
        "state": doc["state"],
        "profile": profile,
        "reason": "|".join(doc["blocks"] + doc["cautions"]),
        "date": doc["date"],
        "at": doc["at"],
        "until": doc["until"],
        "sessions": doc["data"]["sessions"],
        "signals": hist.get("n"),
        "currency": doc["costs"]["quote"],
        **doc["levels"],
        "quantity": plan["quantity"],
        "base": doc["costs"]["base"],
        "net_target": plan["target_net"],
        "net_stop": plan["stop_net"],
        "break_even": plan["break_even_limit"],
        "paths": sim["n"],
        "positive_net": sim["positive_net"],
        "mean_net": sim["mean_net"],
        "intact_net": doc["intact"]["mean_net"],
        "history_net": hist.get("mean_net"),
        "test_cases": test.get("n"),
        "brier": test.get("brier_predicted"),
        "baseline": test.get("brier_baseline"),
        "seed": doc["model"]["seed"],
    }


def one(job):
    symbol, (name, p, day, at, explicit), raw, paths, seed, validation = job
    try:
        w = prepare(symbol, p.market, day, at, raw, p.lookback)
        doc = outcome(
            w, p, explicit, paths=paths, seed=job_seed(seed, symbol), validation=validation, detailed=False
        )
        return compact(doc, name)
    except Problem as ex:
        skip = str(ex) in (REASONS["no_signal"], REASONS["stale"])
        return dict(
            symbol=symbol, profile=name, date=day, at=at, state="WAIT" if skip else "INVALID", reason=str(ex)
        )


def ordered_map(worker, jobs, workers):
    if workers == 1:
        yield from map(worker, jobs)
        return
    with ProcessPoolExecutor(max_workers=workers) as pool:
        pending = deque()
        for job in jobs:
            pending.append(pool.submit(worker, job))
            if len(pending) >= 2 * workers:
                yield pending.popleft().result()
        while pending:
            yield pending.popleft().result()


def export(results, out, *, synthetic, seed, extras=(), digests=None):
    records = sorted(results, key=lambda x: x["symbol"])
    if not records or len(set(r["symbol"] for r in records)) != len(records):
        raise Problem("Lot vide ou identifiants en double")
    aggregate = {
        "version": RELEASE,
        "kind": "intraday",
        "paper_only": True,
        "synthetic": synthetic,
        "seed": seed,
        "requested": len(records),
        "states": pretty_counter(r["state"] for r in records),
        "unrequested_in_bars": len(extras),
        "simulated": sum(bool(r.get("paths")) for r in records),
        "paths": sum(r.get("paths", 0) for r in records),
        "digests": digests or {},
    }
    csv_out(Path(out) / "results.csv", COLUMNS, records)
    save(Path(out) / "batch.json", aggregate)
    return aggregate


def run(bars, manifest, profiles, out, *, paths=10000, seed=19, workers=1, validation=0, synthetic=False):
    check_params(paths, seed, validation)
    workers = integer(workers, "workers", 1, 16)
    spec = specs(manifest, profiles)
    used, extras = set(), set()

    def jobs():
        for symbol, raw in grouped(bars):
            if symbol not in spec:
                extras.add(symbol)
                continue
            used.add(symbol)
            yield symbol, spec[symbol], list(raw), paths, seed, validation

    results = list(ordered_map(one, jobs(), workers))
    results.extend(
        {
            "symbol": k,
            "profile": spec[k][0],
            "date": spec[k][2],
            "at": spec[k][3],
            "state": "MISSING",
            "reason": "no_data",
        }
        for k in spec.keys() - used
    )
    return export(
        results,
        out,
        synthetic=synthetic,
        seed=seed,
        extras=extras,
        digests={
            "bars": file_digest(bars),
            "manifest": file_digest(manifest),
            "profiles": file_digest(profiles),
        },
    )
