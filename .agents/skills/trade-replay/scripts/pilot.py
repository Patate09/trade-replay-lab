"""Anonymous controlled comparison. Software timings are never human observations."""

from __future__ import annotations

from dataclasses import asdict
from decimal import ROUND_CEILING, Decimal as D
from math import isfinite
from statistics import median
from time import perf_counter_ns

from card import Missing, assemble, card_html, from_plan
from common import RELEASE, Problem, fresh_folder, integer, save, strictly_json, verify_keys, write_file
from economics import Costs, Limits
from engine import parse_case
from sample import sample_plan


# Entry, stop, target, units, flat commission per leg, cash, risk, day budget, already committed.
EXAMPLES = {
    "A": (100, 90, 112, 1, .50, 200, 20, 40, 0),
    "B": (100, 90, 110, 1, .50, 200, 15.50, 40, 0),
    "C": (50, 48, 53, 2, .50, 100, 20, 40, 0),
    "D": (40, 38, 44, 3, .25, 200, 14, 20, 9),
    "E": (80, 74, None, 1, .50, 200, 20, 40, 0),
    "F": (50, 48, 54.50, 2, .50, 100.75, 12, 15, 3),
}
MODES = ("without", "with")
FIELDS = ("case", "mode", "verdict", "cause", "net", "elapsed_ms")
ANSWERS = ("within", "blocked", "unknown", "omit")
CAUSES = ("none", "cash", "gap", "stress", "daily", "missing", "omit")


def cases():
    result = {}
    for key, (entry, stop, target, q, fee, cash, risk, day, used) in EXAMPLES.items():
        raw = sample_plan()
        raw.update(symbol="PILOT-"+key, levels=dict(entry=entry, stop=stop))
        if target is not None:
            raw["levels"]["target"] = target
        p = raw["profile"]
        p["market"].update(timezone="Europe/Brussels", quote="EUR", price_unit="EUR")
        p["basis"]["tax"]["jurisdiction"] = "XX"
        p["basis"].pop("fx_entry")
        p["basis"].pop("fx_exit")
        p.update(until="10:30", capital_base=500, costs=asdict(Costs("EUR", "EUR", 1, 0, fee, 0, 0, 0, 0)),
                 limits=asdict(Limits(cash, 0, 500, risk, day, q, used, q)))
        result[key] = raw
    return result


def expected(key):
    """Independent Decimal answer key. No calls to the price, sizing or card implementation."""
    row = EXAMPLES[key]
    if row[2] is None:
        return {"verdict": "unknown", "cause": "missing", "net": None}
    e, s, t, q, fee, cash, risk, day, used = (D(str(x)) for x in row)
    gap = s * D(".95")
    debit = q * e * D("1.0025") + fee
    loss = debit - (q * gap * D(".9975") - fee)
    ordinary = (e-gap) * q + 2 * fee
    if debit > cash:
        cause = "cash"
    elif ordinary > risk:
        cause = "gap"
    elif ordinary > day - used:
        cause = "daily"
    elif loss > min(risk, day-used):
        cause = "stress"
    else:
        cause = "none"
    return dict(verdict="within" if cause == "none" else "blocked", cause=cause,
                net=float((t-e)*q-2*fee), stop=float((s-e)*q-2*fee), gap=float(-ordinary),
                held_cash=float(debit), held_loss=float(loss),
                point=float((e+2*fee/q).quantize(D(".01"), rounding=ROUND_CEILING)))


def answer(result, loss, cash):
    blocks = result["blocks"]
    reason = next((name for code, name in (("cash", "cash"), ("gap_budget", "gap"),
                                           ("daily_gap_budget", "daily"), ("stress_budget", "stress"))
                   if code in blocks), "none")
    state = {"REVIEW": "within", "BLOCK": "blocked"}.get(result["state"], "omit")
    return dict(verdict=state, cause=reason, net=result["target_net"], stop=result["stop_net"],
                gap=result["gap_5_net"], point=result["break_even_limit"], held_loss=loss, held_cash=cash)


def exercise(raw, mode):
    if mode == "with":
        try:
            card = assemble(from_plan(raw))
        except Missing:
            return dict(verdict="unknown", cause="missing", net=None), None
        got = answer(card["sizing"], card["funding"]["held_loss"], card["funding"]["held_cash"])
        got["verdict"] = {"REVIEW": "within", "BLOCK": "blocked"}.get(card["state"], "omit")
        got["net"] = card["lines"]["target"]["net"]
        return got, card_html(card)
    if mode != "without":
        raise Problem("Mode de comparaison inconnu")
    if any(name not in raw["levels"] for name in ("entry", "stop", "target")):
        return dict(verdict="unknown", cause="missing", net=None), None
    profile, _, day, at, levels = parse_case(raw)
    result = profile.assess(levels, day, at)
    risks = [result, *result["budget_stress"].values()]
    return answer(result, max(x["guard_loss"] for x in risks), max(x["entry_cost"] for x in risks)), None


def validate_response(row):
    verify_keys(row, FIELDS, FIELDS)
    if (row["mode"] not in MODES or type(row["case"]) is not str or row["case"] not in EXAMPLES
            or row["verdict"] not in ANSWERS or row["cause"] not in CAUSES):
        raise Problem("Codes de test anonymes attendus")
    for key in ("elapsed_ms", "net"):
        x = row[key]
        if x is None and key == "net":
            continue
        if type(x) not in (int, float) or abs(x) > 86400000 or not isfinite(x) or (key == "elapsed_ms" and x <= 0):
            raise Problem("Durée positive en millisecondes et net chiffré ou inconnu attendus")


def score_mode(rows):
    counts = dict(blocked_cases=0, within_cases=0, unknown_cases=0, dangerous_passes=0, missed_blocks=0,
                  false_blocks=0, omissions=0, wrong_net=0, wrong_cause=0, wrong_verdict=0, unknown_resolved=0)
    durations = {k: [] for k in EXAMPLES}
    for r in rows:
        key = r["case"]
        durations[key].append(r["elapsed_ms"])
        expected_row = expected(key)
        v, answer_key = r["verdict"], expected_row["verdict"]
        counts[answer_key+"_cases"] += 1
        counts["dangerous_passes"] += answer_key == "blocked" and v == "within"
        counts["missed_blocks"] += answer_key == "blocked" and v != "blocked"
        counts["false_blocks"] += answer_key == "within" and v == "blocked"
        counts["unknown_resolved"] += answer_key == "unknown" and v in ("within", "blocked")
        counts["omissions"] += v == "omit" or r["cause"] == "omit" or (r["net"] is None and answer_key != "unknown")
        counts["wrong_verdict"] += v != answer_key
        counts["wrong_cause"] += r["cause"] != expected_row["cause"]
        target = expected_row["net"]
        counts["wrong_net"] += ((target is None) != (r["net"] is None)
                                or (target is not None and r["net"] is not None and abs(target-r["net"]) > 1e-8))
    missing = [k for k, times in durations.items() if not times]
    complete = not missing
    balanced = median(median(times) for times in durations.values()) if complete else None
    blocked, within = counts["blocked_cases"], counts["within_cases"]
    return {
        "n": len(rows), **counts, "missing_cases": missing, "complete": complete,
        "case_counts": {k: len(times) for k, times in durations.items()},
        "passed": complete and not any(counts[k] for k in ("wrong_verdict", "wrong_net", "wrong_cause")),
        "median_ms": median(r["elapsed_ms"] for r in rows) if rows else None,
        "balanced_median_ms": balanced,
        "miss_rate": counts["missed_blocks"]/blocked if blocked else None,
        "false_rate": counts["false_blocks"]/within if within else None,
    }


def aggregate(rows):
    if not isinstance(rows, list) or len(rows) > 1000:
        raise Problem("Liste locale de réponses anonymes attendue")
    for row in rows:
        validate_response(row)
    modes = {k: score_mode([r for r in rows if r["mode"] == k]) for k in MODES}
    complete = all(x["complete"] for x in modes.values())
    difference = (modes["without"]["balanced_median_ms"] - modes["with"]["balanced_median_ms"]
                  if complete else None)
    equal = complete and modes["with"]["case_counts"] == modes["without"]["case_counts"]
    return {"modes": modes, "complete": complete, "median_difference_ms": difference, "equal_counts": equal,
            "comparison_basis": "equal_case_medians",
            "formula": "Dans chaque mode, médiane des six médianes par cas A à F, avec le même poids par cas. "
                       "Écart en ms = sans fiche − avec fiche. Si un cas manque, écart indisponible. "
                       "Les médianes globales (median_ms) décrivent les lignes reçues. "
                       "Les erreurs sont comptées par réponse et peuvent se recouper."}


def benchmark(rounds):
    repetitions = integer(rounds, "rounds", 1, 101)
    plans = cases()
    times = {(key, mode): [] for key in EXAMPLES for mode in MODES}
    results, errors = {}, set()
    for turn in range(repetitions):
        for i, (key, raw) in enumerate(plans.items()):
            for mode in MODES if (i + turn) % 2 == 0 else reversed(MODES):
                before = perf_counter_ns()
                got, _ = exercise(raw, mode)
                times[key, mode].append(max(1, perf_counter_ns()-before)/1e6)
                ref = expected(key)
                for k, value in ref.items():
                    same = got[k] == value if isinstance(value, str) or value is None else (
                        got[k] is not None and abs(got[k]-value) <= 1e-7)
                    if not same:
                        errors.add((key, mode, k))
                results[key, mode] = {k: got[k] for k in ("verdict", "net", "cause")}
    scores = aggregate([dict(case=k, mode=m, elapsed_ms=median(times[k, m]), **v)
                        for (k, m), v in results.items()])
    return {
        "schema": "trade-pilot/1", "version": RELEASE, "paper_only": True, "synthetic": True,
        "rounds": repetitions, "human_observations": 0, "human_time_saved_ms": None,
        "measurement": "software_only", "technical": scores, "mismatches": [list(x) for x in sorted(errors)],
        "technical_passed": not errors and all(v["passed"] for v in scores["modes"].values()),
        "reference": {k: expected(k) for k in plans},
        "timing": "Médiane des six durées médianes par cas. Calcul seul ou calcul et génération HTML en mémoire, "
                  "sans démarrage, saisie, lecture humaine ni écriture. Ordre alterné à chaque passage.",
    }


def pilot_command(a):
    if a.cmd == "pilot-score":
        from journal import location
        location(a.answers.parent)
        if a.answers.is_symlink() or not a.answers.is_file():
            raise Problem("Fichier local de réponses anonymes attendu, sans lien")
        return {"version": RELEASE, "paper_only": True, "verified_human_trial": False,
                "measurement": "anonymous_unverified", "human_time_saved_ms": None,
                "notice": "Réponses anonymes non vérifiées. Aucun gain de temps humain établi.",
                "summary": aggregate(strictly_json(a.answers, max_bytes=300000))}
    data = benchmark(a.rounds)
    if a.out:
        from pilot_html import prompt, render
        folder = fresh_folder(a.out)
        for key, raw in cases().items():
            _, page = exercise(raw, "with")
            write_file(folder/"avec"/(key+".html"), prompt(key, page, assisted=True))
            write_file(folder/"sans"/(key+".html"), prompt(key, None, assisted=False))
        write_file(folder/"pilot.html", render(data))
        save(folder/"pilot.json", data)
    return data
