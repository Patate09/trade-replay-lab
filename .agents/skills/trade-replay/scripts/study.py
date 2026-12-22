"""One locked training period and one later period. No tuning on held-out data."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
from statistics import fmean

from basis import terms
from common import RELEASE, Problem, code, digest, iso, minutes, rows, save, write_file
from engine import parse_case
from financing import assumptions
from market import BAR_COLS, bar, csv_origin, row_metadata, selected_metadata
from protocol import consume, register, specification
from simulation import historical
from validation import POLICY, assess


def period(plan, day):
    if plan["train_from"] <= day <= plan["train_through"]:
        return "development"
    if plan["test_from"] <= day <= plan["test_through"]:
        return "reserved"
    return None


def read_sessions(path, plan, p):
    market = p.market
    metadata, issues = defaultdict(set), set()
    grouped, bad = defaultdict(dict), {}
    for row in rows(path, BAR_COLS):
        day = row["date"]
        if code(row["symbol"]) != plan["symbol"] or not period(plan, iso(day)):
            continue
        if row["time"] not in market.start_labels:
            bad[day] = "off_grid"
            continue
        if len(grouped) > 500 or len(bad) > 500:
            raise Problem("Plus de 500 dates dans le protocole")
        metadata[day].add(row_metadata(row))
        i = market.start_labels[row["time"]]
        if i in grouped[day]:
            bad[day] = "duplicate"
        try:
            grouped[day][i] = bar(*(row[k] for k in BAR_COLS[3:]), row.get("volume"))
        except Problem:
            bad[day] = "invalid_ohlc"
    data = []
    for day, by_slot in sorted(grouped.items()):
        if day in bad:
            continue
        if market.end(day) != market.ends[-1]:
            bad[day] = "short_day"
        elif len(by_slot) != len(market.starts):
            bad[day] = "incomplete"
        else:
            data.append((day, [by_slot[i] for i in range(len(by_slot))]))
    selected, missing_basis = selected_metadata(metadata, (d for d, _ in data), market)
    if missing_basis:
        issues.add("price_basis")
    declaration = plan["profile_input"].get("synthetic")
    if "unknown" in selected and declaration is None:
        issues.add("origin_unknown")
    return data, csv_origin(selected, declaration) or "unknown", bad, issues


def calendar_check(start, end, days, cal):
    """Include both boundaries, even when the file is missing its first or last session."""
    a, b = (date.fromisoformat(x).toordinal() for x in (start, end))
    usable = bool(cal and cal.as_of <= start and cal.start <= start and cal.through >= end)
    weekdays = cal.weekdays if usable else (0, 1, 2, 3, 4)
    closed = {date.fromisoformat(d).toordinal() for d in cal.closed if start <= d <= end} if usable else set()
    full, extra = divmod(b - a + 1, 7)
    expected = full * len(weekdays) + sum((a - 1 + j) % 7 in weekdays for j in range(extra))
    expected -= sum((d - 1) % 7 in weekdays for d in closed)
    actual = [date.fromisoformat(d).toordinal() for d in days]
    unexpected = sum(d in closed or (d-1) % 7 not in weekdays for d in actual)
    return dict(known=usable, expected=expected, missing=expected-len(days)+unexpected, unexpected=unexpected)


def evaluate(plan, sessions, origin, bad, flags):
    if any(not period(plan, iso(d)) for d, _ in sessions):
        raise Problem("Séance hors des périodes enregistrées")
    raw = plan["profile_input"]
    p, _, scenario_day, _, _ = parse_case(raw)
    origins = p.origins(raw.get("synthetic"), prices=origin)
    issues = set(flags)
    synthetic = "synthetic" in origins.values()
    if synthetic:
        issues.add("synthetic")
    if origin == "unknown":
        issues.add("origin_unknown")
    if p.market.price_unit != p.market.quote or p.market.adjustment != "split_adjusted":
        issues.add("price_basis")
    if (not plan["registered_at"] or plan["registered_at"][:10] >= plan["test_from"]
            or scenario_day >= plan["test_from"]):
        issues.add("retrospective")
    if bad:
        issues.add("invalid_sessions")
    basis = p.basis or {}
    for k in ("fees", "tax"):
        ref = basis.get(k, {})
        if (terms(ref, plan["train_from"], today=plan["train_from"])["issues"]
                or terms(ref, plan["test_through"], today=plan["test_through"])["issues"]):
            issues.add("conditional_costs")
    if (p.costs.tariff != "CUSTOM" or basis.get("tax", {}).get("jurisdiction") in (None, "XX", "ZZ")
            or p.fees_checked_for != scenario_day):
        issues.add("conditional_costs")
    if p.costs.base != p.costs.quote:
        for key in ("fx_entry", "fx_exit"):
            fx = basis.get(key, {})
            if not fx.get("source") or not fx.get("as_of") or fx["as_of"] >= plan["test_from"]:
                issues.add("conditional_fx")
    phases = {}
    for name, prefix in (("development", "train"), ("reserved", "test")):
        selected = [d for d, _ in sessions if period(plan, d) == name]
        start, end = plan[prefix+"_from"], plan[prefix+"_through"]
        cal = calendar_check(start, end, selected, p.market.calendar)
        if not cal["known"]:
            issues.add("calendar_unknown")
        if cal["missing"] or cal["unexpected"]:
            issues.add("coverage_gap")
        phases[name] = dict(start=start, end=end, sessions=len(selected), calendar=cal,
                            dropped={d: v for d, v in bad.items() if period(plan, d) == name})
    cut = phases["development"]["sessions"]
    if not cut or not phases["reserved"]["sessions"] or len(sessions) > 500:
        raise Problem("Il faut deux périodes exploitables et au maximum 500 séances")
    if cut < POLICY["min_development"]:
        issues.add("training_small")
    last = p.market.ends.index(minutes(p.until))
    h = historical(sessions, p.market, last, p.opening_bars, p.reward, p.costs, p.limits.quantity,
                   plan["seed"], p.block, plan["paths"], training_count=cut)
    obs = h["validation"]["observations"]
    for key, phase in phases.items():
        trades = [r for r in h["trades"] if period(plan, r["date"]) == key]
        omissions = [r for r in h["omissions"] if period(plan, r["date"]) == key]
        good = sum(r["net"] > 0 for r in trades)
        phase.update(signals=len(trades), positive=good, nonpositive=len(trades)-good,
                     omitted=dict(Counter(r["reason"] for r in omissions)))
        if any(r["reason"] in ("unpriced", "forecast_unavailable") for r in omissions):
            issues.add("unpriced")
    dev = phases["development"]
    if dev["signals"] < POLICY["min_training_signals"]:
        issues.add("training_small")
    if min(dev["positive"], dev["nonpositive"]) == 0:
        issues.add("training_one_class")
    if any(not plan["test_from"] <= x["date"] <= plan["test_through"]
           or x["training_through"] > plan["train_through"] for x in obs):
        issues.add("leakage")
    assessment = assess(obs, reserved=True, failures=issues)
    return {
        "schema": "trade-study/1", "version": RELEASE, "paper_only": True, "private": True,
        "price_model_only": True, "synthetic": synthetic, "provenance": origins,
        "plan_id": digest(plan), "parameters": {k: v for k, v in plan.items() if k != "profile_input"},
        "rule": dict(opening_bars=p.opening_bars, reward=p.reward, block=p.block, until=p.until,
                     hours=p.market.json()["hours"], tick=p.market.tick, quantity=p.limits.quantity),
        "assumptions": assumptions(p, origin), "sessions_digest": digest(sessions), **phases,
        "assessed_net_mean": fmean(x["observed_net"] for x in obs) if obs else None,
        "observations": obs, "omissions": h["omissions"], "assessment": assessment,
        "notice": "Étude de prix sur papier à taille fixe. Aucun test de financement ni garantie d’exécution. "
                  "Le registre local ne peut exclure une consultation préalable hors de cet outil.",
    }


def demo():
    from sample import example_window, sample_plan

    plan = specification(sample_plan(), "2024-12-09", "2025-01-03", "2025-01-06", "2025-02-28",
                         1000, 19, demo=True)
    return evaluate(plan, example_window()[0].prior, "synthetic", {}, set())


def study_command(a):
    if a.cmd == "study-plan":
        return register(a)
    from study_html import render

    if a.cmd == "study-demo":
        data = demo()
        if not a.out:
            return data
        from common import fresh_folder
        out = fresh_folder(a.out)
    else:
        plan, out = consume(a)
        try:
            p = parse_case(plan["profile_input"])[0]
            data = evaluate(plan, *read_sessions(a.bars, plan, p))
        except (ValueError, KeyError, TypeError, ArithmeticError, OSError) as exc:
            save(out/"failure.json", {"status": "failed", "plan_id": digest(plan), "opened": True,
                                      "paper_only": True, "reason": type(exc).__name__})
            raise Problem("Essai inexploitable. Période consommée. Examiner la source ou réserver d’autres dates.") from exc
    save(out/"study.json", data)
    write_file(out/"study.html", render(data))
    return data
