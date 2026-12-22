"""Cross-check the synthetic study and funding boundaries using Decimal, then time fresh CLI calls."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from dataclasses import replace
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP
from itertools import product
from pathlib import Path
from statistics import median
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/".agents/skills/trade-replay/scripts"))

from engine import outcome, verify_report
from pilot import aggregate, benchmark, cases, expected
from sample import example_window, sample_plan
from study import demo

TICK, FX, SHOCK = D(".01"), D("1.1"), D("1.0025")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def reference(sessions):
    """No production ORB, rounding, walking, FX, fee, sizing or sampling functions."""
    result = {}
    for d, candles in sessions:
        # Fixed FICT contract. 09:30–15:55 inclusive of the 15:50–15:55 candle.
        data = [[D(str(v)) for v in b[:4]] for b in candles[:77]]
        top = max(x[1] for x in data[:3])
        low = min(x[2] for x in data[:3])
        i = next((i for i in range(3, 76) if data[i][3] > top), None)
        if i is None:
            continue
        stop = ((top+low)/2).quantize(TICK, rounding=ROUND_FLOOR)
        entry = data[i+1][0].quantize(TICK, rounding=ROUND_HALF_UP)
        close = data[i][3].quantize(TICK, rounding=ROUND_HALF_UP)
        if entry <= stop:
            continue
        target = (entry + (entry-stop)*D("1.5")).quantize(TICK, rounding=ROUND_CEILING)
        sale, why = data[-1][3], "time"
        for j, (o, hi, lo, _) in enumerate(data[i+1:], i+1):
            if o <= stop:
                sale, why = o, "stop"
            elif o >= target:
                sale, why = target, "target"
            elif lo <= stop:
                sale, why = stop, "stop"
            elif hi >= target:
                sale, why = target, "target"
            else:
                continue
            break
        gap = (stop*D(".95")).quantize(TICK, rounding=ROUND_FLOOR)
        debit = max(close, entry)*5*SHOCK/FX
        loss = debit - gap*5*D(".9975")/(FX*SHOCK)
        result[d] = dict(entry=entry, stop=stop, target=target, exit=sale, outcome=why, held=debit,
                         loss=loss, net=(sale-entry)*5/FX, first=i+1, last=j)
    return result


def declaration(day, r, case):
    raw = sample_plan()["profile"]
    cash = 0 if case == "zero" else r["held"] + (-TICK if case == "cash_below" else TICK if case == "above" else 0)
    risk = r["loss"] + (-TICK if case == "risk_below" else TICK if case == "above" else 0)
    daily = r["loss"] + 3 + (-TICK if case == "daily_below" else TICK if case == "above" else 0)
    raw["limits"].update(cash=float(cash), reserve=0, risk=float(risk), daily_remaining=float(daily),
                         committed_risk=3, max_fill_quantity=5)
    raw["costs"].update(tax_bps=0, fx_bps=0, commission_bps=0, minimum_quote=0, slippage_bps=0, exit_per_base=1.1)
    raw["market"]["calendar"]["as_of"] = day
    raw["fees_checked_for"] = day
    for name in ("fees", "tax"):
        raw["basis"][name].update(effective_from=day, effective_until=day, consulted_on=day,
                                   next_review="2025-03-03", excluded=[])
    for name in ("fx_entry", "fx_exit", "limits", "execution"):
        raw["basis"][name]["as_of"] = day
    raw.pop("savings")
    return {"known_at": day+"T09:00", "profile": raw}


def controls(w, p, expected):
    report = outcome(w, p, paths=100, validation=0)
    trades = report["history"]["trades"]
    require(len(expected) == len(trades) == 49, "Effectif T12")
    for x in trades:
        r = expected[x["date"]]
        for k in ("entry", "stop", "target", "exit"):
            require(D(str(x[k])) == r[k], "Prix historique différent "+k)
        require(x["outcome"] == r["outcome"], "Issue historique différente")
    result = {"theoretical": len(trades), "positive": sum(r["net"] > 0 for r in expected.values())}
    for case in ("zero", "cash_below", "risk_below", "daily_below", "at_limit", "above"):
        profiles = {d: declaration(d, r, case) for d, r in expected.items()}
        plan = replace(p, limits=replace(p.limits, cash=0)) if case == "zero" else p
        doc = outcome(w, plan, paths=100, validation=0, history_profiles=profiles)
        verify_report(json.loads(json.dumps(doc)))
        history = doc["history"]
        require(history["trades"] == trades, "Vue théorique modifiée par les budgets")
        f = history["fundable"]
        result[case] = f["n"]
        if case in ("at_limit", "above"):
            require(f["n"] == f["priced"] == 49 and f["positive_net"] == result["positive"], "Cas finançables")
            for row in f["cases"]:
                want = expected[row["date"]]
                require(abs(row["net"] - float(want["net"])) < 1e-10, "Net historique différent")
                for k, field in (("held_cash", "held"), ("held_loss", "loss")):
                    measured = max(row[stage][k] for stage in ("signal_check", "open_check"))
                    require(abs(measured - float(want[field])) < 1e-10, "Montant réservé différent")
        else:
            require(f["n"] == 0 and f["excluded"] == 49 and f["win_rate"] is f["mean_net"] is None,
                    "Exclusion au seuil "+case)
    result["checks"] = len(expected)*6
    return result


def volume_controls(w, p, expected):
    """Apply 25 volume pairs to the bars identified independently by reference()."""
    profiles = {d: declaration(d, r, "above") for d, r in expected.items()}
    funding = None
    tested = supported = shared = 0
    for a, b in product((None, 0, 4.99, 5, 10), repeat=2):
        prior, keep = [], {}
        for day, candles in w.prior:
            bars = list(candles)
            if day in expected:
                r = expected[day]
                i, j = r["first"], r["last"]
                bars[i] = bars[i]._replace(v=a)
                if i != j:
                    bars[j] = bars[j]._replace(v=b)
                else:
                    shared += 1
                keep[day] = (a or 0) >= 10 if i == j else min(a or 0, b or 0) >= 5
            prior.append((day, bars))
        report = outcome(replace(w, prior=prior), p, paths=100, validation=0, history_profiles=profiles)
        history = verify_report(report)["history"]
        if funding is None:
            funding = history["fundable"]
        require(funding == history["fundable"] and funding["n"] == len(expected), "Sélection rétrospective")
        x = history["fundable_execution"]
        require({r["date"]: r["assumed"] for r in x["cases"]} == keep, "Lecture des volumes")
        values = [expected[d]["net"] for d, ok in keep.items() if ok]
        missed = sum(not ok and expected[d]["outcome"] == "target" for d, ok in keep.items())
        require(x["assumed"] == len(values) and x["missed_target"] == missed, "Contacts sans volume")
        require(x["positive_net"] == sum(v > 0 for v in values), "Signe du net filtré")
        if values:
            require(abs(D(str(x["mean_net"])) - sum(values)/len(values)) < D("1e-10"), "Moyenne filtrée")
        else:
            require(x["mean_net"] is x["win_rate"] is None, "Moyenne inventée")
        tested += len(keep)
        supported += len(values)
    return dict(checked=tested, shared=shared, supported=supported, uncertain=tested-supported)


def exercise_control():
    """Equal within-case times with very different case frequencies."""
    rows = []
    for mode, extra in (("without", "F"), ("with", "A")):
        for key in "ABCDEF"+extra*6:
            answer = expected(key)
            rows.append(dict(mode=mode, case=key, elapsed_ms=(ord(key)-64)*1000,
                             **{k: answer[k] for k in ("verdict", "cause", "net")}))
    score = aggregate(rows)
    require(not score["equal_counts"] and score["median_difference_ms"] == 0
            and all(m["balanced_median_ms"] == 3500 for m in score["modes"].values()), "Effet de composition")
    return dict(rows=len(rows), balanced_ms=3500, difference_ms=score["median_difference_ms"])


def process_bench(rounds):
    """Measure separate interpreter, file input and JSON output, plus writing an HTML card."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        plan = root/"fiction.json"
        plan.write_text(json.dumps(cases()["B"]), encoding="utf-8")
        times = {"cost": [], "card": []}
        for n in range(rounds):
            for cmd in (("cost", "card") if n % 2 == 0 else ("card", "cost")):
                out = root/str(n)
                args = ["--out", str(out)] if cmd == "card" else []
                start = perf_counter()
                run = subprocess.run([sys.executable, "-B", "-X", "utf8", "replay.py", cmd, "--plan", str(plan), *args],
                                     cwd=ROOT, capture_output=True, encoding="utf-8", check=True, timeout=60)
                times[cmd].append((perf_counter()-start)*1000)
                data = json.loads(run.stdout)
                if cmd == "card":
                    require((out/"card.html").is_file() and (out/"card.json").is_file(), "Fiche absente")
                else:
                    data = data["cases"][0]
                require(data["state"] == "BLOCK" and "stress_budget" in data["blocks"], "Cas B non bloqué")
    return {"case": "B", "rounds": rounds, "ms": {k: {"median": round(median(v), 3),
            "min": round(min(v), 3), "max": round(max(v), 3)} for k, v in times.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=7)
    n = parser.parse_args().rounds
    if not 1 <= n <= 101:
        parser.error("1 à 101 passages")
    w, p = example_window()
    study = demo()
    a = study["assessment"]
    require(a["classes"] == {"positive": 0, "nonpositive": 31} and not a["favorable"]
            and a["comparisons"]["baseline"]["model"] == 0
            and all(x["training_through"] == "2025-01-03" for x in study["observations"]), "Étude réservée")
    result = benchmark(n)
    require(result["technical_passed"], "Comparer les écarts du pilote")
    truth = reference(w.prior)
    print(json.dumps({"history": controls(w, p, truth), "study": a["status"],
                      "volumes": volume_controls(w, p, truth), "case_balance": exercise_control(),
                      "pilot": result["technical"], "cli": process_bench(n), "human_observations": 0},
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
