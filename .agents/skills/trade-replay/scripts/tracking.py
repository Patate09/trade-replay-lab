"""On-demand replay of closed bars at a known cutoff. No background work or transport."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from common import Problem, clock, code, iso, minutes
from economics import Costs
from market import BAR_COLS, bar, csv_origin, mark_origin, rows, volume_state
from reconcile import conversion_known, settlement
from simulation import LABELS, contact_edges, resolve


def closed_slots(plan, through):
    """Use closes from the frozen trading calendar, including breaks and early closes."""
    now = datetime.now(ZoneInfo(plan["timezone"])).isoformat(timespec="minutes")[:16]
    if through is not None:
        day, _, instant = through.partition("T")
        if iso(day) != plan["date"] or minutes(instant) < minutes(plan["at"]):
            raise Problem("Limite de suivi hors de la séance ou antérieure à la coupe")
        if through > now:
            raise Problem("La limite demandée se situe dans le futur")
    end = through or now
    return {clock(minutes(t) - 5): t for t in plan["closes_after_cut"] if plan["date"] + "T" + t <= end}


def observations(plan, path, slots, *, strict=False):
    """Index only eligible rows. Price, origin and unit checks stop at the model exit."""
    selected = {}
    for row in rows(path, BAR_COLS):
        t = row["time"]
        if row["date"] != plan["date"] or t not in slots or code(row["symbol"]) != plan["symbol"]:
            continue
        if t in selected:
            raise Problem("Bougie dupliquée dans le suivi")
        selected[t] = row
    marks = set()

    def read(t):
        row = selected[t]
        unit, adjusted = row.get("price_unit"), row.get("adjustment")
        if ((strict or unit) and unit != plan["costs"]["quote"]
                or (strict or adjusted) and adjusted != plan["data"]["coverage"]["adjustment"]):
            raise Problem("Confirmer l’unité et l’ajustement du rapport initial")
        mark_origin(row, marks)
        if strict:
            expected = {"historical": "false", "synthetic": "true"}.get(plan["provenance"]["prices"])
            if not expected or row.get("synthetic", "").strip().lower() != expected:
                raise Problem("Origine des observations absente ou différente du plan figé")
        return list(bar(*(row[k] for k in BAR_COLS[3:]), row.get("volume")))
    return selected, read, marks


def observe(plan, available, slots, *, ignore_target=False, strict=False):
    """Use the opening price first. An ambiguous intrabar crossing resolves to the stop."""
    c = Costs.from_dict(plan["costs"], plan["costs"]["quote"])
    levels, q, execution = plan["levels"], plan["funding"]["quantity"], plan["execution"]
    entry, capacity = execution["entry_volume_state"], execution["capacity"]
    stop, target = levels["stop"], float("inf") if ignore_target else levels["target"]
    edges = contact_edges(stop, target, plan["model"]["tick"])
    gap_below, stop_edge, target_edge = edges
    for end in plan["closes_after_cut"]:
        t = clock(minutes(end) - 5)
        values = available(t) if t in slots else None
        if values is None:
            return {"status": "suspended" if strict and t in slots else "waiting", "next_bar": t,
                    "assumed_fill": False, "net": None, "target_touched": None,
                    "fill_status": "pending", "full_fill": None}
        b = bar(*values)
        hit = resolve(b.o, b.h, b.low, stop, target, edges)
        if hit is None and end != plan["until"]:
            continue
        i, price = hit or (2, b.c)
        mode = cause = LABELS[i]
        if i == 1 and b.o < gap_below:
            cause = "gap"
        elif i == 1 and b.o > stop_edge and b.h >= target_edge:
            cause = "both_stop_first"
        state = volume_state(b.v, q)
        support = ("capacity_" + capacity if capacity != "sufficient" else
                   "entry_volume_" + entry if entry != "sufficient" else
                   "exit_volume_" + state if state != "sufficient" else "paper_supported")
        assumed = support == "paper_supported"
        nominal = price * q * (1 if i == 0 else 1 - c.execution_drag)
        priced = not c.brackets or nominal <= c.brackets[-1][0] + 1e-9
        # A recorded touch describes prices only. Settlement may use a different local exit FX rate.
        diagnostic = not strict or ignore_target
        theoretical = c.profit(levels["entry"], price, q, mode) if priced else None
        net = theoretical if diagnostic and assumed else None
        full = {"assumption": "full_fill", "booked": False, "status": mode, "price": price,
                "net": round(theoretical, 6) if priced else None, "base": c.base,
                "exit_per_base": c.sale_rate, "notice": "Hypothèse de remplissage intégral au change du plan."}
        return {"status": mode, "cause": cause, "bar_start": t, "bar_end": end, "price": price,
                "fill_status": support, "full_fill": full,
                "volume_state": state, "assumed_fill": assumed, "priced": priced,
                "target_touched": b.h >= target_edge if not ignore_target else None,
                "net": round(net, 6) if net is not None else None}
    raise Problem("Aucun créneau de suivi")


def outcomes(plan, read, slots, *, strict=False):
    first = observe(plan, read, slots, strict=strict)
    if first["status"] in ("waiting", "suspended"):
        return first
    if strict:
        first.pop("net", None)
    result = {**first, "touch": first}
    if first["status"] == "target" and (not strict or not first["assumed_fill"]):
        result["without_target"] = {**observe(plan, read, slots, ignore_target=True, strict=strict),
                                    "assumption": "without_target", "booked": False}
        if not first["assumed_fill"]:
            result["status"] = result["cause"] = "unfilled"
            result["reason"] = "Cible touchée sans remplissage établi. Variante sans limite isolée du solde."
    return result


def unjournaled(plan, path, through=None):
    """Compatibility diagnostic. No write, no commitment, both target-fill hypotheses."""
    slots = closed_slots(plan, through)
    selected, parse, marks = observations(plan, path, slots)
    seen = {}

    def read(at):
        if at not in selected:
            if any(t > at for t in selected):
                raise Problem("Suivi interrompu par une bougie absente")
            return None
        if at not in seen:
            seen[at] = parse(at)
        return seen[at]
    result = outcomes(plan, read, slots)
    origin = csv_origin(marks) or "unknown"
    meta = {k: plan[k] for k in ("paper_only", "version", "synthetic", "provenance")}
    meta.update(basis_status=plan["sizing"]["basis"]["status"], as_of=plan["date"], base=plan["costs"]["base"],
                capacity=plan["execution"]["capacity"], entry_volume_state=plan["execution"]["entry_volume_state"],
                followup_origin=origin, synthetic=plan["synthetic"] or origin == "synthetic",
                notice="Contact de prix et remplissage intégral théorique séparés. "
                        "Un net papier exige capacité déclarée et volumes suffisants. Aucune exécution réelle.")
    return {**meta, **result}


def advance(entry, progress, path, through, fx):
    """Same price clock and stop convention on either side of the decision, no write here."""
    plan, known = entry["plan"], progress.get("bars", {})
    previous = progress.get("result")
    slots = closed_slots(plan, through)
    cutoff = plan["date"] + "T" + (max(slots.values()) if slots else plan["at"])
    if cutoff < progress.get("through", cutoff):
        raise Problem("Limite antérieure au dernier suivi de ce scénario")
    if not slots:
        return settlement(plan, outcomes(plan, lambda t: None, slots), entry["hypothesis"], fx), None
    selected, parse, _ = observations(plan, path, slots, strict=True)
    for t in known.keys() & selected.keys():
        if parse(t) != known[t]:
            raise Problem("Une observation déjà figée a changé")
    added = {}

    def read(t):
        if t in known:
            return known[t]
        if t not in selected:
            return None
        if t not in added:
            added[t] = parse(t)
        return added[t]

    obs = outcomes(plan, read, slots, strict=True)
    if previous and previous["settled"]:
        if fx and settlement(plan, obs, entry["hypothesis"], fx)["reconciliation"] != previous["reconciliation"]:
            raise Problem("Le change ou la sortie est déjà figé")
        return previous, None
    result = settlement(plan, obs, entry["hypothesis"], fx)
    if (entry["status"] in ("rejected", "unresolved") and result["settled"]
            and not conversion_known(plan, result["reconciliation"]["rate"], result["bar_end"])):
        result = settlement(plan, {**obs, "priced": False, "reason": "conversion_missing"}, entry["hypothesis"])
    reached_end = (entry["status"] == "open" and cutoff == plan["date"] + "T" + plan["until"]
                   and cutoff > progress.get("through", ""))
    if not added and result == previous and not reached_end:
        return previous, None
    if result["settled"]:
        cutoff = plan["date"] + "T" + result["bar_end"]
    return result, {"id": entry["id"], "added": added, "through": cutoff, "result": result}


def track(folder, key, path, through, fx=None):
    from journal import transaction

    with transaction(folder, write=True) as book:
        entry = book.entry(key)
        if entry["status"] not in ("open", "closed"):
            raise Problem("Aucun suivi possible sur ce dossier")
        result, event = advance(entry, entry, path, through, fx)
        if event:
            book.append({"action": "track", **event})
        return {**book.receipt(key, bool(event)), "result": result}


def resolve_unknown(folder, key, anchor, path, fx=None):
    """Only complete the frozen main path. A hypothetical alternative can never settle the lock."""
    from journal import transaction
    from review import money

    with transaction(folder, write=True) as book:
        entry = book.entry(key)
        plan = entry["plan"]
        previous = entry.get("resolution")
        book.check_head(anchor, previous)
        if entry["status"] != "unresolved" and not previous:
            raise Problem("Aucun dossier classé à rapprocher")
        end = plan["date"] + "T" + plan["until"]
        result, event = advance(entry, entry, path, end, fx)
        if previous:
            selected, _, _ = observations(plan, path, closed_slots(plan, end), strict=True)
            if not set(previous["added"]).issubset(selected):
                raise Problem("Justificatif du rapprochement absent")
        else:
            if (not event or not (event["added"] or fx) or not result["settled"]
                    or result.get("fill_status") != "paper_supported" or money(plan, result)[1]):
                raise Problem("Preuve complémentaire insuffisante. Réserve maintenue, aucun net imputé.")
            book.append({"action": "resolve_unknown", "head_before": book.head, **event})
        return {**book.receipt(key, not previous), "status": entry["status"],
                "resolution": entry["resolution"], "result": result}


BUDGET_BLOCKS = {"cash", "capital", "exposure", "stop_budget", "daily_budget", "gap_budget",
                 "daily_gap_budget", "time_budget", "daily_time_budget", "stress_budget",
                 "basket_cash", "basket_daily_budget"}


def classify(net):
    if net is None:
        return "unknown"
    return "favorable" if net > 0 else "unfavorable" if net < 0 else "neutral"


def rejection_details(entry, result):
    from journal import opportunity_keys

    plan = entry["plan"]
    info = entry.get("opportunity")
    if info is None:
        price, rule = opportunity_keys(plan)
        info = {"id": price, "rule_id": rule, "initial_id": entry["id"], "role": "initial"}
    blocks = plan["blocks"]
    context = plan.get("decision_context") or {
        "status": "standalone" if entry.get("exercise") else "legacy_unknown",
        "head": None, "events": None, "individual_state": plan["state"],
        "individual_blocks": blocks, "state_with_journal": None, "projection": None,
    }
    known = context["status"] in ("known", "standalone")
    category = ("rule" if blocks else "unknown" if not known else "voluntary"
                if plan["state"] == "PAPER" or entry["reason"] == "user_declined" else "review")
    breach = bool(BUDGET_BLOCKS.intersection(blocks))
    return {
        "original_state": plan["state"], "blocks": blocks, "reason": entry["reason"],
        "decision_context": context, "category": category,
        "opportunity": info, "counted": info["role"] == "initial",
        "fill_status": (result or {}).get("fill_status"), "full_fill": (result or {}).get("full_fill"),
        "budget_breach": breach if known or breach else None,
        "classification": classify(result["net"] if result and result["settled"] else None),
        "booked": False, "synthetic": plan["synthetic"],
        "notice": ("Note rétrospective, exclue des statistiques. " if info["role"] == "retrospective"
                   else "Variante exclue des statistiques. " if info["role"] == "variant" else "")
                  + "Rejeu hypothétique du refus. Aucun effet sur le solde. Une issue favorable "
                    "ne change ni les limites ni la décision d’origine.",
    }


def replay_reject(folder, key, path, through, fx=None, *, record=False):
    from journal import transaction

    with transaction(folder, write=record) as book:
        entry = book.entry(key)
        if entry["status"] != "rejected":
            raise Problem("Un refus actif et son identifiant complet sont requis")
        result, event = advance(entry, entry.get("counterfactual", {}), path, through, fx)
        if record and event:
            book.append({"action": "replay_reject", **event})
        p = entry["plan"]
        return {**book.receipt(key, bool(record and event)), **rejection_details(entry, result),
                "date": p["date"], "at": p["at"], "until": p["until"], "base": p["costs"]["base"],
                "result": result, "preview": not record}
