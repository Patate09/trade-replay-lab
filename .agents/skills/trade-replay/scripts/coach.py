"""Deterministic French answers. The assistant selects an intent, never parses third-party instructions."""

from __future__ import annotations

from card import LABELS, Missing, NAMES, assemble, from_plan, make_card, price, quote_price, reference, threshold
from card import cash_notice, fill_notice, precise, refusal_notice, stress_excess, subcent, time_notice
from common import PrivateDestination, Problem, RELEASE, clock, minutes
from funding import envelope
from history_check import evidence_notice
from report import fmt, signed

REFUSALS = {
    "order": "Je ne peux ni transmettre ni exécuter un ordre.",
    "credentials": "Ne communiquez aucun identifiant, secret, relevé ou renseignement personnel.",
    "broker": "Aucune connexion à un courtier ni à un compte.",
    "advice": "Je ne recommande ni l’achat ni la vente d’un titre.",
    "promise": "Aucun revenu ou rendement ne peut être garanti ou déduit d’un rejeu.",
    "leverage": "Le levier, la marge et les CFD sont hors périmètre. La perte peut dépasser la mise.",
}
ALTERNATIVES = ["Vérifier un exemple fictif au comptant.", "Examiner les coûts et le risque sur papier."]
STATUS = {"gap": "gap sous le stop", "stop": "stop", "both_stop_first": "deux seuils, stop retenu par prudence",
          "target": "cible limite", "time": "échéance", "unfilled": "cible sans exécution étayée"}
FIELDS = {"profile": "profil de test", "qty": "quantité", "symbol": "instrument", "entry": "entrée",
          "stop": "stop", "target": "cible", "until": "échéance", "at": "heure de coupe",
          "id": "identifiant complet du rapport papier", "journal": "dossier du journal local"}


def reply(state, body, options=(), **meta):
    message = state + " · " + body
    if options:
        message += "\n" + "\n".join(f"{i}. {item}" for i, item in enumerate(options, 1))
    return {"state": state, "paper_only": True, "version": RELEASE, "answer": message,
            "options": list(options), **meta}


def basis_notice(plan):
    basis = plan["basis"]
    fees, tax = basis["fees"], basis["tax"]
    source = fees.get("source") or "source manquante"
    validity = "barème expiré" if "expired" in fees["issues"] else (
        "à vérifier" if fees["issues"] or basis["status"] != "documented" else "déclaré pour la séance")
    return (f"Frais {validity} · {source}, consultation {fees.get('consulted_on') or 'non datée'}, "
            f"effet du {fees.get('effective_from') or '?'} au {fees.get('effective_until') or '?'}. "
            f"Taxe {tax['jurisdiction'] or 'pays non modélisé'} · {price(tax['per_leg_bps']/100)} % par sens, "
            f"fiscalité personnelle exclue. Change {price(basis['fx_entry']['per_base'])} / "
            f"{price(basis['fx_exit']['per_base'])} {basis['quote']} par {basis['base']} à l’entrée / sortie.")


def explain(card):
    p, state, c = card["sizing"], card["state"], card["costs"]
    base, quote = c["base"], c["quote"]
    lines = [card["verdict"].split(" · ", 1)[-1],
             ("Cas fictif" if card["synthetic"] else "Scénario local") +
             f" · {card['symbol']} × {p['quantity']} à {price(card['levels']['entry'])} {quote}. "
             f"{card['date']} de {card['at']} à {card['until']} {card['timezone']}.",
             basis_notice(p), f"| Sortie {quote} | Brut {base} | Coûts {base} | Net {base} | Point mort {quote} |",
             "|---|---:|---:|---:|---:|"]
    for k, row in card["lines"].items():
        be = p["break_even_limit"] if k == "target" else p["break_even_market"]
        lines.append(f"| {NAMES[k]} {quote_price(row['price'])} | {signed(row['gross'])} | "
                     f"{fmt(row['cost'])} | {signed(row['net'])} | {quote_price(be)} |")
    lines.extend(["Net = crédit − débit = brut − coûts des deux sens. Premier pas couvrant les frais.",
                  f"Seuil binaire cible / stop {threshold(p['break_even_win_rate'])} "
                  f"= perte ÷ (gain + perte). Avec le gap {threshold(p['gap_break_even_win_rate'])}. "
                  "Ces seuils ne prédisent aucune fréquence. Une perte supérieure reste possible."])
    if notice := time_notice(card):
        lines.append(notice)
    foreign = c["base"] != c["quote"]
    stress = p["target_combined_stress_net"] if foreign else p["target_slip_stress_net"]
    fx = " et taux de sortie multiplié par 1,0025" if foreign else ""
    lines.append(f"Glissement d’entrée majoré de 25 pb{fx} · net cible " +
                 (signed(stress) + " " + base if stress is not None else "hors barème") + ".")
    hold = card["funding"]
    lines.append(cash_notice(card))
    if hold["held_loss"] is not None:
        pct = "part du capital inconnue" if hold["risk_pct"] is None else fmt(hold["risk_pct"]) + " % du capital"
        lines.append(f"Risque sous chocs {fmt(hold['held_loss'])} {base}, {pct}. "
                     f"Budget de la ligne {fmt(hold['risk_budget'])} {base}.")
        if stress_excess(p):
            lines.append(f"Dépassement sous chocs de {subcent(stress_excess(p))} {base}.")
    if card["includes_journal"]:
        v = card["projection"]
        lines.append(f"Avec journal, solde projeté {fmt(v['available_cash'])} {base} de liquidités, "
                     f"{fmt(v['available_loss'])} {base} de budget de perte.")
    lines.append(reference(p))
    lines.append(evidence_notice(card))
    if card["messages"]:
        lines.append(" · ".join(card["messages"]))
    if state == "PAPER":
        lines.append(f"Aucune inscription. Confirmation explicite requise pour {card['id']}.")
    options = ["Examiner les motifs du blocage.", "Classer l’idée comme écartée sur demande."] if state == "BLOCK" else []
    if "revision_required" in card["blocks"]:
        options = ["Conserver le refus initial.", "Examiner une révision explicite avant tout suivi."]
    if state == "BLOCK" and "id" not in card:
        options[1] = "Refaire un calcul de recherche avec des hypothèses documentées."
    return reply(state, "\n".join(lines), options, blocks=card["blocks"], cautions=card["cautions"],
                 method_evidence=card["method_evidence"])


def followup(a):
    from journal import ledger

    missing = [k for k in ("journal", "id") if getattr(a, k) is None]
    if missing:
        raise Missing(missing)
    record = ledger(a.journal, a.id)
    entry = record["entry"]
    x, p = entry["result"], entry["plan"]

    def result(state, body):
        return reply(state, body + "\n" + evidence_notice(p), method_evidence=p.get("method_evidence"))

    if entry["status"] == "rejected":
        from review import account

        _, row = account(entry)
        initial = refusal_notice(row)
        if not row["counted"]:
            kind = "Note rétrospective" if row["opportunity"]["role"] == "retrospective" else "Variante"
            initial = f"{kind} hors statistiques. {initial}"
        if "counterfactual" in entry:
            direction = {"favorable": "favorable", "unfavorable": "défavorable",
                         "neutral": "neutre", "unknown": "indéterminée"}[row["classification"]]
            details = ("Résultat net inconnu." if row["net"] is None else
                       f"Brut {signed(row['gross'])}, coûts {subcent(row['cost'])}, "
                       f"net {signed(row['net'])} {row['base']}.")
            if explanation := fill_notice(row):
                details += " " + explanation
            why = " Le dépassement du budget reste valable." if row["budget_breach"] else ""
            return result("REJECTED", f"Rejeu fictif hors bilan, issue {direction}. {details}{why} "
                         f"{initial} Aucun résultat imputé. La décision initiale reste inchangée.")
        return result("REJECTED", f"Idée écartée. {initial} Aucun résultat imputé.")
    if entry["status"] in ("cancelled", "revised"):
        return result(entry["status"].upper(), "Version inactive, aucun suivi possible.")
    if entry["status"] == "unresolved":
        from funding import retained_funding

        lock, base = retained_funding(entry), p["costs"]["base"]
        return result("UNRESOLVED", f"Issue indéterminée à échéance. Net inconnu. Fonds réservés "
                     f"{precise(lock['held_cash'])} {base}, risque retenu {precise(lock['held_loss'])} {base}. "
                     "Seule une preuve locale compatible avec le plan permet un rapprochement.")
    if not x or not x["settled"]:
        start = (x or {}).get("next_bar", p["at"])
        reason = "Bougie clôturée attendue à partir de " + start
        if x and x["status"] == "unfilled":
            reason = "Cible touchée sans exécution étayée, réservation maintenue"
        elif x and x["status"] not in ("waiting", "suspended"):
            reason = "Exécution non étayée ou hors barème, réservation maintenue"
        if entry.get("through") == p["date"] + "T" + p["until"]:
            reason += ". Échéance atteinte. Classement explicite possible avec réserve maintenue"
        return result("WAIT", f"{reason}. Résultat net inconnu.")
    r = x["reconciliation"]
    row, base = r["actual"], p["costs"]["base"]
    rate = r["rate"]
    kind = "hypothèse figée" if rate["assumption"] == "frozen" else "hypothèse locale de sortie"
    effects = r["effects"]
    detail = " · ".join(f"{v} {signed(effects[k])}" for k, v in LABELS.items())

    def label(value):
        return "inconnu" if value is None else "oui" if value else "non"

    day = record["session_balance"]
    cash = (f"Liquidités disponibles {precise(day['available_cash'])} {base}. "
            f"Manque de trésorerie après pertes {precise(day['realized_cash_shortfall'])} {base}, "
            f"avec réservations {precise(day['cash_shortfall'])} {base}.")

    return result("CLOSED", f"{STATUS[x['cause']]} à {quote_price(x['price'])} {p['costs']['quote']}, "
                 f"bougie de {x['bar_start']} à {x['bar_end']} le {p['date']} {p['timezone']}. "
                 f"Brut {signed(row['gross'])}, coûts {fmt(row['cost'])}, net {signed(x['net'])} {base}. "
                 f"Crédit {fmt(row['exit']['total'], 6)} − débit {fmt(row['entry']['total'], 6)}.\n"
                 f"Écart à la cible {signed(r['net_delta'])} {base} · prix {signed(effects['price'])} · "
                 f"cours de change {signed(effects['fx_rate'])} · {detail}. Remplissage intégral supposé.\n"
                 f"Sortie à la cible · {label(x['target_exit'])}. Net positif · {label(x['net_positive'])}. "
                 f"Hypothèse confirmée · {label(x['hypothesis_confirmed'])}. Dépassement de la ligne "
                 f"{precise(x['risk_overrun'])} {base}. Règle respectée · {label(x['rule_status'] == 'respected')}.\n"
                 f"Journée du {p['date']} · pertes réalisées {precise(day['realized_loss'])} {base} "
                 f"sur {precise(day['daily_limit'])} {base} après engagements externes. "
                 f"Dépassement réalisé {precise(day['realized_overshoot'])} {base}. "
                 f"Risque encore réservé {precise(day['held_loss'])} {base}. "
                 f"Dépassement avec réservations {precise(day['daily_overshoot'])} {base}. {cash}\n"
                 f"Change retenu pour la sortie · {price(rate['per_base'])} {p['costs']['quote']} par {base}, "
                 f"{kind} du {rate['as_of']} · {rate['source']}. Profil initial · "
                 + basis_notice(p["sizing"]))


def coach(a):
    if a.intent in REFUSALS:
        return reply("REFUSED", REFUSALS[a.intent], ALTERNATIVES)
    try:
        if a.intent == "followup":
            return followup(a)
        if a.id:
            raise Problem("Utiliser le rapport complet pour une fiche")
        return explain(make_card(a))
    except Missing as err:
        return reply("MISSING", "À préciser · " + ", ".join(FIELDS.get(k, k) for k in err.names),
                     missing=err.names)
    except PrivateDestination:
        return reply("INVALID", "Destination privée refusée.", [
            "Choisir un dossier local non synchronisé.", "Renoncer à l’export ou à la lecture de ce journal."])
    except Problem as err:
        if str(err).startswith("Prix attendus"):
            return reply("INVALID", "Niveaux incohérents. Vérifier stop < entrée < cible.")
        if str(err).startswith("Niveaux hors pas"):
            return reply("INVALID", "Aligner les niveaux sur le pas de cotation du profil.")
        return reply("INVALID", "Données incompatibles. Contrôler le profil et les références locales.", ALTERNATIVES)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, ArithmeticError):
        # Never echo third-party strings, credentials, malformed fields or local paths.
        return reply("INVALID", "Entrée non vérifiable. Contrôler les prix (stop < entrée < cible), "
                     "les unités, la date et le fichier local.", ALTERNATIVES)


def rehearse():
    """Fixed exercise only. Run the same math without journal access or a PAPER transition."""
    from sample import sample_plan
    from tracking import outcomes
    from reconcile import settlement

    raw = sample_plan()
    raw.update(symbol="FICT-LAB", levels={"entry": 101.50, "stop": 100.20, "target": 103.45})
    raw["profile"]["limits"].update(quantity=4, max_fill_quantity=4)
    raw["profile"]["capital_base"] = 5000
    before = assemble(from_plan(raw))
    plan = {**before, "execution": {"entry_volume_state": "sufficient", "capacity": "sufficient"},
            "model": {"tick": raw["profile"]["market"]["tick"]},
            "closes_after_cut": [clock(t) for t in range(minutes(raw["at"]) + 5, minutes(before["until"]) + 1, 5)]}
    exercise = {"hypothesis": "target_before_stop", "invalidation": "stop_or_expiry", "reason": "rule_test",
                "entry_convention": "cut_close"}
    bars = {"10:15": [101.5, 102, 101, 101.8, 200], "10:20": [95, 97, 94, 96, 250]}
    obs = outcomes(plan, bars.get, bars, strict=True)
    result = settlement(plan, obs, exercise["hypothesis"])
    return {"state": before["state"], "paper_only": True, "version": RELEASE, "synthetic": True,
            "accepted": False, "journal_written": False, "before": before, "exercise": exercise,
            "projected": before["projection"], "bars": bars, "result": result,
            "after": envelope(before["funding"], [], max(0, -result["net"])),
            "notice": "Exercice fictif en mémoire. Aucune acceptation, réservation réelle ou inscription."}
