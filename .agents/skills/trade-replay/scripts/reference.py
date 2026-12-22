"""Independent compatibility check against Jake Schincariol's MIT day-trader-skill.
See references/ORIGIN.md. For comparison only. Never used as the current trading rule.
"""

import random
from pathlib import Path
from statistics import fmean

from common import Problem, file_digest, strictly_json
from market import Market, yahoo_window
from simulation import opening_signal

FIXTURE = "b326efd64aa807e93325cff52770976e0820610a9cb9442f17dcfc5cffc9ef9f"
COMMIT = "3d0f4ef6986f4984b7c6bd46f7ff4f87744c3abd"
URL = (
    "https://raw.githubusercontent.com/Jakeschincariol/day-trader-skill/"
    + COMMIT
    + "/tests/fixtures/trader-timemachine/TSLA-60d5m.json.gz"
)


def reference_plan():
    return strictly_json(Path(__file__).resolve().parents[1] / "assets" / "price-check.json")


def source_window(path):
    if file_digest(path) != FIXTURE:
        raise Problem("Empreinte du fichier de référence différente")
    plan = reference_plan()
    m = Market.from_dict(plan["profile"]["market"])
    return yahoo_window(path, plan["symbol"], m, plan["date"], plan["at"])


def reference(window, last=77):
    e, s, t = 364.18, 358.32, 370.04
    counts = [0, 0, 0]
    past = window.prior
    pool = [[] for _ in range(78)]
    for _, bars in past:
        for i in range(1, 78):
            prev = bars[i - 1].c
            pool[i].append(tuple(x / prev for x in bars[i][1:4]))
    rng = random.Random(19)
    profits = []
    for _ in range(10000):
        p, first = e, 2
        for i in range(9, last + 1):
            h, low, c = rng.choice(pool[max(1, min(77, i + rng.randint(-2, 2)))])
            if first == 2:
                if low * p <= s:
                    first = 1
                elif h * p >= t:
                    first = 0
            p *= c
        counts[first] += 1
        profits.append((t, s, p)[first] - e)
    hist = [0, 0, 0]
    for _, bars in past:
        sig = opening_signal(bars[: last + 1])
        if sig is None:
            continue
        i, h, low = sig
        price = round(bars[i].c, 2)
        stop = int(round(50 * (h + low), 4)) / 100
        target = round(2 * price - stop, 2)
        for b in bars[i + 1 : last + 1]:
            if b.low <= stop or b.h >= target:
                hist[int(b.low <= stop)] += 1
                break
        else:
            hist[2] += 1
    return dict(
        counts=counts,
        positive_gross=sum(p > 0 for p in profits),
        average_R=round(fmean(profits) / (e - s), 3),
        historical=hist,
        order=["target", "stop", "time"],
        n=len(past),
        source=COMMIT,
        seed=19,
    )
