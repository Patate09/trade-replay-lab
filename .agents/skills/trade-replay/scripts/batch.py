"""Bounded-memory CSV job runner. One accounted outcome for every requested instrument."""

from __future__ import annotations

import hashlib
import re
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from common import (
    RELEASE,
    CSVFormatError,
    Problem,
    code,
    csv_out,
    file_digest,
    fresh_folder,
    integer,
    iso,
    pretty_counter,
    rows,
    save,
    strictly_json,
)
from economics import validate_levels
from engine import Profile, REASONS, check_params, outcome
from market import OriginConflict, csv_origin, grouped, selected_window

STRESS_NAMES = ("entry_slip", "round_trip_slip", "fx", "entry_slip_fx", "round_trip_slip_fx")
BUDGET_FIELDS = (
    "priced", "entry_cost", "exit_debit", "cash_required", "stop_loss", "gap_5_loss", "guard_price",
    "gap_guard_loss", "guard_exit", "guard_loss", "guard_overshoot", "daily_guard_overshoot", "cash_shortfall",
    "exposure_overshoot", "stop_overshoot", "daily_stop_overshoot", "gap_overshoot", "daily_gap_overshoot",
    "budget_exit_per_base", "affordable_with_risk",
)
STRESS_FIELDS = (*BUDGET_FIELDS, "stop_net", "target_net", "gap_5_net", "gap_5_tick_net")

COLUMNS = [
    "symbol",
    "state",
    "synthetic",
    "price_origin",
    "assumption_origin",
    "reason",
    "basis_status",
    "fee_effective_from",
    "fee_consulted_on",
    "fee_next_review",
    "fee_policy_due",
    "fee_due",
    "fee_due_sources",
    "tax_jurisdiction",
    "fx_entry_date",
    "fx_exit_date",
    "limits_date",
    "execution_date",
    "profile",
    "date",
    "at",
    "until",
    "sessions",
    "calendar_status",
    "missing_sessions",
    "unexpected_sessions",
    "price_unit",
    "adjustment",
    "feed_status",
    "signals",
    "currency",
    "entry",
    "stop",
    "target",
    "quantity",
    "base",
    "net_target",
    "net_stop",
    "gap_5_net",
    "gap_5_tick_net",
    "gap_5_price",
    "gap_5_tick_price",
    "affordable_under_stress",
    *BUDGET_FIELDS,
    *(f"{name}_{key}" for name in STRESS_NAMES for key in STRESS_FIELDS),
    "break_even_win_rate",
    "savings_unavailable",
    "savings_rate_date",
    "savings_minutes",
    "savings_interest",
    "savings_net_interest",
    "break_even",
    "break_even_market",
    "break_even_after_time",
    "paths",
    "positive_net",
    "mean_net",
    "price_model_only",
    "execution_capacity",
    "volume_only_exits",
    "volume_only_mean_net",
    "assumed_exits",
    "unconfirmed_exits",
    "missed_target",
    "execution_mean_net",
    "intact_net",
    "history_net",
    "history_priced",
    "history_unpriced",
    "fundable_considered",
    "fundable_signals",
    "fundable_synthetic",
    "fundable_excluded",
    "fundable_priced",
    "fundable_win_rate",
    "fundable_mean_net",
    "fundable_exclusions",
    "fundable_assumed",
    "fundable_unconfirmed",
    "fundable_missed_target",
    "fundable_execution_positive",
    "fundable_execution_mean_net",
    "fundable_unsupported_price_losses",
    "test_cases",
    "brier",
    "baseline",
    "seed",
]


def specs(manifest, profiles):
    base = strictly_json(profiles)
    if not isinstance(base, dict) or not base:
        raise Problem("Profils de marché manquants")
    if any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,47}", key) for key in base):
        raise Problem("Utiliser une clé de profil anonyme et courte, sans espace")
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
    basis = plan["basis"]
    test = hist.get("validation", {})
    eligible = hist.get("fundable", {})
    execution = hist.get("fundable_execution", {})
    return {
        "symbol": doc["symbol"],
        "state": doc["state"],
        "profile": profile,
        "reason": "|".join(doc["blocks"] + doc["cautions"]),
        "basis_status": basis["status"],
        "fee_effective_from": basis["fees"]["effective_from"],
        "fee_consulted_on": basis["fees"]["consulted_on"],
        "fee_next_review": basis["fees"]["next_review"],
        "fee_policy_due": basis["fees"].get("policy_due"),
        "fee_due": basis["fees"].get("due"),
        "fee_due_sources": "|".join(basis["fees"].get("due_sources", [])),
        "tax_jurisdiction": basis["tax"]["jurisdiction"],
        "fx_entry_date": basis["fx_entry"].get("as_of"),
        "fx_exit_date": basis["fx_exit"].get("as_of"),
        "limits_date": basis["limits"].get("as_of"),
        "execution_date": basis["execution"].get("as_of"),
        "date": doc["date"],
        "at": doc["at"],
        "until": doc["until"],
        "sessions": doc["data"]["sessions"],
        **{k: doc["data"]["coverage"][k] for k in
           ("calendar_status", "missing_sessions", "unexpected_sessions", "price_unit", "adjustment")},
        "feed_status": doc["evidence"]["status"],
        "signals": len(hist["signals"]) if hist else None,
        "currency": doc["costs"]["quote"],
        **doc["levels"],
        "quantity": plan["quantity"],
        "base": doc["costs"]["base"],
        "net_target": plan["target_net"],
        "net_stop": plan["stop_net"],
        "gap_5_net": plan["gap_5_net"],
        "gap_5_tick_net": plan["gap_5_tick_net"],
        "gap_5_price": plan["gap_5_price"],
        "gap_5_tick_price": plan["gap_5_tick_price"],
        "affordable_under_stress": plan["affordable_under_stress"],
        **{key: plan[key] for key in BUDGET_FIELDS},
        **{f"{name}_{key}": row.get(key) for name, row in plan["budget_stress"].items()
           for key in STRESS_FIELDS},
        "break_even_win_rate": plan["break_even_win_rate"],
        "savings_unavailable": plan["passive"]["unavailable"],
        "savings_rate_date": (plan["passive"]["savings"] or {}).get("as_of"),
        "savings_minutes": (plan["passive"]["savings"] or {}).get("accrual_minutes"),
        "savings_interest": (plan["passive"]["savings"] or {}).get("interest"),
        "savings_net_interest": (plan["passive"]["savings"] or {}).get("net_interest"),
        "break_even": plan["break_even_limit"],
        "break_even_market": plan["break_even_market"],
        "break_even_after_time": plan.get("break_even_after_time"),
        "paths": sim["n"],
        "positive_net": sim["positive_net"],
        "mean_net": sim["mean_net"],
        "price_model_only": True,
        "execution_capacity": doc["execution"]["capacity"],
        "volume_only_exits": doc["execution"]["volume_only"]["assumed"],
        "volume_only_mean_net": doc["execution"]["volume_only"]["mean_net"],
        "assumed_exits": doc["execution"]["assumed"],
        "unconfirmed_exits": doc["execution"]["unconfirmed"],
        "missed_target": doc["execution"]["missed_target"],
        "execution_mean_net": doc["execution"]["mean_net"],
        "intact_net": doc["intact"]["mean_net"],
        "history_net": hist.get("mean_net"),
        "history_priced": hist.get("n"),
        "history_unpriced": hist["omitted"].get("unpriced", 0) if hist else None,
        "fundable_considered": eligible.get("considered"),
        "fundable_signals": eligible.get("n"),
        "fundable_synthetic": eligible.get("synthetic"),
        "fundable_excluded": eligible.get("excluded"),
        "fundable_priced": eligible.get("priced"),
        "fundable_win_rate": eligible.get("win_rate"),
        "fundable_mean_net": eligible.get("mean_net"),
        "fundable_exclusions": "|".join(f"{k}={v}" for k, v in sorted(eligible.get("primary", {}).items())),
        "fundable_assumed": execution.get("assumed"),
        "fundable_unconfirmed": execution.get("unconfirmed"),
        "fundable_missed_target": execution.get("missed_target"),
        "fundable_execution_positive": execution.get("positive_net"),
        "fundable_execution_mean_net": execution.get("mean_net"),
        "fundable_unsupported_price_losses": execution.get("unsupported_price_results", {}).get("negative_net"),
        "test_cases": test.get("n"),
        "brier": test.get("brier_predicted"),
        "baseline": test.get("brier_baseline"),
        "seed": doc["model"]["seed"],
    }


def one(job):
    symbol, (name, p, day, at, explicit), w, paths, seed, validation = job
    try:
        doc = outcome(
            w, p, explicit, paths=paths, seed=job_seed(seed, symbol), validation=validation,
            detailed=False, origin="batch-csv"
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
        "synthetic": synthetic or any(r["synthetic"] for r in records),
        "price_origins": pretty_counter(r["price_origin"] for r in records),
        "assumption_origins": pretty_counter(r["assumption_origin"] for r in records),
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


def run(bars, manifest, profiles, out, *, paths=10000, seed=19, workers=1, validation=0, synthetic=None):
    out = fresh_folder(out)
    check_params(paths, seed, validation)
    workers = integer(workers, "workers", 1, 16)
    spec = specs(manifest, profiles)
    used, extras = set(), set()
    sources = {}
    invalid = []
    default_prices = csv_origin(set(), synthetic)

    def jobs():
        for symbol, raw in grouped(bars):
            if symbol not in spec:
                extras.add(symbol)
                continue
            used.add(symbol)
            name, p, day, at, _ = spec[symbol]
            try:
                window = selected_window(raw, symbol, p.market, day, at, p.lookback, synthetic)
            except (CSVFormatError, OriginConflict):
                raise
            except Problem as ex:
                invalid.append(dict(symbol=symbol, profile=name, date=day, at=at, state="INVALID", reason=str(ex)))
                continue
            sources[symbol] = window.price_origin
            yield symbol, spec[symbol], window, paths, seed, validation

    results = list(ordered_map(one, jobs(), workers))
    results.extend(invalid)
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
    # Include missing, invalid and waiting rows even when no outcome could be simulated.
    for row in results:
        origins = spec[row["symbol"]][1].origins(prices=sources.get(row["symbol"], default_prices))
        row.update(synthetic="synthetic" in origins.values(), price_origin=origins["prices"],
                   assumption_origin=origins["assumptions"])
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
