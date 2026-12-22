"""Check two stored commission rules by hand on synthetic one-unit notionals. No external data."""
import json
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".agents/skills/trade-replay/scripts"))
from common import RELEASE
from economics import Costs
from pricing import apply_equity, find


# Independently transcribed from the two examples in references/FEES.md.
# Never infer the rules to be tested from the engine's output or the current date.
SAXO = "SAXO-BE-NASDAQ-BRONZE"
BOLERO = "BOLERO-DE"


def check(tariff, currency, boundary, edition, effective_from, formula):
    row, source = find("equity", tariff)
    if (row["quote"] != currency or source["version"] != edition
            or source["effective_from"] != effective_from or source["effective_until"] is not None
            or source["consulted_on"] != "2026-12-21" or source["consultation_basis"] != "catalogue"
            or source["snapshot_version"] != "2026-12-21.1"):
        raise ValueError(f"{tariff} source changed. Review FEES.md before updating this example.")
    costs = apply_equity(Costs(currency, currency, 1, 0, 0, 0, 0, 0, 0), tariff)
    cases = []
    for cents in (-1, 0, 1):
        amount = Decimal(boundary) + Decimal(cents) / 100
        expected = formula(amount)
        observed = {}
        for side, buy in (("buy", True), ("sell", False)):
            # No spread, slippage, tax or conversion. Keep fractions of a cent for this comparison.
            value = costs.components(float(amount), 1, buy)["commission"]
            actual = Decimal(str(value))
            if not actual.is_finite() or abs(actual - expected) > Decimal("1e-10"):
                raise ValueError(f"{tariff} {amount:.2f} {side} differs from the manual calculation.")
            observed[side] = f"{actual:.6f}"
        cases.append(dict(notional=f"{amount:.2f}", expected=f"{expected:.6f}", **observed))
    return dict(tariff=tariff, currency=currency, edition=edition, effective_from=effective_from,
                effective_until=None, consulted_on=source["consulted_on"], source=source["url"], cases=cases)


def commission_checks():
    return dict(
        version=RELEASE, paper_only=True, synthetic=True, scope="commission_only",
        live_terms_verified=False, conversion=1, tax_included=False,
        schedules=[
            check(SAXO, "USD", 1250, "2025-10-01", "2025-10-01",
                  lambda n: max(Decimal(1), n * Decimal("0.0008"))),
            check(BOLERO, "EUR", 1000, "S101-2026-01", None,
                  lambda n: Decimal(5 if n <= 1000 else 15)),
        ],
    )


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("No arguments. This check uses only the bundled examples.")
    print(json.dumps(commission_checks(), indent=2, allow_nan=False))
