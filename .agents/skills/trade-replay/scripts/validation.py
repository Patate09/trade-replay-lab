"""Paired, date-clustered diagnostics. A score describes a test and never grants a decision."""

from __future__ import annotations

import random
from collections import defaultdict
from functools import lru_cache
from math import ceil, fsum, isfinite
from statistics import fmean

from common import Problem, iso
from economics import NET_EPSILON
from simulation import wilson

REFERENCES = ("baseline", "cost_rule", "intact")
POLICY = {"min_dates": 30, "min_dates_per_class": 5, "min_development": 20,
          "min_training_signals": 5, "draws": 5000, "block_dates": 5, "resampling_seed": 918}


@lru_cache(maxsize=32)
def interval(totals):
    """Circular moving blocks of whole dates. Cache only anonymous summed errors and counts."""
    n = len(totals)
    length = POLICY["block_dates"]
    chunks = ceil(n / length)
    if n <= length and length % n == 0:
        value = round(fsum(d for d, _ in totals) / sum(k for _, k in totals), 7)
        return value, value

    def windows(size):
        extended = totals * (1 + ceil(size / n))
        return [(fsum(x for x, _ in extended[i:i+size]), sum(k for _, k in extended[i:i+size]))
                for i in range(n)]

    full, last = windows(length), windows(n % length or length)
    rng = random.Random(POLICY["resampling_seed"])
    draws = []
    for _ in range(POLICY["draws"]):
        error = count = 0
        for _ in range(chunks-1):
            delta, size = full[rng.randrange(n)]
            error += delta
            count += size
        delta, size = last[rng.randrange(n)]
        draws.append((error + delta) / (count + size))
    draws.sort()
    return tuple(round(draws[i], 7) for i in (124, 4874))


def paired(rows, reference="baseline"):
    if not rows:
        return {"rows": 0}
    groups = defaultdict(list)
    model, control = [], []
    for row in rows:
        a = (row["predicted"] - row["observed"]) ** 2
        b = (row[reference] - row["observed"]) ** 2
        model.append(a)
        control.append(b)
        groups[row["date"]].append(a - b)
    dates = sorted(groups)
    totals = tuple((fsum(groups[d]), len(groups[d])) for d in dates)
    return {
        "rows": len(rows), "dates": len(dates), "first": dates[0], "last": dates[-1],
        "positive": sum(r["observed"] for r in rows),
        "predicted": round(fmean(r["predicted"] for r in rows), 6),
        "model": round(fmean(model), 7), "baseline": round(fmean(control), 7),
        "difference": round(fmean(model) - fmean(control), 7),
        "paired_block_interval": list(interval(totals)),
    }


def assess(rows, *, reserved=False, failures=()):
    """No conclusion with leakage, weak class support, non-unique dates or inconclusive comparisons."""
    issues = list(failures)
    seen, dates = set(), set()
    classes = [set(), set()]
    stamped = []
    for r in rows:
        d = iso(r["date"])
        train = iso(r["training_through"])
        stamped.append(train)
        if train >= d:
            issues.append("leakage")
        key = (r.get("symbol"), d)
        if key in seen:
            issues.append("duplicate")
        seen.add(key)
        dates.add(d)
        y, net = r["observed"], r["observed_net"]
        if type(y) is not int or y not in (0, 1) or type(net) not in (float, int) or not isfinite(net):
            raise Problem("Issue de validation invalide")
        if (net > NET_EPSILON) != bool(y):
            issues.append("label_mismatch")
        classes[y].add(d)
        for k in ("predicted", *REFERENCES):
            x = r[k]
            if type(x) not in (int, float) or not isfinite(x) or not 0 <= x <= 1:
                raise Problem("Fréquence de validation invalide")
    if reserved and dates and (len(set(stamped)) != 1 or max(stamped) >= min(dates)):
        issues.append("leakage")
    if len(dates) < POLICY["min_dates"]:
        issues.append("too_few_dates")
    if not rows:
        issues.append("no_observations")
    elif not all(classes):
        issues.append("one_class")
    elif min(map(len, classes)) < POLICY["min_dates_per_class"]:
        issues.append("rare_class")
    comparisons = {}
    if rows and (reserved or not issues):
        comparisons = {k: paired(rows, k) for k in REFERENCES}
        if any(c["paired_block_interval"][1] >= 0 or c["difference"] >= 0 for c in comparisons.values()):
            issues.append("indecisive")
    n, positive = len(rows), sum(r["observed"] for r in rows)
    return {
        "mode": "reserved" if reserved else "expanding",
        "status": "inconclusive" if issues else "supported" if reserved else "exploratory",
        "favorable": bool(reserved and not issues), "issues": sorted(set(issues)), "policy": dict(POLICY),
        "n": n, "dates": len(dates), "classes": {"positive": positive, "nonpositive": n-positive},
        "class_dates": {"positive": len(classes[1]), "nonpositive": len(classes[0])},
        "positive_interval": wilson(positive, n), "comparisons": comparisons,
        "interpretation": "Descriptif sur des dates observées. Les séances peuvent être dépendantes. "
                          "Un écart de score ne garantit ni gain, ni exécution.",
    }


def check_summary(test):
    """Recompute the evidence on report load. A digest alone cannot turn a tie into support."""
    rows = test["observations"]
    if test["n"] != len(rows) or assess(rows) != test["assessment"]:
        raise Problem("Diagnostic de validation incohérent")
    if rows:
        if round(fmean(x["observed_net"] for x in rows), 6) != test["mean_net"]:
            raise Problem("Moyenne de validation incohérente")
        for key in ("predicted", *REFERENCES):
            value = round(fmean((r[key]-r["observed"])**2 for r in rows), 7)
            if value != test["brier_"+key]:
                raise Problem("Score de validation incohérent")
