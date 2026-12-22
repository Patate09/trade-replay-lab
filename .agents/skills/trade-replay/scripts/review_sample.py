"""T13 arithmetic exercise. No journal access or PAPER transition."""

from dataclasses import asdict

from card import assemble, from_plan
from common import digest
from economics import Costs, Limits
from reconcile import settlement
from sample import sample_plan
from tracking import outcomes


def entries():
    """Five independent fictitious case IDs, including two overlapping time intervals."""
    examples = []
    flat = (100, 101, 99, 100, 100)
    for symbol, stop, target, risk, bars, status, reason in (
        ("LAB-A", 90, 110, 30, [(100, 110, 99, 109, 50)], "closed", "rule_test"),
        ("LAB-B", 90, 110, 30, [flat, (99, 100, 90, 92, 40)], "closed", "rule_test"),
        ("LAB-C", 90, 113, 10, [(100, 113, 99, 112, 50)], "rejected", "risk"),
        ("LAB-D", 94, 110, 30, [(100, 100, 94, 95, 50)], "rejected", "user_declined"),
        ("LAB-E", 90, 110, 30, [], "open", "rule_test"),
    ):
        raw = sample_plan()
        raw.update(symbol=symbol, levels=dict(entry=100, stop=stop, target=target))
        p = raw["profile"]
        p["market"].update(timezone="Europe/Brussels", quote="EUR", price_unit="EUR")
        p.update(until="10:30", capital_base=500, costs=asdict(Costs("EUR", "EUR", 1, 0, .5, 0, 0, 0, 0)),
                 limits=asdict(Limits(500, 0, 150, risk, 100, 1, max_fill_quantity=1)))
        p["basis"]["tax"]["jurisdiction"] = "XX"
        plan = assemble(from_plan(raw))
        key = digest(["T13", raw])
        plan.update(id=key, method="manual", model={"tick": .01},
                    closes_after_cut=["10:20", "10:25", "10:30"],
                    execution={"entry_volume_state": "sufficient", "capacity": "sufficient"})
        item = {"id": key, "symbol": symbol, "status": status, "plan": plan, "reason": reason,
                "hypothesis": "target_before_stop", "invalidation": "stop_or_expiry", "revision": 1,
                "exercise": True, "result": None}
        if bars:
            clock = dict(zip(("10:15", "10:20"), bars))
            observation = outcomes(plan, clock.get, clock, strict=True)
            result = settlement(plan, observation, item["hypothesis"])
            stamp = raw["date"] + "T" + result["bar_end"]
            if status == "rejected":
                item["counterfactual"] = {"result": result, "through": stamp}
            else:
                item.update(result=result, through=stamp)
        examples.append(item)
    return examples
