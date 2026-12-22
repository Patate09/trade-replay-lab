"""Reuse the paper cost engine on the bundled fictional profile. No simulation."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".agents/skills/trade-replay/scripts"))
from engine import Profile
from sample import sample_plan


def costs():
    case = sample_plan()
    profile = Profile.parse(case["profile"])
    levels = (101.50, 100.20, 103.45)  # entry, stop, limit target in USD
    plan = profile.assess(levels, case["date"], case["at"])
    fields = ("gross_target", "target_friction", "target_net", "break_even_limit",
              "stop_net", "gap_5_net", "risk_budget", "blocks")
    return {key: plan[key] for key in fields}


if __name__ == "__main__":
    print(json.dumps(costs(), indent=2, allow_nan=False))
