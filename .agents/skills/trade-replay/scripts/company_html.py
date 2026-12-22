"""Static local navigation. Treat names, units and sources as untrusted text."""

from local_html import clean, fr, page, panel, table, timestamp

FLAGS = {
    "multiple_listings": "Un même titre a plusieurs cotations.",
    "multiple_securities": "Plusieurs titres distincts sont rattachés à la société.",
    "duplicate_listing": "Doublon de cotation écarté du décompte.",
    "quote_unknown": "La devise de cotation est inconnue.",
    "listing_unknown": "Cotation sans source vérifiable à la coupe.",
    "series_unknown": "Série absente ou non exploitable à la coupe.",
    "noncomparable_period": "Période non comparable à celle de l’année précédente.",
    "currency_change": "Les devises des deux périodes diffèrent.",
    "stale_accounts": "Comptes anciens. Vérifier si une publication plus récente existe.",
    "accounts_unknown": "Comptes courants indisponibles.",
    "unit_unknown": "Unité ou devise comptable inconnue.",
    "incomplete_metrics": "Certains indicateurs sont indisponibles.",
}
LABELS = {"revenue": "Chiffre d’affaires", "operating_profit": "Résultat d’exploitation",
          "margin_pct": "Marge d’exploitation", "growth_pct": "Variation annuelle du chiffre d’affaires"}
FREQ = {"annual": "Année", "quarter": "Trimestre"}
ADJ = {"raw": "Brut", "split_adjusted": "Divisions de titres", "total_return": "Rendement total"}


def tag(data):
    return "FICHES FICTIVES" if data["synthetic"] else "FICHES LOCALES · SOURCES DÉCLARÉES"


def warnings(card):
    return " ".join(FLAGS[k] for k in card["flags"]) or "Contrôle des sources à poursuivre."


def index(data):
    c = data["coverage"]
    intro = (f"Coupe du {timestamp(data['as_of'])}. Sociétés visibles · {c['issuers']}. "
             f"Indicateurs calculables · {c['metrics_available']} sur {c['metric_slots']}.")
    coverage = table(("Sociétés", "Titres", "Cotations", "Doublons écartés", "Séries déclarées", "Intrajournalier vérifié"),
                     [[c[k] for k in ("issuers", "securities", "listings", "duplicates",
                                      "series_declared", "intraday_verified")]])
    guide = ('<p class="note">Seules les identités documentées et connues à la coupe figurent ici. '
             'Les séries sont déclaratives. Une série disponible ne prouve ni sa qualité ni sa liquidité.</p>')
    rows = []
    for i, card in enumerate(data["cards"], 1):
        link = f'<a href="cards/{i:02}.html">{clean(card["issuer"]["name"])}</a>'
        count = sum(x["value"] is not None for x in card["metrics"].values())
        rows.append((link, len(card["listings"]), f"{count} / 4", warnings(card)))
    content = panel("Couverture à la date de coupe", coverage+guide)
    content += panel("Fiches et points à vérifier", table(
        ("Société", "Cotations", "Indicateurs", "Vérifications"), rows, first_links=True))
    content += panel("Limite du pilote", "<p>Dix sociétés au maximum. Toute extension à cent sociétés "
                     "demande une nouvelle revue des identités, des sources et des droits d’usage.</p>")
    return page("Entreprises et qualité des données", tag(data), intro, content)


def period(row):
    return f"{FREQ[row['frequency']]} du {row['start']} au {row['end']}"


def note(data, card):
    issuer = card["issuer"]
    intro = f"{issuer['id']} · Source {issuer['source']} · Coupe du {timestamp(data['as_of'])}"
    content = panel("Lecture de la fiche", '<a href="../companies.html">Toutes les fiches</a>'
                    f'<p class="note">{clean(warnings(card))}</p>'
                    '<p>Un champ indisponible reste inconnu. Les pourcentages sont arrondis à quatre décimales.</p>')
    rows = []
    for key, m in card["metrics"].items():
        rows.append((LABELS[key], m["display"], " / ".join(period(p) for p in m["periods"]) or None,
                     " · ".join(m["sources"]) or None, m["formula"]+" "+(m["reason"] or "")))
    content += panel("Indicateurs à la coupe", table(("Indicateur", "Valeur", "Période", "Source", "Calcul et limites"), rows))
    rows = []
    for label, row in (("Actuelle", card["current"]), ("Antérieure", card["prior"])):
        rows.append((label, period(row), row["currency"], fr(row["scale"]), fr(row["revenue"]),
                     fr(row["operating_profit"]), row["source"]) if row else (label, *[None]*6))
    content += panel("Montants déclarés avant conversion d’unité", table(
        ("Période", "Dates", "Devise", "Multiplicateur", "Chiffre d’affaires", "Résultat d’exploitation", "Source"), rows)
        +"<p>Ancienneté signalée au-delà de 450 jours après une clôture annuelle ou 135 jours après un trimestre. "
        "Ces seuils de contrôle sont des hypothèses locales.</p>")
    rows = []
    for q in card["listings"]:
        s = q["series"]
        series = (f"{s['observations']} observations en {s['currency']} jusqu’au {s['through']} · "
                  f"{ADJ[s['adjustment']]} · {s['source']}") if s else None
        rows.append((q["security_id"], q["symbol"], q["venue"], q["currency"], q["source"], series))
    content += panel("Titres et cotations", table(("Titre", "Symbole", "Place", "Devise", "Source", "Série déclarée"), rows)
                     +"<p>Aucune série intrajournalière vérifiée. Aucune conversion de devise.</p>")
    content += panel("Sources visibles à la coupe", table(
        ("Référence", "Origine", "Publication", "Collecte", "Fuseau"),
        [(key, v["url"], timestamp(v["published_at"]), timestamp(v["collected_at"]), v["timezone"])
         for key, v in card["sources"].items()]))
    return page(issuer["name"], tag(data), intro, content)
