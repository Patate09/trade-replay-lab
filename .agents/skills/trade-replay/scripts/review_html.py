"""Private, printable statements. Static content only, with the original case IDs."""

from html import escape

from card import LABELS, fill_notice, precise, price, quote_price, refusal_notice, subcent, threshold
from engine import REASONS
from history_check import evidence_notice
from report import fmt, signed

NAMES = {
    "gap": "Gap sous le stop", "stop": "Stop", "time": "Échéance", "target": "Cible limite",
    "both_stop_first": "Deux seuils dans la bougie, stop prioritaire",
    "not_observed": "Scénario non observé", "not_replayed": "Aucun rejeu",
    "suspended": "Bougie manquante", "waiting": "En attente", "unfilled": "Cible sans exécution étayée",
    "conversion_missing": "Conversion absente ou non justifiée", "cashflow_mismatch": "Flux incohérents",
    "tariff_limit": "Hors des paliers documentés",
    "invalid_horizon": "Durée incohérente", "unconfirmed": "Exécution non établie",
    "costs": "Coûts", "risk": "Risque", "timing": "Calendrier", "uncertainty": "Incertitude",
    "user_declined": "Choix de l’utilisateur", "savings_missing": "Taux ou date manquants",
    "savings_partial": "Hypothèses incomplètes", "savings_currency": "Devise différente",
    "savings_future": "Taux postérieur", "savings_expired": "Taux échu", "savings_invalid": "Taux invalide",
    "cash_inconsistent": "Capital insuffisant", "timezone_conflict": "Fuseaux différents",
    "conflicting_rates": "Hypothèses d’épargne incompatibles",
}


def text(value):
    return escape(str(value)) if value is not None else "inconnu"


def label(value):
    return text(NAMES.get(value, REASONS.get(value, value)))


def source(value):
    return '<span class="source">' + text(value) + '</span>'


def net(value):
    if value is None:
        return "inconnu"
    style = "loss" if value < 0 else "gain" if value > 0 else ""
    return f'<strong class="{style}">{signed(value)}</strong>'


def table(headings, records):
    titles = headings.split("|")
    header = "".join(f'<th scope="col">{text(x)}</th>' for x in titles)
    rows = []
    for record in records:
        cells = "".join(f'<td data-label="{text(k)}">{v}</td>' for k, v in zip(titles, record, strict=True))
        rows.append(f"<tr>{cells}</tr>")
    return f'<div class="scroll"><table><thead><tr>{header}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def case(row):
    return (f'<b id="i{text(row["id"])}">{text(row["symbol"])}</b><small>{text(row["id"])}</small>'
            f'<details><summary>Portée du test</summary>{text(evidence_notice(row))}</details>')


def links(keys):
    return " ".join(f'<a href="#i{text(k)}">{text(k[:10])}</a>' for k in keys) or "aucun"


def risk_table(rows):
    out = []
    for r in rows:
        p = r["plan_risk"]
        out.append([links([r["id"]]), text(r["quote"]) + " / " + text(r["base"]),
                    " / ".join(quote_price(p[k]) for k in ("entry", "stop", "target")),
                    quote_price(p["break_even_limit"]) + " / " + quote_price(p["break_even_market"]),
                    threshold(p["break_even_win_rate"]), net(p["target_net"]), net(p["stop_net"]),
                    net(p["gap_5_net"]), subcent(p["risk_budget"])])
    data = table("Dossier|Cours / net|Entrée / stop / cible|Point mort limite / marché|Seuil binaire|"
                 "Net cible|Net stop|Net gap|Budget", out)
    return f"""<details><summary>Point mort, seuil d’équilibre et perte en cas de gap</summary>
<p>Hypothèses figées à l’entrée. Le point mort est le premier pas couvrant les coûts.
Seuil binaire = perte au stop ÷ (gain à la cible + perte au stop), en valeurs positives.
Ce seuil ne mesure aucune probabilité. Le gap à 95 % du stop ne borne pas la perte.</p>{data}</details>"""


def breakdown(totals, field, title):
    return table(f"{title}|Clos|Brut|Courtage|Taxes|Change|Écart|Glissement|Net",
                 ([text(name), r["count"], signed(r["gross"]), *(subcent(r["charges"][k]) for k in LABELS),
                   net(r["net"])] for name, r in totals[field].items()))


def daily_limits(t, base):
    days = [(day, v["daily_risk"] or {}) for day, v in t["dates"].items()]

    def rows(*fields):
        return ([text(day), *(precise(risk.get(k)) for k in fields)] for day, risk in days)

    risk = table("Séance|Budget après engagements|Pertes réalisées|Dépassement réalisé|Risque réservé|"
                 "Dépassement avec réservations",
                 rows("daily_limit", "realized_loss", "realized_overshoot", "held_loss", "daily_overshoot"))
    cash = table("Séance|Liquidités initiales|Perte antérieure rapprochée|Liquidités réservées|"
                 "Manque après pertes|Manque avec réservations|Disponible",
                 rows("cash_limit", "prior_loss", "held_cash", "realized_cash_shortfall",
                      "cash_shortfall", "available_cash"))
    deficits = [(r["realized_cash_shortfall"], day) for day, r in days if r.get("realized_cash_shortfall")]
    alert = ""
    if deficits:
        amount, day = max(deficits)
        alert = (f'<p class="loss">Manque de trésorerie après pertes sur {len(deficits)} séance(s). '
                 f'Le plus élevé atteint {precise(amount)} {text(base)} le {text(day)}.</p>')
    scope = " sur les seules séances vérifiables" if t["daily_unknown"] else ""
    return (f"<p>Dépassements réalisés du budget journalier{scope} · {t['daily_overrun_count']} séance(s) "
            f"pour {precise(t['daily_overrun_amount'])} {text(base)}. "
            f"Séances avec clôture et budget indéterminé · {len(t['daily_unknown'])}.</p>"
            f"{alert}<small>Les pertes se cumulent sans déduire les gains. Les engagements externes réduisent "
            "le budget une seule fois. Ne pas additionner les dépassements des lignes et de la journée."
            " Le manque de trésorerie est calculé avant de ramener le disponible à zéro. "
            "Les pertes antérieures rapprochées affectent les liquidités du jour de rapprochement une seule fois."
            "</small><details><summary>Risque par séance de clôture</summary>" + risk + "</details>"
            "<details><summary>Trésorerie par séance de clôture</summary>" + cash + "</details>")


def performance(base, t):
    passive = t["passive"]
    summary = table("Sorties|Brut|Coûts|Net|Positives|Négatives|Neutres",
                    [[t["count"], signed(t["gross"]), subcent(t["cost"]), net(t["net"]),
                      t["wins"], t["losses"], t["flat"]]])
    charges = table("|".join(LABELS.values()), [[subcent(t["charges"][k]) for k in LABELS]])
    daily, flows = [], []
    for day in passive["days"]:
        r = day["rate"] or {}
        ref = (f'{price(r.get("annual_pct"))} %<small>{text(r.get("source"))} · {text(r.get("as_of"))}</small>'
               if r else "taux incompatible ou absent")
        value = ("Aucun intérêt intrajournalier · valeur le " + text(day["value_from"])
                 if r.get("accrual") == "next_day" else
                 f'Du {text(day["value_from"])} au {text(day["value_through"])}')
        details = f'{text(day["date"])} · {text(", ".join(day["timezones"]))}<small>{value}</small>'
        if day["issues"]:
            details += "<small>Réserves · " + " · ".join(label(i) for i in day["issues"]) + "</small>"
        daily.append([details, ref, subcent(day["peak_capital"]), subcent(day["capital_minutes"]),
                      net(day["gross_interest"]), subcent(day["tax_base"]), subcent(day["fees_base"]),
                      net(day["net_interest"])])
        for item in day["flows"]:
            flows.append([text(item["at"]), links([item["id"]]),
                          "Débit" if item["leg"] == "entry" else "Crédit", net(item["amount"])])
    rates = table("Séance|Taux annuel|Pic|Capital × min|Brut|Taxe|Frais|Net", daily)
    ledger = table("Heure locale|Dossier|Flux|Montant", flows)
    rates_used = sorted({(x["rate"]["annual_pct"], x["rate"]["as_of"], x["rate"]["source"])
                         for x in passive["days"] if x["net_interest"] is not None})
    if passive["net_interest"] is None:
        shown = "Comparaison nette indisponible sur la période. Voir les réserves par séance."
    elif len(rates_used) == 1:
        pct, stamp, source = rates_used[0]
        shown = f'Hypothèse annuelle de {price(pct)} % · {text(source)} · {text(stamp)}.'
    else:
        shown = "Les hypothèses datées de chaque séance figurent dans les flux ci-dessous."
    return f"""<section><h2>Résultats retenus · {text(base)}</h2>{summary}
<p><b>{fmt(100*t["win_rate"])} %</b> de sorties nettes positives ({t['wins']} sur {t['count']}).
Gain moyen {net(t['average_win'])}, perte moyenne {net(t['average_loss'])}.
Dépassements du plafond de perte par ligne · {t['overrun_count']} pour {subcent(t['overrun_amount'])} {text(base)}.</p>
{daily_limits(t, base)}
{charges}<small>Net = brut − coûts des deux sens, avant arrondi. Le taux descriptif inclut les sorties neutres
au dénominateur. Une moyenne sans observation reste inconnue.</small>
<div class="passive"><h3>Épargne sur les mêmes débits et durées</h3>
<p>Capital maximal simultané <b>{subcent(passive['peak_capital'])} {text(base)}</b>.
Liquidités sans rémunération {net(passive['cash_net'])}. Épargne nette {net(passive['net_interest'])}.
Écart du bilan à l’épargne {net(passive['net_minus_savings'])}.</p>
<small>{shown} {text(passive["formula"])} Les flux des refus et des dossiers ouverts sont exclus.</small>
<details><summary>Taux, dates et flux locaux</summary>{rates}{ledger}</details></div>
<details><summary>Rapprochement par règle et date de clôture</summary>
{breakdown(t, 'rules', 'Version de règle')}{breakdown(t, 'dates', 'Date')}</details></section>"""


def closed_lines(rows):
    if not rows:
        return ""
    data = table("Dossier|Clôture locale|Cours|Cause|Brut|Coûts|Net|Devise",
                 ([case(r), text(r["closed_at"]), quote_price(r["price"]) + " " + text(r["quote"]),
                   label(r["cause"]), signed(r["gross"]), subcent(r["cost"]), net(r["net"]), text(r["base"])]
                  for r in rows))
    refs = []
    for r in rows:
        fees, tax = r["fees"], r["transaction_tax"]
        reminder = "À revoir le " + text(fees.get("next_review"))
        if fees.get("due"):
            from basis import review_reason
            reminder = ("À revoir le " + text(fees["due"]) + " · " + text(review_reason(fees))
                        + " · Catalogue " + text(fees.get("next_review")))
        country = tax.get("jurisdiction")
        country = "Pays non modélisé" if country in ("XX", "ZZ", None) else text(country)
        fx = [f'{price(x["per_base"])} {text(r["quote"])}/{text(r["base"])} · '
              f'<time>{text(x.get("as_of"))}</time> · {source(x.get("source"))}'
              for x in (r["fx_entry"], r["fx_exit"])]
        refs.append([links([r["id"]]), text(r["rule_version"]) + "<small>" + text(r["timezone"]) + "</small>",
                     source(fees.get("source")) + " · " + text(fees.get("consulted_on"))
                     + "<small>" + reminder + "</small>",
                     country + " · " + source(tax.get("source")) + " · " + text(tax.get("consulted_on"))
                     + "<small>Entrée / sortie · " + subcent(r["entry_charges"]["tax"]) + " / "
                     + subcent(r["exit_charges"]["tax"]) + " " + text(r["base"]) + "</small>", *fx])
    sources = table("Dossier|Version de règle|Frais et consultation|Taxe modélisée|Cours d’entrée|Cours de sortie", refs)
    return f"""<section><h2>Dossiers retenus et soldés</h2>{data}
{risk_table(rows)}
<details><summary>Règles, sources et change</summary>{sources}</details></section>"""


def rejections(rows):
    if not rows:
        return "<section><h2>Refus</h2><p>Aucun dossier écarté sur la période.</p></section>"
    origin = {"rule": "Règle", "voluntary": "Choix volontaire", "review": "Réserves à vérifier",
              "unknown": "Contexte inconnu"}
    direction = {"favorable": "Favorable", "unfavorable": "Défavorable", "neutral": "Neutre", "unknown": "Indéterminée"}
    data = table("Dossier|Date et règle|Motif initial|Issue fictive|Brut|Coûts|Net hors bilan|Devise",
                 ([case(r), text(r["date"]) + "<small>" + text(r["rule_version"]) + "</small>",
                   origin[r["category"]] + " · " + text(r["original_state"])
                   + "<small>" + " · ".join(label(k) for k in [r["reason"], *r["blocks"]]) + "</small>"
                   + "<small>" + text(refusal_notice(r)) + "</small>",
                   direction[r["classification"]] + "<small>" + label(r.get("issue") or r["observation"])
                   + " " + text(fill_notice(r)) + "</small>",
                   signed(r["gross"]) if "gross" in r else "—", subcent(r.get("cost")), net(r["net"]),
                   text(r["base"])] for r in rows))
    return f"""<section><h2>Refus · hors du solde</h2>
<p>Un rejeu favorable ne remet pas en cause un dépassement de budget. Une issue inconnue reste hors calcul.</p>
{data}{risk_table(rows)}</section>"""


def variants(rows):
    if not rows:
        return ""
    data = table("Calcul|Type|Référence initiale|Issue|Net hypothétique|Devise",
                 ([case(r), "Note rétrospective" if r["opportunity"]["role"] == "retrospective" else "Variante",
                   text(r["opportunity"]["initial_id"]), label(r.get("issue") or r["observation"])
                   + "<small>" + text(fill_notice(r)) + "</small>",
                   net(r["net"]), text(r["base"])] for r in rows))
    return ("<section><h2>Variantes et notes rétrospectives</h2>"
            "<p>Exclues du solde, des effectifs, des fréquences et des incidents. "
            "La première décision reste la référence.</p>" + data + "</section>")


def coverage(doc):
    rows = []
    for base, group in doc["coverage"].items():
        for version, v in group["rules"].items():
            c, kinds = v["counts"], v["rejection_categories"]
            rows.append([text(base), text(version), c["closed"], c["open"], c["unresolved"], c["unpriced"], c["rejected"],
                         f'{kinds["rule"]} / {kinds["voluntary"]} / {kinds["review"]} / {kinds.get("unknown", 0)}',
                         c["cancelled"], c["revised"]])
    if not rows:
        return ""
    data = table("Devise|Version de règle|Soldés chiffrés|Ouverts|Indéterminés|Non chiffrables|Refus|"
                 "Règle / choix / réserve / inconnu|Annulés|Remplacés", rows)
    return ("<details><summary>Périmètre par devise et version</summary>"
            "<p>Ces catégories détaillent la colonne Refus. Une devise sans clôture chiffrée "
            "ne donne aucun solde.</p>" + data + "</details>")


def retained(doc):
    records = []
    for group, title in (("unresolved", "Indéterminé"), ("carried", "Antérieur, hors décompte")):
        for r in doc[group]:
            hold = r["plan_risk"]
            records.append([case(r), text(r["date"]), title, label(r["issue"] or r["observation"]),
                            precise(hold["held_cash"]), precise(hold["held_loss"]), text(r["base"])])
    if not records:
        return ""
    return ("<section><h2>Issues indéterminées et réserves maintenues</h2>"
            "<p>Aucune sortie imputée. Ces réserves restent indisponibles pour les séances suivantes. "
            "Les anciens dossiers sont rappelés hors décompte.</p>" +
            table("Dossier|Séance|État|Motif|Fonds réservés|Risque retenu|Devise", records) + "</section>")


def exclusions(doc):
    labels = {"open": "Ouvert", "unpriced": "Non chiffrable", "cancelled": "Annulé", "revised": "Remplacé"}
    rows = []
    for k, title in labels.items():
        for r in doc[k]:
            detail = r.get("reason") or r.get("issue") or r.get("observation") or "—"
            rows.append([case(r), text(r["date"]) + "<small>" + text(r["rule_version"]) + "</small>",
                         title, label(detail), text(r["base"]), "hors total"])
    table_html = table("Dossier|Date|État|Observation|Devise|Traitement", rows) if rows else "<p>Aucun autre dossier exclu.</p>"
    return '<section><h2>Ouverts et autres exclusions</h2>' + table_html + coverage(doc) + '</section>'


def findings(doc):
    facts = []
    for x in doc["incidents"]:
        mark = "Récurrent" if x["status"] == "repeated" else "Isolé"
        keys = [r["id"] for r in x["evidence"]]
        effect = ("Effet non isolable" if x["effect"] is None else
                  text(x["formula"]) + " · " + net(x["effect"]) + " " + text(x["base"]))
        facts.append(f"""<article><b>{mark} · {text(x["title"])}</b>
<span> {x['observed']} sur {x['denominator']} évaluables · {len(x['missing_ids'])} inconnus</span>
<p>{effect}. {text(x["next_check"])}</p>
<small>{text(x['rule_version'])} · {text(x['quote'])}/{text(x['base'])} · {text(x['timezone'])}.
Dossiers concernés · {links(keys)}. Données manquantes · {links(x['missing_ids'])}.</small></article>""")
    return ('<section><h2>Contrôles à refaire</h2><p>' + text(doc["interpretation"]) + '</p>'
            + ("".join(facts) or "<p>Aucun incident identifié sur les données disponibles.</p>") + '</section>')


def render(doc):
    p, c = doc["period"], doc["counts"]
    title = "Bilan hebdomadaire" if p["kind"] == "weekly" else "Synthèse annuelle"
    context = "EXERCICE T13 EN MÉMOIRE" if doc["demo"] else "JOURNAL LOCAL"
    performance_html = "".join(performance(k, v) for k, v in doc["currencies"].items())
    if not performance_html:
        performance_html = '<section><h2>Aucun résultat net calculable</h2><p>Réussite nette inconnue.</p></section>'
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none';form-action 'none'">
<title>{title} · {text(p['key'])} · Simulation privée</title><style>{STYLE}</style></head>
<body><main><header><div>TRADE REPLAY LAB &nbsp; / &nbsp; {context}</div>
<h1>{title} · {text(p['key'])}</h1>
<p>Du {text(p['start'])} au {text(p['end'])} · {text(p['basis'])}</p></header>
<aside><b>Bilan fictif.</b> {text(doc["notice"])}</aside>
<p class="totals">Soldés et chiffrés · {c['closed']} &nbsp; Ouverts · {c['open']} &nbsp; Refus · {c['rejected']} &nbsp;
Indéterminés · {c['unresolved']} &nbsp; Non chiffrables · {c['unpriced']} &nbsp; Annulés · {c['cancelled']} &nbsp; Remplacés · {c['revised']}</p>
{performance_html}{closed_lines(doc['closed'])}{rejections(doc["rejected"])}{variants(doc["variants"])}{retained(doc)}{exclusions(doc)}{findings(doc)}
<footer><b>Recherche fictive · aucune déclaration fiscale</b>
<p>Les taxes indiquées font partie des coûts modélisés. Les gains imposables, déductions, retenues personnelles
et coûts absents du profil restent inconnus. Aucun cumul entre devises. Les barèmes figés peuvent être périmés.
Aucun taux actualisé en ligne.</p>
<small>{text(doc["version"])} · {text(doc["head"] or "Exemple sans journal")}</small></footer></main></body></html>"""


STYLE = """
*{box-sizing:border-box}body{margin:0;color:#173440;background:#eff4f5;font:15px/1.45 system-ui,sans-serif}
main{max-width:1080px;margin:16px auto;padding:0 28px 20px;background:#fff}
header{margin:0 -28px;background:#133e50;color:#fff;padding:22px 28px}
header div{font-weight:650;font-size:12px;letter-spacing:.1em;color:#a6e2d9}
h1{font-size:clamp(23px,3vw,31px);margin:7px 0}h2{font-size:20px;margin:0 0 8px}h3{margin:0;font-size:16px}
aside{background:#fff3d4;color:#62431e;padding:11px 16px;margin:14px 0}p{margin:6px 0}
section,footer{padding:18px 0;border-top:1px solid #d3dee0}footer{margin-top:5px;font-size:13px}
.totals{font-weight:600;margin:12px 0 16px}.passive,article{background:#edf6f5;padding:12px;margin:14px 0 0}
article{border-left:3px solid #27726b}a,summary{color:#155a69}summary{cursor:pointer;font-weight:650}
details{margin-top:12px}small{display:block;color:#445e6a;font-size:12px;overflow-wrap:anywhere}
section,footer{overflow-wrap:anywhere}a{display:inline-block}summary:focus-visible,a:focus-visible{outline:2px solid #155a69}
.scroll{overflow:auto;margin:10px 0}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{text-align:right;border-bottom:1px solid #d9e3e7;padding:8px;vertical-align:top;overflow-wrap:normal}
.source,td b{overflow-wrap:anywhere}time{white-space:nowrap}
td:first-child,th:first-child{text-align:left}th{background:#e5eff1}td small{max-width:230px}
td:has(strong){white-space:nowrap}strong.loss{color:#9e342b}strong.gain{color:#155d56}
@media screen and (max-width:900px){
 main{margin:0;padding:0 14px}header{margin:0 -14px;padding:14px}body{font-size:14px}
 table,tbody,tr{display:block}thead{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
 tr{margin-bottom:14px}td{display:grid;grid-template-columns:42% 1fr;gap:6px;padding:5px;text-align:right}
 td:first-child{text-align:right;background:#e5eff1}td:before{content:attr(data-label);font-weight:600;text-align:left}
 td small{grid-column:1/-1;max-width:none}td{overflow-wrap:anywhere}td:has(strong){white-space:normal}
 td:has(.source){display:block}td:has(.source):before{display:block}
}
@media print{body{background:white;font-size:10pt}main{margin:0;padding:0}header{margin:0;padding:5px;color:#143845}
header div{color:#143845}details::details-content{content-visibility:visible}.scroll{overflow:visible}
article,tr,aside{break-inside:avoid}table{font-size:8pt}h2,h3{break-after:avoid}}
"""
