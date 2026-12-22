"""Private, read-only catalogue review. Local deadlines are policy choices, never provider promises."""

from collections import Counter
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path
import re

from basis import public_source, terms, validate_dates
from common import RELEASE, Problem, code, digest, iso, number, strictly_json, verify_keys
from fee_trials import equity_costs, replays, text
from local_html import clean, fr, output, page, panel, table
from pricing import catalogue, quote_asset
from spot_cash import decimal, fee_number

META = ("name", "scope", "note", "url", "consulted_on", "consultation_basis", "effective_from",
        "effective_until", "version", "snapshot_version", "next_review", "excluded")
STATUS = {"due": "À relire", "soon": "Sous sept jours", "pending": "À suivre"}


def register(sub):
    p = sub.add_parser("fee-review", help="Comparer des tarifs locaux et préparer une liste de relecture privée")
    p.add_argument("--as-of", required=True, help="Date de revue AAAA-MM-JJ")
    source = p.add_mutually_exclusive_group()
    source.add_argument("--demo", action="store_true", help="Modification fictive du minimum sur une copie")
    source.add_argument("--candidate", type=Path, help="Copie locale proposée au format trade-fees/2")
    for option in ("policy", "cases", "previous", "out"):
        p.add_argument("--"+option, type=Path)


def label(x, limit=500):
    if not isinstance(x, str) or not x.strip() or len(x) > limit or any(ord(c) < 32 for c in x):
        raise Problem("Libellé de barème incorrect")


def key(x):
    if not isinstance(x, str) or code(x) != x or x == "CUSTOM":
        raise Problem("Identifiant de barème invalide")
    return x


def index(book, as_of):
    fields = ("schema", "checked", "sources", "equity", "spot")
    verify_keys(book, fields, fields)
    if (book["schema"] != "trade-fees/2" or iso(book["checked"]) > as_of
            or not isinstance(book["sources"], dict) or not 1 <= len(book["sources"]) <= 500):
        raise Problem("Version, sources ou date du catalogue incompatibles avec la revue")
    for k, ref in book["sources"].items():
        key(k)
        verify_keys(ref, (*META, "fx_bps"), META)
        validate_dates(ref)
        if iso(ref["consulted_on"]) > book["checked"] or not iso(ref["next_review"]):
            raise Problem("Date de consultation incompatible")
        for field in ("name", "scope", "note", "consultation_basis", "snapshot_version"):
            label(ref[field])
        if ref["version"] is not None:
            label(ref["version"])
        if (not isinstance(ref["excluded"], list) or not all(isinstance(s, str) and
                re.fullmatch(r"[a-z0-9_]{1,40}", s) for s in ref["excluded"])):
            raise Problem("Liste de frais exclus incorrecte")
        known = catalogue()["sources"].get(k, {}).get("url")
        if not ref["url"] or (ref["url"] != known and not public_source(ref["url"])):
            raise Problem("Référence publique ou fictive explicite requise")
        if "fx_bps" in ref:
            if type(ref["fx_bps"]) not in (int, float):
                raise Problem("Marge de change invalide ou de précision non prise en charge")
            number(ref["fx_bps"], minimum=0, maximum=1000)
    result = {}
    for lane in ("equity", "spot"):
        if not isinstance(book[lane], list) or len(book[lane]) > 2000:
            raise Problem("Liste de barèmes invalide ou trop grande")
        for row in book[lane]:
            fields = ("id", "tier", "source", *(("market", "quote", "fee") if lane == "equity"
                                               else ("maker", "taker", "quotes")))
            verify_keys(row, fields, fields)
            identifier = key(row["id"])
            if identifier in result or key(row["source"]) not in book["sources"]:
                raise Problem("Barème en double ou sans source")
            label(row["tier"])
            if lane == "equity":
                label(row["market"])
                equity_costs(row)
            else:
                quotes = row["quotes"]
                if (not isinstance(quotes, list) or not all(isinstance(x, str) and quote_asset(x) == x
                        and x.isalnum() and 2 <= len(x) <= 12 for x in quotes) or len(set(quotes)) != len(quotes)):
                    raise Problem("Unités de cotation au comptant invalides")
                for role, low in (("maker", -100), ("taker", 0)):
                    decimal(row[role], role, low, 1000)
            result[identifier] = (lane, row)
    return result


def spot_rates(book, old, new):
    """Compare exact values. Equivalent decimal spellings reuse the original representation."""
    rates = []
    for row in book["spot"]:
        key, copy = row["id"], dict(row)
        for role in ("maker", "taker"):
            value = D(str(row[role]))
            if key in old and old[key][0] == "spot" and value == D(str(old[key][1][role])):
                copy[role] = old[key][1][role]
            elif value == int(value):
                copy[role] = int(value)
            else:
                copy[role] = float(value) if D(str(float(value))) == value else text(value)
        rates.append(copy)
        new[key] = ("spot", copy)
    return {**book, "spot": rates}


def changes(group, identifier, a, b, prefix=""):
    if a == b:
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(a.keys() | b.keys()):
            yield from changes(group, identifier, a.get(k), b.get(k), prefix+"."+k if prefix else k)
    else:
        yield dict(group=group, id=identifier, field=prefix or "record", before=a, after=b)


def deadlines(book, rows, day, policy):
    if not isinstance(policy, dict) or set(policy).difference(book["sources"]):
        raise Problem("Fréquence attendue pour chaque identifiant de source connu")
    counts = Counter(row["source"] for _, row in rows.values())
    spot = {r["source"] for k, r in rows.values() if k == "spot"}
    result = {}
    for k, ref in sorted(book["sources"].items()):
        cadence = policy.get(k, 30 if k in spot else 90)
        if type(cadence) is not int or not 1 <= cadence <= 365:
            raise Problem("Fréquence de revue de 1 à 365 jours attendue")
        planned = date.fromisoformat(ref["consulted_on"]) + timedelta(days=cadence)
        deadline = min(planned, date.fromisoformat(ref["next_review"]))
        if ref["effective_until"]:
            deadline = min(deadline, date.fromisoformat(ref["effective_until"]))
        remaining = (deadline-date.fromisoformat(day)).days
        state = "due" if remaining <= 0 else "soon" if remaining <= 7 else "pending"
        result[k] = dict(tariffs=counts[k], cadence_days=cadence, due=deadline.isoformat(), days_left=remaining,
                         status=state, consulted_on=ref["consulted_on"], next_review=ref["next_review"],
                         effective_from=ref["effective_from"], effective_until=ref["effective_until"],
                         version=ref["snapshot_version"], source=ref["url"],
                         issues=terms(ref, day, today=day)["issues"])
    return result


def history(prior, day):
    if prior is None:
        return []
    if (not isinstance(prior, dict) or prior.get("schema") != "trade-fee-review/1"
            or prior.get("activated") is not False or prior.get("automated") is not False
            or prior.get("id") != digest({k: v for k, v in prior.items() if k != "id"})
            or not isinstance(prior.get("history"), list)):
        raise Problem("Revue antérieure non reconnue ou modifiée")
    result = prior["history"] + [dict(as_of=prior["as_of"], review_id=prior["id"],
                                     active_digest=prior["active_digest"], candidate_digest=prior["candidate_digest"])]
    if len(result) > 500:
        raise Problem("Conserver une archive séparée des revues")
    first = ""
    for item in result:
        names = ("review_id", "active_digest", "candidate_digest")
        verify_keys(item, (*names, "as_of"), (*names, "as_of"))
        if (not first <= iso(item["as_of"]) <= day
                or any(not isinstance(item[k], str) or not re.fullmatch("[a-f0-9]{64}", item[k]) for k in names)):
            raise Problem("Historique des versions incorrect")
        first = item["as_of"]
    return result


def review(day, candidate=None, *, demo=False, policy=None, cases=None, previous=None):
    today = iso(day)
    active = catalogue()
    if demo:
        candidate = deepcopy(active)
        x = next(r for r in candidate["equity"] if r["id"] == "SAXO-BE-NASDAQ-BRONZE")
        x["fee"]["minimum_quote"] *= 2
    proposed = active if candidate is None else candidate
    old, new = index(active, today), index(proposed, today)
    proposed = spot_rates(proposed, old, new)
    if policy is None:
        policy = {}
    if not isinstance(policy, dict) or set(policy).difference(active["sources"], proposed["sources"]):
        raise Problem("Source inconnue pour la fréquence de relecture")
    due = deadlines(active, old, today, {k: v for k, v in policy.items() if k in active["sources"]})
    diffs, changed, affected = [], set(), set()
    diffs.extend(changes("catalogue", "CATALOGUE", active["checked"], proposed["checked"], "checked"))
    for k in sorted(active["sources"].keys() | proposed["sources"].keys()):
        a, b = active["sources"].get(k), proposed["sources"].get(k)
        if a != b:
            changed.add(k)
            diffs.extend(changes("source", k, a, b))
    for k in sorted(old.keys() | new.keys()):
        left, right = old.get(k), new.get(k)
        if left and right and left[0] != right[0]:
            raise Problem("Un identifiant ne peut pas changer de catégorie d’actif")
        if left != right or any(x and x[1]["source"] in changed for x in (left, right)):
            affected.add(k)
            diffs.extend(changes((left or right)[0], k, left[1] if left else None, right[1] if right else None))
    results, skipped = replays(old, new, affected, cases if cases is not None else [],
                               sources=(active["sources"], proposed["sources"]), day=today)
    checks = [
        "Relire la source, la date d’effet et les conditions du barème sur une copie autorisée.",
        "Vérifier la place, les unités, les paliers, le change, les taxes et les coûts exclus.",
        "Rapprocher chaque cas touché et chaque changement de signe avant toute décision distincte.",
    ]
    doc = dict(schema="trade-fee-review/1", version=RELEASE, paper_only=True, private=True,
               synthetic=demo or any(s["url"] == "SYNTHETIC" for s in proposed["sources"].values()),
               activated=False, automated=False, requires_review=True, as_of=today,
               active_digest=digest(active), candidate_digest=digest(proposed), sources=due,
               candidate_sources=deadlines(proposed, new, today, {k: v for k, v in policy.items()
                                                                if k in proposed["sources"]}),
               active_checked=active["checked"], candidate_checked=proposed["checked"],
               affected=sorted(affected), changes=diffs, replays=results, checklist=checks,
               history=history(previous, today),
               counts=dict(schedules=len(old), candidate_schedules=len(new), affected=len(affected),
                           replays=len(results), sign_changes=sum(x["sign_changed"] is True for x in results),
                            fx_evaluated=sum(x["fx"]["status"] == "evaluated" for x in results),
                            fx_not_applicable=sum(x["fx"]["status"] == "not_applicable" for x in results),
                            fx_unassessed=sum(x["fx"]["status"] in ("not_evaluated", "unavailable") for x in results),
                           unaffected_cases=skipped, due=sum(x["status"] == "due" for x in due.values())))
    doc["id"] = digest(doc)
    return doc


def schedule_rows(sources):
    order = sorted(sources.items(), key=lambda t: (t[1]["due"], t[0]))
    rows = [(k, v["tariffs"], v["consulted_on"], v["cadence_days"], v["due"], STATUS[v["status"]])
            for k, v in order]
    details = [(k, v["version"], v["effective_from"], v["effective_until"], v["source"]) for k, v in order]
    return (table(("Source", "Tarifs", "Consultation", "Jours", "À relire le", "État"), rows)
            + "<details><summary>Références locales et dates d’effet connues</summary>"
            + table(("Source", "Version locale", "Début", "Fin", "Adresse déclarée"), details)+"</details>")


def render(doc):
    n = doc["counts"]
    label = "ESSAI FICTIF" if doc["synthetic"] else "SOURCE LOCALE"
    intro = (f"Barèmes concernés · {n['affected']} sur un catalogue initial de {n['schedules']}. "
             f"Cas recalculés · {n['replays']}. Changements de signe · {n['sign_changes']}. "
             f"Change mesuré sur {n['fx_evaluated']} cas, non évalué sur {n['fx_unassessed']} "
             f"et sans objet sur {n['fx_not_applicable']}. "
             "La grille active reste inchangée.")
    body = panel("Relecture manuelle requise", "<ol>"+"".join(
        f"<li>{clean(x)}</li>" for x in doc["checklist"])+"</ol>")
    if doc["changes"]:
        body += panel("Différences proposées", table(("Référence", "Champ", "Actif", "Proposé"),
                      [(x["id"], x["field"], x["before"], x["after"]) for x in doc["changes"]]))
    if doc["replays"]:
        rows, flows = [], []
        for i, x in enumerate(doc["replays"], 1):
            case, left, right = x["case"], x["before"] or {}, x["after"] or {}
            spec = f"{fr(case['quantity'])} × {fr(case['entry'])} → {fr(case['exit'])} {x['quote']}"
            if "buy" in case:
                qty = [fr(v.get("sell_quantity")) or "indisponible" for v in (left, right)]
                spec += f" · {case['buy']} / {case['sell']} · quantité à la sortie {qty[0]} → {qty[1]}"
                for name, result in (("avant", left), ("après", right)):
                    if result:
                        spec += (f" · Résidu {name} {fr(result['remaining_quantity'])} unité(s), "
                                 f"valeur indicative {fr(result['remaining_value'])} {x['quote']}. "
                                 f"Net avec le solde valorisé {fr(result['net_with_marked_residual'])} {x['quote']}.")
            spec += " · " + x["notice"]
            if x["scope"] == "account":
                p, fx = case["profile"], x["fx"]
                spec += (f" Taux d’entrée {fr(p['per_base'])} et sortie {fr(p.get('exit_per_base') or p['per_base'])} "
                         f"{x['quote']}/{x['net_currency']} · {p.get('as_of') or 'hypothèse non datée'}.")
                spec += (f" Taxe par sens {fr(p['tax_bps'])} pb · glissement d’entrée {fr(p['slippage_bps'])} pb"
                         f" · écart total {fr(p.get('spread_bps', 0))} pb"
                         f" · prélèvements additionnels {fr(p.get('buy_levy_bps', 0))} et "
                         f"{fr(p.get('sell_levy_bps', 0))} pb. "
                         "Écart et prélèvements non fournis supposés nuls.")
                if fx["status"] == "evaluated":
                    spec += (f" Change par sens en points de base · {fr(left['fx_bps'])} → {fr(right['fx_bps'])}."
                             f" Écart de frais de change · {fr(fx['delta_cost'])} {x['net_currency']}.")
            if x["sign_changed"]:
                spec += " Changement de signe du net en liquidités."
            label_case = f"{i}. {x['tariff']}"
            for name, result in (("Active", left), ("Proposée", right)):
                if result and not x["generated"]:
                    costs = result.get("costs_excluding_residual", result["friction"])
                    flows.append([label_case, name, x["net_currency"], fr(result["entry_cost"]),
                                  fr(result["exit_credit"]), fr(result["gross"]), fr(costs),
                                  fr(result.get("remaining_value", 0)), fr(result["net"])])
            rows.append([label_case, spec, x["net_currency"], fr(left.get("net")), fr(right.get("net")), fr(x["delta_net"]),
                         fr(left.get("break_even")), fr(right.get("break_even"))])
        body += panel("Cas de contrôle fictifs", table(("Barème", "Quantité, prix et portée", "Devise du net", "Net avant", "Net après",
                      "Écart net", "Seuil avant", "Seuil après"), rows)+
                      "<small>Net en liquidités = encaissement de sortie − débit d’entrée, commissions comprises. "
                      "Tout solde fractionné reste détenu sans encaissement. "
                      "Seuils en devise de cotation. Fiscalité personnelle exclue. Hypothèses constantes entre les deux grilles. "
                      "Les cas non comparables restent indisponibles. Un changement de source ou de change "
                      "requiert également une relecture des hypothèses.</small>")
        if flows:
            body += panel("Flux des cas fournis", table(("Cas", "Grille", "Devise", "Débit", "Crédit",
                          "Brut", "Coûts", "Solde valorisé", "Net en liquidités"), flows) +
                          "<small>Net en liquidités = brut − coûts − solde valorisé. "
                          "Solde chiffré au prix de sortie, sans frais de revente éventuels. "
                          "Le détail des frais par sens figure dans le JSON.</small>")
    unknown_start = sum(v["effective_from"] is None for v in doc["sources"].values())
    unknown_end = sum(v["effective_until"] is None for v in doc["sources"].values())
    body += panel("Échéances du catalogue actif au "+doc["as_of"],
                  f'<p class="note">Sources arrivées à échéance · {n["due"]}. Début inconnu · {unknown_start}. '
                  f'Fin inconnue · {unknown_end}. Les tarifs peuvent être périmés.</p>'
                  "<p>Fréquence interne par source. La première échéance connue prévaut. "
                  "Une date de revue ne prouve aucune validité tarifaire.</p>"+schedule_rows(doc["sources"]))
    if doc["candidate_sources"] != doc["sources"]:
        body += panel("Échéances de la copie proposée", schedule_rows(doc["candidate_sources"]))
    prior = table(("Date", "Empreinte de la revue", "Empreinte de la proposition"),
                  [(x["as_of"], x["review_id"], x["candidate_digest"]) for x in doc["history"]])
    body += panel("Historique local", prior+f"<small>Empreinte de la revue actuelle · {clean(doc['id'])}</small>")
    return page("Revue des frais", label, intro, body)


def command(a):
    def read(path, *, exact=False):
        if path is None:
            return None
        data = strictly_json(path, parse_float=fee_number if exact else None)
        if data is None:
            raise Problem("Le fichier de revue fourni ne peut pas contenir null")
        return data
    doc = review(a.as_of, read(a.candidate, exact=True), demo=a.demo, policy=read(a.policy),
                 cases=read(a.cases, exact=True), previous=read(a.previous))
    return output(doc, a.out, "review", render)
