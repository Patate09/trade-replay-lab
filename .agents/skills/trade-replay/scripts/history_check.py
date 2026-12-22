"""Reconcile saved ORB totals, labels and dated cash flows. Raw bars are required to rerun the model."""

from collections import Counter

from common import Problem, digest, iso, minutes
from economics import NET_EPSILON
from financing import budget, cost_fields, execution_diagnostic, snapshot_issues, summarize_cases
from reconcile import line
from simulation import LABELS, from_stop, history_totals, observed_value
from validation import POLICY, check_summary


def replay_origins(origins, facts, history):
    """A synthetic calendar or a fictional dated profile also makes the analysis illustrative."""
    snapshots = history["fundable"]["cases"] if history is not None else ()
    if facts["calendar"]["synthetic"] or any(row.get("synthetic") for row in snapshots):
        return dict(origins, assumptions="synthetic")
    return origins


def method_evidence(history, origins, *, pretrade=False):
    """Separate paper eligibility from the scope of the historical diagnostic."""
    synthetic = "synthetic" in origins.values()
    nature = ("Exercice fictif" if synthetic else "Origine des cours à vérifier"
              if origins["prices"] == "unknown" else "Cours historiques déclarés")
    proof = dict(mode="pretrade" if pretrade else "manual", synthetic=synthetic, status="not_evaluated",
                 signals=None, theoretical_priced=None, fundable=None, fundable_priced=None,
                 fundable_assumed=None, fundable_unconfirmed=None, fundable_missed_target=None,
                 unsupported_price_losses=None, missing_profiles=None, validation_n=None, favorable=False)
    if history is None:
        kind = "Calcul préalable" if pretrade else "Niveaux manuels"
        detail = f"{kind}, aucun historique de règle évalué."
    else:
        assessment = history["validation"]["assessment"]
        eligible, execution = history["fundable"], history["fundable_execution"]
        n = len(history["signals"])
        proof.update(mode="expanding", signals=n, theoretical_priced=len(history["trades"]),
                     fundable=eligible["n"], fundable_priced=eligible["priced"],
                     fundable_assumed=execution["assumed"], fundable_unconfirmed=execution["unconfirmed"],
                     fundable_missed_target=execution["missed_target"],
                     unsupported_price_losses=execution["unsupported_price_results"]["negative_net"],
                     missing_profiles=eligible["reasons"].get("no_snapshot", 0),
                     validation_n=assessment["n"], status=assessment["status"])
        detail = (f"{n} signaux théoriques, dont {proof['theoretical_priced']} chiffrés aux frais du scénario. "
                  f"Cas finançables selon les profils disponibles · {proof['fundable']} sur {n}, "
                  f"dont {proof['fundable_priced']} chiffrés. "
                  if n else "Aucun signal théorique à examiner. ")
        if proof["fundable"]:
            detail += (f"Sorties chiffrées compatibles avec les volumes d’entrée et de sortie · "
                       f"{execution['assumed']} sur {execution['considered']}. "
                       f"{execution['unconfirmed']} incertaines, dont {execution['missed_target']} cibles "
                       "sans volume suffisant établi. Aucune exécution prouvée. ")
        if proof["unsupported_price_losses"]:
            detail += (f"Pertes théoriques parmi les cas sans volume suffisant établi · "
                       f"{proof['unsupported_price_losses']}. Elles restent dans le bilan initial. ")
        if proof["missing_profiles"]:
            detail += (f"Profil daté absent pour {proof['missing_profiles']} signaux. "
                       "Leur financement reste inconnu. ")
        if proof["validation_n"]:
            label = "exploratoire" if proof["status"] == "exploratory" else "exploratoire non concluant"
            detail += (f"Test chronologique {label} sur {proof['validation_n']} dates de la série théorique. "
                       "Aucune période réservée.")
        else:
            detail += "Aucune date évaluée pour le test chronologique."
    proof["notice"] = f"{nature}. {detail} Étude sur papier uniquement, efficacité non établie."
    return proof


def evidence_notice(record):
    """An old journal did not store this information. Never invent zero counts."""
    proof = record.get("method_evidence")
    return proof["notice"] if proof else "Effectifs historiques non consignés, efficacité non établie."


def matches(actual, expected):
    if any(actual[k] != v for k, v in expected.items()):
        raise Problem("Détail et totaux historiques incohérents. Refaire le calcul.")


def check_priced(row, trade, assumptions, model):
    from engine import Profile

    day = trade["date"]
    cal = row["calendar"]
    market = {k: assumptions[k] for k in ("hours", "tick", "price_unit", "adjustment", "timezone")}
    terms = {k: cal[k] for k in ("source", "as_of", "start", "through", "weekdays")}
    market.update(quote=assumptions["costs"]["quote"], calendar={**terms, "closed": []})
    p = Profile.parse({
        "market": market, "costs": row["costs"], "limits": row["limits"], "basis": row["basis"],
        "capital_base": row["capital_base"], "fees_checked_for": row["fees_checked_for"],
        "until": assumptions["until"], "opening_bars": model["opening_bars"], "reward": model["reward"],
        "block": model["block"], "lookback": assumptions["lookback"], "synthetic": row["synthetic"],
    })
    q = p.limits.quantity
    stamp = row["known_at"]
    if (not stamp.startswith(day+"T") or minutes(stamp[11:]) > minutes(trade["at"])
            or row["signal_volume"] != "sufficient" or cal["closed"] is not False
            or cal["end"] != p.market.ends[-1] or snapshot_issues(p, day)
            or q != assumptions["quantity"] or p.costs.base != assumptions["costs"]["base"]
            or row["synthetic"] != (p.origins()["assumptions"] == "synthetic")):
        raise Problem("Hypothèses incohérentes à la date du signal")
    signal = from_stop(row["signal_close"], trade["stop"], p.market.tick, p.reward)
    levels = (trade["entry"], trade["stop"], trade["target"])
    for name, prices in (("signal_check", signal), ("open_check", levels)):
        expected = budget(p, prices, day)
        if expected["blocks"] or row[name] != expected:
            raise Problem("Budget historique incohérent")
    try:
        cash = line(p.costs, trade["entry"], trade["exit"], q, trade["outcome"])
    except Problem:
        if row.get("unpriced") != "exit_tariff" or row["net"] is not None:
            raise Problem("Sortie historique non chiffrable")
    else:
        matches(row, {k: trade[k] for k in ("exit", "outcome")})
        matches(row, {k: cash[k] for k in ("charges", "cost", "gross", "net")})
        matches(row, {"entry_debit": cash["entry"]["total"]})
        if "unpriced" in row:
            raise Problem("Sortie chiffrée et inconnue à la fois")


def check_history(doc, costs):
    h = doc["history"]
    if doc["method"] == "manual" and h is None:
        return
    if doc["method"] != "orb" or not isinstance(h, dict):
        raise Problem("Méthode et historique incompatibles")
    data, model, proof = doc["data"], doc["model"], h["assumptions"]
    test, trades, filtered = h["validation"], h["trades"], h["fundable"]
    rows = filtered["cases"]
    signs = tuple(section[k] for section in (h, filtered) for k in ("positive_net", "negative_net", "zero_net"))
    counts = (*signs, h["n"], filtered["n"], filtered["priced"], filtered["considered"], test["n"],
              test["assessment"]["n"], filtered["reasons"].get("no_snapshot", 0))
    if (any(type(n) is not int or n < 0 for n in counts)
            or test["assessment"]["favorable"] is not False):
        raise Problem("Effectifs ou diagnostic exploratoire incohérents")
    if type(filtered["synthetic"]) is not bool or any(type(r.get("synthetic", False)) is not bool for r in rows):
        raise Problem("Origine des profils historiques invalide")
    q = doc["sizing"]["quantity"]
    base = dict(entry="next_open", quantity=q, timezone=doc["timezone"], until=doc["until"],
                price_unit=data["coverage"]["price_unit"], adjustment=data["coverage"]["adjustment"])
    matches(proof, dict(**base, price_origin=doc["provenance"]["prices"], tick=model["tick"],
                        calendar_source=data["coverage"]["calendar_source"], costs=cost_fields(costs),
                        constant_scenario_costs=True, budget_applied=False,
                        scenario_zero_cash=(doc["funding"]["cash_after_reserve"] == 0
                                            or doc["funding"]["capital_ceiling"] == 0)))
    matches(filtered, dict(**base, basis="dated_at_signal", price_model_only=True, signal_check="close",
                           base=costs.base, quote=costs.quote,
                           synthetic=proof["price_origin"] == "synthetic" or any(r.get("synthetic") for r in rows)))
    if any(type(r["net"]) not in (int, float) for r in trades) or any(
            r["net"] is not None and type(r["net"]) not in (int, float) for r in rows):
        raise Problem("Résultat net historique non numérique")
    matches(h, history_totals(trades))
    matches(filtered, summarize_cases(rows))
    signals = h["signals"]
    signals_on = [iso(t["date"]) for t in signals]
    dates = [iso(t["date"]) for t in trades]
    omissions = {iso(t["date"]): t["reason"] for t in h["omissions"]}
    skipped = {d for d, reason in omissions.items() if reason in ("no_signal", "session_break", "invalid_gap")}
    unpriced = {d for d, reason in omissions.items() if reason == "unpriced"}
    timeline = sorted(skipped.union(signals_on))
    if (not timeline or len(signals) != len(rows) or signals_on != sorted(set(signals_on))
            or dates != [d for d in signals_on if d not in unpriced]
            or len(omissions) != len(h["omissions"]) or skipped.intersection(signals_on)
            or set(omissions).difference(timeline) or dict(Counter(omissions.values())) != h["omitted"]
            or set(omissions.values()) - {"no_signal", "session_break", "invalid_gap",
                                          "unpriced", "forecast_unavailable"}
            or len(timeline) != data["sessions"] or h["sessions"] != data["sessions"]
            or timeline[0] != data["from"] or timeline[-1] != data["through"] or timeline[-1] >= doc["date"]
            or test["paths_per_case"] != model["validation_paths"]):
        raise Problem("Séances ou effectifs historiques incohérents")
    by_date = {t["date"]: t for t in trades}
    for t, r in zip(signals, rows):
        d, outcome, price = t["date"], t["outcome"], t["exit"]
        if (set(t) != {"date", "at", "entry", "stop", "target", "exit", "outcome"}
                or outcome not in LABELS or (outcome == "target" and price != t["target"])
                or (outcome == "stop" and price > t["stop"]) or minutes(t["at"]) >= minutes(doc["until"])):
            raise Problem("Issue historique incohérente")
        levels = from_stop(t["entry"], t["stop"], model["tick"], model["reward"])
        matches(t, dict(entry=levels[0], target=levels[2]))
        # Price the two views independently, including signals with no current tariff.
        try:
            net = costs.profit(levels[0], price, q, outcome)
            costs.profit(levels[0], levels[2], q, "target")
        except Problem:
            if d not in unpriced:
                raise Problem("Tarif courant hors grille sans exclusion historique")
        else:
            if d in unpriced:
                raise Problem("Exclusion tarifaire historique injustifiée")
            matches(by_date[d], {**t, "gross": costs.gross_profit(levels[0], price, q),
                                 "net": observed_value(net, costs.amount(levels[0], q, True))})
        matches(r, dict(date=d, at=t["at"]))
        if (type(r["included"]) is not bool or not isinstance(r["reasons"], list)
                or bool(r["reasons"]) == r["included"] or (not r["included"] and r["net"] is not None)):
            raise Problem("Exclusion historique incohérente")
        if r["included"]:
            check_priced(r, t, proof, model)

    execution = h["fundable_execution"]
    if digest(execution) != digest(execution_diagnostic(h, execution["cases"])):
        raise Problem("Bilan d’exécution des plans finançables incohérent")
    index = {d: i for i, d in enumerate(timeline)}
    check_summary(test)
    expected_scores = []
    for i, t in enumerate(trades):
        d = t["date"]
        if (test["paths_per_case"] and i >= POLICY["min_training_signals"]
                and index[d] >= POLICY["min_development"] and d not in omissions):
            expected_scores.append(dict(date=d, training_through=timeline[index[d]-1],
                                        observed_net=t["net"], observed=int(t["net"] > NET_EPSILON)))
    if len(expected_scores) != test["n"]:
        raise Problem("Effectif des observations historiques incohérent")
    for result, expected in zip(test["observations"], expected_scores):
        matches(result, expected)
