"""One checked dataset for weekly and yearly paper statements. No write on a read."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import date, timedelta
from math import fsum, isclose, isfinite

from common import RELEASE, Problem, iso, minutes
from economics import Costs, cash_limit, raw_excess
from funding import cash_usage, daily_risk, locked_on, retained_funding
from lessons import incidents
from reconcile import CHARGES, conversion_known, line
from review_passive import passive
from tracking import classify, rejection_details

NOTICE = ("Recherche fictive sur papier · document privé. Ce bilan ne constitue pas une déclaration fiscale. "
          "Fiscalité personnelle non modélisée. Les montants ne sont ni des prévisions ni des revenus réels.")
REASONS = ("favorable", "unfavorable", "neutral", "unknown")
BUCKETS = ("closed", "open", "unresolved", "rejected", "unpriced", "cancelled", "revised")


def period_bounds(kind, label):
    try:
        if kind == "weekly" and re.fullmatch(r"[0-9]{4}-W[0-9]{2}", label):
            start = date.fromisocalendar(int(label[:4]), int(label[-2:]), 1)
            end = start + timedelta(days=6)
        elif kind == "annual" and re.fullmatch(r"[0-9]{4}", label):
            start = date(int(label), 1, 1)
            end = date(int(label), 12, 31)
        else:
            raise ValueError
    except (ValueError, OverflowError, TypeError) as err:
        raise Problem("Période invalide. Semaine ISO AAAA-Wss ou année civile AAAA attendue.") from err
    return {"start": start.isoformat(), "end": end.isoformat(), "key": label, "kind": kind,
            "basis": "Clôture locale simulée incluse. Date du plan pour les dossiers non soldés."}


def rule_version(plan):
    model = plan["model"]
    fields = [plan["version"], plan["method"], plan["funding"]["entry_convention"], plan["until"]]
    if plan["method"] == "orb":
        fields.extend((str(model["opening_bars"]), str(model["reward"])))
    return " / ".join(fields)


def reference(entry):
    plan = entry["plan"]
    hold = retained_funding(entry) if entry["status"] in ("open", "unresolved") else plan["funding"]
    return {
        "id": entry["id"], "symbol": plan["symbol"], "date": plan["date"], "revision": entry["revision"],
        "version": plan["version"], "rule_version": rule_version(plan), "method": plan["method"],
        "timezone": plan["timezone"], "opened_at": plan["date"] + "T" + plan["at"], "until": plan["until"],
        "synthetic": plan["synthetic"], "base": plan["costs"]["base"], "quote": plan["costs"]["quote"],
        "status": entry["status"], "net": None, "method_evidence": plan.get("method_evidence"),
        **{k: entry[k] for k in ("administrative", "resolution") if k in entry},
        "plan_risk": {**plan["levels"],
                      "cash_limit": cash_limit(hold["cash_after_reserve"], capital=hold["capital_ceiling"]),
                      **{k: hold[k] for k in ("risk_budget", "daily_remaining", "committed_risk",
                                              "held_loss", "held_cash")},
                      **{k: plan["sizing"].get(k) for k in ("target_net", "stop_net", "gap_5_net",
                          "break_even_limit", "break_even_market", "break_even_win_rate")}},
    }


def close_enough(a, b):
    return type(a) in (float, int) and isfinite(a) and isclose(a, b, rel_tol=1e-12, abs_tol=1e-10)


def money(plan, result):
    """Check original sides and conversion before admitting even one net into a subtotal."""
    bridge = result.get("reconciliation") or {}
    rate, actual = bridge.get("rate") or {}, bridge.get("actual") or {}
    x = rate.get("per_base")
    if type(x) not in (float, int) or not isfinite(x) or x <= 0 or not close_enough(actual.get("exit_per_base"), x):
        return None, "conversion_missing"
    raw, levels, caps = plan["costs"], plan["levels"], plan["funding"]
    if not raw.get("per_base") or not conversion_known(plan, rate, result.get("bar_end")):
        return None, "conversion_missing"
    try:
        costs = Costs.from_dict(raw, raw["quote"])
        realized = replace(costs, exit_per_base=x)
        q, price, mode = caps["quantity"], result["price"], result["status"]
        if mode not in ("target", "stop", "time") or not result["assumed_fill"] or not result["priced"]:
            return None, "unconfirmed"
        expected = line(realized, levels["entry"], price, q, mode)
        for key in ("entry", "exit", "charges"):
            if not all(close_enough(actual[key].get(k), v) for k, v in expected[key].items()):
                return None, "cashflow_mismatch"
        if (any(not close_enough(actual.get(k), expected[k]) for k in ("net", "gross", "cost", "price", "quantity"))
                or not close_enough(result["net"], expected["net"]) or actual.get("mode") != mode):
            return None, "cashflow_mismatch"
        if (result["bar_end"] not in plan["closes_after_cut"]
                or minutes(result["bar_end"]) - minutes(result["bar_start"]) != 5
                or not minutes(plan["at"]) <= minutes(result["bar_start"]) < minutes(plan["until"])):
            return None, "invalid_horizon"
        stop = realized.profit(levels["entry"], levels["stop"], q, "stop")
        at_original_fx = costs.profit(levels["entry"], price, q, mode)
    except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError):
        return None, "cashflow_mismatch"
    amount = expected["net"]
    funds = cash_limit(caps["cash_after_reserve"], capital=caps["capital_ceiling"])
    basis = plan["sizing"]["basis"]
    return {
        "closed_at": plan["date"] + "T" + result["bar_end"], "bar_start": result["bar_start"],
        "exit": mode, "cause": result["cause"], "price": price, "quantity": q,
        "debit": actual["entry"]["total"], "credit": actual["exit"]["total"],
        "gross": actual["gross"], "charges": actual["charges"], "cost": actual["cost"], "net": amount,
        "entry_charges": {k: actual["entry"][k] for k in CHARGES},
        "exit_charges": {k: actual["exit"][k] for k in CHARGES},
        "classification": classify(amount), "rule_status": result["rule_status"],
        "hypothesis_confirmed": result["hypothesis_confirmed"], "risk_budget": caps["risk_budget"],
        "risk_overrun": raw_excess(-amount, caps["risk_budget"], actual["entry"]["total"]),
        "gap_effect": amount - stop if result["cause"] == "gap" else None,
        "fx_effect": amount - at_original_fx, "cash_limit": funds,
        "fx_entry": basis["fx_entry"], "fx_exit": rate,
        "fees": basis["fees"], "transaction_tax": basis["tax"],
        "savings": plan["sizing"]["passive"].get("savings"),
    }, None


def pending_issue(result):
    if not result or result["status"] in ("suspended", "waiting", "unfilled"):
        return None
    if result.get("reason") == "conversion_missing":
        return "conversion_missing"
    return "tariff_limit" if result.get("priced") is False else "unconfirmed"


def account(entry):
    row = reference(entry)
    status, plan, result = entry["status"], entry["plan"], entry["result"]
    if status == "rejected":
        shadow = entry.get("counterfactual", {}).get("result")
        row.update(rejection_details(entry, shadow))
        row["observation"] = shadow["status"] if shadow else "not_replayed"
        if shadow and shadow["settled"]:
            values, issue = money(plan, shadow)
            if values is None:
                row.update(classification="unknown", issue=issue)
            else:
                row.update(values)
        else:
            row["issue"] = pending_issue(shadow)
        return status, row
    if status in ("cancelled", "revised"):
        return status, row
    if status in ("open", "unresolved"):
        row.update(booked=False, observation=result["status"] if result else "not_observed", issue=pending_issue(result),
                   missing_at=(result or {}).get("next_bar"), volume_state=(result or {}).get("volume_state"),
                   priced=(result or {}).get("priced"))
        return status, row
    if status != "closed" or not result or not result["settled"]:
        raise Problem("État du journal incompatible avec le bilan")
    if entry["through"] != plan["date"] + "T" + result["bar_end"]:
        raise Problem("Date de clôture incohérente dans le journal")
    values, issue = money(plan, result)
    if values is None:
        return "unpriced", {**row, "status": "unpriced", "reason": issue}
    return "closed", {**row, **values}


def subtotal(rows):
    """A single currency and only closed, reconciled, retained cases."""
    if not rows or len({x["base"] for x in rows}) != 1:
        raise Problem("Sous-total vide ou devises incompatibles")
    wins = [x["net"] for x in rows if x["net"] > 0]
    losses = [x["net"] for x in rows if x["net"] < 0]
    overruns = [x for x in rows if x["risk_overrun"] > 0]
    charges = {key: fsum(x["charges"][key] for x in rows) for key in CHARGES}
    return {
        "base": rows[0]["base"], "count": len(rows), "ids": [x["id"] for x in rows],
        "gross": fsum(x["gross"] for x in rows), "charges": charges, "cost": fsum(charges.values()),
        "net": fsum(x["net"] for x in rows), "wins": len(wins), "losses": len(losses),
        "flat": len(rows) - len(wins) - len(losses), "win_rate": len(wins)/len(rows),
        "average_win": fsum(wins)/len(wins) if wins else None,
        "average_loss": fsum(losses)/len(losses) if losses else None,
        "overrun_ids": [x["id"] for x in overruns], "overrun_count": len(overruns),
        "overrun_amount": fsum(x["risk_overrun"] for x in overruns),
    }


def grouped(rows, field):
    groups = defaultdict(list)
    for row in rows:
        groups[row[field]].append(row)
    return {k: groups[k] for k in sorted(groups)}


def scope(rows):
    """Include currencies and rules even when every amount in them is unknown."""
    ids = {k: [] for k in BUCKETS}
    outcomes, origins = Counter(), Counter()
    for row in rows:
        ids[row["status"]].append(row["id"])
        if row["status"] == "rejected":
            outcomes[row["classification"]] += 1
            origins[row["category"]] += 1
    categories = ("rule", "voluntary", "review") + (("unknown",) if origins["unknown"] else ())
    return {
        "ids": ids, "counts": {**{k: len(v) for k, v in ids.items()}, "total": len(rows)},
        "rejection_counts": {k: outcomes[k] for k in REASONS},
        "rejection_categories": {k: origins[k] for k in categories},
    }


def session_risk(rows, carried=(), recognized=()):
    """Reconstruct a single closing day's risk. Never offset losses by other winners."""
    settings = {(r["timezone"], r["plan_risk"]["daily_remaining"], r["plan_risk"]["committed_risk"])
                for r in rows}
    if len(settings) != 1 or any(r["status"] == "unpriced" for r in rows):
        return None
    _, daily, committed = settings.pop()
    realized = fsum(max(0, -r["net"]) for r in rows if r["status"] == "closed")
    pending = [r["plan_risk"] for r in rows if r["status"] in ("open", "unresolved")]
    pending.extend(retained_funding(entry) for entry in carried)
    priced = all(h["held_loss"] is not None and h["held_cash"] is not None for h in pending)
    held = fsum(h["held_loss"] for h in pending) if priced else None
    debit = fsum(h["held_cash"] for h in pending) if priced else None
    risk = {**daily_risk(daily, committed, realized, held, debit), "carried_ids": [e["id"] for e in carried]}
    limits = {r["plan_risk"]["cash_limit"] for r in rows}
    # A late settlement affects cash on recognition, without booking a second
    # loss or using any of that day's risk allowance for the original session.
    late = [money(e["plan"], e["result"])[0] for e in recognized]
    if len(limits) == 1 and None not in late:
        prior = fsum(max(0, -r["net"]) for r in late)
        risk.update(cash_usage(limits.pop(), realized, debit, prior))
    return risk


def closing_days(closed, pending, locks=()):
    dates = {}
    overruns, unknown = [], []
    for day, settled in grouped(closed, "date").items():
        prior = [e for e in locks if e["plan"]["date"] < day and locked_on(e, day)]
        recognized = [e for e in locks if e["plan"]["date"] < day
                      and e.get("resolution", {}).get("recognized_on") == day]
        risk = session_risk(settled + pending.get(day, []), prior, recognized)
        dates[day] = {**subtotal(settled), "daily_risk": risk}
        if risk is None:
            unknown.append(day)
        elif risk["realized_overshoot"]:
            # Aggregate the unrounded amounts once per day, independently of line overruns.
            overruns.append(risk["realized_loss"] - risk["daily_limit"])
    return {"dates": dates, "daily_overrun_count": len(overruns),
            "daily_overrun_amount": fsum(overruns), "daily_unknown": unknown}


def summarize_period(entries, kind, label, *, demo=False, head=None):
    period = period_bounds(kind, label)
    rows = {k: [] for k in BUCKETS}
    from journal import opportunity_keys

    seen, variants, carried = set(), [], []
    # Inputs without a journal index may be presented in either order. The
    # actual paper case owns this occasion regardless of its eventual outcome.
    entries = tuple(entries)
    initial = {opportunity_keys(e["plan"]): e["id"] for e in entries
               if e["status"] in ("closed", "open", "unresolved")}
    reserves = defaultdict(list)
    for entry in entries:
        if entry["id"] in seen:
            raise Problem("Dossier dupliqué. Aucun total calculé.")
        seen.add(entry["id"])
        day = iso(entry["through"][:10] if entry["status"] == "closed" else entry["plan"]["date"])
        if "administrative" in entry:
            reserves[entry["plan"]["costs"]["base"]].append(entry)
        if entry["status"] == "unresolved" and day < period["start"]:
            carried.append(account(entry)[1])
        if period["start"] <= day <= period["end"]:
            key, row = account(entry)
            if key == "rejected":
                info = row["opportunity"]
                group = (info["id"], info["rule_id"])
                if row["counted"] and group in initial:
                    row.update(counted=False, opportunity={**info, "initial_id": initial[group], "role": "variant"},
                               notice="Variante exclue des statistiques. " + row["notice"])
                if not row["counted"]:
                    variants.append(row)
                    continue
                initial[group] = row["id"]
            rows[key].append(row)
    rows["closed"].sort(key=lambda x: (x["closed_at"], x["id"]))
    totals = {}
    for base, closed in grouped(rows["closed"], "base").items():
        pending = [r for r in rows["open"] + rows["unpriced"] + rows["unresolved"] if r["base"] == base]
        totals[base] = {
            **subtotal(closed), "passive": passive(closed),
            **closing_days(closed, grouped(pending, "date"), reserves[base]),
            "rules": {k: subtotal(v) for k, v in grouped(closed, "rule_version").items()},
        }
    all_rows = [r for bucket in rows.values() for r in bucket]
    overall = scope(all_rows)
    coverage = {base: {**scope(group), "rules": {key: scope(cases) for key, cases in
                                                grouped(group, "rule_version").items()}}
                for base, group in grouped(all_rows, "base").items()}
    return {
        "schema": "trade-review/1", "version": RELEASE, "paper_only": True, "fictional": True,
        "personal_tax_modelled": False, "tax_return": False, "private": True, "demo": demo,
        "notice": NOTICE, "period": period, "head": head, "currencies": totals,
        "counts": overall["counts"], "coverage": coverage,
        "incidents": incidents(rows),
        "variants": variants, "variant_count": len(variants), "carried": carried,
        "interpretation": "Une seule décision active par occasion et règle. Variantes et notes rétrospectives hors décompte. "
                          "Récurrent à partir de deux occasions du même contexte. "
                          "Les effets peuvent se recouper. Ne pas les additionner. Aucune causalité déduite.",
        "rejection_counts": overall["rejection_counts"], "rejection_categories": overall["rejection_categories"],
        **rows,
    }


def review_command(a):
    label = a.week if a.cmd == "weekly" else a.year
    if a.demo:
        from review_sample import entries
        if a.expect_head is not None:
            raise Problem("Aucune empreinte de journal dans l’exercice")
        result = summarize_period(entries(), a.cmd, label, demo=True)
    else:
        from journal import identifier, transaction
        with transaction(a.journal) as book:
            if a.expect_head is not None and identifier(a.expect_head) not in book.stamps:
                raise Problem("Empreinte de référence absente du journal")
            result = summarize_period(book.entries.values(), a.cmd, label, head=book.head)
    if a.out:
        from common import fresh_folder, save, write_file
        from review_html import render
        page = render(result)
        folder = fresh_folder(a.out)
        save(folder / (a.cmd + ".json"), result)
        write_file(folder / (a.cmd + ".html"), page)
    return result
