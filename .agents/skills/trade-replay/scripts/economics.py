"""Long-only paper economics. Amounts in account currency unless indicated."""

from __future__ import annotations

import math
from dataclasses import dataclass, fields, MISSING

from common import Problem, code, integer, number, verify_keys


def down(price, tick):
    return round(math.floor(price / tick + 1e-8) * tick, 8)


def up(price, tick):
    return round(math.ceil(price / tick - 1e-8) * tick, 8)


def nearest(price, tick):
    return round(math.floor(price / tick + 0.50000001) * tick, 8)


@dataclass(frozen=True)
class Costs:
    base: str  # account currency
    quote: str
    per_base: float  # quote currency per 1 unit of account currency
    commission_bps: float
    minimum_quote: float
    tax_bps: float
    tax_cap_base: float  # 0 = uncapped
    fx_bps: float
    slippage_bps: float
    # Optional fields. Quotes use major currency units (GBP, not pence).
    maximum_quote: float = 0
    per_share_quote: float = 0
    maximum_bps: float = 0
    fixed_quote: float = 0
    sell_bps: float | None = None
    buy_levy_bps: float = 0
    sell_levy_bps: float = 0
    # Rows are inclusive upper consideration, commission floor and rate, in quote and bps.
    brackets: tuple = ()
    tariff: str = "CUSTOM"

    @classmethod
    def from_dict(cls, data, quote):
        keys = set(cls.__annotations__)
        required = {f.name for f in fields(cls) if f.default is MISSING}
        verify_keys(data, keys, required)
        base = code(data["base"])
        if not base.isalpha() or len(base) != 3 or data["base"] != base or data["quote"] != quote:
            raise Problem("La devise de frais ne correspond pas au titre")
        rate = number(data["per_base"], "per_base", minimum=1e-9, maximum=1e9)
        rates = {
            k: number(data[k], k, minimum=0, maximum=1000 if k.endswith("bps") else 1e9)
            for k in set(data) - {"base", "quote", "per_base", "tariff", "brackets"}
            if k != "sell_bps" or data[k] is not None
        }
        tariff = code(data.get("tariff", "CUSTOM"))
        if rates.get("maximum_quote") and rates["maximum_quote"] < rates["minimum_quote"]:
            raise Problem("Plafond de commission inférieur au minimum")
        raw = data.get("brackets", ())
        if not isinstance(raw, (list, tuple)) or len(raw) > 100:
            raise Problem("Grille de courtage invalide")
        brackets = []
        if raw and any(
            rates.get(k, 0)
            for k in (
                "minimum_quote",
                "maximum_quote",
                "commission_bps",
                "per_share_quote",
                "sell_bps",
                "maximum_bps",
            )
        ):
            raise Problem("Ne pas superposer deux formules de courtage")
        for row in raw:
            if not isinstance(row, (list, tuple)) or len(row) != 3:
                raise Problem("Tranche de courtage invalide")
            bound = number(row[0], "through", minimum=1e-8, maximum=1e12)
            floor = number(row[1], "floor", minimum=0, maximum=1e10)
            pct = number(row[2], "bps", minimum=0, maximum=1000)
            if brackets:
                prev, fixed, old = brackets[-1]
                if bound <= prev or max(floor, prev * pct / 10000) + 1e-9 < max(fixed, prev * old / 10000):
                    raise Problem("Les tranches de courtage doivent être croissantes")
            brackets.append((bound, floor, pct))
        if base == quote and (rate != 1 or rates["fx_bps"]):
            raise Problem("Devise identique, taux attendu 1 et frais de change nuls")
        return cls(base, quote, rate, **rates, tariff=tariff, brackets=tuple(brackets))

    def brokerage(self, notional, qty, buy):
        rate = self.commission_bps if buy or self.sell_bps is None else self.sell_bps
        nominal = notional * self.per_base
        if self.brackets:
            for through, floor, pct in self.brackets:
                if nominal <= through + 1e-9:
                    return (max(floor, nominal * pct * 0.0001) + self.fixed_quote) / self.per_base
            raise Problem("Montant au-delà du dernier palier documenté")
        fee = max(self.minimum_quote, nominal * rate * 0.0001 + qty * self.per_share_quote)
        if self.maximum_quote:
            fee = min(fee, self.maximum_quote)
        if self.maximum_bps:
            fee = min(fee, nominal * self.maximum_bps * 0.0001)
        return (fee + self.fixed_quote) / self.per_base

    def components(self, quote_price, quantity, buy, limit=False):
        """Adverse slippage on entry, stop and time exit. Limit profit fills at its price."""
        side = 1 if buy else -1
        gross = quantity * quote_price / self.per_base
        slip = 0.0 if limit else gross * self.slippage_bps * 0.0001
        notional = gross + side * slip
        commission = self.brokerage(notional, quantity, buy)
        tax = notional * self.tax_bps * 0.0001
        if self.tax_cap_base:
            tax = min(tax, self.tax_cap_base)
        # Additional, side-specific levies have their own base and do not consume the tax cap.
        tax += notional * (self.buy_levy_bps if buy else self.sell_levy_bps) * 0.0001
        fx = notional * self.fx_bps * 0.0001
        return dict(
            nominal=gross,
            commission=commission,
            tax=tax,
            fx=fx,
            slippage=slip,
            total=notional + side * (commission + tax + fx),
        )

    def amount(self, price, quantity, buy, limit=False):
        return self.components(price, quantity, buy, limit)["total"]

    def profit(self, entry, exit_, qty, outcome):
        return self.amount(exit_, qty, False, outcome == "target") - self.amount(entry, qty, True)

    def break_even(self, entry, qty, tick, limit=True):
        cost = self.amount(entry, qty, True)
        if self.brackets:
            # At a commission jump a profitable tick can be followed by a loss. Search each
            # monotone interval in order. Never bisect across a change of tariff band.
            low = 1
            adjusted = qty * tick * (1 if limit else 1 - self.slippage_bps * 0.0001)
            for through, _, _ in self.brackets:
                high = math.floor((through + 1e-9) / adjusted)
                if high < low:
                    continue
                if self.amount(round(high * tick, 8), qty, False, limit) >= cost - 1e-10:
                    while low < high:
                        mid = (low + high) // 2
                        if self.amount(round(mid * tick, 8), qty, False, limit) >= cost - 1e-10:
                            high = mid
                        else:
                            low = mid + 1
                    return round(low * tick, 8)
                low = high + 1
            raise Problem("Aucun seuil dans les tranches documentées")
        low, high = 0.0, entry
        for _ in range(90):
            if self.amount(high, qty, False, limit) >= cost:
                break
            high *= 2
        else:
            raise Problem("Seuil de rentabilité hors limites")
        for _ in range(65):
            mid = (high + low) / 2
            if self.amount(mid, qty, False, limit) >= cost:
                high = mid
            else:
                low = mid
        return up(high, tick)


@dataclass(frozen=True)
class Limits:
    cash: float
    reserve: float
    max_investment: float
    risk: float
    daily_remaining: float
    quantity: int

    @classmethod
    def from_dict(cls, data):
        keys = set(cls.__annotations__)
        verify_keys(data, keys, keys)
        return cls(
            **{k: number(data[k], k, minimum=0, maximum=1e11) for k in keys - {"quantity"}},
            quantity=integer(data["quantity"], "quantity", 1, 10**7),
        )

    @property
    def ceiling(self):
        return max(0.0, min(self.cash - self.reserve, self.max_investment))

    def check(self, prices, costs, tick):
        e, s, t = prices
        q = self.quantity
        risk_cap = min(self.risk, self.daily_remaining)
        lo, hi = 0, min(10**7 + 1, int(self.ceiling * costs.per_base / e) + 1)
        if costs.brackets:
            hi = min(hi, 1 + int(costs.brackets[-1][0] / max(t, e * (1 + costs.slippage_bps * 0.0001))))
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if (
                costs.amount(e, mid, True) <= self.ceiling + 1e-10
                and -costs.profit(e, s, mid, "stop") <= risk_cap + 1e-10
            ):
                lo = mid
            else:
                hi = mid
        buy = costs.components(e, q, True)
        win = costs.components(t, q, False, True)
        loss = costs.components(s, q, False)
        r = buy["total"] - loss["total"]
        gain = win["total"] - buy["total"]
        reasons = []
        if buy["total"] > max(0.0, self.cash - self.reserve) + 1e-10:
            reasons.append("cash")
        if buy["total"] > self.max_investment + 1e-10:
            reasons.append("exposure")
        if r > self.risk + 1e-10:
            reasons.append("stop_budget")
        if r > self.daily_remaining + 1e-10:
            reasons.append("daily_budget")
        if gain <= 1e-10:
            reasons.append("costs_exceed_target")
        return {
            "quantity": q,
            "affordable_with_risk": lo,
            "entry_cost": round(buy["total"], 6),
            "stop_net": round(-r, 6),
            "target_net": round(gain, 6),
            "gross_target": round((t - e) * q / costs.per_base, 6),
            "target_friction": round((t - e) * q / costs.per_base - gain, 6),
            "target_fees": {k: round(buy[k] + win[k], 6) for k in ("commission", "fx", "slippage", "tax")},
            "break_even_limit": costs.break_even(e, q, tick),
            "break_even_market": costs.break_even(e, q, tick, False),
            "net_reward_risk": round(gain / r, 5) if r > 0 else None,
            "gap_5_net": round(costs.profit(e, s * 0.95, q, "stop"), 6),
            "blocks": reasons,
        }


def validate_levels(prices, tick):
    e, s, t = (
        number(v, key, minimum=1e-8, maximum=1e10) for v, key in zip(prices, ("entry", "stop", "target"))
    )
    if not (s < e < t):
        raise Problem("Prix attendus dans l’ordre stop < entrée < objectif")
    if any(abs(nearest(p, tick) - p) > tick * 1e-6 for p in (e, s, t)):
        raise Problem("Niveaux hors pas de cotation")
    return e, s, t
