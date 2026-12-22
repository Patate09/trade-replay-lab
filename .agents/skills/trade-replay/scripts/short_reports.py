"""Short local views derived only from already validated company and rehearsal reports."""
from __future__ import annotations

from company_html import FLAGS
from fee_receipt import money


EN_FLAGS = {
    "multiple_listings": "Multiple listings for one security.",
    "multiple_securities": "Several securities for this issuer.",
    "duplicate_listing": "Duplicate listing excluded.",
    "quote_unknown": "Unknown trading currency.",
    "listing_unknown": "Listing source unavailable at cutoff.",
    "series_unknown": "Series unavailable or unusable at cutoff.",
    "noncomparable_period": "Periods cannot be compared year on year.",
    "currency_change": "Currencies differ. No conversion assumed.",
    "stale_accounts": "Old accounts. Check for later publications.",
    "accounts_unknown": "Current accounts unavailable.",
    "unit_unknown": "Unknown accounting scale or currency.",
    "incomplete_metrics": "Some metrics are unavailable.",
}


def company_lines(data, lang, issuer=None):
    """No company ranking. Use IDs in place of arbitrary names or narrative from local input."""
    fr = lang == "fr"

    def tr(french, english):
        return french if fr else english

    def metric(m):
        if m["value"] is None:
            return tr("indisponible", "unavailable")
        return m["display"] if fr else m["value"] + " " + m["unit"]

    c = data["coverage"]
    label = (tr("Exercice fictif", "Fictional exercise") if data["synthetic"]
             else tr("Sources locales déclarées", "Declared local sources"))
    yield (label + " · " + data["as_of"] + tr(" · ensemble du fichier ", " · whole dataset ") + str(c["issuers"]) + tr(" sociétés", " issuers")
           + f" · {c['metrics_available']}/{c['metric_slots']}" + tr(" indicateurs disponibles", " metrics available"))
    yield tr("Marge = résultat d’exploitation / chiffre d’affaires × 100. Variation = (actuel / antérieur − 1) × 100.",
             "Margin = operating profit / revenue × 100. Growth = (current / previous − 1) × 100.")
    for card in data["cards"]:
        if issuer is not None and card["issuer"]["id"] != issuer:
            continue
        m = card["metrics"]
        yield (card["issuer"]["id"] + tr(" · chiffre d’affaires ", " · revenue ") + metric(m["revenue"])
               + tr(" · exploitation ", " · operating profit ") + metric(m["operating_profit"])
               + tr(" · marge ", " · margin ") + metric(m["margin_pct"])
               + tr(" · variation annuelle ", " · annual change ") + metric(m["growth_pct"]))
        for key in ("current", "prior"):
            period = card[key]
            if period:
                source = card["sources"][period["source"]]
                yield (f"  {period['start']} → {period['end']} · {period['source']} · "
                       + tr("publication ", "published ") + source["published_at"]
                       + tr(" · relevé ", " · collected ") + source["collected_at"] + " · " + source["url"])
        if card["flags"]:
            yield "  " + " ".join((FLAGS if fr else EN_FLAGS)[key] for key in card["flags"])
    yield tr("Aucun cours intrajournalier vérifié. Aucun classement ni conseil financier.",
             "No intraday prices verified. No rankings or financial advice.")


def rehearsal_lines(data, lang):
    """The rehearsal is always synthetic. Do not mix it with the five-share FICT card."""
    fr = lang == "fr"

    def tr(french, english):
        return french if fr else english

    def eur(value):
        if 0 < abs(value) < .01:
            return money(value, fr)
        return money(round(value, 2), fr)

    def number(value):
        text = f"{value:.2f}"
        return text.replace(".", ",") if fr else text

    before, outcome = data["before"], data["result"]
    levels, p, costs = before["levels"], before["sizing"], before["costs"]
    actual, after = outcome["reconciliation"]["actual"], data["after"]
    yield (tr("Exercice fictif · stop franchi par un gap", "Fictional exercise · price gapped through stop")
           + f" · {eur(outcome['net'])} net · {data['state']}")
    yield (f"{before['date']} · {before['at']}–{before['until']} {before['timezone']} · "
           + f"{p['quantity']} × {number(levels['entry'])} USD · {number(costs['per_base'])} USD/EUR · "
           + tr("débit ", "debit ") + eur(p["entry_cost"]))
    yield (tr("Objectif ", "Target ") + number(levels["target"]) + " USD · "
           + f"{eur(p['gross_target'])} − {eur(p['target_friction'])} ≈ {eur(p['target_net'])} net"
           + tr(" · seuil limite ", " · limit break-even ") + number(p["break_even_limit"]) + " USD")
    yield (f"Stop {number(levels['stop'])} USD · {eur(p['stop_net'])} net · "
           + tr("gap fictif à ", "paper gap at ") + number(outcome["price"]) + " USD · "
           + f"{outcome['bar_start']}–{outcome['bar_end']}")
    yield (tr("Brut − coûts ≈ net", "Gross − costs ≈ net")
           + f" · {eur(actual['gross'])} − {eur(actual['cost'])} ≈ {eur(actual['net'])}")
    fees = actual["charges"]
    yield (tr("Courtage ", "Commission ") + eur(fees["commission"]) + tr(" · change ", " · FX ") + eur(fees["fx"])
           + tr(" · taxe fictive ", " · assumed tax ") + eur(fees["tax"]) + " · spread " + eur(fees["spread"])
           + tr(" · glissement ", " · slippage ") + eur(fees["slippage"]))
    yield (tr("Équilibre objectif/stop seuls", "Target/stop only break-even")
           + tr(" · perte / (gain + perte) ≈ ", " · loss / (gain + loss) ≈ ")
           + number(100 * p["break_even_win_rate"]) + tr(" %. Ce gap sort de ce modèle.", "%. This gap falls outside it."))
    yield (tr("Perte cumulée ", "Loss so far ") + eur(after["realized_loss"])
           + tr(" · reste sur la limite journalière ", " · unused daily loss allowance ") + eur(after["available_loss"])
           + tr(" sur ", " out of ") + eur(after["daily_limit"]))
    passive = p["passive"]
    rate = passive["savings"]
    yield (tr("Épargne fictive", "Fictional savings") + f" · {rate['source']} {rate['as_of']} · "
           + f"{eur(passive['capital'])} × {number(rate['annual_pct'])}% × {rate['accrual_minutes']}/525600"
           + " ≈ " + eur(rate["net_interest"]) + tr(" · frais et impôts supposés nuls", " · fees and tax assumed zero"))
    yield tr("Hypothèses de l’exercice local FICT-LAB uniquement. Pas de plafond de perte, d’écriture ou d’ordre.",
             "Local FICT-LAB assumptions only. No loss cap, journal entry or order.")
