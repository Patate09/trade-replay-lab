"""Transparent counts of recorded facts. No score, optimization or automatic changes."""

from collections import defaultdict
from math import fsum


def closed(row):
    return row["status"] == "closed"


def observed(row):
    return closed(row) or (row["status"] in ("open", "unresolved") and row["observation"] != "not_observed")


def incidents(rows):
    groups = defaultdict(list)
    for bucket in ("closed", "open", "unresolved", "unpriced", "rejected"):
        for row in rows[bucket]:
            context = (row["base"], row["quote"], row["rule_version"], row["timezone"], row["synthetic"])
            groups[context].append(row)
    result = []
    for context in sorted(groups):
        base, quote, version, zone, synthetic = context
        candidates = [r for r in groups[context] if r["status"] != "rejected"]
        declined = [r for r in groups[context] if r["status"] == "rejected"]

        def check(rule, kind, title, next_check, predicate, *, population=None, known=closed,
                  effect=None, formula=None):
            pool = candidates if population is None else population
            eligible, missing, evidence = [], [], []
            for item in pool:
                if not known(item):
                    missing.append(item["id"])
                    continue
                eligible.append(item["id"])
                if predicate(item):
                    evidence.append({"id": item["id"], "date": item["date"],
                                     "effect": effect(item) if effect else None})
            if not evidence:
                return
            result.append({
                "rule": rule, "kind": kind, "title": title, "next_check": next_check,
                "base": base, "quote": quote, "rule_version": version, "timezone": zone,
                "synthetic": synthetic, "scope": "rejections" if population is declined else "retained",
                "observed": len(evidence), "denominator": len(eligible), "eligible_ids": sorted(eligible),
                "missing_ids": sorted(missing), "evidence": evidence,
                "status": "repeated" if len(evidence) >= 2 else "isolated",
                "effect": fsum(x["effect"] for x in evidence) if effect else None, "formula": formula,
            })

        check("rule_violation", "rule", "Sortie incompatible avec la règle figée",
              "Revoir le prix et la bougie de sortie face à l’invalidation d’origine.",
              lambda x: x["rule_status"] == "violated",
              known=lambda x: closed(x) and x["rule_status"] in ("respected", "violated"))
        check("cost_flip", "cost", "Brut positif effacé par les coûts",
              "Recalculer les frais des deux sens et le premier pas couvrant les coûts.",
              lambda x: x["gross"] > 0 and x["net"] <= 0, effect=lambda x: -x["cost"],
              formula="Net moins brut pour les dossiers concernés")
        check("gap_stop", "market", "Ouverture sous le stop",
              "Tester une ouverture dégradée avec les mêmes frais et le même budget.",
              lambda x: x["cause"] == "gap", effect=lambda x: x["gap_effect"],
              formula="Net de sortie moins net au stop, avec le même taux de sortie")
        check("risk_overrun", "budget", "Perte supérieure au plafond de la ligne",
              "Comparer la perte au plafond avant arrondi et vérifier le risque de gap.",
              lambda x: x["risk_overrun"] > 0, effect=lambda x: x["risk_overrun"],
              formula="Part de la perte qui dépasse le plafond, en valeur positive")
        if base != quote:
            check("fx_drag", "market", "Change de sortie défavorable",
                  "Vérifier la date, le sens et la source du change de sortie.",
                  lambda x: x["fx_effect"] < 0, effect=lambda x: x["fx_effect"],
                  known=lambda x: closed(x) and x["fx_exit"]["assumption"] == "local",
                  formula="Net simulé moins net au même prix avec le change prévu")
        check("missing_bar", "data", "Bougie clôturée manquante",
              "Reprendre au premier créneau manquant et vérifier l’heure locale.",
              lambda x: x.get("observation") == "suspended", known=observed)
        check("unfilled_target", "execution", "Cible touchée, exécution non établie",
              "Vérifier le volume et conserver la variante sans cible hors du bilan.",
              lambda x: x.get("observation") == "unfilled",
              known=lambda x: observed(x) and x.get("observation") not in ("waiting", "suspended"))
        check("unpriced", "data", "Montant non rapprochable ou hors barème",
              "Contrôler la devise, le taux de sortie et les paliers couverts par la source.",
              lambda x: x["status"] == "unpriced" or x.get("priced") is False,
              known=lambda x: closed(x) or x["status"] == "unpriced" or x.get("priced") is not None)
        check("refused_budget", "prevention", "Refus initial pour dépassement de budget",
              "Contrôler les budgets de ligne et de journée sans interpréter le résultat ultérieur comme un signal.",
              lambda x: x["budget_breach"], population=declined, known=lambda x: x["budget_breach"] is not None)
    return sorted(result, key=lambda x: (-x["observed"], x["rule"], x["base"], x["rule_version"]))
