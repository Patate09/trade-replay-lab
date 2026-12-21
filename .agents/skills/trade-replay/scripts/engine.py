"""Single analysis contract, shared by CLI, bulk engine and file viewers."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from common import RELEASE, Problem, code, clock, digest, integer, iso, minutes, number, verify_keys
from economics import Costs, Limits, validate_levels
from evidence import events
from market import Market, csv_window, yahoo_window
from simulation import fan, historical, make_blocks, opening_signal, orb_levels, simulate, summarize, tails

SCHEMA = "trade-replay/1"
REASONS = {
    "preset": "Barème indicatif, vérifier les frais annexes, le pays et la date avant utilisation",
    "cash": "Liquidités insuffisantes après réserve",
    "exposure": "Plafond engagé dépassé",
    "stop_budget": "Perte au stop supérieure au budget",
    "daily_budget": "Budget de perte journalier dépassé",
    "costs_exceed_target": "Même l’objectif ne couvre pas les coûts",
    "negative_net": "Moyenne nette simulée non positive",
    "fragile": "Les séances entières ne confirment pas la moyenne positive",
    "thin": "Moins de 30 signaux historiques comparables",
    "history_negative": "Moyenne historique nette non positive",
    "manual": "Plan manuel sans règle historique équivalente",
    "uncalibrated": "Trop peu de validations chronologiques",
    "baseline": "Le modèle ne bat pas toutes les références simples",
    "halt": "Suspension signalée, vérification nécessaire",
    "no_feed": "Actualité manquante ou non vérifiée",
    "stale": "Le premier signal de la séance a déjà eu lieu",
    "no_signal": "Aucun franchissement confirmé sur la dernière bougie",
}


@dataclass(frozen=True)
class Profile:
    market: Market
    costs: Costs
    limits: Limits
    until: str
    opening_bars: int
    reward: float
    block: int
    lookback: int

    @classmethod
    def parse(cls, raw):
        keys = set(cls.__annotations__)
        verify_keys(raw, keys, keys)
        m = Market.from_dict(raw["market"])
        if minutes(raw["until"]) not in m.ends:
            raise Problem("Heure de sortie hors séance")
        return cls(
            m,
            Costs.from_dict(raw["costs"], m.quote),
            Limits.from_dict(raw["limits"]),
            raw["until"],
            integer(raw["opening_bars"], "opening_bars", 1, m.ends.index(minutes(raw["until"])) - 1),
            number(raw["reward"], "reward", minimum=0.01, maximum=100),
            integer(raw["block"], "block", 1, 150),
            integer(raw["lookback"], "lookback", 15, 500),
        )


def parse_case(raw):
    keys = ("symbol", "date", "at", "profile")
    verify_keys(raw, (*keys, "levels", "synthetic"), keys)
    p = Profile.parse(raw["profile"])
    s, d, t = code(raw["symbol"]), iso(raw["date"]), raw["at"]
    k = p.market.slot(t, d)
    if p.market.slot(p.until, d) <= k:
        raise Problem("Aucune bougie à rejouer avant la sortie")
    explicit = raw.get("levels")
    if explicit is not None:
        verify_keys(explicit, ("entry", "stop", "target"), ("entry", "stop", "target"))
        explicit = validate_levels(tuple(explicit[k] for k in ("entry", "stop", "target")), p.market.tick)
    if not isinstance(raw.get("synthetic", False), bool):
        raise Problem("Indicateur synthetic invalide")
    return p, s, d, t, explicit


def load_window(raw, path, source):
    p, s, d, t, levels = parse_case(raw)
    if source not in ("chart", "csv"):
        raise Problem("Format de marché inconnu")
    fn = yahoo_window if source == "chart" else csv_window
    return fn(path, s, p.market, d, t, p.lookback), p, levels


def auto_levels(w, p):
    signal = opening_signal(w.current, p.opening_bars)
    if not signal:
        raise Problem(REASONS["no_signal"])
    if signal[0] != len(w.current) - 1:
        raise Problem(REASONS["stale"])
    return orb_levels(signal, w.current[-1].c, w.market.tick, p.reward)


def check_params(paths, seed, validation):
    return (
        integer(paths, "paths", 100, 200_000),
        integer(seed, "seed", 0, 2**32 - 1),
        integer(validation, "validation", 0, 5000),
    )


def outcome(
    w,
    p,
    explicit=None,
    *,
    paths=10000,
    seed=19,
    validation=1000,
    event_path=None,
    detailed=True,
    synthetic=False,
    origin="local",
):
    paths, seed, validation = check_params(paths, seed, validation)
    m = w.market
    k, last = len(w.current) - 1, m.slot(p.until, w.date)
    if last <= k or m != p.market or m.ends[k] != m.starts[k + 1]:
        raise Problem("Fenêtre incohérente ou pause de séance juste après l’entrée")
    manual = explicit is not None
    levels = validate_levels(explicit, m.tick) if manual else auto_levels(w, p)
    e, stop, target = levels
    if manual and abs(w.current[-1].c - e) > m.tick * 0.500001:
        raise Problem("Pour ce rejeu, l’entrée doit correspondre à la dernière clôture disponible")
    costs, q = p.costs, p.limits.quantity
    plan = p.limits.check(levels, costs, m.tick)
    opts = make_blocks(w.prior, k, last, p.block)
    sims = summarize(simulate(opts, levels, paths, seed), levels, costs, q)
    full = summarize(tails(w.prior, levels, k, last), levels, costs, q)
    hist = (
        None
        if manual
        else historical(w.prior, m, last, p.opening_bars, p.reward, costs, q, seed, p.block, validation)
    )
    facts = events(event_path, w.symbol, w.date, w.asof)
    blocks, cautions = list(plan["blocks"]), []
    if costs.tariff != "CUSTOM":
        cautions.append("preset")
    if facts.get("halt_on_date"):
        blocks.append("halt")
    if not any(item["published"][:10] == w.date for item in facts["items"]):
        cautions.append("no_feed")
    if sims["mean_net"] <= 0:
        blocks.append("negative_net")
    if full["mean_net"] <= 0:
        cautions.append("fragile")
    if manual:
        cautions.append("manual")
    else:
        test = hist["validation"]
        if hist["n"] < 30:
            cautions.append("thin")
        if hist["n"] and hist["mean_net"] <= 0:
            cautions.append("history_negative")
        if test["n"] < 30:
            cautions.append("uncalibrated")
        elif test["brier_predicted"] >= min(
            test["brier_baseline"], test["brier_cost_rule"], test["brier_intact"]
        ):
            cautions.append("baseline")
    state = "BLOCK" if blocks else ("REVIEW" if cautions else "PAPER")
    out = {
        "schema": SCHEMA,
        "version": RELEASE,
        "paper_only": True,
        "synthetic": bool(synthetic),
        "symbol": w.symbol,
        "date": w.date,
        "at": w.asof,
        "until": p.until,
        "timezone": m.timezone,
        "method": "manual" if manual else "orb",
        "levels": {"entry": e, "stop": stop, "target": target},
        "model": {
            "seed": seed,
            "block": p.block,
            "opening_bars": p.opening_bars,
            "reward": p.reward if not manual else None,
            "tick": m.tick,
            "paths": paths,
            "validation_paths": validation if not manual else 0,
        },
        "data": {
            "source": origin,
            "from": w.prior[0][0],
            "through": w.prior[-1][0],
            "sessions": len(w.prior),
            "skipped": len(w.skipped),
        },
        "costs": asdict(costs),
        "sizing": plan,
        "sim": sims,
        "intact": full,
        "history": hist,
        "evidence": facts,
        "state": state,
        "blocks": blocks,
        "cautions": cautions,
        "messages": [REASONS[x] for x in blocks + cautions],
    }
    if detailed:
        out["curve"] = {
            "clock": [clock(t) for t in m.ends[: last + 1]],
            "closes": [round(x.c, 8) for x in w.current],
            "bands": fan(w.prior, k, last, p.block, e, seed),
        }
        out["window_hash"] = digest([w.market.json(), w.symbol, w.date, w.prior, w.current])
        out["id"] = digest(out)
    return out


def verify_report(doc):
    if (
        not isinstance(doc, dict)
        or doc.get("schema") != SCHEMA
        or doc.get("paper_only") is not True
        or doc.get("state") not in {"BLOCK", "REVIEW", "PAPER"}
        or doc.get("id") != digest({k: v for k, v in doc.items() if k != "id"})
    ):
        raise Problem("Rapport invalide ou modifié. Refaire le calcul.")
    return doc
