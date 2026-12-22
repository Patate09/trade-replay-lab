"""Independent offline Decimal control of paper exits, both legs and changes from plan."""

import json
from dataclasses import asdict
from decimal import Decimal as D, localcontext
from math import fsum

from check_p0 import RELEASE, scenarios
from check_p1 import dec, net_flow
from funding import envelope
from reconcile import settlement
from tracking import outcomes


def close(got, expected, context):
    if abs(dec(got) - expected) > D("0.00000051"):
        raise AssertionError((context, got, str(expected)))


def check():
    settled = unknown = balances = deficits = 0
    peak = 0
    for i, (costs, levels, tick, limits, _, _) in enumerate(scenarios()):
        e, s, t = levels
        q = limits.quantity
        gap = s * .89
        frames = (
            ("target", "target", t, (e, t, e, e, q)),
            ("stop", "gap", gap, (gap, t, gap, e, q)),
            ("stop", "both_stop_first", s, (e, t, s, t, q)),
            ("stop", "stop", s, (e, e, s, s, q)),
            ("time", "time", e, (e, e, e, e, q)),
        )
        wallet = dict(cash_after_reserve=20000, committed_risk=20, daily_remaining=500,
                      capital_base=20000, capital_ceiling=20000, quantity=q, risk_budget=limits.risk)
        plan = dict(costs=asdict(costs), date="2025-03-03", at="10:15", until="10:20",
                    levels=dict(entry=e, stop=s, target=t), closes_after_cut=["10:20"],
                    execution=dict(entry_volume_state="sufficient", capacity="sufficient"),
                    model=dict(tick=tick), sizing={"basis": {"fx_exit": {}}}, funding=wallet)
        first, last = dec(costs.per_base), dec(costs.exit_per_base or costs.per_base)
        debit = net_flow(costs, q, True, 0, first)(dec(e))
        expected = net_flow(costs, q, False, 0, last, limit=True)(dec(t)) - debit
        for mode, cause, price, bar in frames:
            obs = outcomes(plan, lambda _: bar, {"10:15"}, strict=True)
            ctx = (i, mode, cause)
            if (obs["status"], obs["cause"], obs["price"]) != (mode, cause, price):
                raise AssertionError((ctx, obs))
            for ratio in (D(1), D("1.027")):
                rate = last * ratio
                fx = None if ratio == 1 else (float(rate), "https://example.invalid/rate", "2025-03-03T10:20")
                got = settlement(plan, obs, "target_before_stop", fx)
                detail = got["reconciliation"]
                actual, effects = detail["actual"], detail["effects"]
                credit = net_flow(costs, q, False, 0, rate, limit=mode == "target")(dec(price))
                net = credit - debit
                gross = q * (dec(price) / rate - dec(e) / first)
                close(actual["entry"]["total"], debit, ctx)
                close(actual["exit"]["total"], credit, ctx)
                close(actual["cost"], gross - net, ctx)
                close(got["net"], net, ctx)
                close(got["risk_overrun"], max(D(0), -net - dec(limits.risk)), ctx)
                close(effects["price"], q * (dec(price) - dec(t)) / last, ctx)
                close(effects["fx_rate"], q * dec(price) * (1/rate - 1/last), ctx)
                close(fsum(effects.values()), net - expected, ctx)
                peak = max(peak, abs(detail["residual"]))
                spent = max(D(0), -net)
                closed = envelope(wallet, [], max(0, -got["net"]))
                close(closed["available_cash"], max(0, 20000 - spent), ctx)
                close(closed["available_loss"], max(0, 480 - spent), ctx)
                close(closed["cash_shortfall"], max(0, spent - 20000), ctx)
                if spent > D(".01"):
                    tight = envelope({**wallet, "capital_ceiling": float(spent - D(".01"))}, [], max(0, -got["net"]))
                    close(tight["cash_shortfall"], D(".01"), ctx)
                    if tight["available_cash"] or "basket_cash" not in tight["blocks"]:
                        raise AssertionError((ctx, "hidden shortfall"))
                    deficits += 1
                settled += 1
                balances += 1
        for bar in (None, (e, t, e, e, q - 1), (e, e, s, s, None)):
            obs = outcomes(plan, lambda _: bar, {"10:15"}, strict=True)
            got = settlement(plan, obs, "target_before_stop")
            if got["settled"] or got["net"] is not None or got["reconciliation"] is not None:
                raise AssertionError((i, "unexpected final net"))
            unknown += 1
    return dict(version=RELEASE, synthetic=True, paper_only=True, settled=settled, unknown=unknown,
                balance_checks=balances, cash_deficits=deficits, max_abs_bridge_residual=peak)


if __name__ == "__main__":
    with localcontext() as context:
        context.prec = 42
        print(json.dumps(check()))
