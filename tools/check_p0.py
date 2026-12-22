"""Extended offline P0 checks. Python standard library and local Node.js, generated inputs only."""

import json
import random
import subprocess
import sys
from dataclasses import asdict, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents/skills/trade-replay"
sys.path.insert(0, str(SKILL / "scripts"))
from common import RELEASE
from economics import Costs, Limits
from market import Bar
from simulation import make_blocks, simulate


def contacts():
    """A contiguous sequence ending on a barrier must leave at that exact barrier."""
    rng = random.Random(137)
    levels = (130, 127.54, 133)
    count = 0
    # The longest case probes the numeric kernel alone, without imposing an exchange calendar.
    for n in (6, 13, 26, 78, 152, 240):
        for i in range(3000):
            prices = [130] + [rng.randint(12800, 13200) / 100 for _ in range(n - 1)]
            bars = [Bar(p, p, p, p, 100) for p in prices]
            body = make_blocks([("FICT", bars)], 0, n - 1, 1)
            for last, result in ((Bar(130, 130, 127.54, 130), (1, 127.54)), (Bar(130, 133, 130, 130), (0, 133))):
                blocks = body + make_blocks([("FICT", [bars[-1], last])], 0, 1, 1)
                if simulate(blocks, levels, 1, 19, .01) != [result]:
                    raise AssertionError(("contact", n, i, result))
                count += 1
    return count


def scenarios():
    """Mix currencies, quote increments, commission jumps, tax caps and budget constraints."""
    rng = random.Random(1701)
    for i in range(1200):
        quantity = rng.randrange(1, 151)
        scale = 10 ** rng.choice([1, 2, 3])
        tick = 1 / scale
        e = rng.randint(150, 9000)
        s, t = e - rng.randint(1, min(200, e - 1)), e + rng.randint(1, 300)
        levels = (e / scale, s / scale, t / scale)
        rate = rng.choice([1, 1.1253, 1.3, 1.078])
        sale = rng.choice([rate, rate * .99, rate * 1.003])
        costs = Costs(
            "EUR", "USD", rate, 0, 0, rng.choice([0, 5, 35]), rng.choice([0, 30, 1600]),
            rng.choice([0, 12, 25]), rng.choice([0, 3, 7, 15]), spread_bps=rng.choice([0, 5, 20, 50]),
            exit_per_base=sale, buy_levy_bps=rng.choice([0, 15, 50]), sell_levy_bps=rng.choice([0, 20, 50])
        )
        if i % 2:
            boundary = quantity * s * tick * rng.uniform(.945, 1.005)
            bands = ((boundary, 1, 0), (boundary * 1.027, 3, 0), (boundary * 1.1, 10, 0), (1e7, 25, 0))
            costs = replace(costs, brackets=bands, fixed_quote=rng.choice([0, .85]))
        else:
            costs = replace(costs, minimum_quote=rng.choice([0, .95, 1, 5]),
                            commission_bps=rng.choice([0, 8, 15, 25]), maximum_bps=rng.choice([0, 100, 200]),
                            sell_bps=rng.choice([0, None, 20]))
        limits = Limits(1e6, 240, 2e5, rng.choice([5, 10, 25, 100, 150, 500, 5000]), rng.choice([60, 160, 1e4]),
                        quantity, rng.choice([0, 10, 20]), rng.choice([None, 50, quantity, 0]))
        yield Costs.from_dict(asdict(costs), "USD"), levels, tick, limits, range(s * 95 // 100, t), scale


def compare(actual, expected, context):
    if isinstance(actual, dict):
        for key, value in actual.items():
            compare(value, expected[key], (context, key))
    elif isinstance(actual, (float, int)) and isinstance(expected, (float, int)):
        if abs(actual - expected) > 1.1e-6 or actual * expected < 0:
            raise AssertionError((context, actual, expected))
    elif actual != expected:
        raise AssertionError((context, actual, expected))


def budgets():
    """Cross-check optimized loss against a tick sweep, then compare the two engines."""
    requests, results, ticks = [], [], 0
    for i, (costs, levels, tick, limits, grid, scale) in enumerate(scenarios()):
        plan = limits.check(levels, costs, tick)
        q = limits.quantity
        guards = (costs, replace(costs, exit_per_base=None))
        debit = costs.amount(levels[0], q, True)
        prices = [k / scale for k in grid] + [levels[1] * .95]
        ticks += len(grid)
        credit, at = min((guard.amount(x, q, False) if x else 0, x) for x in prices for guard in guards)
        compare(at, plan["guard_price"], ("worst exit", i))
        role = "time" if at > levels[1] else "gap" if at < levels[1] else "stop"
        compare(role, plan["guard_exit"], ("exit type", i))
        recovers = (role == "time" and at > plan["break_even_market"]
                    and costs.amount(at, q, False) < debit - 1e-10)
        compare(recovers, "break_even_after_time" in plan, ("recovery present", i))
        if recovers:
            next_tick = next((x for x in prices if x > at and costs.amount(x, q, False) >= debit - 1e-10), None)
            compare(next_tick, plan["break_even_after_time"], ("recovery", i))
        compare(debit + max(0, -credit), plan["cash_required"], ("cash", i))
        compare(debit - credit, plan["guard_loss"], ("interval", i))
        for field, limit in (("break_even_limit", True), ("break_even_market", False)):
            price = plan[field]
            if costs.amount(price, q, False, limit) < debit - 1e-7:
                raise AssertionError((field, "loss", i))
            if price > tick and costs.amount(round(price - tick, 8), q, False, limit) > debit + 1e-7:
                raise AssertionError((field, "earlier tick", i))
        requests.append([asdict(costs), levels, q, tick, asdict(limits)])
        results.append(plan)
    program = """
        import {pricePlan} from './replay.mjs'
        import {readFileSync} from 'node:fs'
        const cases=JSON.parse(readFileSync(0,'utf8'))
        process.stdout.write(JSON.stringify(cases.map(row=>pricePlan(...row))))
    """
    child = subprocess.run(["node", "--input-type=module", "-e", program], cwd=SKILL / "scripts",
                           input=json.dumps(requests), text=True, encoding="utf-8", stdout=subprocess.PIPE,
                           check=True)
    for i, (js, py) in enumerate(zip(json.loads(child.stdout), results, strict=True)):
        if not {"guard_price", "guard_loss", "target_net", "blocks", "affordable_with_risk"} <= js.keys():
            raise AssertionError(("missing output", i))
        compare(js, py, i)
    return len(results), ticks


if __name__ == "__main__":
    count = contacts()
    plans, ticks = budgets()
    print(json.dumps({"version": RELEASE, "paper_only": True, "synthetic": True,
                      "contact_checks": count, "compared_plans": plans, "price_ticks": ticks}))
