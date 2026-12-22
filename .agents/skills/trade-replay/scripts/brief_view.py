"""Bilingual terminal receipts. Agent integrations consume the same figures as JSON."""
from fee_question import MESSAGES
from fee_receipt import money, percent, rule, working


QUESTIONS = {
    "brief_input": ("Donne les hypothèses anonymes de l’exemple en JSON, ou lance bilan --demo risque.",
                    "Provide the anonymous case as JSON, or run brief --demo risk."),
    "units_required": ("Combien d’actions entières, à quel prix unitaire en EUR ?",
                       "How many whole shares and what unit price in EUR?"),
    "levels": ("Vérifie les prix. L’objectif doit dépasser l’entrée, le stop être inférieur à l’entrée "
               "et le prix après gap inférieur au stop.",
               "Check the prices. Target must exceed entry, stop must be below entry "
               "and a gap execution must be below the stop."),
    "parts": ("Le nombre d’achats doit diviser la quantité en au moins deux lots identiques d’actions entières.",
              "The purchase count must divide the quantity into at least two equal lots of whole shares."),
    "alternative": ("Il faut deux barèmes distincts en euros sur la même place de cotation.",
                    "Provide two different EUR schedules on the same exchange."),
    "move": ("Précise une variation à partir de −100 % ou un prix coté au centime.",
             "Use a number without % for a move of at least −100%, or a price in euros with at most "
             "two decimals (50.00 for €50)."),
    "horizon": ("Indique deux dates de comparaison couvrant de 1 à 366 jours.",
                "Give comparison dates spanning 1 to 366 days."),
}


def message(reason, lang):
    return QUESTIONS.get(reason, MESSAGES.get(reason, QUESTIONS["brief_input"]))[lang == "en"]


def _pct(number, fr):
    text = f"{number:.8f}".rstrip("0").rstrip(".")
    return (text.replace(".", ",") + " %") if fr else (text + "%")


def _interest(value, fr):
    if 0 < abs(value) < .000001:
        return ("−" if value < 0 else "") + ("moins de 0,000001 €" if fr else "under €0.000001")
    return money(value, fr)


def lines(data, fr):
    def tr(french, english):
        return french if fr else english

    def eur(value):
        return money(value, fr)

    labels = dict(flat=tr("Inchangé", "Flat"), move=tr("Variation", "Move"), exit=tr("Sortie", "Exit"),
                  target=tr("Objectif", "Target"), stop="Stop", gap="Gap")
    base = data["base"]
    marks = data["exits"]
    model = data["assumptions"]
    heading = tr("Exemple fictif", "Fictional example") if data["synthetic"] else tr("Sur papier", "On paper")
    focus = [tr("courtage seul", "brokerage only")]
    budget = data["limits"].get("cash")
    if budget and budget["shortfall"]:
        focus.append(tr("Manque ", "Shortfall ") + eur(budget["shortfall"]))
    if data["limits"].get("loss", {}).get("exceeded_by"):
        focus.append(tr("Limite dépassée", "Loss limit exceeded"))
    for name in ("move", "exit", "target", "stop", "gap"):
        if name not in marks:
            continue
        label = labels[name]
        if name == "move":
            label += " " + _pct(model["move"]["requested_pct"], fr)
        if name == "gap" and model["gap"]["assumed"]:
            label += tr(" supposé", " assumed")
        focus.append(f"{label} {eur(marks[name]['net'])} net")
    if len(marks) == 1:
        focus.append(tr("Inchangé ", "Flat ") + eur(base["unchanged_net"]))
    focus.append(tr("Seuil ", "Threshold ") + percent(base, fr) + " (+" + eur(base["rise_eur"])
                 + tr(" au total)", " total)"))
    focus.append(tr("À zéro sans revente ", "Zero, no resale ") + eur(base["zero_value_net"]))
    yield " · ".join([heading, *focus])
    if model.get("gap", {}).get("unavailable"):
        yield tr("Gap non chiffrable. Aucun cours positif inférieur au stop au pas de 0,01 €.",
                 "Gap unavailable. No positive price below the stop on the €0.01 grid.")
    tariff = base["tariff"]
    if set(tariff["issues"]) & {"review_due", "review_missing", "retrospective", "expired"}:
        yield tr("Tarif à vérifier avant toute interprétation.", "Recheck terms before interpretation.")
    if not tariff["effective_from"]:
        yield tr("Édition mensuelle, date d’effet exacte inconnue.",
                 "Monthly edition, exact start date unknown.")
    if base["later_loss"]:
        yield tr("Une hausse supérieure au seuil peut redevenir déficitaire à un palier.",
                 "A price above the first threshold can lose money again at a fee step.")
    yield from working(base, fr)

    for name, row in marks.items():
        if name == "flat":
            continue
        if name == "gap":
            if model["gap"]["assumed"]:
                yield tr("Gap illustratif à 5 % sous le stop, arrondi au centime inférieur.",
                         "Illustrative gap 5% below stop, rounded down to the cent.")
            yield tr("Un stop ne garantit ni ce prix ni une perte maximale.",
                     "The stop guarantees neither a fill nor a maximum loss.")
        if name == "move" and model["move"]["rounded_down"]:
            yield (tr("Arrondi au centime inférieur. Variation effective ", "Rounded down to cents. Effective move ")
                   + _pct(model["move"]["effective_pct"], fr))
        level = row["unit_price"] if row["unit_price"] is not None else row["value"]
        suffix = "" if level else tr(" · sans revente", " · no resale")
        yield (labels[name] + f" · {eur(level)} → {eur(row['gross'])} − {eur(row['costs'])} = {eur(row['net'])}"
               + suffix)

    two = data["two_outcomes"]
    if two:
        if two["rate"] is not None:
            loss, gain = eur(two["loss"]), eur(two["gain"])
            yield (tr("Équilibre si seuls l’objectif et le stop existent",
                      "Break-even if only target and stop occur")
                   + f" · {loss} / ({gain} + {loss}) ≈ {_pct(100 * two['rate'], fr)}"
                   + tr(" · sans gap ni autre sortie, aucune prévision",
                        " · no gaps or other exits, no forecast"))
        elif two["status"] == "flat_target":
            yield tr("Objectif à zéro net. Seules des sorties à l’objectif éviteraient la perte dans ce modèle.",
                     "Target nets zero. Only target exits would avoid a loss in this model.")
        else:
            yield tr("Objectif et stop en perte. Aucun taux de réussite ne couvre les frais.",
                     "Both target and stop lose money. No win rate covers these costs.")

    for name, case in (("", data), ("split", data.get("split")), ("alternative", data.get("alternative"))):
        if not case:
            continue
        if name:
            tariff = case["tariff"]
            if name == "split":
                yield (tr("Même quantité en achats égaux, revente unique", "Equal purchases, one resale")
                       + f" · {case['parts']} × {eur(case['commission_per_order'])} = {eur(case['entry_commission'])}"
                       + tr(" de courtage à l’achat", " in buy fees"))
            else:
                yield (tr("Autre hypothèse, même place", "Second scenario, same exchange")
                       + f" · {tariff['id']} · {tariff['dated']} · {tariff['url']}")
                yield (tr("Consultation", "Consultation") + f" {tariff['consulted_on']} · "
                       + rule(tariff["fee"], base["gross_entry"], fr))
            if "review_due" in tariff["issues"] or "review_missing" in tariff["issues"]:
                yield tr("Tarif à revoir", "Recheck terms")
            if not tariff["effective_from"]:
                yield tr("Édition mensuelle, date d’effet exacte inconnue.",
                         "Monthly edition, exact start date unknown.")
            threshold = case["break_even_price"] or case["break_even_value"]
            yield (tr("Débit", "Debit") + " " + eur(case["debit"]) + " · " + labels["flat"] + " "
                   + eur(case["unchanged_net"]) + " · " + tr("seuil", "threshold") + " " + eur(threshold)
                   + " · " + percent(case, fr))
            if case["later_loss"]:
                yield tr("Palier supérieur en perte.", "A higher fee step loses money.")
            for key, row in case["exits"].items():
                if key != "flat":
                    yield f"{labels[key]} · {eur(row['gross'])} − {eur(row['costs'])} = {eur(row['net'])}"
        cash = case["limits"].get("cash")
        if cash:
            yield (tr("Budget", "Cash budget") + f" {eur(cash['budget'])}"
                   + tr(" · manque à l’achat ", " · entry shortfall ") + eur(cash["entry_shortfall"])
                   + tr(" · manque avec les sorties affichées ", " · shortfall including shown exits ")
                   + eur(cash["shortfall"]))
        risk = case["limits"].get("loss")
        if risk:
            exceeds = ", ".join(f"{labels[key]} +{eur(value)}" for key, value in risk["exceeded_by"].items())
            yield (tr("Limite de perte ", "Loss limit ") + eur(risk["limit"])
                   + tr(" · dépassements sur les sorties chiffrées ", " · excess on priced exits ")
                   + (exceeds or tr("aucun", "none")))
        passive = case["passive"]
        if not name or "start" in passive:
            yield from passive_lines(passive, fr)


def passive_lines(passive, fr):
    def tr(french, english):
        return french if fr else english

    def eur(value):
        return money(value, fr)

    if "start" not in passive:
        yield tr("Pour comparer l’épargne, préciser les dates de début et de fin.",
                 "Savings comparison needs exact start and end dates.")
        return
    yield (tr("Même capital", "Same capital") + f" {eur(passive['capital'])} · {passive['start']} → {passive['end']}"
           + tr(" · fin exclue, espèces sans intérêt ni frais 0 € net", " · exclusive end, idle fee-free cash €0 net"))
    savings = passive["savings"]
    if not savings:
        yield tr("Épargne non chiffrée. Taux daté, valide et documenté requis.",
                 "Savings not priced. A valid documented and dated rate is required.")
    else:
        yield (tr("Taux déclaré, à vérifier", "Declared rate, verify") + f" · {savings['source']} · "
               + f"{savings['published']} · {savings['valid_from']} → {savings['valid_until']}")
        yield (tr("Dates de valeur", "Value dates") + f" · {savings['value_from']} → {savings['value_until']} · "
               + f"{eur(passive['capital'])} × {_pct(savings['annual_pct'], fr)} × {savings['days']}/365"
               + f" ≈ {_interest(savings['interest'], fr)}")
        yield (tr("Taxe déclarée ", "Assumed tax ") + _pct(savings["tax_pct"], fr)
               + f" ({_interest(savings['tax_eur'], fr)}) · " + tr("frais ", "fees ")
               + eur(savings["fees_eur"]) + f" · net ≈ {_interest(savings['net'], fr)}")


def answer(data, lang):
    return (data["message"] if data["state"] != "ESTIMATE"
            else "\n".join(lines(data, lang == "fr")))
