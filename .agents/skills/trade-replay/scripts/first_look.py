"""One-screen view of the bundled FICT exercise. No user inputs or saved report."""

from card import assemble, from_plan
from common import Problem
from sample import sample_plan


def example_card():
    raw = sample_plan()
    if not (isinstance(raw, dict) and raw.get("symbol") == "FICT" and raw.get("synthetic") is True
            and isinstance(raw.get("profile"), dict) and raw["profile"].get("synthetic") is True):
        raise Problem("Expected the fictional FICT profile in assets/example.json")
    raw["levels"] = dict(entry=101.50, stop=100.20, target=103.45)
    return assemble(from_plan(raw))


def summary(card, language):
    """Use the full card's numbers and verdict. Limit the captions to this exercise."""
    p, c = card["sizing"], card["costs"]
    stress = p["budget_stress"].get("round_trip_slip_fx")
    passive = p["passive"]
    savings = passive["savings"]
    fr = language == "fr"

    def label(en, french):
        return french if fr else en

    def num(value, places=2, sign=False):
        result = format(value, f"{'+' if sign else ''}.{places}f")
        return result.replace(".", ",") if fr else result

    def overrun(value):
        amount = "<" + num(.01) if 0 < value < .01 else num(value)
        return label("excess", "dépassement") + " " + amount + " EUR"

    # A modified local profile must never get a misleading shortcut explanation.
    if not (card["paper_only"] and card["synthetic"] and card["timezone"] == "America/New_York"
            and c["base"] == "EUR" and c["quote"] == "USD" and not c["exit_per_base"]
            and p["guard_exit"] == "gap" and p["guard_price"] == p["gap_5_price"]
            and p["break_even_win_rate"] is not None and stress and stress["priced"]
            and stress["guard_exit"] == "gap" and stress["guard_price"] == p["gap_5_price"]
            and savings and savings["source"] == "SYNTHETIC" and savings["as_of"] == card["date"]
            and savings["accrual"] == "linear_minutes" and savings["fees_base"] == savings["tax_pct"] == 0):
        raise Problem("Unexpected FICT assumptions. Check the full card with example --json.")

    rows = [
        f"{card['state']} | {card['symbol']} | "
        + label("Fictional paper exercise", "Exercice fictif sur papier"),
        f"{label('Gap loss', 'Perte sur gap')} {num(-p['gap_5_net'])} EUR"
        f" | budget {num(p['risk_budget'])} EUR | {overrun(p['gap_overshoot'])}",
        f"{card['date']} {card['at']}-{card['until']} New York | {p['quantity']} x "
        f"{num(card['levels']['entry'])} USD | {num(c['per_base'])} USD/EUR",
        "",
        label("Exit            USD   Gross EUR   Costs EUR     Net EUR",
              "Sortie          USD    Brut EUR   Coûts EUR     Net EUR"),
    ]
    for key, name in (("target", label("Target", "Cible")), ("stop", "Stop"), ("gap", "Gap -5%")):
        line = card["lines"][key]
        rows.append(f"{name:<10}{num(line['price']):>9}{num(line['gross'], sign=True):>12}"
                    f"{num(line['cost']):>12}{num(line['net'], sign=True):>12}")

    rows.extend([
        label("Net = gross - round-trip costs, before rounding. Losses can be worse.",
              "Net = brut - coûts aller-retour avant arrondi. La perte peut être pire."),
        f"{label('Break-even', 'Point mort')} | {label('limit', 'limite')} {num(p['break_even_limit'])} USD"
        f" | {label('market', 'marché')} {num(p['break_even_market'])} USD",
        f"{label('Target or stop only', 'Cible ou stop seuls')} | {num(100*p['break_even_win_rate'])} % "
        + label("to break even. No forecast.", "pour équilibrer. Aucune prévision."),
        "",
        label("Stress | Market slippage", "Choc | Glissement au marché")
        + f" {num(c['slippage_bps']/100)} % -> {num(stress['entry_slip_bps']/100)} %"
        + f" | {label('exit', 'sortie')} {num(stress['exit_per_base'], 5)} USD/EUR",
        f"{label('Target', 'Cible')} {num(stress['target_net'], sign=True)} EUR"
        f" | gap {num(stress['gap_5_net'], sign=True)} EUR | {overrun(stress['gap_overshoot'])}",
        f"{label('Savings', 'Épargne')} | {num(passive['capital'], 6)} EUR x "
        f"{num(savings['annual_pct'])} % x {passive['minutes']}/525600 "
        f"= {num(savings['net_interest'], 8)} EUR",
        label("Assumed fills, fees, tax and rate. Personal tax excluded. No orders.",
              "Exécution, frais, taxe et taux fictifs. Hors impôt personnel. Aucun ordre."),
    ])
    return "\n".join(rows)
