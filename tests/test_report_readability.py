"""Screen order, accessible amounts and offline safeguards in the three paper reports."""

from copy import deepcopy
from html import unescape
import re

from base import Local
from card import assemble, card_html, from_plan
from engine import outcome
from first_look import example_card
from report import html_report, rounding_notice
from review import summarize_period
from review_html import render
from review_sample import entries
from sample import example_window, sample_plan
from test_priority1 import stepped


def visible(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def header(page):
    return visible(page.split("<header>", 1)[1].split("</header>", 1)[0])


class ReportReadability(Local):
    @classmethod
    def setUpClass(cls):
        cls.replay = outcome(*example_window(), synthetic=True, paths=100, validation=0)
        cls.card = example_card()
        cls.period = summarize_period(entries(), "annual", "2025", demo=True)

    def test_loss_then_three_exits_before_sources_with_or_without_historical_comparison(self):
        # A separate reference table must never replace the scenario rows.
        original = {"16:00": {"counts": [2, 1, 1]}, "15:55": {"counts": [1, 1, 2]}}
        frozen = deepcopy(self.replay)
        pages = [html_report(self.replay), html_report(self.replay, original), card_html(self.card)]
        for page in pages:
            top = header(page)
            self.assertIn("Simulation bloquée · le risque de gap dépasse le budget de 1,13 EUR", top)
            self.assertNotIn("BLOCK", top)
            self.assertIn("36,13 EUR pour un budget de 35,00 EUR", top)
            self.assertIn("Hypothèses à vérifier", top)
            self.assertLess(page.index("</header>"), page.index('<table class="results">'))
            self.assertLess(page.index('<table class="results">'), page.index("<details>"))
            table = page.split('<table class="results">')[1].split("</table>")[0]
            for label in ("Sortie USD", "Brut EUR", "Coûts EUR", "Net EUR", "Point mort USD"):
                self.assertIn(f'<th scope="col">{label}</th>', table)
                self.assertEqual(table.count(f'data-label="{label}"'), 3)
            self.assertEqual(table.count('<th scope="row">'), 3)
            self.assertIn("Cible limite 103,45 +8,86 7,55 +1,32 103,16", visible(table))
            self.assertIn("Stop 100,20 −5,91 7,59 −13,50 103,19", visible(table))
            self.assertIn("Gap de 5 % 95,19 −28,68 7,45 −36,13 103,19", visible(table))
        self.assertIn("Méthode d’origine à 16 h", pages[1])
        self.assertEqual(self.replay, frozen)

    def test_rounding_disclosure_is_computed_from_the_displayed_columns_only(self):
        for page in [html_report(self.replay), card_html(self.card)]:
            self.assertIn("Résultat après frais selon la sortie", page)
            self.assertIn("Cible limite · 8,86 − 7,55 = 1,31 EUR", visible(page))
            self.assertIn("Le net arrondi en dernier est de 1,32 EUR", visible(page))
        for gross, cost, net in ((10., 4., 6.), (0, 4., -4.), (.001, .002, -.001)):
            self.assertEqual(rounding_notice({"stop": dict(gross=gross, cost=cost, net=net)}, "GBP"), "")
        note = rounding_notice({"gap": dict(gross=-8.864, cost=7.554, net=-16.418)}, "GBP")
        self.assertIn("−8,86 − 7,55 = −16,41 GBP", note)
        self.assertIn("−16,42 GBP", note)

    def test_reference_budget_explains_the_rate_even_when_the_table_shows_a_gain(self):
        raw = sample_plan()
        raw.update(symbol="ESSAI", levels=dict(entry=100, target=110, stop=98))
        raw["profile"]["costs"]["exit_per_base"] = 1
        view = visible(card_html(assemble(from_plan(raw))).split("</header>")[1].split("<section>")[0])
        self.assertIn("+3,25", view)
        self.assertIn("Le tableau suppose 1,00 USD pour 1 EUR à la sortie", view)
        self.assertIn("perte de 38,71 EUR sous le stop à 93,10 USD au taux de 1,10 USD pour 1 EUR", view)
        self.assertNotIn("Calcul du budget.", card_html(self.card))

    def test_off_tick_gap_and_zero_recovery_are_not_claimed_as_fills(self):
        raw = stepped(quantity=100, risk=595, daily_remaining=595, max_fill_quantity=100)
        raw["profile"]["costs"].pop("brackets")
        raw["profile"]["market"]["tick"] = 1
        page = visible(card_html(assemble(from_plan(raw))))
        self.assertIn("−590,00", page)
        self.assertIn("théorique à 93,10 EUR. Au pas inférieur de 93,00 EUR, le net serait de −600,00 EUR", page)
        self.assertIn("perte de 600,00 EUR sous le stop à 93,00 EUR", page)
        raw = stepped()
        raw["levels"].update(entry=.02, stop=.01, target=10)
        raw["profile"]["costs"].pop("brackets")
        raw["profile"]["costs"]["minimum_quote"] = 2
        page = visible(card_html(assemble(from_plan(raw))))
        self.assertIn("Sans pas positif, sans vente ni récupération, le net serait de −2,02 EUR", page)
        self.assertIn("perte de 4,01 EUR sous le stop à 0,0095 EUR", page)

    def test_fee_jump_after_break_even_depends_on_a_reachable_market_price(self):
        for target, recovery in ((130, "124,00"), (124, "aucun pas avant la cible")):
            raw = stepped()
            raw["levels"]["target"] = target
            page = card_html(assemble(from_plan(raw)))
            table = visible(page.split('<table class="results">')[1].split("</table>")[0])
            self.assertIn("Échéance au palier 100,01 +1,01 25,00 −23,99 Premier 99,00 Après palier · " + recovery, table)
            self.assertIn("perte de 23,99 EUR à l’échéance à 100,01 EUR", visible(page))
        for stop, where in ((102, "sous le stop"), (100.01, "au stop")):
            raw = stepped()
            raw["levels"].update(entry=104, stop=stop)
            page = visible(card_html(assemble(from_plan(raw))))
            self.assertIn("perte de 53,99 EUR " + where + " à 100,01 EUR", page)
            self.assertNotIn("aucun pas avant la cible", page)

    def test_card_header_uses_actual_quantity_and_losses(self):
        raw = sample_plan()
        raw.update(symbol="ESSAI", levels=dict(entry=100, target=110, stop=98))
        raw["profile"]["limits"]["quantity"] = 2
        top = header(card_html(assemble(from_plan(raw))))
        self.assertIn("ESSAI × 2 à 100,00 USD", top)
        self.assertIn("16,58 EUR pour un budget de 35,00 EUR", top)
        self.assertIn("17,87 EUR", top)
        self.assertIn("hypothèse fictive", top)
        self.assertNotIn("SYNTHETIC", top)

    def test_period_leads_with_net_and_keeps_all_counts_in_scope_details(self):
        page = render(self.period)
        self.assertIn("2 clôtures · 0,00 EUR brut, 2,00 EUR de coûts, −2,00 EUR net", header(page))
        self.assertNotIn("Ouverts", header(page))
        scope = page.split("<summary>Périmètre par devise et version</summary>")[1].split("</details>")[0]
        self.assertIn("Soldés et chiffrés Ouverts Refus Indéterminés Non chiffrables Annulés Remplacés 2 1 2 0 0 0 0",
                      visible(scope))

    def test_separate_currencies_missing_rate_and_no_closes(self):
        rows = entries()
        rows[1]["plan"]["costs"].update(base="USD", quote="USD")
        top = header(render(summarize_period(rows, "weekly", "2025-W10", demo=True)))
        self.assertIn("1 clôture · +10,00 EUR brut, 1,00 EUR de coûts, +9,00 EUR net", top)
        self.assertIn("1 clôture · −10,00 USD brut, 1,00 USD de coûts, −11,00 USD net", top)
        self.assertNotIn("−2,00", top)
        rows = entries()
        rows[1]["result"]["reconciliation"]["rate"]["per_base"] = None
        top = header(render(summarize_period(rows, "annual", "2025", demo=True)))
        self.assertIn("Non chiffrables · 1", top)
        self.assertIn("+9,00 EUR net", top)
        top = header(render(summarize_period([], "annual", "2025", demo=True)))
        self.assertIn("Aucun résultat net calculable", top)
        self.assertNotIn("0,00", top)

    def test_no_script_or_interpreted_user_markup(self):
        marker = "<script>alert(1)</script>"
        for view, doc, field in ((html_report, self.replay, "symbol"), (card_html, self.card, "symbol"),
                                 (render, self.period, "notice")):
            page = view(dict(doc, **{field: marker}))
            self.assertIn("default-src 'none';style-src 'unsafe-inline';base-uri 'none';form-action 'none'", page)
            self.assertNotIn("<script", page.lower())
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
            self.assertIn("content:attr(data-label)", page)
            self.assertIn("font-variant-numeric:tabular-nums", page)
