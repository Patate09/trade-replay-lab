"""Fictional practice sheets and a separate moderator key. No forms, collection or storage."""

from html import escape

from pilot import EXAMPLES
from report import fmt, signed


def page(title, contents):
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none'">
<title>{escape(title)} · Trade Replay Lab</title>
<style>body{{margin:0 auto;background:#eef3f5;color:#193b46;font:16px/1.5 system-ui;max-width:970px;padding:18px}}
header,section,footer{{padding:17px 22px;background:white;margin:0 0 14px}}header{{background:#163f50;color:white}}
h1{{font-size:26px;margin:6px 0}}h2{{font-size:19px;margin:4px 0}}p{{margin:6px 0}}small{{overflow-wrap:anywhere}}
a{{color:#125d68;font-weight:650}}table{{border-collapse:collapse;font:15px/1.4 system-ui;width:100%}}
th,td{{border-bottom:1px solid #d5e0e5;padding:8px;text-align:right;font-variant-numeric:tabular-nums}}
th:first-child,td:first-child{{text-align:left}}thead{{background:#e5efef}}footer{{border-left:4px solid #387267}}
@media screen and (max-width:810px){{body{{padding:8px;font-size:14px}}header,section,footer{{padding:12px}}
h1{{font-size:22px}}table,tr,tbody,td,th{{display:block}}thead{{display:none}}td{{padding:5px}}
td:first-child{{background:#e5efef;font-weight:700}}td:before{{content:attr(data-label);font-weight:550;float:left}}
td:first-child:before{{display:none}}tr{{margin-bottom:10px}}a{{display:inline-block;padding:5px}}}}
</style></head><body><main><header><small>TRADE REPLAY LAB · EXERCICE FICTIF</small>
<h1>{escape(title)}</h1></header>{contents}</main></body></html>"""


def table(labels, rows):
    head = "".join(f"<th>{x}</th>" for x in labels)
    body = "".join("<tr>" + "".join(f'<td data-label="{k}">{v}</td>' for k, v in zip(labels, row, strict=True))
                   + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def prompt(key, card, *, assisted):
    e, s, t, q, fee, cash, risk, day, used = EXAMPLES[key]
    target = fmt(t) + " €" if t is not None else "non renseignée"
    task = f"""<section><h2>Exercice {key} · Vérifier le budget sur papier</h2>
<p>Calculez le net à la cible. Classez le cas selon le budget et indiquez la raison principale.
Réponses possibles · dans les limites, bloqué ou indéterminé.</p>
<p>{q} unité{'s' if q > 1 else ''} à {fmt(e)} €, stop à {fmt(s)} €, cible {target}. Frais de {fmt(fee)} € par sens.
Devise EUR, aucun autre coût supposé. Capital fictif 500 €. Trésorerie disponible {fmt(cash)} €.
Perte autorisée {fmt(risk)} € sur la ligne. Budget du jour {fmt(day)} €, dont {fmt(used)} € déjà utilisés.</p>
<p>Net = quantité × (sortie − entrée) − deux commissions. Tester un gap à 95 % du stop, puis un débit
majoré de 0,25 % sur le prix d’entrée et une baisse de 0,25 % sur le prix du gap. Comparer le débit,
frais inclus, à la trésorerie et la perte aux deux budgets. L’égalité est admise. Une donnée absente
reste inconnue. Le gap ne borne pas la perte.</p>
<small>3 mars 2025, de 10 h 15 à 10 h 30 à Bruxelles. Fiscalité personnelle exclue.
Cette page ne recueille aucune réponse.</small></section>"""
    if assisted and card:
        return card.replace("<main>", "<main>"+task, 1)
    if assisted:
        task += "<section><h2>Information manquante</h2><p>La cible manque. Aucun net final à afficher.</p></section>"
    return page("Vérification avec fiche" if assisted else "Vérification sans fiche", task)


def render(doc):
    labels = {"within": "Budget respecté", "blocked": "Blocage", "unknown": "Indéterminé"}
    causes = {"gap": "Gap", "cash": "Liquidités", "stress": "Choc", "daily": "Budget du jour",
              "missing": "Cible absente", "none": "Aucun dépassement"}
    technical = []
    for mode, name in (("without", "Calcul seul"), ("with", "Avec fiche")):
        m = doc["technical"]["modes"][mode]
        technical.append([name, f'{m["missed_blocks"]} / {m["blocked_cases"]}',
                          f'{m["false_blocks"]} / {m["within_cases"]}', m["unknown_cases"], m["omissions"],
                          m["wrong_net"], m["wrong_cause"], fmt(m["balanced_median_ms"], 3)])
    summary = table(("Mode", "Blocages manqués", "Fausses alertes", "Indécidables", "Oublis", "Net erroné",
                     "Motif erroné", "Médiane par mode (ms)"), technical)
    data = []
    for key, x in doc["reference"].items():
        value = signed(x["net"]) if x["net"] is not None else "inconnu"
        data.append([key, labels[x["verdict"]], causes[x["cause"]], value, fmt(x.get("point")),
                     fmt(x.get("held_loss"), 5), f'<a href="sans/{key}.html">Sans</a> · '
                     f'<a href="avec/{key}.html">Avec</a>'])
    answers = table(("Cas", "Classe", "Motif", "Net cible", "Point mort", "Risque prudent", "Exercice"), data)
    verdict = "Contrôle technique réussi" if doc["technical_passed"] else "Écart à examiner"
    return page("Six cas pour vérifier la fiche", f"""<section><h2>{verdict}</h2>
<p><b>Aucun essai humain réalisé.</b> Ces mesures ne permettent pas de conclure à un gain de temps
pour une personne.</p>{summary}<p>{doc['rounds']} passage{'s' if doc['rounds'] > 1 else ''} par cas et par mode.
{escape(doc['timing'])}</p><small>{escape(doc['technical']['formula'])}</small></section>
<section><h2>Corrigé réservé à la préparation · EUR</h2>{answers}
<p>Les deux témoins dans les limites restent au stade de la vérification papier. Aucun cas fictif ne
peut être accepté. Le corrigé est calculé séparément en arithmétique décimale.</p>
<small>Perte prudente = quantité × (entrée × 1,0025 − stop × 0,95 × 0,9975) + deux commissions.
Point mort = premier centime couvrant entrée + deux commissions ÷ quantité.</small></section>
<footer>Sur accord préalable uniquement, présenter une version par cas en alternant les modes.
Ne pas afficher les corrigés avant la fin. Aucun nom, contact, compte, position ou relevé.</footer>""")
