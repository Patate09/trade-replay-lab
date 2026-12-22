"""Short local views derived only from already validated company and rehearsal reports."""
from __future__ import annotations

from decimal import Decimal

from common import minutes
from company_accounts import metrics
from company_html import FLAGS, FREQ
from fee_receipt import digits, money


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
        return m["display"] if fr else f"{Decimal(m['value']):,f} {m['unit']}"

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
        yield (card["issuer"]["id"] + tr(" · résultat d’exploitation ", " · operating profit ")
               + metric(m["operating_profit"])
               + tr(" · marge ", " · margin ") + metric(m["margin_pct"])
               + tr(" · variation annuelle ", " · annual change ") + metric(m["growth_pct"]))
        for key in ("current", "prior"):
            period = card[key]
            if not period:
                if key == "current":
                    yield tr("  Chiffre d’affaires actuel indisponible.", "  Current revenue unavailable.")
                else:
                    yield tr("  Chiffre d’affaires antérieur indisponible.", "  Prior revenue unavailable.")
            else:
                source = card["sources"][period["source"]]
                frequency = (FREQ if fr else {"annual": "Full year", "quarter": "Quarter"})[period["frequency"]]
                # Normalize the prior figure in its own currency, even when growth is unavailable.
                values = m if key == "current" else metrics(period, None, data["as_of"], set())
                yield (f"  {frequency} {period['start']} → {period['end']}"
                       + tr(" · chiffre d’affaires ", " · revenue ") + metric(values["revenue"])
                       + f" · {period['source']} · "
                       + tr("publication ", "published ") + source["published_at"]
                       + tr(" · relevé ", " · collected ") + source["collected_at"] + " · " + source["url"])
        if card["flags"]:
            yield "  " + " ".join((FLAGS if fr else EN_FLAGS)[key] for key in card["flags"])
        if "noncomparable_period" in card["flags"] and card["current"]["frequency"] != card["prior"]["frequency"]:
            if card["current"]["frequency"] == "quarter":
                yield tr("  Il manque le même trimestre un an plus tôt.", "  The same quarter a year earlier is missing.")
            else:
                yield tr("  Il manque l’exercice annuel précédent.", "  The previous full year is missing.")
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

    def sale(row):
        leg = row["exit"]
        # Convert only the price impact back to USD per share. It is already in the costs.
        fill = (leg["nominal"] - leg["slippage"] - leg["spread"]) * row["exit_per_base"] / row["quantity"]
        return (number(row["price"]) + " USD → " + digits(fill, fr) + " USD · "
                + f"{eur(row['gross'])} − {eur(row['cost'])} ≈ {eur(row['net'])} net")

    before, outcome = data["before"], data["result"]
    levels, p, costs = before["levels"], before["sizing"], before["costs"]
    stop = before["lines"]["stop"]
    actual, after = outcome["reconciliation"]["actual"], data["after"]
    yield (tr("Exercice fictif · stop franchi par un gap", "Fictional exercise · price gapped through stop")
           + f" · {eur(outcome['net'])} net · {data['state']}")
    yield (f"{before['date']} · {before['at']}–{before['until']} {before['timezone']} · "
           + f"{p['quantity']} × {number(levels['entry'])} USD · {number(costs['per_base'])} USD/EUR · "
           + tr("débit ", "debit ") + eur(p["entry_cost"]))
    yield (tr("Objectif ", "Target ") + number(levels["target"]) + " USD · "
           + f"{eur(p['gross_target'])} − {eur(p['target_friction'])} ≈ {eur(p['target_net'])} net"
           + tr(" · seuil limite ", " · limit break-even ") + number(p["break_even_limit"]) + " USD")
    yield tr("Le stop déclenche la vente sans garantir son prix. Le cours peut passer directement sous ce seuil.",
             "The stop triggers a sale without guaranteeing its price. The next price can be below the stop.")
    yield tr("Cours → exécution simulée · brut − coûts ≈ net", "Quote → simulated fill · gross − costs ≈ net")
    yield "Stop " + sale(stop)
    elapsed = minutes(outcome["bar_start"]) - minutes(before["at"])
    end = minutes(outcome["bar_end"]) - minutes(before["at"])
    yield (f"Gap {outcome['bar_start']}–{outcome['bar_end']} " + tr("(après ", "(after ")
           + f"{elapsed}–{end} min) · " + sale(actual))
    yield (eur(stop["net"] - actual["net"]) + tr(" de perte en plus après le gap", " extra loss after the gap")
           + tr(" · seuil au marché ", " · market break-even ") + number(p["break_even_market"]) + " USD")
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
    yield (tr("Épargne fictive sur toute la durée prévue", "Fictional savings over the full planned horizon")
           + f" ({passive['minutes']} min) · {rate['source']} {rate['as_of']} · "
           + f"{eur(passive['capital'])} × {number(rate['annual_pct'])}% × {rate['accrual_minutes']}/525600"
           + " ≈ " + eur(rate["net_interest"]) + tr(" · frais et impôts supposés nuls", " · fees and tax assumed zero"))
    yield tr("Hypothèses de l’exercice local FICT-LAB uniquement. Pas de plafond de perte, d’écriture ou d’ordre.",
             "Local FICT-LAB assumptions only. No loss cap, journal entry or order.")
