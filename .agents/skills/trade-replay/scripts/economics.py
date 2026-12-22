"""Long-only paper economics. Amounts in account currency unless indicated."""

from __future__ import annotations

import math
from dataclasses import dataclass, fields, MISSING, replace

from common import Problem, code, integer, number, verify_keys
from pricing import find

NET_EPSILON = 1e-10  # Absolute sign tolerance in the account currency, before display rounding.


def numeric_fields(data, *, skip=(), nullable=()):
    """Profiles are JSON. Do not silently coerce strings, booleans or missing numbers."""
    for key, value in data.items():
        if key in skip or (value is None and key in nullable):
            continue
        if type(value) not in (int, float):
            raise Problem(f"{key} attend un nombre JSON")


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
    exit_per_base: float | None = None  # optional, hypothetical quote units per account unit on sale
    spread_bps: float = 0  # full bid-ask spread, charged half on each non-limit fill

    @classmethod
    def from_dict(cls, data, quote):
        keys = set(cls.__annotations__)
        required = {f.name for f in fields(cls) if f.default is MISSING}
        verify_keys(data, keys, required)
        numeric_fields(data, skip=("base", "quote", "tariff", "brackets"),
                       nullable=("sell_bps", "exit_per_base"))
        base = code(data["base"])
        if base in ("GBX", "ZAC", "ILA") or quote in ("GBX", "ZAC", "ILA"):
            raise Problem("Les sous-unités doivent être converties explicitement avant calcul")
        if (not base.isalpha() or len(base) != 3 or data["base"] != base or data["quote"] != quote
                or not isinstance(quote, str) or not quote.isascii() or not quote.isalpha()
                or len(quote) != 3 or not quote.isupper()):
            raise Problem("La devise de frais ne correspond pas au titre")
        rate = number(data["per_base"], "per_base", minimum=1e-9, maximum=1e9)
        rates = {
            k: number(data[k], k, minimum=0, maximum=1000 if k.endswith("bps") else 1e9)
            for k in set(data) - {"base", "quote", "per_base", "exit_per_base", "tariff", "brackets"}
            if k != "sell_bps" or data[k] is not None
        }
        tariff = code(data.get("tariff", "CUSTOM"))
        if tariff != data.get("tariff", "CUSTOM"):
            raise Problem("Référence tarifaire invalide")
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
            if any(type(x) not in (int, float) for x in row):
                raise Problem("Les tranches de courtage exigent des nombres JSON")
            bound = number(row[0], "through", minimum=1e-8, maximum=1e12)
            floor = number(row[1], "floor", minimum=0, maximum=1e10)
            pct = number(row[2], "bps", minimum=0, maximum=1000)
            if brackets:
                prev, fixed, old = brackets[-1]
                if bound <= prev or max(floor, prev * pct / 10000) + 1e-9 < max(fixed, prev * old / 10000):
                    raise Problem("Les tranches de courtage doivent être croissantes")
            brackets.append((bound, floor, pct))
        exit_rate = data.get("exit_per_base")
        if exit_rate is not None:
            exit_rate = number(exit_rate, "exit_per_base", minimum=1e-9, maximum=1e9)
        if base == quote and (rate != 1 or exit_rate not in (1, None) or rates["fx_bps"]):
            raise Problem("Devise identique, taux attendu 1 et frais de change nuls")
        result = cls(base, quote, rate, **rates, tariff=tariff, brackets=tuple(brackets), exit_per_base=exit_rate)
        result.verify_tariff()
        return result

    def verify_tariff(self):
        """A named commission must match the installed schedule. FX and taxes are separate."""
        if self.tariff == "CUSTOM":
            return
        row, _ = find("equity", self.tariff)
        fee = row["fee"]
        keys = ("commission_bps", "minimum_quote", "maximum_quote",
                "per_share_quote", "maximum_bps", "fixed_quote")
        sale = self.commission_bps if self.sell_bps is None else self.sell_bps
        if (row["quote"] != self.quote
                or any(getattr(self, k) != fee.get(k, 0) for k in keys)
                or sale != fee.get("sell_bps", fee["commission_bps"])
                or self.brackets != tuple(tuple(b) for b in fee.get("brackets", ()))):
            raise Problem(f"Courtage incompatible avec {self.tariff}. Recharger le barème ou utiliser CUSTOM.")

    @property
    def sale_rate(self):
        return self.per_base if self.exit_per_base is None else self.exit_per_base

    def gross_profit(self, entry, exit_, qty):
        if self.sale_rate == self.per_base:
            return (exit_ - entry) * qty / self.per_base
        return qty * exit_ / self.sale_rate - qty * entry / self.per_base

    def brokerage(self, notional, qty, buy):
        rate = self.commission_bps if buy or self.sell_bps is None else self.sell_bps
        conversion = self.per_base if buy else self.sale_rate
        nominal = notional * conversion
        if self.brackets:
            for through, floor, pct in self.brackets:
                if nominal <= through + 1e-9:
                    return (max(floor, nominal * pct * 0.0001) + self.fixed_quote) / conversion
            raise Problem("Montant au-delà du dernier palier documenté")
        fee = max(self.minimum_quote, nominal * rate * 0.0001 + qty * self.per_share_quote)
        if self.maximum_quote:
            fee = min(fee, self.maximum_quote)
        if self.maximum_bps:
            fee = min(fee, nominal * self.maximum_bps * 0.0001)
        return (fee + self.fixed_quote) / conversion

    def components(self, quote_price, quantity, buy, limit=False):
        """Adverse slippage on entry, stop and time exit. Limit profit fills at its price."""
        side = 1 if buy else -1
        gross = quantity * quote_price / (self.per_base if buy else self.sale_rate)
        slip = 0.0 if limit else gross * self.slippage_bps * 0.0001
        spread = 0.0 if limit else gross * self.spread_bps / 20000
        notional = gross + side * (slip + spread)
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
            spread=spread,
            slippage=slip,
            total=notional + side * (commission + tax + fx),
        )

    def amount(self, price, quantity, buy, limit=False):
        return self.components(price, quantity, buy, limit)["total"]

    def profit(self, entry, exit_, qty, outcome):
        return self.amount(exit_, qty, False, outcome == "target") - self.amount(entry, qty, True)

    def break_even(self, entry, qty, tick, limit=True, *, after=None, before=None, entry_debit=None):
        """Use a recorded all-in debit only when supplied. Never add a modelled buy fee to it."""
        if entry_debit is None:
            cost = self.amount(entry, qty, True)
        elif type(entry_debit) in (float, int) and math.isfinite(entry_debit) and entry_debit > 0:
            cost = entry_debit
        else:
            raise Problem("Débit d’entrée invalide")
        if self.brackets:
            # At a commission jump a profitable tick can be followed by a loss. Search each
            # monotone interval in order. Never bisect across a change of tariff band.
            # The bounded search is used only after a losing commission jump.
            low = 1 if after is None else round(after / tick) + 1
            last = None if before is None else round(before / tick) - 1
            adjusted = qty * tick * (1 if limit else 1 - self.execution_drag)
            for through, _, _ in self.brackets:
                high = math.floor((through + 1e-9) / adjusted)
                if last is not None:
                    high = min(high, last)
                if high < low:
                    continue
                if self.amount(round(high * tick, 8), qty, False, limit) >= cost - NET_EPSILON:
                    while low < high:
                        mid = (low + high) // 2
                        if self.amount(round(mid * tick, 8), qty, False, limit) >= cost - NET_EPSILON:
                            high = mid
                        else:
                            low = mid + 1
                    return round(low * tick, 8)
                low = high + 1
            if last is not None:
                return None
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

    @property
    def execution_drag(self):
        return (self.slippage_bps + self.spread_bps / 2) / 10000


def win_rate(gain, loss):
    """Two-point expectation only. A negative target cannot be treated as a win."""
    if gain < -NET_EPSILON:
        return None
    if loss <= NET_EPSILON:
        return 0.0
    return round(loss / (loss + max(gain, 0)), 9)


def gap_prices(stop, tick):
    """Keep the original continuous stress and the next lower tradable price."""
    raw = stop * .95
    return raw, down(raw, tick)


def proceeds(costs, price, quantity):
    # A sub-tick stress with no lower positive price assumes no recovery and no sale.
    return costs.amount(price, quantity, False) if price > 0 else 0.0


def stress_exits(costs, quantity, stop, tick, target=None):
    """Gap through stop, plus tradable time exits strictly below a supplied limit target.

    Within a band net proceeds increase with price. Check each jump, including
    bands reached only after the market price has risen above the stop.
    """
    raw, lower = gap_prices(stop, tick)
    yield lower
    yield raw
    yield stop
    if lower == 0:
        yield tick  # a positive but fee-bearing liquidation may recover less than zero
    if len(costs.brackets) < 2:
        return
    ceiling = stop if target is None else target
    if ceiling / tick > 2**52:
        raise Problem("Pas de cotation trop fin pour contrôler les paliers")
    # Boundaries are on the quote consideration after execution drag, before FX.
    step = quantity * tick * (1 - costs.execution_drag)
    for through, _, _ in costs.brackets[:-1]:
        boundary = (through + 1e-9) / step
        if boundary > ceiling / tick + 2:
            break
        k = math.floor(boundary)
        # Test both sides, plus neighbours to cover rounding of the consideration.
        for i in range(max(1, k - 1), k + 3):
            price = round(i * tick, 8)
            if lower < price < ceiling:
                yield price


def budget_sales(entry, sale):
    """Reprice the complete leg. A smaller divisor can worsen a debit or a capped tax."""
    rates = sorted({entry.per_base, entry.sale_rate, sale.sale_rate}, reverse=True)
    return tuple(sale if r == sale.sale_rate else replace(sale, exit_per_base=r) for r in rates)


def worst_sale(sales, quantity, stop, tick, target=None):
    # All variants have the same prices and quote-currency commission boundaries.
    prices = (stop,) if tick is None else stress_exits(sales[0], quantity, stop, tick, target)
    # Rates arrive in descending order. An exact tie uses the lower price,
    # then the first rate, as in the portable engine.
    checks = ((proceeds(c, x, quantity), x, c.sale_rate) for x in prices for c in sales)
    return min(checks, key=lambda row: (row[0], row[1]))


def raw_excess(amount, limit, scale=0):
    """Include the original operands when comparing a difference of two cash flows."""
    delta = amount - limit
    tolerance = 8 * math.ulp(1.0) * max(scale, abs(amount), abs(limit))
    return 0 if delta <= tolerance else delta


def excess(amount, limit, scale=0):
    delta = raw_excess(amount, limit, scale)
    if not delta:
        return 0
    return round(delta, 6) if delta >= 1e-6 else float(f"{delta:.7g}")


def displayed_amounts(amounts):
    """Round for output without erasing a small sale debit or changing its FX rate."""
    rounded = {k: v if k == "guard_exit" else round(v, 8 if k == "guard_price" else 6)
               for k, v in amounts.items()}
    rounded["exit_debit"] = excess(amounts["exit_debit"], 0)
    if "budget_exit_per_base" in amounts:
        rounded["budget_exit_per_base"] = amounts["budget_exit_per_base"]
    return rounded


def stress_terms(costs):
    """A limit target has no sale slippage. Stop, time and gap sales do."""
    slipped = replace(costs, slippage_bps=costs.slippage_bps + 25)
    yield "entry_slip", slipped, costs
    yield "round_trip_slip", slipped, slipped
    if costs.quote != costs.base:
        fx = replace(costs, exit_per_base=costs.sale_rate * 1.0025)
        yield "fx", costs, fx
        yield "entry_slip_fx", slipped, fx
        yield "round_trip_slip_fx", slipped, replace(fx, slippage_bps=slipped.slippage_bps)


def risk_amounts(prices, q, tick, entry, sale):
    """Unrounded cash flows, shared by line and basket checks."""
    e, stop, target = prices
    if entry.brackets and e * q * (1 + entry.execution_drag) > entry.brackets[-1][0] + 1e-9:
        return None
    paid = entry.amount(e, q, True)
    guards = budget_sales(entry, sale)
    raw, lower = gap_prices(stop, tick)
    minimum, at, rate = worst_sale(guards, q, stop, tick, target)
    # Keep gap-only overruns independent of a worse close at expiry.
    gap_credit = worst_sale(guards, q, stop, tick)[0] if at > stop else minimum
    exit_debit = max(0, -minimum)
    return {
        "entry_cost": paid,
        "exit_debit": exit_debit,
        "cash_required": paid + exit_debit,
        "budget_exit_per_base": rate,
        "target_net": sale.amount(target, q, False, True) - paid,
        "stop_net": sale.amount(stop, q, False) - paid,
        "gap_5_net": sale.amount(raw, q, False) - paid,
        "gap_5_tick_net": proceeds(sale, lower, q) - paid,
        "stop_loss": max(0, paid - min(c.amount(stop, q, False) for c in guards)),
        "gap_5_loss": max(0, paid - min(proceeds(c, x, q) for c in guards for x in (raw, lower))),
        "gap_guard_loss": max(0, paid - gap_credit),
        "guard_exit": "time" if at > stop else "stop" if at == stop else "gap",
        "guard_loss": max(0, paid - minimum),
        "guard_price": at,
    }


def risk_matrix(prices, costs, q, tick):
    return {name: risk_amounts(prices, q, tick, entry, sale)
            for name, entry, sale in [("base", costs, costs), *stress_terms(costs)]}


def fee_segment(c, price, qty, buy):
    """Select the band and the active floor before commission and tax caps."""
    if not price:
        return None
    nominal = qty * price * (1 + c.execution_drag if buy else 1 - c.execution_drag)
    if c.brackets:
        for i, (bound, floor, pct) in enumerate(c.brackets):
            if nominal <= bound + 1e-9:
                return i, nominal * pct * .0001 <= floor
        raise Problem("Montant au-delà du dernier palier documenté")
    pct = c.commission_bps if buy or c.sell_bps is None else c.sell_bps
    return nominal * pct * .0001 + qty * c.per_share_quote <= c.minimum_quote


def cash_limit(cash, reserve=0, capital=None):
    """Common spendable amount before journal holds. A zero ceiling is binding."""
    free = max(0.0, cash - reserve)
    return free if capital is None else min(free, capital)


@dataclass(frozen=True)
class Limits:
    cash: float
    reserve: float
    max_investment: float
    risk: float
    daily_remaining: float
    quantity: int
    committed_risk: float = 0  # open paper risk not yet deducted from daily_remaining
    max_fill_quantity: int | None = None  # smaller of assumed full-fill capacities on both sides

    @classmethod
    def from_dict(cls, data):
        keys = set(cls.__annotations__)
        required = {f.name for f in fields(cls) if f.default is MISSING}
        verify_keys(data, keys, required)
        numeric_fields(data, nullable=("max_fill_quantity",))
        capacity = data.get("max_fill_quantity")
        return cls(
            **{k: number(data[k], k, minimum=0, maximum=1e11) for k in required - {"quantity"}},
            quantity=integer(data["quantity"], "quantity", 1, 10**7),
            committed_risk=number(data.get("committed_risk", 0), "committed_risk", minimum=0, maximum=1e11),
            max_fill_quantity=None if capacity is None else integer(capacity, "max_fill_quantity", 0, 10**7),
        )

    def capped(self, capital):
        ceiling = cash_limit(self.cash, self.reserve, capital)
        if ceiling < self.cash - self.reserve:
            return replace(self, cash=ceiling, reserve=0)
        return self

    @property
    def ceiling(self):
        return min(cash_limit(self.cash, self.reserve), self.max_investment)

    @property
    def daily_available(self):
        return max(0.0, self.daily_remaining - self.committed_risk)

    def _fits(self, debit, credit):
        funds, daily = cash_limit(self.cash, self.reserve), self.daily_available
        loss = debit - credit
        return (not raw_excess(max(debit, loss), funds, self.cash if funds else 0)
                and not raw_excess(debit, self.max_investment)
                and not raw_excess(loss, self.risk, debit)
                and not raw_excess(loss, daily, max(debit, self.daily_remaining if daily else 0)))

    @staticmethod
    def _extra_pairs(entry, sales, tick):
        # A favorable conversion or a band above entry can create holes in the
        # set of feasible sizes. Do not binary-search across these holes.
        expiry = tick is not None and len(entry.brackets) > 1
        return [(entry, sale) for sale in sales if expiry or sale.sale_rate < sale.per_base]

    def _joint_cap(self, prices, tick, cap, pairs):
        """Find the largest jointly feasible size, even if smaller sizes can fail.

        At a fixed price within a single band and floor segment, loss is affine plus
        capped charges, hence concave. If that same loss exceeds the same limit at
        both ends, it excludes the whole interval. Otherwise split, largest first.
        """
        e, s, t = prices
        if not pairs or not cap:
            return cap

        def search(lo, hi):
            if hi < lo:
                return 0
            for entry, sale in pairs:
                received, x, _ = worst_sale((sale,), hi, s, tick, t)
                if self._fits(entry.amount(e, hi, True), received):
                    continue
                if lo == hi:
                    return 0
                # Both sizes already fit all entry-only constraints. A breach
                # here can only be of loss versus min(cash, risk, daily).
                if (fee_segment(entry, e, lo, True) == fee_segment(entry, e, hi, True)
                        and fee_segment(sale, x, lo, False) == fee_segment(sale, x, hi, False)
                        and not self._fits(entry.amount(e, lo, True), proceeds(sale, x, lo))):
                    return 0
                mid = (lo + hi) // 2
                return search(mid + 1, hi - 1) or search(lo, mid)
            return hi

        return search(1, cap)

    def capacity(self, prices, costs, tick=None, entry_costs=None):
        """Find the largest size that covers entry, exit and each loss limit."""
        e, s, t = prices
        entry = entry_costs or costs
        sales = budget_sales(entry, costs)
        # At or below the stop with flat/adverse FX the gross loss and
        # fees are nondecreasing in quantity. This gives an upper bound.
        regular = tuple(c for c in sales if c.sale_rate >= c.per_base)
        lo, hi = 0, min(10**7 + 1, math.ceil(self.ceiling * costs.per_base / e) + 1)
        if self.max_fill_quantity is not None:
            hi = min(hi, self.max_fill_quantity + 1)
        if costs.brackets:
            max_price = max(t, e * (1 + entry.execution_drag))
            hi = min(hi, 1 + int((costs.brackets[-1][0] + 1e-9) / max_price))
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if self._fits(entry.amount(e, mid, True), worst_sale(regular, mid, s, tick)[0]):
                lo = mid
            else:
                hi = mid
        return self._joint_cap(prices, tick, lo, self._extra_pairs(entry, sales, tick))

    def budget_check(self, amounts):
        if amounts is None:
            return {"priced": False, "blocks": ["stress_unpriced"], "entry_cost": None, "guard_loss": None,
                    "exit_debit": None, "cash_required": None, "budget_exit_per_base": None}
        constraints = [
            ("cash", "cash_shortfall", amounts["cash_required"], cash_limit(self.cash, self.reserve)),
            ("exposure", "exposure_overshoot", amounts["entry_cost"], self.max_investment),
            ("stop_budget", "stop_overshoot", amounts["stop_loss"], self.risk),
            ("daily_budget", "daily_stop_overshoot", amounts["stop_loss"], self.daily_available),
            ("gap_budget", "gap_overshoot", amounts["gap_guard_loss"], self.risk),
            ("daily_gap_budget", "daily_gap_overshoot", amounts["gap_guard_loss"], self.daily_available),
        ]
        if amounts["guard_exit"] == "time":
            constraints.extend([
                ("time_budget", "guard_overshoot", amounts["guard_loss"], self.risk),
                ("daily_time_budget", "daily_guard_overshoot", amounts["guard_loss"], self.daily_available),
            ])
        debit = amounts["entry_cost"]

        def magnitude(reason, cap):
            if reason == "cash":
                return self.cash if cap else 0
            if reason.startswith("daily_") and cap:
                return max(debit, self.daily_remaining)
            return debit

        overruns = {field: excess(loss, cap, magnitude(reason, cap)) for reason, field, loss, cap in constraints}
        overruns.setdefault("guard_overshoot", overruns["gap_overshoot"])
        overruns.setdefault("daily_guard_overshoot", overruns["daily_gap_overshoot"])
        blocks = [reason for reason, field, _, _ in constraints if overruns[field]]
        return {
            "priced": True,
            **displayed_amounts(amounts),
            **overruns,
            "blocks": blocks,
        }

    def check(self, prices, costs, tick):
        costs.verify_tariff()
        e, s, t = prices
        q = self.quantity
        buy = costs.components(e, q, True)
        win = costs.components(t, q, False, True)
        gain = win["total"] - buy["total"]
        gross = costs.gross_profit(e, t, q)
        raw = risk_amounts(prices, q, tick, costs, costs)
        stop, gap = raw["stop_net"], raw["gap_5_net"]
        base = self.budget_check(raw)
        reasons = base.pop("blocks")
        if self.max_fill_quantity is not None and q > self.max_fill_quantity:
            reasons.insert(sum(k in reasons for k in ("cash", "exposure")), "liquidity")
        if gain <= NET_EPSILON:
            reasons.append("costs_exceed_target")
        combined = list(reasons)
        cap = self.capacity(prices, costs, tick)
        stressed_cap = cap
        pairs = self._extra_pairs(costs, budget_sales(costs, costs), tick)
        scenarios = {}
        for name, entry, sale in stress_terms(costs):
            pairs.extend(self._extra_pairs(entry, budget_sales(entry, sale), tick))
            row = self.budget_check(risk_amounts(prices, q, tick, entry, sale))
            size = self.capacity(prices, sale, tick, entry)
            stressed_cap = min(stressed_cap, size)
            scenarios[name] = {
                "entry_slip_bps": entry.slippage_bps, "exit_slip_bps": sale.slippage_bps,
                "exit_per_base": sale.sale_rate,
                "affordable_with_risk": size, **row,
            }
            if row["blocks"]:
                reason = "stress_budget" if row["priced"] else "stress_unpriced"
                if reason not in combined:
                    combined.append(reason)
        raw_price, tick_price = gap_prices(s, tick)
        market_be = costs.break_even(e, q, tick, False)
        # Compare the time row at the declared conversion, just like the first
        # break-even. Never report a recovery at the separate limit-only price.
        at = raw["guard_price"]
        if (raw["guard_exit"] == "time" and at > market_be
                and costs.profit(e, at, q, "time") < -NET_EPSILON):
            base["break_even_after_time"] = costs.break_even(e, q, tick, False, after=at, before=t)
        return {
            "quantity": q,
            "affordable_at_stop": self.capacity(prices, costs),
            "affordable_with_risk": cap,
            "affordable_under_stress": self._joint_cap(prices, tick, stressed_cap, pairs),
            **base,
            "gross_target": round(gross, 6),
            "target_friction": round(gross - gain, 6),
            "target_fees": {
                k: round(buy[k] + win[k], 6) for k in ("commission", "fx", "slippage", "spread", "tax")
            },
            "break_even_limit": costs.break_even(e, q, tick),
            "break_even_market": market_be,
            "net_reward_risk": round(gain / -stop, 5) if stop < 0 else None,
            "break_even_win_rate": win_rate(gain, -stop),
            "gap_break_even_win_rate": win_rate(gain, -gap),
            "gap_5_price": round(raw_price, 10),
            "gap_5_tick_price": tick_price,
            **{f"gap_{pct}_net": round(costs.profit(e, s * (1 - pct / 100), q, "stop"), 6) for pct in (1, 10)},
            "risk_budget": self.risk,
            "daily_available": round(self.daily_available, 6),
            "target_fx_stress_net": scenarios.get("fx", {}).get("target_net"),
            "target_slip_stress_net": scenarios["entry_slip"].get("target_net"),
            "target_combined_stress_net": scenarios.get("entry_slip_fx", {}).get("target_net"),
            "budget_stress": scenarios,
            "base_blocks": reasons,
            "blocks": combined,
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
