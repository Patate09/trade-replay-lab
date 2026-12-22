"""Independent offline checks of P5 with synthetic data, integer boundaries and rational cash flows."""

import argparse
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal as D, localcontext
from fractions import Fraction as F
import itertools
import json
from math import ceil, floor
from pathlib import Path
from random import Random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/".agents/skills/trade-replay/scripts"))

import agenda
from common import Problem, digest
from companies import study
from company_sample import CUT, example
from maintenance import review
from pricing import catalogue, schedule_for, spot

NODE = """
import {readFileSync} from 'node:fs'
import {spotExact} from './.agents/skills/trade-replay/scripts/replay.mjs'
const output = JSON.parse(readFileSync(0,'utf8')).map(spec=>{
  try {return spotExact(spec)}
  catch {return null}
})
process.stdout.write(JSON.stringify(output))
"""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def reference(spec):
    """Fractions throughout, without the Decimal/BigInt implementations."""
    q, e, t, grid, step, minimum, notional, extra = (
        F(str(spec[k])) for k in ("quantity", "entry", "exit", "tick", "quantityStep",
                                  "minQuantity", "minNotional", "extra"))
    m, n, s = (F(str(spec[k]))/10000 for k in ("buyBps", "sellBps", "slipBps"))
    in_cash = spec["buyFeeAsset"] == "quote"
    out_cash = spec["sellFeeAsset"] == "quote"
    entry_before = q*e*(1+s)
    fee_in = (entry_before if in_cash else q) * m
    balance = q if in_cash else q-fee_in
    factor = 1 if out_cash or n < 0 else 1+n
    sold = floor(min(q, balance)/factor/step)*step
    require(sold <= balance and sold*factor <= balance, "Inventaire insuffisant")
    # Do not rely on an uncredited entry rebate even to finance the exit fee.
    require((sold+step)*factor > min(balance, q), "Sortie trop petite")
    exit_before = sold*t*(1-s)
    if min(q, sold) < minimum or min(entry_before, exit_before) < notional or sold <= 0:
        return None
    paid = entry_before+(fee_in if in_cash else 0)
    fee_out = (exit_before if out_cash else sold) * n
    received = exit_before-(fee_out if out_cash else 0)
    remaining = balance - sold - (0 if out_cash else fee_out)
    net = received-paid-extra
    gross = q*(t-e)
    first = ceil(max((paid+extra)/(1-n if out_cash else 1), notional)/(sold*(1-s)*grid))*grid

    def feasible(exit_price):
        amount = sold*exit_price*(1-s)
        return amount >= notional and amount*(1-n if out_cash else 1) >= paid+extra

    require(feasible(first) and not feasible(first-grid), "Frontière économique incorrecte")
    require(remaining >= 0, "Stock négatif")
    return dict(available_quantity=balance, sell_quantity=sold, remaining_quantity=remaining,
                remaining_value=remaining*t, gross=gross, friction=gross-net, net=net,
                entry_cost=paid, exit_credit=received, buy_fee=fee_in, sell_fee=fee_out,
                buy_fee_quote=fee_in if in_cash else fee_in*t, sell_fee_quote=fee_out if out_cash else fee_out*t,
                slippage=q*e*s+sold*t*s, break_even=first, costs_excluding_residual=gross-net-remaining*t,
                net_with_marked_residual=net+remaining*t)


def sample():
    assets = ("base", "quote")
    roles = ("maker", "taker")
    for i, row in enumerate(catalogue()["spot"]):
        for a, b, u, v in itertools.product(assets, assets, roles, roles):
            spec = dict(quantity="0.0025", entry="63000", exit="64447", tick=".01",
                        quantityStep=(".0001", ".000001", "1e-18")[i % 3],
                        buyBps=str(row[u]), sellBps=str(row[v]), slipBps="3", extra=".02",
                        buyFeeAsset=a, sellFeeAsset=b, buyRole=u, sellRole=v,
                        minQuantity="0.0001", minNotional="1")
            yield row["id"], (row["quotes"] or ["USD"])[0], spec, row["maker"], row["taker"]
    for i, (a, b, rate, step, minimum, notional) in enumerate(itertools.product(
            assets, assets, ("-100", "0", "1e-18", "1000"), ("1", ".1", ".01", "1e-18"),
            ("0", ".99"), ("0", "99", "100.01"))):
        spec = dict(quantity="1", entry="100", exit="110", tick="1e-18", quantityStep=step,
                    buyBps=rate, sellBps=rate, slipBps=("0", "1e-18", "1000")[i % 3],
                    extra="1e-18", buyFeeAsset=a, sellFeeAsset=b, buyRole="maker", sellRole="maker",
                    minQuantity=minimum, minNotional=notional)
        yield "CUSTOM", "EUR", spec, rate, 0


def stress_sample(seed):
    """Broader precision grid with reproducible inputs and no market data."""
    rng = Random(seed)

    def decimal_string(n, places):
        return format(D(n).scaleb(-places), "f")

    for _ in range(5000):
        a, b = rng.choice(("base", "quote")), rng.choice(("base", "quote"))
        u, v = rng.choice(("maker", "taker")), rng.choice(("maker", "taker"))
        with localcontext() as ctx:
            ctx.prec = 100
            grids = (1, 1, 1, 2, 7, 9, 13, 35)
            step = decimal_string(rng.choice(grids), rng.randint(0, 18))
            tick = decimal_string(rng.choice(grids), rng.randint(0, 18))
            qty = str(D(step)*rng.randrange(1, 11111))
            entry = str(D(tick)*rng.randrange(1, 10**9))
            target = str(D(tick)*rng.randrange(1, 10**9))
            maker = decimal_string(rng.randrange(-10**20, 10**21), 18)
            taker = decimal_string(rng.randrange(0, 10**21), 18)
            rates = {"maker": maker, "taker": taker}
            extra = decimal_string(rng.randrange(1, 5000), 18)
            spec = dict(quantity=qty, entry=entry, exit=target, tick=tick, quantityStep=step,
                        buyBps=rates[u], sellBps=rates[v], slipBps=decimal_string(rng.randrange(0, 10**21), 18),
                        extra=extra, buyFeeAsset=a, sellFeeAsset=b, buyRole=u, sellRole=v,
                        minQuantity=step, minNotional=0)
        yield "CUSTOM", "EUR", spec, maker, taker


def python_price(row):
    name, quote, x, maker, taker = row
    try:
        return spot(name, quote, x["quantity"], x["entry"], x["exit"], x["tick"],
                    x["buyRole"], x["sellRole"], slip=x["slipBps"], extra=x["extra"],
                    buy_fee_asset=x["buyFeeAsset"], sell_fee_asset=x["sellFeeAsset"],
                    quantity_step=x["quantityStep"], min_quantity=x["minQuantity"],
                    min_notional=x["minNotional"], **(dict(maker=maker, taker=taker) if name == "CUSTOM" else {}))
    except Problem:
        return None


def invalid(rows):
    for token in ("-1e-19", "1e-19", ".1234567890123456789", "1e99", "1.0000000000000000001", "1_0",
                  "100000000000000.000000000000000001", "nan", True, [1], " 1", "1\n"):
        for key in ("quantity", "entry", "exit", "tick", "slipBps", "extra", "quantityStep",
                    "minQuantity", "minNotional"):
            x = dict(rows[0][2], **{key: token})
            rows.append(("CUSTOM", "EUR", x, 0, 0))


def prices(seed=None):
    rows = list(sample() if seed is None else stress_sample(seed))
    valid = len(rows)
    if seed is None:
        invalid(rows)
    node = subprocess.run(["node", "--input-type=module", "-e", NODE], cwd=ROOT, timeout=120,
                          input=json.dumps([r[2] for r in rows]), text=True, capture_output=True, check=True)
    priced = rejected = fields = 0
    for i, (row, js) in enumerate(zip(rows, json.loads(node.stdout), strict=True)):
        ref = reference(row[2]) if i < valid else None
        py = python_price(row)
        if ref is None:
            require(py is None and js is None, f"Refus attendu au cas {i}")
            rejected += 1
            continue
        require(py is not None and js is not None, f"Refus inattendu au cas {i}")
        for key, amount in ref.items():
            require(F(py[key]) == amount == F(js[key]), f"Référence rationnelle différente au cas {i} pour {key}")
            fields += 1
        require(all(F(py[k]) == F(v) for k, v in js.items()), f"Moteurs divergents au cas {i}")
        priced += 1
    return dict(schedules=len(catalogue()["spot"]) if seed is None else 0, cases=len(rows), priced=priced,
                refused=rejected, precision_or_type_refusals=len(rows)-valid, exact_comparisons=fields)


def catalog():
    book = catalogue()
    original = digest(book)
    proposed = deepcopy(book)
    for source in proposed["sources"].values():
        source["snapshot_version"] += "-PAPER"
    doc = review(book["checked"], proposed)
    ids = {x["id"] for x in book["equity"]+book["spot"]}
    require(len(ids) == len(doc["replays"]) and {row["tariff"] for row in doc["replays"]} == ids,
            "Un barème dépendant a été omis")
    require(all(row["status"] == "compared" and row["delta_net"] == "0" and row["before"] == row["after"]
                for row in doc["replays"]), "Une métadonnée a changé le prix")
    checks = 0
    families = {r["source"] for r in book["spot"]}
    for interval, shift in itertools.product((30, 90), (-1, 0, 1)):
        day = date.fromisoformat(book["checked"]) + timedelta(days=interval+shift)
        admin = review(day.isoformat())["sources"]
        for row in book["equity"]+book["spot"]:
            family = row["source"]
            src = book["sources"][family]
            reminder = date.fromisoformat(src["consulted_on"]) + timedelta(days=30 if family in families else 90)
            due = min(reminder, date.fromisoformat(src["next_review"]),
                      date.fromisoformat(src["effective_until"]) if src["effective_until"] else date.max)
            case = schedule_for(family, day.isoformat(), today=day.isoformat())
            for view in (case, admin[family]):
                require(view["due"] == due.isoformat() and view["next_review"] == src["next_review"]
                        and view["policy_due"] == reminder.isoformat() and view["days_left"] == (due-day).days
                        and (view["status"] == "due") == ("review_due" in view["issues"]) == (day >= due),
                        "Échéances de relecture divergentes")
            checks += 1
    require(digest(catalogue()) == original and not doc["activated"], "Le catalogue actif a changé")
    return dict(sources=len(doc["sources"]), isolated_replays=len(ids), deadline_checks=checks, active_unchanged=True)


def dated():
    def at(hour, minute, data):
        return agenda.snapshot(data, "FICT", "2025-03-03", f"{hour:02}:{minute:02}", "America/New_York", "15:55")
    data = agenda.example()
    counts = 0
    for m in range(9*60, 15*60+55):
        snapshot = at(*divmod(m, 60), data)
        version = 3 if m >= 11*60+3 else 2 if m >= 9*60+45 else 1
        visible = next(v for v in snapshot["items"] if v["id"] == "RESULTS")
        require(visible["revision"] == version, "Révision connue incorrecte")
        if version < 3:
            require("17:02" not in json.dumps(snapshot), "Publication future visible")
            require(snapshot == at(*divmod(m, 60), dict(data, events=data["events"][:2]+data["events"][3:])),
                    "La seule présence d’une révision ultérieure modifie la fiche")
        counts += 1
    return dict(cutoffs=counts, revisions=3)


def cards():
    fixture = example()
    data = study(fixture, CUT)
    require(data["coverage"]["issuers"] == 10 and data["coverage"]["duplicates"] == 1, "Pilote incomplet")
    removed = 0
    for i, card in enumerate(data["cards"]):
        for metric in card["metrics"].values():
            if metric["value"] is None:
                require(metric["display"] == "indisponible" and metric["reason"], "Absence non expliquée")
                continue
            require(metric["sources"] and metric["periods"] and metric["formula"], "Indicateur non sourcé")
        for ref in card["sources"]:
            partial = deepcopy(fixture)
            partial["cards"] = partial["cards"][i:i+1]
            partial["sources"][ref]["collected_at"] = "2025-03-03T15:16Z"
            after = study(partial, CUT)["cards"]
            require(all(ref not in row["sources"] and all(ref not in m["sources"] for m in row["metrics"].values())
                        for row in after), "Référence postérieure à la coupe")
            if ref == card["issuer"]["source"]:
                require(not after, "Identité future")
            if card["current"] and ref == card["current"]["source"]:
                require(all(m["value"] is None for m in after[0]["metrics"].values()), "Comptes futurs")
            removed += 1
    return {**data["coverage"], "source_withdrawals": removed}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stress", action="store_true", help="Also check 5,000 synthetic high-precision cases")
    args = parser.parse_args()
    results = dict(fees=catalog(), calendar=dated(), companies=cards(), spot=prices())
    if args.stress:
        results["stress"] = dict(seed=17075, **prices(17075))
    print(json.dumps(results, indent=2))
