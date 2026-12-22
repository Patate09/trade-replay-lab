"""Independent offline Decimal checks of each shock, each price and both sides of each size limit."""

import json
from decimal import Decimal as D, localcontext

from check_p0 import RELEASE, scenarios
from economics import Costs, Limits, risk_amounts

STRESS = {
    "entry_slip": (25, 0, False),
    "round_trip_slip": (25, 25, False),
    "fx": (0, 0, True),
    "entry_slip_fx": (25, 0, True),
    "round_trip_slip_fx": (25, 25, True),
}
BP = D("0.0001")


def dec(n):
    return D(str(n))


def net_flow(c, size, buying, extra, rate, limit=False):
    """Charge the broker in quote units first. Apply the per-leg tax cap in the account unit."""
    sign = 1 if buying else -1
    drag = 0 if limit else BP * (dec(c.slippage_bps) + extra + dec(c.spread_bps) / 2)
    units = size * (1 + sign * drag)
    bands = [tuple(map(dec, b)) for b in c.brackets]
    bps = dec(c.commission_bps if buying or c.sell_bps is None else c.sell_bps) * BP
    floor, fixed, shares = dec(c.minimum_quote), dec(c.fixed_quote), size * dec(c.per_share_quote)
    maximum, pct = dec(c.maximum_quote), dec(c.maximum_bps) * BP
    tax, cap = dec(c.tax_bps) * BP, dec(c.tax_cap_base)
    extra_pct = (dec(c.fx_bps) + dec(c.buy_levy_bps if buying else c.sell_levy_bps)) * BP

    def value(price):
        if not price or not size:
            return D(0)
        quote = units * price
        if bands:
            fee = next(max(low, quote * factor * BP) for end, low, factor in bands if quote <= end + D("1e-9"))
        else:
            fee = max(floor, quote * bps + shares)
            if maximum:
                fee = min(maximum, fee)
            if pct:
                fee = min(pct * quote, fee)
        duty = quote * tax / rate
        if cap:
            duty = min(cap, duty)
        return (quote + sign * (fee + fixed + quote * extra_pct)) / rate + sign * duty

    return value


def boundaries_at_equality():
    """The same loss equals the position cap and exceeds a slightly lower daily cap."""
    local = Costs("EUR", "EUR", 1, 0, 0, 0, 0, 0, 0)
    examples = range(101, 10000)
    for i in examples:
        loss = (i + 1 - i * 95 // 100) / 100
        limits = Limits(2200, 0, 1200, loss, loss - 2e-10, 1)
        amounts = risk_amounts(((i + 1) / 100, i / 100, (i + 6) / 100), 1, .01, local, local)
        row = limits.budget_check(amounts)
        if row["blocks"] != ["daily_gap_budget"] or not 1.99e-10 <= row["daily_gap_overshoot"] <= 2.01e-10:
            raise AssertionError((i, loss, row))
    return len(examples)


def exhaustive_sizes(samples=2000):
    """Check all sizes, including holes below the largest affordable quantity."""
    from dataclasses import replace
    from random import Random

    rng = Random(2204)
    shifts = {"base": (0, 0, False), **STRESS}
    checks = holes = 0
    for i in range(samples):
        e = rng.randrange(2, 81)
        s = rng.randrange(1, e)
        entry, stop, target = (D(k)/10 for k in (e, s, e+600))
        levels = tuple(map(float, (entry, stop, target)))
        gap_prices = [D(k)/10 for k in range(s*95//100, s+1)] + [stop*D(".95")]
        c = Costs("EUR", "USD", rng.choice([1, 1.12]), 0, 0, rng.choice([0, 35, 100]),
                  rng.choice([0, .05]), rng.choice([0, 15]), rng.choice([0, 3]),
                  fixed_quote=rng.choice([0, 3]), exit_per_base=rng.choice([.08, .3, .7, .95, 1, 1.13]))
        if i % 2:
            boundary = rng.randrange(1, 15)*s/10
            c = replace(c, brackets=((boundary, 1, 20), (boundary*1.1, 9, 0), (2000, 20, 15)))
        else:
            c = replace(c, minimum_quote=rng.choice([1, 5, 15, 20]), commission_bps=20,
                        per_share_quote=rng.choice([0, .1]), maximum_bps=rng.choice([0, 0, 100]))
        # Exhaust the ticks up through the last possible fee jump for each
        # size. Beyond it credits increase. 0.99 is below all fill factors here.
        grids = {}
        for q in range(1, 17):
            end = min(e + 600, int(10 * boundary * 1.1 / (.99 * q)) + 2) if c.brackets else s + 1
            grids[q] = gap_prices + [D(k) / 10 for k in range(s + 1, end)]
        cap = rng.randrange(8, 151)
        limits = Limits(cap, 0, 130, rng.randrange(10, 140), 125, 1, 5, 16)
        p = limits.check(levels, c, .1)
        allowed = {}
        for name, (buy, sell, fx) in shifts.items():
            first, stated = dec(c.per_base), dec(c.exit_per_base)
            rates = {first, stated, stated*D("1.0025") if fx else stated}
            sizes = set()
            for q in range(1, 17):
                debit = net_flow(c, q, True, buy, first)(entry)
                credit = min(min(map(net_flow(c, q, False, sell, r), grids[q])) for r in rates)
                loss = debit - credit
                if max(debit, loss) <= cap and debit <= 130 and loss <= min(limits.risk, 120):
                    sizes.add(q)
                checks += 1
            row = p if name == "base" else p["budget_stress"][name]
            if max(sizes, default=0) != row["affordable_with_risk"]:
                raise AssertionError((i, name, sizes, row["affordable_with_risk"], c, levels, limits))
            allowed[name] = sizes
        joint = set.intersection(*allowed.values())
        if max(joint, default=0) != p["affordable_under_stress"]:
            raise AssertionError((i, joint, p["affordable_under_stress"], c, levels, limits))
        holes += len(joint) != max(joint, default=0)
    if not holes:
        raise AssertionError("Missing non-monotone size cases")
    return dict(plans=samples, size_checks=checks, nonmonotone=holes)


def check():
    count = prices_checked = boundaries = 0
    for i, (c, levels, tick, limits, grid, scale) in enumerate(scenarios()):
        plan = limits.check(levels, c, tick)
        entry, stop, target = map(dec, levels)
        continuous = stop * D("0.95")
        prices = [D(k) / scale for k in grid] + [continuous]
        gap_prices = [x for x in prices if x <= stop]
        cash = max(0, dec(limits.cash) - dec(limits.reserve))
        risk = dec(limits.risk)
        daily = max(0, dec(limits.daily_remaining) - dec(limits.committed_risk))
        expected_block = False
        for key, (buy_shift, sell_shift, fx) in STRESS.items():
            first = dec(c.per_base)
            stated = dec(c.exit_per_base or c.per_base)
            last = stated * (D("1.0025") if fx else 1)
            row = plan["budget_stress"][key]
            q, cap = limits.quantity, row["affordable_with_risk"]
            for size in {q, cap, cap + 1} - {0}:
                debit = net_flow(c, size, True, buy_shift, first)(entry)
                guards = [net_flow(c, size, False, sell_shift, r) for r in sorted({first, stated, last})]
                credit = min(min(map(fn, prices)) for fn in guards)
                loss = max(0, debit - credit)
                required = debit + max(0, -credit)
                prices_checked += len(prices)*len(guards)
                if size in (cap, cap + 1):
                    feasible = (required <= cash and debit <= dec(limits.max_investment)
                                and loss <= min(risk, daily) and size <= 10**7
                                and (limits.max_fill_quantity is None or size <= limits.max_fill_quantity))
                    if feasible != (size == cap):
                        raise AssertionError((i, key, size, cap, debit, loss, feasible))
                    boundaries += 1
                if size != q:
                    continue
                actual = net_flow(c, q, False, sell_shift, last)
                at_stop = max(0, debit - min(fn(stop) for fn in guards))
                gap_loss = max(0, debit - min(min(map(fn, gap_prices)) for fn in guards))
                prices_checked += len(gap_prices)*len(guards)
                checks = {
                    "entry_cost": debit, "stop_net": actual(stop) - debit,
                    "target_net": net_flow(c, q, False, sell_shift, last, limit=True)(target) - debit,
                    "gap_5_net": actual(continuous) - debit, "gap_5_tick_net": actual(prices[0]) - debit,
                    "stop_loss": at_stop, "guard_loss": loss,
                    "cash_required": required, "exit_debit": max(0, -credit),
                    "cash_shortfall": max(0, required - cash),
                    "exposure_overshoot": max(0, debit - dec(limits.max_investment)),
                    "gap_guard_loss": gap_loss,
                    "gap_overshoot": max(0, gap_loss - risk), "daily_gap_overshoot": max(0, gap_loss - daily),
                    "guard_overshoot": max(0, loss - risk), "daily_guard_overshoot": max(0, loss - daily),
                    "stop_overshoot": max(0, at_stop - risk), "daily_stop_overshoot": max(0, at_stop - daily),
                }
                for field, measured in checks.items():
                    if abs(dec(row[field]) - measured) > D("0.00000051"):
                        raise AssertionError((i, key, field, row[field], measured))
                violated = any(x > 0 for k, x in checks.items() if k.endswith(("shortfall", "overshoot")))
                if violated != bool(row["blocks"]):
                    raise AssertionError((i, key, "verdict", row["blocks"], checks))
                expected_block |= violated
                count += 1
        if expected_block != ("stress_budget" in plan["blocks"]):
            raise AssertionError((i, "joint verdict"))
    return dict(version=RELEASE, paper_only=True, synthetic=True, stress_cases=count,
                paired_boundaries=boundaries_at_equality(), exhaustive=exhaustive_sizes(),
                price_checks=prices_checked, size_checks=boundaries)


if __name__ == "__main__":
    with localcontext() as ctx:
        ctx.prec = 42
        print(json.dumps(check()))
