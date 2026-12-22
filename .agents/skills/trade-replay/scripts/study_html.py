"""Readable, script-free local diagnostics in French."""

from html import escape

from report import fmt, signed


ISSUES = {
    "leakage": "dates de mise au point et de test non indépendantes",
    "duplicate": "couple instrument et date répété", "label_mismatch": "signe du net incohérent",
    "one_class": "une seule classe observée", "rare_class": "moins de cinq dates pour une classe",
    "too_few_dates": "moins de trente dates évaluables", "no_observations": "aucune observation",
    "indecisive": "avantage de score incertain ou absent sur au moins une référence",
    "training_small": "mise au point insuffisante", "training_one_class": "une seule classe en mise au point",
    "synthetic": "données ou hypothèses fictives", "retrospective": "exercice rétrospectif",
    "price_basis": "unité ou ajustement inconnu", "conditional_costs": "frais ou taxes non confirmés sur la période",
    "conditional_fx": "change non confirmé avant la période", "calendar_unknown": "calendrier non attesté",
    "coverage_gap": "séances manquantes ou inattendues", "invalid_sessions": "séances non exploitables",
    "origin_unknown": "origine des cours incertaine", "unpriced": "calcul ou estimation indisponible",
    "skipped_inputs": "sources exclues",
}


def assessment_text(a):
    title = {"inconclusive": "Conclusion indécise", "supported": "Écart de score observé sur la période réservée",
             "exploratory": "Diagnostic exploratoire"}[a["status"]]
    classes = a["classes"]
    priority = ("leakage", "one_class", "no_observations", "rare_class", "too_few_dates")
    keys = sorted(a["issues"], key=lambda k: priority.index(k) if k in priority else len(priority))
    reasons = " · ".join(escape(ISSUES.get(k, k)) for k in keys)
    interval = a["positive_interval"]
    limits = ("Intervalle non calculable." if interval is None else
              f"Intervalle descriptif de Wilson à 95 % pour la fréquence positive, de {fmt(interval[0]*100)} "
              f"à {fmt(interval[1]*100)} %. Il suppose des observations indépendantes.")
    return f"""<h3>{title}</h3>
<p>{a['n']} observations sur {a['dates']} dates · {classes['positive']} positives et
{classes['nonpositive']} négatives ou nulles. {limits}</p>
<p>{reasons + '.' if reasons else ''}</p>
<small>{escape(a['interpretation'])}</small>"""


def phase_text(label, phase):
    cal = phase["calendar"]
    missing = f"{cal['missing']} absentes, {cal['unexpected']} inattendues"
    if not cal["known"]:
        missing += " selon un décompte indicatif du lundi au vendredi"
    names = {"no_signal": "sans signal", "session_break": "avant une pause",
             "invalid_gap": "avec ouverture incompatible", "unpriced": "sans prix exploitable",
             "forecast_unavailable": "sans estimation"}
    details = " · ".join(f"{n} {names[k]}" for k, n in phase["omitted"].items()) or "aucune omission"
    return f"""<p><b>{label} du {phase['start']} au {phase['end']}</b><br>
{phase['sessions']} séances complètes · {phase['signals']} signaux exploitables · {details}.
Nets positifs {phase['positive']} · négatifs ou nuls {phase['nonpositive']}.<br>
<small>Contrôle du calendrier · {missing}. Journées écartées à la lecture · {len(phase['dropped'])}.</small></p>"""


def render(data):
    a, dev, test = data["assessment"], data["development"], data["reserved"]
    p, rule = data["parameters"], data["rule"]
    costs = data["assumptions"]["costs"]
    base, quote = escape(costs["base"]), escape(costs["quote"])
    kind = "EXERCICE FICTIF" if data["synthetic"] else "ÉTUDE LOCALE"
    rows = []
    for key, name in (("baseline", "Fréquence lissée"), ("cost_rule", "Règle de coûts"), ("intact", "Séances intactes")):
        x = a["comparisons"].get(key)
        if not x:
            continue
        lo, hi = x["paired_block_interval"]
        rows.append(f"<tr><th>{name}</th><td>{fmt(x['model'], 7)}</td><td>{fmt(x['baseline'], 7)}</td>"
                    f"<td>{fmt(x['difference'], 7)}</td><td>{fmt(lo, 7)} à {fmt(hi, 7)}</td></tr>")
    net = data["assessed_net_mean"]
    mean = "inconnue" if net is None else signed(net) + " " + base
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none'">
<title>Période réservée · Recherche sur papier</title>
<style>body{{margin:0 auto;padding:24px;max-width:950px;background:#f1f5f6;color:#173946;font:16px/1.5 system-ui}}
header,section{{background:white;padding:20px;margin-bottom:12px;border-left:4px solid #347873}}
header{{background:#163e50;color:white}}h1,h2,h3{{margin:0 0 8px;line-height:1.2}}h1{{font-size:26px}}
h2,h3{{font-size:20px}}p{{margin:8px 0}}small{{overflow-wrap:anywhere}}table{{width:100%;border-collapse:collapse}}
td,th{{font-size:14px;text-align:right;padding:8px;border-bottom:1px solid #dce5ea;font-variant-numeric:tabular-nums}}
th:first-child{{text-align:left}}td{{white-space:nowrap}}thead{{background:#e8f4f3}}
@media screen and (max-width:750px){{body{{padding:8px;font-size:14px}}header,section{{padding:12px}}
table,tr,tbody,td,th{{display:block}}thead{{display:none}}td:before{{float:left;font-weight:bold}}
td:nth-child(2):before{{content:"Modèle"}}td:nth-child(3):before{{content:"Référence"}}
td:nth-child(4):before{{content:"Écart"}}td:nth-child(5):before{{content:"Intervalle"}}
td:last-child:before{{float:none;display:block;text-align:left}}td:last-child{{white-space:normal}}}}
</style></head><body><main><header><small>TRADE REPLAY LAB · {kind} · PRIVÉ</small>
<h1>Essai sur une période réservée</h1>{escape(data["notice"])}</header>
<section>{assessment_text(a)}<p>Net moyen théorique sur les cas évalués · {mean}.</p></section>
<section><h2>Dates et effectifs</h2>
{phase_text('Mise au point', dev)}
{phase_text('Test réservé', test)}
<p>Prix en {quote}, résultats en {base}. Frais, taxes de transaction et change du scénario maintenus
constants. Fiscalité personnelle exclue. Les hypothèses, les dates et les exclusions figurent dans le JSON privé.</p>
<small>Première clôture au-dessus de la plage de {rule['opening_bars']} bougies. Entrée à l’ouverture suivante.
Limite à {escape(rule['until'])} · {rule['quantity']} unités · {p['paths']} tirages par cas, graine {p['seed']}.
Les jours du test ne servent jamais à ajuster les paramètres, les blocs ou les références.</small></section>
<section><h2>Écart de score face à trois références</h2>
<p>Score de Brier = moyenne de (fréquence estimée − observation binaire)². Écart = modèle − référence.
Un écart négatif favorise le modèle sur les dates examinées.</p>
<table><thead><tr><th>Comparaison</th><th>Modèle</th><th>Référence</th><th>Écart</th>
<th>Intervalle à 95 %</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
<small>5 000 rééchantillonnages appariés par blocs de cinq dates. Les tirages ne créent aucune journée.
Il faut au moins 30 dates et cinq dates par classe. La borne supérieure doit être strictement négative pour
chaque référence. Un résultat favorable sur les scores ne prouve aucune rentabilité.</small></section>
<footer><small>{escape(data['version'])} · Protocole {escape(data['plan_id'])}</small></footer></main></body></html>"""
