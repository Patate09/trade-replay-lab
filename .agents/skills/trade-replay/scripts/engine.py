"""Single analysis contract, shared by CLI, bulk engine and file viewers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from datetime import date, timedelta
from math import isfinite

from basis import REVIEW_FIELDS, assess_basis, declarations, public_source
from common import RELEASE, Problem, code, clock, digest, integer, iso, minutes, number, verify_keys
from economics import Costs, Limits, validate_levels
from evidence import events
from funding import funding, verify_funding
from history_check import check_history, method_evidence, replay_origins
from market import SESSION_MESSAGES, Market, csv_window, yahoo_window
from pricing import find, schedule_for
from sessions import window_coverage
from simulation import (execution_sample, fan, historical, make_blocks, opening_signal, orb_levels,
                        sign_tolerance, simulate, summarize, tails)

SCHEMA = "trade-replay/12"
REASONS = {
    **SESSION_MESSAGES,
    "capital": "Le débit dépasse le capital fictif confirmé",
    "basket_cash": "Les pertes et les réservations dépassent les liquidités communes",
    "basket_daily_budget": "Le cumul des risques dépasse le solde de perte de la journée",
    "revision_required": "Refus déjà enregistré pour cette occasion et cette règle. Révision explicite requise avec --replaces",
    "already_decided": "Décision déjà enregistrée pour cette version du dossier",
    "approval_expired": "Signal périmé ou daté dans le futur. Refaire le calcul.",
    "approval_undated": "Revue des frais ou de la taxe échue. Actualiser les sources avant toute décision.",
    "already_open": "Une réservation existe déjà pour ce symbole",
    "coverage_gap": "Séances manquantes ou incompatibles avec la période, historique à contrôler",
    "calendar_unknown": "Calendrier local non confirmé pour toute la période",
    "adjustments_unknown": "Ajustement des cours pour les divisions de titres non confirmé",
    "terms_unconfirmed": "Frais à confirmer pour la date, la version et le périmètre du scénario",
    "tax_unconfirmed": "Juridiction, taxe ou période non confirmée. Fiscalité personnelle exclue",
    "fx_unconfirmed": "Taux d’entrée ou de sortie non documenté pour cette date",
    "limits_undated": "Budgets non datés pour cette séance",
    "execution_undated": "Hypothèses d’exécution non datées pour cette séance",
    "unit_unknown": "Unité des prix non confirmée, devise principale supposée",
    "preset": "Barème indicatif, vérifier les frais annexes, le pays et la date avant utilisation",
    "schedule_date": "La date du catalogue diffère de la séance, vérifier le barème applicable",
    "cash": "Liquidités insuffisantes après réserve",
    "exit_debit": "Les frais peuvent dépasser le produit de la vente. Débit de sortie réservé par prudence. "
                  "Vérifier si le barème permet cette liquidation et facture le solde.",
    "exposure": "Plafond engagé dépassé",
    "stress_budget": "Le change ou le glissement dégradé fait dépasser au moins un budget",
    "stress_unpriced": "Un choc dépasse le barème connu, budget impossible à vérifier",
    "stop_budget": "Perte au stop supérieure au budget",
    "daily_budget": "Budget de perte journalier dépassé",
    "gap_budget": "Le risque entre le stop et le gap de 5 %, paliers inclus, dépasse le budget de la position",
    "daily_gap_budget": "Le risque entre le stop et le gap de 5 %, paliers inclus, dépasse le budget journalier",
    "time_budget": "Le palier de courtage à l’échéance dépasse le budget de perte de la position",
    "daily_time_budget": "La perte possible à l’échéance dépasse le budget journalier",
    "liquidity": "La quantité dépasse la capacité d’exécution intégrale indiquée",
    "fill_unknown": "Capacité inconnue, seuls les scénarios théoriques de remplissage sont chiffrés",
    "entry_volume": "Volume d’entrée nul ou inférieur à la quantité simulée",
    "volume_unknown": "Volume d’entrée absent, exécution non vérifiable",
    "volume_uncertain": "Exécutions non étayées sur certaines séances, résultats de prix conditionnels",
    "fees_unconfirmed": "Frais et taxes non confirmés pour cette date",
    "fx_scenario": "Le cours de change de sortie est une hypothèse distincte de celui de l’entrée",
    "fragile_costs": "Un seul choc de 25 points de base efface le gain à l’objectif",
    "combined_costs": "Le change et le glissement dégradés ensemble effacent le gain à l’objectif",
    "no_fill_fragile": "Sans exécution à l’objectif, les séances entières perdent leur moyenne positive",
    "no_fill_unknown": "Coût sans exécution à l’objectif hors du barème connu",
    "unpriced_stress": "Le prix d’entrée dégradé dépasse le barème connu",
    "holdout_negative": "Moyenne nette non positive sur les observations de validation",
    "synthetic": "Cours ou hypothèses fictifs, aucune acceptation papier",
    "origin_unknown": "Origine à vérifier avant toute acceptation papier",
    "savings_missing": "Taux d’épargne daté manquant, seule la conservation des liquidités est chiffrée",
    "savings_partial": "Comparaison brute seulement, frais, fiscalité, devise ou validité non confirmés",
    "savings_currency": "Devise de l’épargne différente ou non attestée, taux écarté",
    "savings_expired": "Taux d’épargne expiré avant la séance",
    "savings_future": "Taux d’épargne postérieur au scénario, comparaison écartée",
    "savings_example": "Taux d’épargne fictif pour illustrer le calcul",
    "costs_exceed_target": "Même l’objectif ne couvre pas les coûts",
    "negative_net": "Moyenne nette simulée non positive",
    "fragile": "Moyenne nette non positive sur les séances entières",
    "thin": "Moins de 30 signaux historiques comparables",
    "history_negative": "Moyenne historique nette non positive",
    "manual": "Plan manuel sans règle historique équivalente",
    "uncalibrated": "Trop peu de validations chronologiques",
    "one_class": "Une seule classe observée. Le score ne démontre aucun pouvoir de discrimination.",
    "weak_validation": "Comparaison chronologique trop incertaine ou dates insuffisamment séparées",
    "baseline": "Le modèle ne bat pas toutes les références simples",
    "halt": "Suspension signalée, vérification nécessaire",
    "no_feed": "Actualité manquante ou non vérifiée",
    "collection_unknown": "Heure de collecte manquante, publications non vérifiables écartées",
    "agenda_review": "Calendrier d’annonces à vérifier avant toute décision papier",
    "stale": "Le premier signal a déjà eu lieu. Signal périmé, rejeu historique seulement",
    "no_signal": "Aucun franchissement confirmé sur la dernière bougie",
}


@dataclass(frozen=True)
class Savings:
    annual_pct: float | None
    as_of: str | None
    source: str | None
    accrual: str | None
    currency: str | None = None
    tax_pct: float | None = None
    fees_base: float | None = None
    valid_until: str | None = None
    jurisdiction: str | None = None

    @classmethod
    def parse(cls, raw):
        verify_keys(raw, cls.__annotations__)
        if raw.get("accrual") not in (None, "next_day", "linear_minutes"):
            raise Problem("Convention d’intérêts inconnue")
        unit, jurisdiction = raw.get("currency"), raw.get("jurisdiction")
        for value, n in ((unit, 3), (jurisdiction, 2)):
            if value is not None and (not isinstance(value, str) or len(value) != n
                                      or not value.isascii() or not value.isalpha() or not value.isupper()):
                raise Problem("Devise ou juridiction d’épargne invalide")
        start = iso(raw["as_of"]) if raw.get("as_of") is not None else None
        end = iso(raw["valid_until"]) if raw.get("valid_until") is not None else None
        if end and start and end < start:
            raise Problem("Période de validité du taux inversée")
        return cls(
            None if raw.get("annual_pct") is None else number(raw["annual_pct"], "annual_pct", minimum=0, maximum=100),
            start, public_source(raw.get("source")), raw.get("accrual"), unit,
            None if raw.get("tax_pct") is None else number(raw["tax_pct"], "tax_pct", minimum=0, maximum=100),
            None if raw.get("fees_base") is None else number(raw["fees_base"], "fees_base", minimum=0),
            end, jurisdiction,
        )

    def interest(self, capital, duration):
        # All supported plans enter and exit on the same local calendar day.
        if self.accrual == "next_day":
            return 0.0
        return capital * (self.annual_pct / 100) * duration / (365 * 1440)


def passive_reference(rate, capital, currency, day, at, until, target_net):
    duration = minutes(until) - minutes(at)
    if duration <= 0:
        raise Problem("Durée de comparaison non positive")
    ref = {
        "from": day + "T" + at, "through": day + "T" + until,
        "capital": round(capital, 6), "currency": currency, "minutes": duration, "cash_net": 0,
        "savings": None, "unavailable": None,
    }
    if rate is None or not rate.source or not rate.as_of or rate.annual_pct is None or not rate.accrual:
        ref["unavailable"] = "savings_missing"
    elif rate.as_of > day:
        ref["unavailable"] = "savings_future"
    elif rate.valid_until and rate.valid_until < day:
        ref["unavailable"] = "savings_expired"
    elif rate.currency != currency and (rate.currency or rate.source != "SYNTHETIC"):
        ref["unavailable"] = "savings_currency"
    if ref["unavailable"]:
        return ref, [ref["unavailable"]]
    cautions = ["savings_example"] if rate.source == "SYNTHETIC" else []
    start = ref["from"]
    if rate.accrual == "next_day":
        try:
            start = (date.fromisoformat(day) + timedelta(days=1)).isoformat() + "T00:00"
        except OverflowError as err:
            raise Problem("Date de valeur hors limites") from err
    interest = rate.interest(capital, duration)
    if (rate.tax_pct is None or rate.fees_base is None or rate.currency is None or
            (rate.source != "SYNTHETIC" and (not rate.jurisdiction or (not rate.valid_until and rate.as_of < day)))):
        cautions.append("savings_partial")
        tax = net = None
    else:
        tax = interest * rate.tax_pct / 100
        net = interest - tax - rate.fees_base
    ref["savings"] = {
        **asdict(rate), "value_from": start, "value_through": ref["through"],
        "accrual_minutes": duration if rate.accrual == "linear_minutes" else 0,
        "interest": round(interest, 8), "tax_base": None if tax is None else round(tax, 8),
        "net_interest": None if net is None else round(net, 8),
        "target_minus_interest": round(target_net - interest, 6),
        "target_minus_net": None if net is None else round(target_net - net, 6),
    }
    return ref, cautions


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
    fees_checked_for: str | None = None
    savings: Savings | None = None
    synthetic: bool = False  # Whether the budget, costs or other profile inputs are illustrative.
    basis: dict | None = None
    capital_base: float | None = None

    @classmethod
    def parse(cls, raw, *, arithmetic=False):
        keys = set(cls.__annotations__)
        verify_keys(raw, keys, keys - {"fees_checked_for", "savings", "synthetic", "basis", "capital_base"})
        capital = raw.get("capital_base")
        if capital is not None:
            if type(capital) not in (int, float):
                raise Problem("Capital fictif attendu en devise du compte")
            capital = number(capital, "capital_base", minimum=0, maximum=1e11)
        if type(raw.get("synthetic", False)) is not bool:
            raise Problem("Indicateur synthetic du profil invalide")
        m = Market.from_dict(raw["market"])
        exit_time = m.on_grid(raw["until"])
        if exit_time not in m.ends and not arithmetic:
            raise Problem("Heure de sortie hors séance")
        horizon = m.ends.index(exit_time) if exit_time in m.ends else len(m.ends) - 1
        return cls(
            m,
            Costs.from_dict(raw["costs"], m.quote),
            Limits.from_dict(raw["limits"]),
            raw["until"],
            integer(raw["opening_bars"], "opening_bars", 1, horizon - 1),
            number(raw["reward"], "reward", minimum=0.01, maximum=100),
            integer(raw["block"], "block", 1, 150),
            integer(raw["lookback"], "lookback", 15, 500),
            iso(raw["fees_checked_for"]) if "fees_checked_for" in raw else None,
            Savings.parse(raw["savings"]) if "savings" in raw else None,
            raw.get("synthetic", False),
            declarations(raw.get("basis", {})),
            capital,
        )

    def origins(self, synthetic=None, *, prices=None, example=False):
        """A missing declaration never certifies a real history. Keep prices and assumptions separate."""
        if synthetic is not None and type(synthetic) is not bool:
            raise Problem("Indicateur synthetic invalide")
        if synthetic is not None:
            declared = "synthetic" if synthetic else "historical"
            if prices not in (None, "unknown", declared):
                raise Problem("Le fichier et la déclaration d’origine des cours se contredisent")
            prices = declared
        elif prices is None:
            prices = "unknown"
        if prices not in ("unknown", "synthetic", "historical"):
            raise Problem("Origine des cours invalide")
        illustrative = (self.synthetic or example or (self.savings and self.savings.source == "SYNTHETIC")
                        or (self.market.calendar and self.market.calendar.source == "SYNTHETIC")
                        or any(v.get("source") == "SYNTHETIC" for v in (self.basis or {}).values()))
        return {"prices": prices, "assumptions": "synthetic" if illustrative else "declared"}

    def assess(self, levels, day, at, *, quantity=None, tariff_costs=None):
        """One cost, budget and reference calculation for every equity entry point."""
        costs = self.costs if tariff_costs is None else tariff_costs
        limits = self.limits if quantity is None else replace(self.limits, quantity=quantity)
        plan = limits.capped(self.capital_base).check(levels, costs, self.market.tick)
        cautions = []
        session = self.market.session(day, at, self.until)
        if session["reason"]:
            for name in ("blocks", "base_blocks"):
                plan[name] = [session["reason"], *plan[name]]
        elif session["status"] == "unverified":
            cautions.append("calendar_unknown")
        schedule = None
        if costs.tariff != "CUSTOM":
            row, _ = find("equity", costs.tariff)
            if row["quote"] != costs.quote:
                raise Problem("Devise du barème différente de celle du titre")
            schedule = schedule_for(row["source"], day)
            cautions.append("preset")
            if schedule["checked"] != day:
                cautions.append("schedule_date")
        checked_for = self.fees_checked_for if tariff_costs is None and schedule is None else None
        declared = dict(self.basis or {})
        if tariff_costs is not None:
            declared.pop("tax", None)
            declared.pop("execution", None)
        if quantity not in (None, self.limits.quantity):
            declared.pop("execution", None)
        basis, issues = assess_basis(declared, day, self.market, costs, schedule, checked_for)
        cautions.extend(issues)
        if checked_for != day:
            cautions.append("fees_unconfirmed")
        if limits.max_fill_quantity is None:
            cautions.append("fill_unknown")
        if costs.sale_rate != costs.per_base:
            cautions.append("fx_scenario")
        if any(x["exit_debit"] for x in (plan, *plan["budget_stress"].values())):
            cautions.append("exit_debit")
        if plan["target_slip_stress_net"] is None:
            cautions.append("unpriced_stress")
        if plan["target_net"] > 0 and any(
            v is not None and v <= 0 for v in (plan["target_slip_stress_net"], plan["target_fx_stress_net"])
        ):
            cautions.append("fragile_costs")
        elif plan["target_net"] > 0 and plan["target_combined_stress_net"] is not None:
            if plan["target_combined_stress_net"] <= 0:
                cautions.append("combined_costs")
        debit = costs.amount(levels[0], limits.quantity, True)
        passive, warnings = passive_reference(
            self.savings, debit, costs.base, day, at, self.until,
            costs.amount(levels[2], limits.quantity, False, True) - debit,
        )
        cautions.extend(warnings)
        return {
            "state": "BLOCK" if plan["blocks"] else "REVIEW",
            "basis": basis, "cautions": cautions, "session": session,
            **plan, "fees_checked_for": checked_for, "schedule": schedule,
            "passive": passive,
        }


def parse_case(raw, *, arithmetic=False):
    keys = ("symbol", "date", "at", "profile")
    verify_keys(raw, (*keys, "levels", "synthetic"), keys)
    p = Profile.parse(raw["profile"], arithmetic=arithmetic)
    s, d, t = code(raw["symbol"]), iso(raw["date"]), raw["at"]
    reason = p.market.issue(d, t, p.until)
    if reason and not arithmetic:
        raise Problem(SESSION_MESSAGES[reason])
    if minutes(p.until) <= minutes(t):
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
    kwargs = {"until": p.until} if source == "chart" else {"declared": raw.get("synthetic")}
    return fn(path, s, p.market, d, t, p.lookback, **kwargs), p, levels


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


def replay_gate(plan, execution, provenance, stale, facts, coverage, sims, full, no_fill, manual, hist):
    """Recheck the same reasons on load, independently of any prose in a saved file."""
    blocks, cautions = list(plan["blocks"]), list(plan["cautions"])
    if execution["entry_volume_state"] == "missing":
        cautions.append("volume_unknown")
    elif execution["entry_volume_state"] != "sufficient":
        blocks.append("entry_volume")
    if execution["unconfirmed"] or execution["missed_target"]:
        cautions.append("volume_uncertain")
    synthetic = "synthetic" in provenance.values()
    if synthetic:
        cautions.append("synthetic")
    if "unknown" in provenance.values():
        cautions.append("origin_unknown")
    if stale:
        cautions.append("stale")
    agenda = facts.get("calendar", {})
    if facts.get("halt_on_date") or agenda.get("halt_on_date"):
        blocks.append("halt")
    if agenda.get("needs_review"):
        cautions.append("agenda_review")
    if coverage["missing_sessions"] or coverage["unexpected_sessions"]:
        cautions.append("coverage_gap")
    if coverage["calendar_status"] != "documented" and "calendar_unknown" not in cautions:
        cautions.append("calendar_unknown")
    if coverage["adjustment"] != "split_adjusted":
        cautions.append("adjustments_unknown")
    if facts["status"] != "available":
        cautions.append("no_feed")
    if facts.get("collection_unknown"):
        cautions.append("collection_unknown")
    if sims["mean_net"] <= 0:
        blocks.append("negative_net")
    if full["mean_net"] <= 0:
        cautions.append("fragile")
    if no_fill is None:
        cautions.append("no_fill_unknown")
    elif full["mean_net"] > 0 and no_fill["mean_net"] <= 0:
        cautions.append("no_fill_fragile")
    if manual:
        cautions.append("manual")
    else:
        test = hist["validation"]
        if test["n"] and test["mean_net"] <= 0:
            cautions.append("holdout_negative")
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
        problems = set(test["assessment"]["issues"])
        if "one_class" in problems:
            cautions.append("one_class")
        if problems - {"one_class", "no_observations", "too_few_dates"}:
            cautions.append("weak_validation")
    state = "BLOCK" if blocks else ("REVIEW" if cautions else "PAPER")
    return state, blocks, cautions


def outcome(
    w,
    p,
    explicit=None,
    *,
    paths=10000,
    seed=19,
    validation=1000,
    event_path=None,
    event_calendar=None,
    detailed=True,
    synthetic=None,
    origin="local",
    example_fees=False,
    history_profiles=None,
):
    paths, seed, validation = check_params(paths, seed, validation)
    m = w.market
    k, last = len(w.current) - 1, m.slot(p.until, w.date)
    if last <= k or m != p.market or m.ends[k] != m.starts[k + 1]:
        raise Problem("Fenêtre incohérente ou pause de séance juste après l’entrée")
    manual = explicit is not None
    if manual and history_profiles is not None:
        raise Problem("Aucun historique de règle pour les niveaux manuels")
    levels = validate_levels(explicit, m.tick) if manual else auto_levels(w, p)
    e, stop, target = levels
    if manual and abs(w.current[-1].c - e) > m.tick * 0.500001:
        raise Problem("Pour ce rejeu, l’entrée doit correspondre à la dernière clôture disponible")
    costs, q = p.costs, p.limits.quantity
    plan = p.assess(levels, w.date, w.asof)
    opts = make_blocks(w.prior, k, last, p.block)
    sims = summarize(simulate(opts, levels, paths, seed, m.tick), levels, costs, q)
    full = summarize(tails(w.prior, levels, k, last, m.tick), levels, costs, q)
    # Keep identical sessions and stops. A high touching a sell limit need not result in a fill.
    missed = tails(w.prior, (e, stop, float("inf")), k, last, m.tick)
    if costs.brackets and any(
        price * q * (1 - costs.execution_drag) > costs.brackets[-1][0] + 1e-9 for _, price in missed
    ):
        no_fill = None
    else:
        no_fill = summarize(missed, levels, costs, q)
    provenance = p.origins(synthetic, prices=w.price_origin, example=example_fees)
    hist = (
        None
        if manual
        else historical(w.prior, m, last, p.opening_bars, p.reward, costs, q, seed, p.block, validation,
                        profile=p, history_profiles=history_profiles, price_origin=provenance["prices"])
    )
    from agenda import snapshot
    facts = {**events(event_path, w.symbol, w.date, w.asof, m.timezone, diagnostics=False),
             "calendar": snapshot(event_calendar, w.symbol, w.date, w.asof, m.timezone, p.until)}
    provenance = replay_origins(provenance, facts, hist)
    coverage = window_coverage(w)
    execution = execution_sample(w, levels, last, costs, q, p.limits.max_fill_quantity)
    synthetic = "synthetic" in provenance.values()
    state, blocks, cautions = replay_gate(plan, execution, provenance, w.stale, facts, coverage,
                                         sims, full, no_fill, manual, hist)
    out = {
        "schema": SCHEMA,
        "version": RELEASE,
        "paper_only": True,
        "synthetic": bool(synthetic),
        "provenance": provenance,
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
            "last_closed": w.last_closed or w.asof,
            "timing": w.timing,
            "from": w.prior[0][0],
            "through": w.prior[-1][0],
            "sessions": len(w.prior),
            "skipped": len(w.skipped),
            "coverage": coverage,
        },
        "costs": asdict(costs),
        "sizing": plan,
        "execution": execution,
        "price_model_only": True,
        "sim": sims,
        "intact": full,
        "intact_no_fill": no_fill,
        "history": hist,
        "method_evidence": method_evidence(hist, provenance),
        "evidence": facts,
        "state": state,
        "blocks": blocks,
        "cautions": cautions,
        "messages": [REASONS[x] for x in blocks + cautions],
    }
    if detailed:
        out["funding"] = funding(p, levels, w.date)
        out["curve"] = {
            "clock": [clock(t) for t in m.ends[: last + 1]],
            "closes": [round(x.c, 8) for x in w.current],
            "bands": fan(w.prior, k, last, p.block, e, seed),
        }
        out["window_hash"] = digest([w.market.json(), w.symbol, w.date, w.prior, w.current])
        out["id"] = digest(out)
    return out


NET_COUNTS = ("positive_net", "negative_net", "zero_net")


def verify_signs(row, total, debit):
    """Only assert the mean's direction beyond sign tolerance and half a display unit."""
    mean = row["mean_net"]
    margin = sign_tolerance(debit) + .5e-6
    if (type(total) is not int or total < 0
            or any(type(row[k]) is not int or not 0 <= row[k] <= total for k in NET_COUNTS)
            or sum(row[k] for k in NET_COUNTS) != total or (mean is None) != (total == 0)
            or mean is not None and (type(mean) not in (int, float) or not isfinite(mean)
                                     or mean > margin and not row["positive_net"]
                                     or mean < -margin and not row["negative_net"])):
        raise Problem("Répartition des signes du résultat net incohérente")


def verify_execution(fills, sessions, wallet, debit):
    """Do not promote price or volume assumptions to paper observations on reload."""
    cap, q = wallet["max_fill_quantity"], wallet["quantity"]
    expected = "unknown" if cap is None else "insufficient" if q > cap else "sufficient"
    volume, missed = fills["volume_only"], fills["missed_target"]
    if (fills["capacity"] != expected or type(missed) is not int or not 0 <= missed <= sessions):
        raise Problem("Capacité ou contacts manqués incohérents")
    fields = ("sessions", "assumed", "unconfirmed", "unpriced")
    for row, name in ((fills, "paper_supported"), (volume, "volume_only")):
        counts = row["counts"]
        verify_signs(row, row["assumed"], debit)
        if (row["basis"] != name or row["sessions"] != sessions
                or any(type(row[k]) is not int or not 0 <= row[k] <= sessions for k in fields)
                or set(counts) != {"target", "stop", "time"}
                or any(type(n) is not int or n < 0 for n in counts.values())
                or sum(counts.values()) != row["assumed"]
                or row["assumed"] + row["unconfirmed"] != sessions
                or row["unpriced"] > row["unconfirmed"]):
            raise Problem("Synthèse d’exécution incohérente")
    if (fills["entry_volume_state"] != "sufficient" and (volume["assumed"] or missed or volume["unpriced"])
            or expected != "sufficient" and (fills["assumed"] or fills["unpriced"])
            or fills["assumed"] + fills["unpriced"] + missed > sessions
            or any(fills["counts"][k] > n for k, n in volume["counts"].items())
            or any(fills[k] > volume[k] for k in (*NET_COUNTS, "unpriced"))
            or (expected == "sufficient" and volume["assumed"] - fills["assumed"]
                + volume["unpriced"] - fills["unpriced"] > missed)
            or (fills["assumed"] == volume["assumed"]
                and any(fills[k] != volume[k] for k in ("mean_net", *NET_COUNTS, "counts")))):
        raise Problem("Exécution papier incompatible avec le volume ou la capacité")


def verify_report(doc):
    if isinstance(doc, dict) and (doc.get("schema") != SCHEMA or doc.get("version") != RELEASE):
        raise Problem("Version du rapport incompatible. Refaire le calcul avant un suivi ou une décision.")
    if (
        not isinstance(doc, dict)
        or doc.get("paper_only") is not True
        or doc.get("price_model_only") is not True
        or type(doc.get("synthetic")) is not bool
        or not isinstance(doc.get("provenance"), dict)
        or doc["provenance"].get("prices") not in ("synthetic", "historical", "unknown")
        or doc["provenance"].get("assumptions") not in ("synthetic", "declared")
        or doc["synthetic"] != ("synthetic" in doc["provenance"].values())
        or doc.get("state") not in ("BLOCK", "REVIEW", "PAPER")
        or not isinstance(doc.get("execution"), dict)
        or not isinstance(doc.get("data"), dict)
        or not isinstance(doc.get("costs"), dict)
        or not isinstance(doc.get("sizing"), dict)
        or not isinstance(doc["sizing"].get("basis"), dict)
        or doc["sizing"]["basis"].get("status") not in ("conditional", "documented")
        or doc["sizing"]["basis"].get("date") != doc.get("date")
        or not isinstance(doc["sizing"].get("budget_stress"), dict)
        or not isinstance(doc["data"].get("coverage"), dict)
        or not isinstance(doc.get("evidence"), dict)
        or not isinstance(doc.get("funding"), dict)
        or doc.get("id") != digest({k: v for k, v in doc.items() if k != "id"})
    ):
        raise Problem("Rapport invalide ou modifié. Refaire le calcul.")
    data, fills = doc["data"], doc["execution"]
    if (
        data.get("timing") not in ("historical", "at_cut", "stale")
        or minutes(data.get("last_closed")) < minutes(doc.get("at"))
        or (data["last_closed"] != doc["at"] and data["timing"] != "stale")
        or fills.get("entry_volume_state") not in ("sufficient", "insufficient", "missing", "zero")
    ):
        raise Problem("Horaire ou hypothèses d’exécution incohérents. Refaire le calcul.")
    costs = Costs.from_dict(doc["costs"], doc["costs"].get("quote"))
    try:
        debit = costs.amount(doc["levels"]["entry"], doc["sizing"]["quantity"], True)
        for key in ("sim", "intact", "intact_no_fill"):
            row = doc[key]
            if key == "intact_no_fill" and row is None:
                continue
            total = doc["model"]["paths"] if key == "sim" else data["sessions"]
            if type(row["n"]) is not int or row["n"] != total or total <= 0:
                raise Problem("Effectif des résultats nets incohérent")
            verify_signs(row, total, debit)
        verify_execution(fills, data["sessions"], doc["funding"], debit)
        verify_funding(doc, costs)
        verify_references(doc, costs)
        check_history(doc, costs)
        origins = replay_origins(doc["provenance"], doc["evidence"], doc["history"])
        if (origins != doc["provenance"]
                or digest(doc.get("method_evidence")) != digest(method_evidence(doc["history"], origins))):
            raise Problem("Effectifs, diagnostic ou origine du test incohérents. Refaire le calcul.")
        from agenda import verify
        from evidence import verify_events
        verify(doc)
        verify_events(doc)
        expected = replay_gate(doc["sizing"], fills, doc["provenance"], data["timing"] == "stale",
                               doc["evidence"], data["coverage"], doc["sim"], doc["intact"],
                               doc["intact_no_fill"], doc["method"] == "manual", doc["history"])
        if (doc["state"], doc["blocks"], doc["cautions"]) != expected:
            raise Problem("Verdict ou motifs incohérents. Refaire le calcul.")
    except (TypeError, KeyError, AttributeError) as err:
        raise Problem("Preuves de calcul incomplètes. Refaire le calcul.") from err
    return doc


def verify_references(doc, costs):
    """Check the fee fields and the entire cash comparison independently of the stored display text."""
    plan = doc["sizing"]
    basis, ref = plan["basis"], plan["passive"]
    if any(x["exit_debit"] for x in (plan, *plan["budget_stress"].values())) != ("exit_debit" in plan["cautions"]):
        raise Problem("Hypothèse de liquidation à vérifier")
    tax = basis["tax"]
    date_, q = iso(doc["date"]), plan["quantity"]
    data = doc["data"]
    if data["source"] not in ("local", "chart", "chart-example-fees", "csv", "pinned-tsla", "synthetic"):
        raise Problem("Origine locale non reconnue")
    coverage, session = data["coverage"], plan["session"]
    status = session["status"]
    if (status not in ("within_hours", "unverified") or session["reason"] is not None
            or session["source"] != coverage["calendar_source"] or session["as_of"] != coverage["calendar_as_of"]
            or (status == "unverified") != ("calendar_unknown" in plan["cautions"])
            or (coverage["calendar_status"] in ("unknown", "future") and status != "unverified")
            or (coverage["calendar_status"] in ("documented", "synthetic") and status != "within_hours")):
        raise Problem("Séance incompatible avec le calendrier du rapport")
    sources = [public_source(coverage.get("calendar_source")), public_source(tax["source"])]
    if costs.tariff == "CUSTOM":
        sources.append(public_source(basis["fees"]["source"]))
        if plan["schedule"] is not None or any(k in basis["fees"] for k in REVIEW_FIELDS):
            raise Problem("Échéance du catalogue attribuée à un tarif libre")
    else:
        row, _ = find("equity", costs.tariff)
        original = schedule_for(row["source"], date_, today=iso(basis["fees"]["review_as_of"]))
        if any(digest(saved) != digest(original) for saved in (basis["fees"], plan["schedule"])):
            raise Problem("Source ou dates de revue différentes du barème local")
    for leg in ("fx_entry", "fx_exit"):
        source = basis[leg].get("source")
        if source != "IDENTITY" or costs.quote != costs.base:
            sources.append(public_source(source))
    if (basis["base"] != costs.base or basis["quote"] != costs.quote
            or basis["fx_entry"]["per_base"] != costs.per_base or basis["fx_exit"]["per_base"] != costs.sale_rate
            or basis["conversion_bps"] != costs.fx_bps or tax["per_leg_bps"] != costs.tax_bps
            or tax["cap_per_leg_base"] != costs.tax_cap_base or tax["personal_tax_modelled"] is not False
            or any(tax[k] != getattr(costs, k) for k in ("buy_levy_bps", "sell_levy_bps"))):
        raise Problem("Frais, devise ou taxe incohérents dans le rapport")
    rate = None
    if ref["savings"] is not None:
        rate = Savings.parse({k: ref["savings"][k] for k in Savings.__annotations__})
        sources.append(rate.source)
    debit = costs.amount(doc["levels"]["entry"], q, True)
    target = costs.amount(doc["levels"]["target"], q, False, True) - debit
    expected, warnings = passive_reference(rate, debit, costs.base, date_, doc["at"], doc["until"], target)
    if rate is None and ref["unavailable"] in ("savings_future", "savings_expired", "savings_currency"):
        expected["unavailable"] = ref["unavailable"]
        warnings = [ref["unavailable"]]
    if (ref != expected or not set(warnings).issubset(plan["cautions"])
            or (not doc["synthetic"] and ("SYNTHETIC" in sources or data["source"] == "synthetic"))):
        raise Problem("Comparaison passive ou provenance incohérente. Refaire le calcul.")
