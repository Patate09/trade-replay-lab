"""Auditable commission presets and an independent two-sided cash spot calculator."""

from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal, ROUND_CEILING, localcontext
from functools import lru_cache
from pathlib import Path

from common import Problem, code, number, iso, save, strictly_json
from economics import Costs
from engine import parse_case

BOOK = Path(__file__).resolve().parents[1] / "assets" / "fee-book.json"
CAUTION = (
    "Partial cost estimate. Check the actual account tier, instrument, time, currency, "
    "taxes, market charges and execution terms. No ranking or eligibility check."
)


@lru_cache(maxsize=1)
def catalogue():
    data = strictly_json(BOOK)
    if data["schema"] != "trade-fees/1":
        raise Problem("Version du tarif incompatible")
    iso(data["checked"])
    ids = set()
    for row in data["equity"] + data["spot"]:
        key = code(row["id"])
        if key in ids or row["source"] not in data["sources"]:
            raise Problem("Identifiant en double ou sans source")
        ids.add(key)
    return data


def search(kind, keyword="", quote=None):
    book = catalogue()
    fields = ("equity", "spot") if kind == "all" else (kind,)
    selected = []
    if quote:
        quote = code(quote)
    for asset in fields:
        for x in book[asset]:
            ref = book["sources"][x["source"]]
            match = " ".join(
                [x["id"], x["tier"], x.get("market", ""), ref["scope"], ref["name"], x.get("quote", "")]
            )
            units = [x["quote"]] if asset == "equity" else x["quotes"]
            if keyword.casefold() not in match.casefold() or (quote and units and quote not in units):
                continue
            selected.append({"type": asset, **x, "provider": ref["name"]})
    return {
        "checked": book["checked"],
        "notice": CAUTION,
        "count": len(selected),
        "sources": {k: book["sources"][k] for k in sorted({r["source"] for r in selected})},
        "schedules": selected,
    }


def find(kind, name):
    key = code(name)
    for x in catalogue()[kind]:
        if key == x["id"]:
            return x, catalogue()["sources"][x["source"]]
    raise Problem("Barème absent pour ce type d’actif. Chercher avec fees --search.")


def apply_equity(base, name, fx_bps=None, buy_levy=None, sell_levy=None):
    row, ref = find("equity", name)
    if row["quote"] != base.quote:
        raise Problem("Devise du barème différente de celle du titre")
    if base.base == base.quote:
        if fx_bps not in (0, None):
            raise Problem("Aucun change entre devises identiques")
        fx_bps = 0
    elif fx_bps is None:
        fx_bps = ref.get("fx_bps")
        if fx_bps is None:
            raise Problem("Préciser --fx-bps, ou 0 si le solde de la devise est déjà financé")
    terms = dict(
        base=base.base,
        quote=base.quote,
        per_base=base.per_base,
        tax_bps=base.tax_bps,
        tax_cap_base=base.tax_cap_base,
        fx_bps=fx_bps,
        buy_levy_bps=base.buy_levy_bps if buy_levy is None else buy_levy,
        sell_levy_bps=base.sell_levy_bps if sell_levy is None else sell_levy,
        slippage_bps=base.slippage_bps,
        tariff=row["id"],
        **row["fee"],
    )
    return Costs.from_dict(terms, base.quote)


def comparison(plan, names, fx_bps=None, buy_levy=None, sell_levy=None, out=None):
    p, symbol, day, at, levels = parse_case(plan)
    if out and len(names) != 1:
        raise Problem("Choisir un seul barème pour créer un plan")
    if not levels and not out:
        raise Problem("Fournir les trois prix du plan ou utiliser --write-plan")
    if len(set(map(code, names))) != len(names):
        raise Problem("Barème répété")
    result = []
    for name in names:
        c = apply_equity(p.costs, name, fx_bps, buy_levy, sell_levy)
        row, source = find("equity", name)
        line = dict(
            tariff=c.tariff, provider=source, market=row["market"], tier=row["tier"], assumptions=asdict(c)
        )
        if levels:
            line.update(p.limits.check(levels, c, p.market.tick))
        result.append(line)
    if out:
        if Path(out).exists():
            raise Problem("Choisir un nouveau fichier pour le plan")
        save(Path(out), {**plan, "profile": {**plan["profile"], "costs": result[0]["assumptions"]}})
    return {
        "paper_only": True,
        "checked": catalogue()["checked"],
        "notice": CAUTION,
        "symbol": symbol,
        "base": p.costs.base,
        "quote": p.costs.quote,
        "date": day,
        "at": at,
        "levels": levels,
        "cases": result,
    }


def decimal(x, field, minimum=0, maximum=1e14):
    number(x, field, minimum=minimum, maximum=maximum)
    d = Decimal(str(x))
    if (
        not d.is_finite()
        or not Decimal(str(minimum)) <= d <= Decimal(str(maximum))
        or abs(d.as_tuple().exponent) > 26
    ):
        raise Problem(f"Précision invalide pour {field}")
    return d


def spot(
    name,
    quote,
    qty,
    entry,
    exit_,
    tick,
    buy="taker",
    sell="taker",
    *,
    slip=0,
    extra=0,
    maker=None,
    taker=None,
):
    """Quote-denominated cash flow for buy, then sale of the exact same asset amount."""
    quote = code(quote)
    if not quote.isalnum() or not 2 <= len(quote) <= 12:
        raise Problem("Unité de cotation invalide")
    if buy not in ("maker", "taker") or sell not in ("maker", "taker"):
        raise Problem("Choisir maker ou taker à chaque sens")
    if name.upper() == "CUSTOM":
        if maker is None or taker is None:
            raise Problem("Fournir --maker-bps et --taker-bps pour le barème libre")
        row = {"id": "CUSTOM", "tier": "Custom", "maker": maker, "taker": taker, "quotes": []}
        source = None
    else:
        if maker is not None or taker is not None:
            raise Problem("Utiliser CUSTOM pour remplacer les frais")
        row, source = find("spot", name)
        if row["quotes"] and quote not in row["quotes"]:
            raise Problem("Paire non couverte par ce barème")
    with localcontext() as ctx:
        ctx.prec = 48
        qty = decimal(qty, "quantity", 1e-18)
        e = decimal(entry, "entry", 1e-18)
        t = decimal(exit_, "exit", 1e-18)
        grid = decimal(tick, "tick", 1e-18)
        if e % grid or t % grid:
            raise Problem("Prix hors pas de cotation")
        slip = decimal(slip, "slippage_bps", 0, 1000) / 10000
        extra = decimal(extra, "extra")
        maker_rate = decimal(row["maker"], "maker_bps", -100, 1000) / 10000
        taker_rate = decimal(row["taker"], "taker_bps", 0, 1000) / 10000
        rates = dict(maker=maker_rate, taker=taker_rate)
        debit = qty * e * (1 + slip)
        credit = qty * t * (1 - slip)
        start = debit * (1 + rates[buy])
        end = credit * (1 - rates[sell])
        even = (start + extra) / (qty * (1 - slip) * (1 - rates[sell]))
        be = (even / grid).to_integral_value(rounding=ROUND_CEILING) * grid
        net = end - start - extra
        gross = (t - e) * qty
        values = {
            "entry": e,
            "exit": t,
            "quantity": qty,
            "buy_bps": rates[buy] * 10000,
            "sell_bps": rates[sell] * 10000,
            "buy_fee": debit * rates[buy],
            "sell_fee": credit * rates[sell],
            "other_quote": extra,
            "gross": gross,
            "slippage": (e + t) * qty * slip,
            "friction": gross - net,
            "net": net,
            "break_even": be,
            "entry_cost": start,
        }
    return {
        "paper_only": True,
        "asset": "spot",
        "quote": quote,
        "tier": row["tier"],
        "tariff": row["id"],
        "checked": catalogue()["checked"] if source else None,
        "source": source,
        "buy_role": buy,
        "sell_role": sell,
        **{k: format(v, "f") for k, v in values.items()},
        "notice": "Quote-equivalent fees. Equal base quantity both ways. No leveraged products. "
        "Confirm roles, pair, minimums, rounding and local availability. Maker execution is not guaranteed. "
        "Costs charged in the acquired asset can reduce the quantity available to sell. "
        "No withdrawals, network charges or tax unless included in extra.",
    }


def add_commands(sub):
    a = sub.add_parser("fees", help="Search the dated broker and spot schedules")
    a.add_argument("--asset", choices=["equity", "spot", "all"], default="all")
    a.add_argument("--search", default="")
    a.add_argument("--quote")
    a = sub.add_parser(
        "compare",
        help="Apply equity commissions to the same plan. Preserves its tax and slippage assumptions.",
    )
    a.add_argument("--plan", required=True, type=Path)
    a.add_argument("--tariff", nargs="+", required=True)
    a.add_argument("--fx-bps", type=float, help="Override each FX markup on both sides, in basis points")
    a.add_argument("--buy-levy-bps", type=float)
    a.add_argument("--sell-levy-bps", type=float)
    a.add_argument("--write-plan", type=Path)
    a = sub.add_parser("spot", help="Fractional spot round trip, fees expressed in quote currency")
    for x in ("tariff", "quote", "quantity", "entry", "exit", "tick"):
        a.add_argument("--" + x, required=True)
    for k in ("buy", "sell"):
        a.add_argument("--" + k, choices=["maker", "taker"], default="taker")
    a.add_argument("--maker-bps")
    a.add_argument("--taker-bps")
    a.add_argument("--slippage-bps", default="0")
    a.add_argument("--extra", default="0", help="Other round-trip costs in quote units")


def run_pricing(a):
    if a.cmd == "fees":
        return search(a.asset, a.search, a.quote)
    if a.cmd == "compare":
        return comparison(
            strictly_json(a.plan), a.tariff, a.fx_bps, a.buy_levy_bps, a.sell_levy_bps, a.write_plan
        )
    return spot(
        a.tariff,
        a.quote,
        a.quantity,
        a.entry,
        a.exit,
        a.tick,
        a.buy,
        a.sell,
        maker=a.maker_bps,
        taker=a.taker_bps,
        slip=a.slippage_bps,
        extra=a.extra,
    )
