"""Independent cash-only spot arithmetic. A remaining asset is never treated as cash."""

from decimal import Decimal, localcontext
import re

from common import Problem

UNIT = Decimal("1e-18")
LIMIT = 10**14
DECIMAL = re.compile(r"-?(?:[0-9]+(?:\.[0-9]{0,18})?|\.[0-9]{1,18})(?:[eE][+-]?[0-9]{1,2})?")


def decimal(raw, field, minimum=0, maximum=LIMIT):
    """Same input grid as the portable BigInt engine, including strings in scientific notation."""
    if not isinstance(raw, (str, int, float, Decimal)) or isinstance(raw, bool):
        raise Problem(f"Décimal attendu pour {field}")
    value = str(raw)
    if len(value) > 44 or not DECIMAL.fullmatch(value):
        raise Problem(f"Décimal invalide ou précision de plus de 18 décimales pour {field}")
    x = Decimal(value)
    with localcontext() as ctx:
        ctx.prec = 100
        if not minimum <= x <= maximum or x % UNIT:
            raise Problem(f"Valeur ou précision hors limites pour {field}")
    return x


def fee_number(token):
    """Keep JSON decimal tokens that would change on a float → str round trip."""
    value = decimal(token, "barème ou cas", -LIMIT, LIMIT)
    as_float = float(value)
    return as_float if Decimal(str(as_float)) == value else value


def installed_number(token):
    value = fee_number(token)
    if isinstance(value, Decimal):
        raise Problem("La précision du catalogue installé dépasse celle du lecteur numérique")
    return value


def ceiling(x, y):
    """Return the exact number of ticks without rounding a ratio close to an integer."""
    return x // y + int(x % y != 0)


def cash_flows(qty, entry, exit_, tick, maker, taker, buy, sell, slip, extra,
               buy_fee_asset, sell_fee_asset, quantity_step, min_quantity, min_notional):
    if any(v not in ("base", "quote") for v in (buy_fee_asset, sell_fee_asset)):
        raise Problem("Frais attendus dans l’actif ou la devise de cotation")
    in_base, out_base = buy_fee_asset == "base", sell_fee_asset == "base"
    if (in_base or out_base) and quantity_step is None:
        raise Problem("Pas de quantité obligatoire pour des frais prélevés en actif")
    with localcontext() as ctx:
        ctx.prec = 180
        q = decimal(qty, "quantity", UNIT)
        e = decimal(entry, "entry", UNIT)
        t = decimal(exit_, "exit", UNIT)
        grid = decimal(tick, "tick", UNIT)
        step = decimal(quantity_step, "quantity_step", UNIT) if quantity_step is not None else None
        minimum = decimal(min_quantity, "min_quantity")
        notional = decimal(min_notional, "min_notional")
        if e % grid or t % grid or (step and q % step):
            raise Problem("Prix ou quantité hors pas")
        extra = decimal(extra, "extra")
        s = decimal(slip, "slippage_bps", 0, 1000) / 10000
        rates = {"maker": decimal(maker, "maker_bps", -100, 1000) / 10000,
                 "taker": decimal(taker, "taker_bps", 0, 1000) / 10000}
        m, n = rates[buy], rates[sell]

        debit = q * e * (1+s)
        buy_fee = (q if in_base else debit) * m
        paid = debit if in_base else debit + buy_fee
        available = q - buy_fee if in_base else q
        # A possible maker rebate cannot be used to increase the planned quantity.
        reserve = max(0, n) if out_base else 0
        sold = q if step is None else min(q, available) // (step * (1+reserve)) * step
        credit = sold * t * (1-s)
        sell_fee = (sold if out_base else credit) * n
        received = credit if out_base else credit - sell_fee
        remaining = available - sold - (sell_fee if out_base else 0)
        if sold <= 0 or sold > available or remaining < 0:
            raise Problem("Quantité insuffisante après frais et arrondi")
        if min(q, sold) < minimum or min(debit, credit) < notional:
            raise Problem("Minimum de quantité ou de montant non atteint à l’entrée ou à la sortie")
        per_tick = sold * grid * (1-s)
        first = max(ceiling(paid+extra, per_tick if out_base else per_tick*(1-n)),
                    ceiling(notional, per_tick))
        if first * grid > LIMIT:
            raise Problem("Point mort hors de la plage de prix prise en charge")
        gross = (t-e)*q
        net = received - paid - extra
        values = dict(entry=e, exit=t, tick=grid, quantity=q, min_quantity=minimum, min_notional=notional,
                      available_quantity=available, sell_quantity=sold, remaining_quantity=remaining,
                      remaining_value=remaining*t, buy_bps=m*10000, sell_bps=n*10000, slippage_bps=s*10000,
                      buy_fee=buy_fee, sell_fee=sell_fee, other_quote=extra,
                      buy_fee_quote=buy_fee*t if in_base else buy_fee,
                      sell_fee_quote=sell_fee*t if out_base else sell_fee,
                      gross=gross, slippage=(q*e+sold*t)*s, friction=gross-net, net=net,
                      costs_excluding_residual=gross-net-remaining*t, net_with_marked_residual=net+remaining*t,
                      break_even=first*grid, entry_cost=paid, exit_credit=received)
        if step is not None:
            values["quantity_step"] = step
        return {key: format(value, "f") for key, value in values.items()}
