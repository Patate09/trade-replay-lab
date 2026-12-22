"""One synthetic cash exercise with the same capital and horizon for the passive comparator."""

from decimal import Decimal as D

from common import RELEASE, Problem, minutes
from local_html import fr, output, page, panel, table
from pricing import spot
from sample import sample_plan


def demonstration(out=None):
    plan = sample_plan()
    savings = plan["profile"]["savings"]
    if (savings["source"] != "SYNTHETIC" or savings["currency"] != "EUR" or
            savings["as_of"] != plan["date"] or savings["valid_until"] < plan["date"] or
            savings["fees_base"] or savings["tax_pct"] or savings["accrual"] != "linear_minutes"):
        raise Problem("Hypothèse d’épargne fictive à revalider")
    until = "10:30"
    duration = minutes(until)-minutes(plan["at"])

    def scenario(exit_price, step=".1"):
        return spot("CUSTOM", "EUR", 1, 100, exit_price, ".01", day=plan["date"], maker=0, taker=100,
                    base_asset="UNIT", buy_fee_asset="base", sell_fee_asset="quote",
                    quantity_step=step, min_quantity=".1", min_notional="1")

    target, stop, gap = scenario(110), scenario(90), scenario("85.50")
    win, loss = D(target["net"]), -D(stop["net"])
    capital = D(target["entry_cost"])
    passive = capital * D(str(savings["annual_pct"])) / 100 * duration / 525600
    doc = dict(schema="trade-spot-example/1", version=RELEASE, paper_only=True, private=True, synthetic=True,
               date=plan["date"], at=plan["at"], until=until, timezone=plan["profile"]["market"]["timezone"],
               target=target, stop=stop, gap=gap, gap_formula="90 × (1 − 5 / 100)",
               required_win_rate=str(loss/(loss+win)) if win > 0 else None,
               win_rate_formula="perte au stop / (gain à la cible + perte au stop), si gain positif",
               tax="Non modélisée, aucun pays présumé", fx="EUR sans conversion",
               passive=dict(**savings, minutes=duration, capital=str(capital), net=format(passive, "f"),
                            reference="assets/example.json", formula="capital × (annual_pct / 100) × minutes / 525600"),
               sensitivity=scenario(110, ".01"))
    return output(doc, out, "spot", render)


def render(doc):
    target, passive = doc["target"], doc["passive"]
    intro = ("À la cible, les liquidités récupérées restent inférieures à la mise. "
             "Les 0,09 unité restantes sont encore détenues. Leur valeur de revente reste incertaine.")
    rows = []
    for key, label in (("target", "Cible"), ("stop", "Stop"), ("gap", "Gap sous le stop")):
        x = doc[key]
        rows.append((label, *(fr(x[f], 2) for f in ("exit", "gross", "costs_excluding_residual",
                                                    "remaining_value", "net", "break_even"))))
    content = panel("Bilan de trésorerie en EUR", table(
        ("Hypothèse", "Sortie", "Brut", "Coûts", "Solde non encaissé", "Net en liquidités", "Point mort"), rows)
        + '<p class="note">Aucun taux de réussite ne suffit à équilibrer la trésorerie avec cette cible et ce stop. '
        'La formule perte au stop / (gain à la cible + perte au stop) exige un gain positif.</p>'
        '<p>Brut = (sortie − entrée) × quantité achetée. Net en liquidités = brut − coûts − solde non encaissé. '
        'Le point mort est le premier prix coté qui couvre le débit initial et respecte les minimums.</p>')
    content += panel("Reconstituer la sortie", (
        "<p>Exercice fictif du 03/03/2025 de 10 h 15 à 10 h 30 à New York. Une unité à 100 EUR. "
        "Rôle taker dans les deux sens, à 1 % fictif par opération. Minimum de 0,1 unité et de 1 EUR. "
        "Pas de prix de 0,01 EUR. Glissement et autres frais supposés nuls. Fiscalité et pays non modélisés. "
        "Aucun change.</p>"
        "<p>Après prélèvement de 1 × 1 % en actif, il reste 0,99 unité. Au pas de 0,1, la sortie porte sur "
        "0,9 unité. À la cible, 0,9 × 110 × 99 % − 100 = −1,99 EUR de trésorerie.</p>"
        "<p>L’écart de 11,99 EUR comprend 0,01 × 110 = 1,10 EUR de frais en actif valorisés à la cible, "
        "0,9 × 110 × 1 % = 0,99 EUR de frais en devise et 0,09 × 110 = 9,90 EUR de solde non encaissé. "
        "En comptant ce solde au prix fictif de sortie, la variation indicative est de −1,99 + 9,90 = +7,91 EUR "
        "avant les frais éventuels de sa revente.</p>"
        "<p>Hypothèse de gap de 5 % sous le stop, soit 90 × 0,95 = 85,50 EUR. La perte peut être supérieure.</p>"))
    content += panel("Même capital, mêmes quinze minutes", (
        f"<p>Épargne fictive de {fr(passive['annual_pct'])} % par an. "
        f"{fr(passive['capital'])} × ({fr(passive['annual_pct'])} / 100) × {passive['minutes']} / 525 600 ≈ "
        f"{fr(D(passive['net']).quantize(D('0.00000001')))} EUR. "
        "Source locale assets/example.json du 03/03/2025. Calcul linéaire sans frais ni impôt supposés.</p>"))
    content += panel("Sensibilité au pas de quantité", (
        f"<p>Avec un pas fictif de 0,01, la sortie porte sur {fr(doc['sensitivity']['sell_quantity'])} unité. "
        f"Le net en liquidités à la cible devient {fr(doc['sensitivity']['net'])} EUR. "
        "Cet écart dépend de la quantité effectivement cessible. Aucune exécution n’est garantie.</p>"))
    return page(f"{fr(target['net'])} EUR de trésorerie à la cible", "COMPTANT FICTIF", intro, content)
