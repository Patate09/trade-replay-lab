"""Anonymous paper journal. A decision and its reservation are a single local transaction."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from math import fsum

from common import RELEASE, Problem, code, digest, packed, private_destination
from funding import SHARED, active_funding, envelope, locked_on, retained_funding

SCHEMA = "trade-journal/1"
GENESIS = digest({"schema": SCHEMA, "paper_only": True})
HYPOTHESES = {"target_before_stop": "stop_or_expiry", "above_entry": "stop_or_lower_close"}
REASONS = {"rule_test", "costs", "risk", "uncertainty", "timing", "user_declined"}
DB = "paper.sqlite3"


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
        raise Problem("Identifiant papier complet requis")
    return value


def location(folder):
    path = private_destination(folder) / DB
    if path.is_symlink():
        raise Problem("Lien de journal refusé")
    return path


def initialize(conn):
    conn.execute("CREATE TABLE events(seq INTEGER PRIMARY KEY, payload TEXT NOT NULL, stamp TEXT NOT NULL)")
    for op in ("UPDATE", "DELETE"):
        conn.execute(f"""CREATE TRIGGER immutable_{op.lower()} BEFORE {op} ON events BEGIN
                         SELECT RAISE(ABORT, 'journal immuable'); END""")
    conn.execute("CREATE TABLE seal(id INTEGER PRIMARY KEY CHECK(id=1), n INTEGER, head TEXT, format TEXT)")
    conn.execute("INSERT INTO seal VALUES(1,0,?,?)", (GENESIS, SCHEMA))


def opportunity_keys(plan):
    """One local price occasion. A model seed, path count or report version is not a new occasion."""
    price = digest([plan["symbol"], plan["costs"]["quote"], plan["timezone"], plan["date"], plan["at"]])
    model = plan["model"]
    rule = [plan["costs"]["base"], plan["synthetic"], plan["method"],
            plan["funding"]["entry_convention"], plan["until"]]
    if plan["method"] == "orb":
        rule.extend([model["opening_bars"], float(model["reward"])])
    return price, digest(rule)


class Book:
    """Fold events in sequence. Never store an independently mutable cash total."""

    def __init__(self, conn):
        self.conn = conn
        self.entries = {}
        self.head = GENESIS
        self.stamps = []
        self.history = []
        self.latest_day = None
        self.watermark = None
        self.observed_rejections = {}
        self.observed_prices = {}
        self.initial = {}
        seal = conn.execute("SELECT n, head, format FROM seal WHERE id=1").fetchone()
        for seq, payload, stamp in conn.execute("SELECT seq, payload, stamp FROM events ORDER BY seq"):
            event = json.loads(payload)
            if seq != len(self.stamps) + 1 or stamp != digest([self.head, seq, event]):
                raise Problem("Journal altéré, séquence ou empreinte invalide")
            self.apply(event, stamp)
        if seal != (len(self.stamps), self.head, SCHEMA):
            raise Problem("Journal incomplet ou incompatible. Vérifier la dernière empreinte conservée.")

    def entry(self, key):
        if identifier(key) not in self.entries:
            raise Problem("Identifiant absent du journal")
        return self.entries[key]

    def check_head(self, anchor, previous=None):
        """Mutations require the latest seal. Only an immediately repeated request can reuse its seal."""
        if identifier(anchor) != self.head and not (previous and previous["stamp"] == self.head
                                                   and previous["head_before"] == anchor):
            raise Problem("Empreinte dépassée. Relire le journal avant de confirmer.")

    def replay_seen(self, plan):
        key = (plan["symbol"], plan["date"], plan["timezone"])
        return self.observed_rejections.get(key, "") > plan["date"] + "T" + plan["at"]

    def sealed(self, entry):
        plan = entry["plan"]
        return (entry["result"] is not None or "counterfactual" in entry or self.replay_seen(plan) or
                bool(self.watermark and self.watermark > plan["date"] + "T" + plan["at"]))

    def unrevised_refusal(self, keys, replaces=None):
        """A new seed cannot silently replace the first active refusal for this rule."""
        first = self.initial.get(keys)
        if first and first != replaces and self.entry(first)["status"] == "rejected":
            return first
        return None

    def opportunity(self, event):
        """Classify in original event order, including for journals predating this index."""
        plan, key = event["plan"], event["id"]
        price, rule = opportunity_keys(plan)
        first = self.initial.get((price, rule))
        if first and (first == event["replaces"] or self.entry(first)["status"] in ("revised", "cancelled")):
            first = None
        symbol_day = (plan["symbol"], plan["date"], plan["timezone"])
        known = self.observed_prices.get(symbol_day, "")
        if event["action"] == "reject" and known > plan["date"] + "T" + plan["at"]:
            role = "retrospective"
        elif first and event["action"] == "reject":
            role = "variant"
        else:
            role, first = "initial", key
        return {"id": price, "rule_id": rule, "initial_id": first, "role": role}

    def apply(self, event, stamp):
        action, key = event["action"], event["id"]
        if action in ("accept", "reject"):
            info = self.opportunity(event)
            if "opportunity" in event and event["opportunity"] != info:
                raise Problem("Contexte de décision incohérent dans le journal")
            group = (info["id"], info["rule_id"])
            if action == "accept" and (prior := self.unrevised_refusal(group, event["replaces"])):
                # Older writers allowed two initial decisions. Verify the original
                # stamp and classification above, then demote only the shadow in
                # the read model. Never edit a stored event, result or reservation.
                previous = self.entry(prior)
                original = previous["opportunity"]
                previous["recorded_opportunity"] = original
                previous["opportunity"] = {**original, "role": "variant", "initial_id": key}
            if info["role"] == "initial":
                self.initial[group] = key
            if event["replaces"]:
                self.entry(event["replaces"])["status"] = "revised"
            self.entries[key] = {**event, "opportunity": info,
                                 "status": "open" if action == "accept" else "rejected",
                                 "bars": {}, "result": None, "stamp": stamp}
            if action == "accept":
                plan = event["plan"]
                self.latest_day = plan["date"]
                self.watermark = plan["date"] + "T" + plan["at"]
        elif action == "cancel":
            entry = self.entry(key)
            entry["status"] = "cancelled"
            entry["cancellation"] = event
        elif action == "track":
            entry = self.entry(key)
            if entry["status"] != "open":
                raise Problem("Suivi sans réservation ouverte")
            entry["bars"].update(event["added"])
            entry.update(result=event["result"], through=event["through"])
            self.watermark = max(self.watermark, event["through"])
            if event["result"]["settled"]:
                entry["status"] = "closed"
        elif action == "close_unknown":
            entry = self.entry(key)
            self.check_head(event["head_before"])
            result, plan = entry["result"], entry["plan"]
            if (entry["status"] != "open" or not result or result["settled"] or result["net"] is not None
                    or entry.get("through") != plan["date"] + "T" + plan["until"]):
                raise Problem("Classement réservé aux issues inconnues suivies jusqu’à l’échéance")
            entry.update(status="unresolved", administrative={
                "time_utc": event["time_utc"], "head_before": self.head, "stamp": stamp,
                "through": entry["through"], "result": result,
                "held_cash": event["held_cash"], "held_loss": event["held_loss"],
            })
        elif action == "resolve_unknown":
            entry = self.entry(key)
            self.check_head(event["head_before"])
            result, plan = event["result"], entry["plan"]
            if (entry["status"] != "unresolved" or entry["bars"].keys() & event["added"].keys()
                    or not result["settled"] or not result["assumed_fill"] or result["net"] is None
                    or event["through"] != plan["date"] + "T" + result["bar_end"]):
                raise Problem("Rapprochement incohérent avec le dossier classé")
            entry["bars"].update(event["added"])
            entry.update(status="closed", result=result, through=event["through"], resolution={
                "time_utc": event["time_utc"], "head_before": self.head, "stamp": stamp,
                "recognized_on": self.latest_day, "added": sorted(event["added"]),
            })
            # A late observation belongs to its original session. Never move the decision clock backwards.
            self.watermark = max(self.watermark, event["through"])
        elif action == "replay_reject":
            entry = self.entry(key)
            if entry["status"] != "rejected":
                raise Problem("Rejeu hors de la liste des refus")
            shadow = entry.setdefault("counterfactual", {"bars": {}})
            if ((shadow.get("result") or {}).get("settled") or shadow["bars"].keys() & event["added"].keys()
                    or event["through"] < shadow.get("through", "")):
                raise Problem("Rejeu de refus incohérent")
            shadow["bars"].update(event["added"])
            shadow.update(result=event["result"], through=event["through"], stamp=stamp)
        else:
            raise Problem("Action de journal inconnue")
        if action in ("track", "replay_reject", "resolve_unknown") and event["added"]:
            plan = entry["plan"]
            symbol_day = (plan["symbol"], plan["date"], plan["timezone"])
            self.observed_prices[symbol_day] = max(self.observed_prices.get(symbol_day, ""), event["through"])
            if action == "replay_reject":
                self.observed_rejections[symbol_day] = max(self.observed_rejections.get(symbol_day, ""), event["through"])
        self.head = stamp
        self.stamps.append(stamp)
        self.history.append({"action": action, "id": key, "time_utc": event["time_utc"], "head": stamp})

    def append(self, event):
        seq = len(self.stamps) + 1
        event = {"time_utc": datetime.now(timezone.utc).isoformat(timespec="microseconds"), **event}
        stamp = digest([self.head, seq, event])
        self.conn.execute("INSERT INTO events VALUES(?,?,?)", (seq, packed(event), stamp))
        self.conn.execute("UPDATE seal SET n=?, head=? WHERE id=1", (seq, stamp))
        self.apply(event, stamp)

    def portfolio(self, candidate=None, replaces=None, *, day=None):
        day = candidate["date"] if candidate else day or self.latest_day
        if not day:
            return None
        if candidate and self.watermark and day + "T" + candidate["at"] < self.watermark:
            raise Problem("Coupe antérieure à une décision ou observation déjà connue")
        if candidate and self.replay_seen(candidate):
            raise Problem("Coupe antérieure au rejeu enregistré du même instrument et de la même séance")
        entries = [e for e in self.entries.values() if e["action"] == "accept"]
        if candidate and any(e["status"] == "open" and e["plan"]["date"] != day for e in entries):
            raise Problem("Un scénario d’une autre séance reste ouvert")
        current = [e for e in entries if e["plan"]["date"] == day]
        if not current and not candidate:
            return None
        base = candidate if candidate else current[0]["plan"]
        wallet = base["funding"]
        locked = [e for e in entries if locked_on(e, day)]
        prior = [e for e in entries if "resolution" in e and e["plan"]["date"] < day
                 and e["resolution"]["recognized_on"] == day]
        for e in locked + prior:
            p = e["plan"]
            if p["timezone"] != base["timezone"] or p["costs"]["base"] != base["costs"]["base"]:
                raise Problem("Réserve reportée dans une autre devise ou un autre fuseau")
        for e in current:
            p = e["plan"]
            if (p["timezone"] != base["timezone"] or p["costs"]["base"] != base["costs"]["base"]
                    or any(p["funding"][k] != wallet[k] for k in SHARED)):
                raise Problem("Devise, fuseau, capital et budgets de séance doivent rester identiques")
        ongoing = [e for e in current if e["status"] == "open" and e["id"] != replaces]
        holds = [active_funding(e["plan"]) for e in ongoing]
        if candidate:
            holds.append(wallet)
        spent = fsum(max(0, -e["result"]["net"]) for e in current if e["status"] == "closed")
        prior_loss = fsum(max(0, -e["result"]["net"]) for e in prior)
        result = envelope(wallet, holds, spent, locked=[retained_funding(e) for e in locked], prior_loss=prior_loss)
        if candidate and any(e["symbol"] == candidate["symbol"] for e in ongoing + locked):
            result["blocks"].append("already_open")
        return {"date": day, "base": base["costs"]["base"], "timezone": base["timezone"], **result}

    def receipt(self, key, changed=True):
        return {"schema": SCHEMA, "version": RELEASE, "paper_only": True, "id": key, "head": self.head,
                "events": len(self.stamps), "changed": changed, "balance": self.portfolio()}


@contextmanager
def transaction(folder, *, write=False, create=False):
    """BEGIN IMMEDIATE serializes both the budget check and the event insert."""
    path = location(folder)
    if create:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    existed = path.exists()
    if not existed and not create:
        raise Problem("Journal absent. Seule une décision explicite peut le créer.")
    mode = "rwc" if create else "rw" if write else "ro"
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=10,
                                     isolation_level=None)) as conn:
            conn.execute("PRAGMA trusted_schema=OFF")
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='seal'").fetchone():
                if existed or not create or conn.execute("SELECT 1 FROM sqlite_master").fetchone():
                    raise Problem("Journal incompatible ou tronqué")
                initialize(conn)
            book = Book(conn)
            triggers = {x[0] for x in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
            if triggers != {"immutable_update", "immutable_delete"}:
                raise Problem("Protections du journal altérées")
            yield book
            conn.commit()
    except (sqlite3.Error, json.JSONDecodeError) as err:
        raise Problem("Journal illisible, occupé ou modifié. Aucune opération confirmée.") from err


def select(obj, fields):
    return {k: obj[k] for k in fields.split() if k in obj}


def frozen_basis(basis):
    """Keep useful dated references without carrying through arbitrary extra fields."""
    out = select(basis, "status date base quote price_unit conversion_bps")
    terms = ("source checked review_as_of effective_from effective_until consulted_on next_review "
             "version scope excluded issues")
    from basis import REVIEW_FIELDS
    out["fees"] = select(basis["fees"], terms + " family snapshot_version consultation_basis "
                         + " ".join(REVIEW_FIELDS))
    out["tax"] = select(basis["tax"], terms + " jurisdiction per_leg_bps cap_per_leg_base "
                        "buy_levy_bps sell_levy_bps personal_tax_modelled")
    for k in ("fx_entry", "fx_exit"):
        out[k] = select(basis[k], "as_of source issues per_base")
    for k in ("limits", "execution"):
        out[k] = select(basis[k], "as_of issues")
    return out


def freeze(doc):
    """Keep the plan and public references only. No raw news, paths, observations or user notes."""
    from common import minutes
    from history_check import method_evidence

    curve = doc["curve"]
    times, n = curve["clock"], len(curve["closes"])
    if (not 0 < n < len(times) or times[n - 1] != doc["at"] or times[-1] != doc["until"]
            or any(minutes(y) - minutes(x) < 5 for x, y in zip(times, times[1:]))
            or abs(curve["closes"][-1] - doc["levels"]["entry"]) > doc["model"]["tick"] * .500001 + 5e-9):
        raise Problem("Entrée de clôture ou horloge incohérente")
    plan = {k: doc[k] for k in ("id", "version", "paper_only", "synthetic", "provenance", "symbol",
                                "date", "at", "until", "timezone", "window_hash", "levels", "method",
                                "funding", "costs", "state", "blocks", "cautions", "execution", "model")}
    plan["symbol"] = code(plan["symbol"])
    plan["provenance"] = select(doc["provenance"], "prices assumptions")
    plan["levels"] = select(doc["levels"], "entry stop target")
    plan["model"] = select(doc["model"], "seed block opening_bars reward tick paths validation_paths")
    plan["execution"] = select(doc["execution"], "entry_volume_state capacity")
    plan["funding"] = select(doc["funding"], "entry_convention quantity max_fill_quantity cash_after_reserve "
                             "max_investment risk_budget daily_remaining committed_risk capital_base "
                             "capital_ceiling held_cash held_loss risk_pct")
    plan["sizing"] = {k: doc["sizing"][k] for k in ("basis", "passive", "quantity", "fees_checked_for",
                                                    "target_net", "stop_net", "gap_5_net", "break_even_limit",
                                                    "break_even_market", "break_even_win_rate")}
    plan["sizing"]["basis"] = frozen_basis(doc["sizing"]["basis"])
    plan["data"] = {k: doc["data"][k] for k in ("source", "timing", "last_closed", "from", "through")}
    plan["data"]["coverage"] = {k: doc["data"]["coverage"].get(k) for k in (
        "calendar_source", "calendar_as_of", "calendar_status", "adjustment", "price_unit")}
    plan["news_status"] = doc["evidence"]["status"]
    plan["method_evidence"] = method_evidence(doc["history"], plan["provenance"])
    plan["closes_after_cut"] = times[n:]
    return plan


def rationale(action, hypothesis, invalidation, reason):
    if action == "reject" and not hypothesis and not invalidation:
        hypothesis = invalidation = "not_recorded"
    elif hypothesis not in HYPOTHESES or HYPOTHESES[hypothesis] != invalidation:
        raise Problem("Préciser l’hypothèse et son invalidation avant de retenir un scénario")
    if action == "reject" and reason is None:
        reason = "user_declined"
    if reason not in REASONS or (action == "accept") != (reason == "rule_test"):
        raise Problem("Motif anonyme incompatible avec la décision")
    return {"hypothesis": hypothesis, "invalidation": invalidation, "reason": reason}


def rejected_plan(book, plan, replaces):
    """Freeze the hypothetical reservation under the same lock as the refusal."""
    try:
        projection = book.portfolio(plan, replaces)
    except Problem:
        # Even with an incompatible session or chronology the user can decline.
        # The unavailable balance must never be treated as an empty portfolio.
        projection = None
    blocks = list(dict.fromkeys(plan["blocks"] + (projection["blocks"] if projection else [])))
    state = "BLOCK" if blocks else plan["state"] if projection else "UNKNOWN"
    context = {
        "status": "known" if projection else "unavailable",
        "head": book.head, "events": len(book.stamps),
        "individual_state": plan["state"], "individual_blocks": plan["blocks"],
        "state_with_journal": state if projection else None, "projection": projection,
    }
    return {**plan, "state": state, "blocks": blocks, "decision_context": context}


def record(folder, doc, action, hypothesis, invalidation, reason, replaces):
    notes = rationale(action, hypothesis, invalidation, reason)
    plan = freeze(doc)
    key = identifier(doc["id"])
    if (location(folder).parent / (key + ".json")).exists():
        raise Problem("Ancienne décision présente. Ne pas dupliquer une décision.")
    if replaces is not None:
        identifier(replaces)
    with transaction(folder, write=True, create=replaces is None) as book:
        if key in book.entries:
            raise Problem("Décision déjà enregistrée")
        revision = 1
        if replaces:
            old = book.entry(replaces)
            if (old["status"] not in ("open", "rejected") or book.sealed(old)
                    or any(old["plan"][k] != plan[k] for k in ("symbol", "date", "timezone"))
                    or (old["status"] == "open" and old["plan"]["at"] != plan["at"])
                    or old["plan"]["at"] > plan["at"]):
                raise Problem("Révision incompatible, déjà remplacée ou suivi commencé")
            revision = old["revision"] + 1
        if action == "accept":
            from paper import freshness

            if freshness(doc):
                raise Problem("Signal périmé ou hypothèses à revoir lors de la réservation")
            projection = book.portfolio(plan, replaces)
            prior = book.unrevised_refusal(opportunity_keys(plan), replaces)
            if prior:
                raise Problem(f"Refus initial actif pour cette occasion et cette règle. Révision requise · --replaces {prior}")
            if projection["blocks"]:
                from engine import REASONS as MESSAGES
                raise Problem("BLOCK · " + " · ".join(MESSAGES[k] for k in projection["blocks"]))
        else:
            plan = rejected_plan(book, plan, replaces)
        event = {"id": key, "symbol": plan["symbol"], "plan": plan, "action": action,
                 "revision": revision, "replaces": replaces, **notes}
        book.append({**event, "opportunity": book.opportunity(event)})
        return {**book.receipt(key), **book.entry(key)}


def cancel(folder, key, reason):
    if reason not in REASONS - {"rule_test"}:
        raise Problem("Motif d’annulation inconnu")
    with transaction(folder, write=True) as book:
        entry = book.entry(key)
        if entry["status"] == "cancelled":
            return book.receipt(key, False)
        if entry["status"] != "open" or book.sealed(entry):
            raise Problem("Aucune réservation annulable avant observation")
        book.append({"action": "cancel", "id": key, "reason": reason})
        return book.receipt(key)


def close_unknown(folder, key, anchor):
    """Archive an unresolved paper case explicitly, never cancel or book its outcome."""
    with transaction(folder, write=True) as book:
        entry = book.entry(key)
        book.check_head(anchor, entry.get("administrative"))
        changed = entry["status"] != "unresolved"
        if changed:
            hold = active_funding(entry["plan"])
            book.append({"action": "close_unknown", "id": key, "head_before": book.head,
                         "held_cash": hold["held_cash"], "held_loss": hold["held_loss"]})
        return {**book.receipt(key, changed), "status": entry["status"], "administrative": entry["administrative"]}


def ledger(folder, key=None, anchor=None):
    with transaction(folder) as book:
        if anchor is not None and identifier(anchor) not in book.stamps:
            raise Problem("Empreinte de référence absente. Journal tronqué ou remplacé.")
        summary = {k: [] for k in ("open", "closed", "rejected", "cancelled", "revised", "variants", "unresolved")}
        for eid, value in book.entries.items():
            status = value["status"]
            if status == "rejected" and value["opportunity"]["role"] != "initial":
                status = "variants"
            summary[status].append(eid)
        entry = book.entry(key) if key is not None else None
        doc = {**book.receipt(key, False), **summary, "history": book.history, "entry": entry}
        if entry and entry["action"] == "accept":
            doc["session_balance"] = book.portfolio(day=entry["plan"]["date"])
        return doc


def preview(folder, card, keys=None):
    with transaction(folder) as book:
        key = card.get("id")
        if key in book.entries:
            status = book.entries[key]["status"]
            balance = book.portfolio() or envelope(card["funding"], [])
            reason = "already_open" if status == "open" else "already_decided"
            return {**balance, "blocks": [*balance["blocks"], reason]}
        projection = book.portfolio(card)
        if keys and (prior := book.unrevised_refusal(keys)):
            projection["blocks"].append("revision_required")
            projection["required_replacement"] = prior
        return projection
