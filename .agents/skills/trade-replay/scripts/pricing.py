"""Auditable commission presets and an independent two-sided cash spot calculator."""

from __future__ import annotations

from dataclasses import asdict
from datetime import date
from functools import lru_cache
from pathlib import Path

from basis import review_dates, terms, validate_dates
from common import Problem, code, iso, new_file, save, strictly_json
from spot_cash import cash_flows, installed_number

BOOK = Path(__file__).resolve().parents[1] / "assets" / "fee-book.json"
CAUTION = (
    "Partial cost estimate. Check the actual account tier, instrument, time, currency, "
    "taxes, market charges and execution terms. No ranking or eligibility check."
)


@lru_cache(maxsize=1)
def catalogue():
    data = strictly_json(BOOK, parse_float=installed_number)
    if data["schema"] != "trade-fees/2":
        raise Problem("Version du tarif incompatible")
    iso(data["checked"])
    for ref in data["sources"].values():
        validate_dates(ref)
        if not {"consulted_on", "effective_from", "effective_until", "version", "next_review",
                "scope", "url", "excluded", "snapshot_version"} <= set(ref):
            raise Problem("Métadonnées tarifaires incomplètes")
        if (not ref["url"].startswith("https://") or not ref["scope"] or not ref["consulted_on"]
                or not ref["next_review"] or ref["consulted_on"] > data["checked"]):
            raise Problem("Référence tarifaire incohérente")
    ids = set()
    for row in data["equity"] + data["spot"]:
        key = code(row["id"])
        if key in ids or row["source"] not in data["sources"]:
            raise Problem("Identifiant en double ou sans source")
        ids.add(key)
    return data


def schedule_for(family, day, *, today=None):
    """Default policy for one source family, including families shared by two asset classes."""
    book = catalogue()
    source = book["sources"][family]
    today = iso(today) if today is not None else date.today().isoformat()
    dates = review_dates(source, day or today, has_spot=any(x["source"] == family for x in book["spot"]))
    return {**terms(source, day, today=today, deadlines=dates), "family": family,
            "note": source["note"], "snapshot_version": source["snapshot_version"],
            "consultation_basis": source["consultation_basis"]}


def search(kind, keyword="", quote=None):
    book = catalogue()
    fields = ("equity", "spot") if kind == "all" else (kind,)
    selected = []
    if quote:
        quote = quote_asset(quote)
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
        "sources": {k: {**book["sources"][k], **schedule_for(k, None)}
                    for k in sorted({r["source"] for r in selected})},
        "schedules": selected,
    }


def find(kind, name):
    key = code(name)
    for x in catalogue()[kind]:
        if key == x["id"]:
            return x, catalogue()["sources"][x["source"]]
    raise Problem("Barème absent pour ce type d’actif. Chercher avec fees --search.")


def apply_equity(base, name, fx_bps=None, buy_levy=None, sell_levy=None):
    from economics import Costs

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
        exit_per_base=base.exit_per_base,
        spread_bps=base.spread_bps,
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
    from engine import parse_case

    p, symbol, day, at, levels = parse_case(plan, arithmetic=not out)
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
            line.update(p.assess(levels, day, at, tariff_costs=c))
        result.append(line)
    if out:
        new_file(out)
        profile = {**plan["profile"], "costs": result[0]["assumptions"]}
        profile.pop("fees_checked_for", None)
        profile.pop("basis", None)
        save(Path(out), {**plan, "profile": profile})
    provenance = p.origins(plan.get("synthetic"))
    return {
        "paper_only": True,
        "checked": catalogue()["checked"],
        "notice": CAUTION,
        "symbol": symbol,
        "base": p.costs.base,
        "quote": p.costs.quote,
        "date": day,
        "at": at,
        "until": p.until,
        "synthetic": "synthetic" in provenance.values(),
        "provenance": provenance,
        "levels": levels,
        "cases": result,
    }


def quote_asset(quote):
    if quote in ("GBp", "ZAc", "ILa") or code(quote) in ("GBX", "ZAC", "ILA"):
        raise Problem("Confirmer l’unité de prix avant d’utiliser une sous-unité")
    return code(quote)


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
    day=None,
    base_asset=None,
    buy_fee_asset="quote",
    sell_fee_asset="quote",
    quantity_step=None,
    min_quantity=0,
    min_notional=0,
):
    """Conditional cash flow for a fully funded spot purchase and a feasible sale."""
    if not isinstance(quote, str) or not isinstance(name, str):
        raise Problem("Devise et barème explicites attendus")
    quote = quote_asset(quote)
    if not quote.isalnum() or not 2 <= len(quote) <= 12:
        raise Problem("Unité de cotation invalide")
    if base_asset is not None:
        if not isinstance(base_asset, str):
            raise Problem("Actif de base invalide")
        base_asset = code(base_asset)
        if not base_asset.isalnum() or not 1 <= len(base_asset) <= 16 or base_asset == quote:
            raise Problem("Actif de base invalide ou identique à la devise de cotation")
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
    values = cash_flows(qty, entry, exit_, tick, row["maker"], row["taker"], buy, sell,
                        slip, extra, buy_fee_asset, sell_fee_asset, quantity_step, min_quantity, min_notional)
    return {
        "paper_only": True,
        "asset": "spot",
        "state": "REVIEW",
        "date": iso(day) if day is not None else None,
        "schedule": schedule_for(row["source"], day) if source else terms({}, day),
        "basis_status": "conditional",
        "quote": quote,
        "tier": row["tier"],
        "tariff": row["id"],
        "checked": catalogue()["checked"] if source else None,
        "source": source,
        "buy_role": buy,
        "sell_role": sell,
        "base_asset": base_asset,
        "buy_fee_asset": buy_fee_asset,
        "sell_fee_asset": sell_fee_asset,
        "buy_fee_currency": quote if buy_fee_asset == "quote" else base_asset or "BASE",
        "sell_fee_currency": quote if sell_fee_asset == "quote" else base_asset or "BASE",
        "quantity_step": None,
        **values,
        "formulas": {
            "net": "exit_credit − entry_cost − other_quote",
            "gross": "(exit − entry) × quantity",
            "friction": "buy_fee_quote + sell_fee_quote + slippage + other_quote + remaining_value",
            "remaining_value": "remaining_quantity × exit, valeur indicative exclue du cash",
            "costs_excluding_residual": "buy_fee_quote + sell_fee_quote + slippage + other_quote",
            "net_with_marked_residual": "net + remaining_value, valorisation indicative avant frais de revente",
            "break_even": "Premier tick avec net ≥ 0 et montant de sortie avant commission ≥ min_notional",
        },
        "notice": "Comptant sur papier. Le solde en actif est conservé sans encaissement. "
        "Les équivalents de frais en actif utilisent le prix de sortie avant glissement. "
        "Pas absent ou minimum nul par défaut signifie contrainte non modélisée. "
        "Vérifier paire, palier, rôle, arrondi des frais et minimums. Aucune exécution garantie. "
        "Fiscalité, retraits et réseau exclus sauf montant explicite dans extra.",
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
    a = sub.add_parser("spot-demo", help="Exemple fictif avec solde en actif, stop, gap et épargne")
    a.add_argument("--out", type=Path)
    a = sub.add_parser("spot", help="Comptant fractionné, frais en actif ou devise de cotation")
    a.add_argument("--base-asset")
    a.add_argument("--quantity-step")
    a.add_argument("--min-quantity", default="0")
    a.add_argument("--min-notional", default="0")
    a.add_argument("--date", help="Paper scenario date (YYYY-MM-DD)")
    for x in ("tariff", "quote", "quantity", "entry", "exit", "tick"):
        a.add_argument("--" + x, required=True)
    for k in ("buy", "sell"):
        a.add_argument("--" + k, choices=["maker", "taker"], default="taker")
        a.add_argument("--"+k+"-fee-asset", choices=["quote", "base"], default="quote")
    a.add_argument("--maker-bps")
    a.add_argument("--taker-bps")
    a.add_argument("--slippage-bps", default="0")
    a.add_argument("--extra", default="0", help="Other round-trip costs in quote units")


def run_pricing(a):
    if a.cmd == "spot-demo":
        from spot_demo import demonstration
        return demonstration(a.out)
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
        day=a.date,
        base_asset=a.base_asset,
        buy_fee_asset=a.buy_fee_asset,
        sell_fee_asset=a.sell_fee_asset,
        quantity_step=a.quantity_step,
        min_quantity=a.min_quantity,
        min_notional=a.min_notional,
    )
