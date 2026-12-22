"""Beginner checks use only public catalogue terms and invented, anonymous purchases."""
import contextlib
import io
import json
import subprocess
import sys
from unittest.mock import patch

from base import Local, ROOT, SKILL
from common import RELEASE
from fee_question import EXAMPLE, read_question
from pricing import find
from run import execute, parser


BRUSSELS = "SAXO-BE-BRU-BRONZE"


def ask(*args):
    return execute(parser().parse_args(["frais", *args]))


def call(folder, *args, skill=False, env=None):
    main = SKILL/"scripts/run.py" if skill else ROOT/"replay.py"
    return subprocess.run([sys.executable, "-B", main, *map(str, args)], cwd=folder, env=env,
                          input=b"", capture_output=True, timeout=30)


class ReboundQuestions(Local):
    purchase = "10 actions à 50 € chez Saxo Belgique Bronze à Bruxelles"

    def test_move_or_explicit_price_does_not_change_fees_or_exit(self):
        for command, text in (
            ("bilan", self.purchase + ", si le cours baisse de 20 %, combien faut-il regagner pour retrouver ma mise après frais ?"),
            ("bilan", self.purchase + ", le prix passe à 40 €"),
            ("bilan", self.purchase.replace("50 €", "50 € par titre") + ", baisse de 20 %"),
            ("bilan", self.purchase.replace("50 €", "50 € chacune") + ", baisse de 20 %"),
            ("bilan", "10 actions à 50 € chez Saxo Belgique Bronze sur la bourse de Bruxelles, baisse de 20 %"),
            ("brief", "10 shares at €50 with Saxo Belgium Bronze on the Brussels stock exchange, down 20%"),
            ("bilan", "$trade-replay Si j’achète " + self.purchase + ", si le cours baisse de 20 % ?"),
            ("brief", "Using $trade-replay, if I buy 10 shares at €50 with Saxo Belgium Bronze in Brussels, down 20%?"),
            ("brief", "10 shares at €50 with Saxo Belgium Bronze in Brussels, down 20%, how much to break even after fees?"),
            ("brief", "10 shares at €50 with Saxo Belgium Bronze in Brussels, if it falls to €40, how much to break even?"),
        ):
            with self.subTest(text=text):
                actual = execute(parser().parse_args([command, "--question", text]))
                self.assertEqual(actual["state"], "ESTIMATE")
                self.assertTrue(actual["paper_only"])
                self.assertFalse(actual["synthetic"])
                self.assertEqual(actual["base"]["debit"], 502)
                self.assertEqual(actual["rebound"]["from_price"], 40)
                self.assertEqual(actual["rebound"]["to_price"], 50.4)
                self.assertEqual(actual["rebound"]["rise_eur"], 104)
                self.assertEqual(actual["rebound"]["rise_pct"], 26)
                self.assertNotIn(text, json.dumps(actual, ensure_ascii=False))
        self.assertFalse(list(self.d.iterdir()))

    def test_unchanged_fees_for_two_or_ten_shares_change_the_required_recovery(self):
        for quantity, loss, target, rate, prior in ((10, 104, 50.4, 26, -.10), (2, 24, 52, 30, -.02)):
            for label, text in (
                ("bilan", f"$trade-replay {quantity} actions à 50 € chez Saxo Belgique Bronze à Bruxelles, baisse de 20 %"),
                ("brief", f"$trade-replay {quantity} shares at €50 with Saxo Belgium Bronze in Brussels, down 20%"),
            ):
                with self.subTest(quantity=quantity, label=label):
                    result = execute(parser().parse_args([label, "--question", text]))
                    self.assertEqual(result["base"]["debit"], quantity * 50 + 2)
                    self.assertEqual(result["exits"]["move"]["net"], -loss)
                    self.assertEqual(result["exits"]["flat"]["net"], -4)
                    self.assertEqual(result["rebound"], dict(state="below", from_price=40, rise_eur=loss,
                                     rise_pct=rate, to_price=target, at_price=0, prior_net=prior))
        explicit = self.purchase.replace("à 50 €", "pour 50 € hors frais") + ", baisse de 20 %"
        result = execute(parser().parse_args(["bilan", "--question", explicit]))
        self.assertEqual(result["base"]["gross_entry"], 50)
        self.assertEqual(result["rebound"]["rise_pct"], 35)

    def test_from_an_amount_at_a_fee_step_and_at_zero(self):
        for text, basis, threshold in (
            ("pour 500 € chez Saxo Belgique Bronze à Bruxelles, baisse de 20 %", 400, 504),
            ("une action à 990 € chez Bolero en Allemagne, le cours monte à 1000,01 €", 1000.01, 1010),
            ("une action à 990 € chez Bolero en Allemagne, cours actuel 1 000,01 €", 1000.01, 1010),
            ("one share at €990 with Bolero in Germany, current price €1 000.01", 1000.01, 1010),
            (self.purchase + ", après une chute de 100 %", 0, None),
            (self.purchase + ", hausse de 5 %, quel est le net après frais ?", 52.5, 52.5),
        ):
            with self.subTest(text=text):
                proc = call(self.d, "bilan", "--question", text, "--json", skill=True)
                self.assertEqual(proc.returncode, 0, proc.stdout)
                rebound = json.loads(proc.stdout)["rebound"]
                self.assertEqual((rebound["from_price"], rebound["to_price"]), (basis, threshold))
        self.assertFalse(list(self.d.iterdir()))

    def test_ambiguous_moves_and_changing_scope_cannot_be_ignored(self):
        invalid = (
            self.purchase + ", baisse de -20 %", self.purchase + ", hausse de 1 % et baisse de 3 %",
            self.purchase + ", le cours descend à 60 €", self.purchase + ", le cours monte à 40 €",
            self.purchase + ", la commission baisse de 20 %", self.purchase + ", le courtage baisse de 20 %",
            self.purchase + ", le tarif du courtier baisse de 20 %", self.purchase + ", le tarif baisse de 20 %",
            self.purchase + ", le marché de Bruxelles baisse de 20 %",
            self.purchase + ", la bourse de Bruxelles baisse de 20 %",
            "10 shares at €50 with Saxo Belgium Bronze in Brussels, the Brussels stock exchange falls 20%",
            "10 actions à 50 € par achat chez Saxo Belgique Bronze à Bruxelles, baisse de 20 %",
            "10 shares at €50 per purchase with Saxo Belgium Bronze in Brussels, down 20%",
            "10 shares at €50 for the shares with Saxo Belgium Bronze in Brussels, down 20%",
            "10 shares at €50 for my shares with Saxo Belgium Bronze in Brussels, down 20%",
            self.purchase + ", la formule baisse de 20 %", self.purchase + ", le marché baisse de 20 %",
            "10 shares at €50 with Saxo Belgium Bronze in Brussels, the broker drops by 20%",
            self.purchase + " avec une retenue fiscale, baisse de 20 %", self.purchase + ", les frais chutent de 5 %",
            self.purchase + " et droits de timbre, baisse de 20 %", self.purchase + ", frais de change, baisse de 20 %",
            "10 shares at €50 with Saxo Belgium Bronze in Brussels, commission drops by 20%",
            "10 shares at €50 with Saxo Belgium Bronze in Brussels, the dividend falls by 20%",
            self.purchase + " avec TVA, baisse de 20 %", self.purchase + " avec change, baisse de 20 %",
            "$trade-replay " + self.purchase + ", prix actuel 40 $",
            "10 shares at €50 with Saxo Belgium Bronze in Brussels, if it falls to €60",
            "10 shares at €50 with Saxo Belgium Bronze in Brussels, if it rises to €50",
            self.purchase + ", baisse de 20 %, sauf erreur", self.purchase + ", baisse de 20 % avec TOB",
            self.purchase + ", cours actuel 40", self.purchase + ", prix actuel 40 $",
            self.purchase + ", si le cours baisse de 20 % et que je revends deux fois",
            self.purchase + ", si le cours ne baisse pas de 20 %", self.purchase + ", baisse de 100,01 %",
            self.purchase + ", baisse de 20 % avec marge", self.purchase + ", baisse de 20 % puis passe un ordre",
            self.purchase + " et un stop à 45 €, baisse de 20 %", self.purchase + ", baisse de 20 %, code TEST-PRIVE",
            "pour 500 € chez Saxo Belgique Bronze à Bruxelles, cours actuel 40 €",
            "budget de 500 € chez Saxo Belgique Bronze à Bruxelles, baisse de 20 %",
            "pour 500 € frais inclus chez Saxo Belgique Bronze à Bruxelles, baisse de 20 %",
            "10 shares at €50 with Saxo Belgium Bronze in Brussels, tax, down 10%",
            "10 shares at €50 with Saxo Belgium Bronze in Brussels, not down 10%",
            self.purchase + "\n, baisse de 20 %", self.purchase + " " * 480 + ", baisse de 20 %",
        )
        for text in invalid:
            with self.subTest(text=text):
                refusal = execute(parser().parse_args(["bilan", "--question", text]))
                self.assertEqual(refusal["state"], "INCOMPLETE")
                self.assertNotIn("rebound", refusal)
                self.assertNotIn("TEST-PRIVE", json.dumps(refusal))
        missing = execute(parser().parse_args(["brief", "--question", "10 shares at €50 with Saxo in Brussels, down 20%"]))
        self.assertEqual(missing["missing"], ["entity", "tier"])
        self.assertNotIn("base", missing)

    def test_ambiguous_cli_arguments_do_not_echo_the_question(self):
        for flags in (("--demo", "rebond"), ("--stdin",), ("--question", "autre")):
            proc = call(self.d, "bilan", "--question", "ESSAI-ANONYME", *flags)
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn(b"ESSAI-ANONYME", proc.stdout + proc.stderr)


class FeeQuestions(Local):
    def test_real_skill_prompt_and_only_the_explicit_invocation_are_safe_to_strip(self):
        ui = (SKILL/"agents/openai.yaml").read_text(encoding="utf-8").splitlines()
        prompt = json.loads(next(l.split(": ", 1)[1] for l in ui if l.strip().startswith("default_prompt:")))
        for raw in (prompt, "$trade-replay 10 actions fictives à 50 € chez Saxo Belgique Bronze à Bruxelles",
                    "Use $trade-replay, 10 fictional shares at €50 with Saxo Belgium Bronze in Brussels",
                    "$trade-replay 10 paper shares at €50 with Saxo Belgium Bronze in Brussels"):
            with self.subTest(raw=raw):
                result = ask(raw)
                self.assertEqual(result["state"], "ESTIMATE")
                self.assertEqual((result["quantity"], result["gross_entry"], result["debit"]), (10, 500, 502))
                self.assertEqual(result["tariff"]["id"], BRUSSELS)
        for raw in ("$trade-replay 10 actions à $50", "$trade-replay 10 shares at €50 account USD",
                    "$trade-replay-else 10 actions à 50 €", "$trade-replay -10 actions à 50 €",
                    "10 actions à 50 € $trade-replay", "$trade-replay Achète 10 actions à 50 €"):
            self.assertEqual(ask(raw, "--tarif", BRUSSELS)["state"], "INCOMPLETE")

    def test_do_not_multiply_a_total_or_spend_more_than_an_all_in_amount(self):
        for suffix in ("pour la totalité", "pour l’achat complet", "pour tout le lot",
                       "pour la position entière", "toutes ensemble", "pour la totalité des titres",
                       "for the whole purchase", "for the entire position", "combined", "overall",
                       "for both shares", "for the whole order", "par achat", "par transaction", "par ordre",
                       "/achat", "/ordre", "per purchase", "per order", "per transaction", "/purchase",
                       "for the shares", "for my shares", "for the position", "for the order"):
            with self.subTest(suffix=suffix):
                data = ask("10 actions à 500 € " + suffix, "--tarif", BRUSSELS)
                self.assertEqual(data.get("reason"), "total")
                self.assertNotIn("gross_entry", data)
        for raw in ("J’investis 500 € en incluant les frais", "Pour 500 € dont les frais",
                    "J’investis 500 € avec les frais inclus", "Pour 500 € courtage compris",
                    "Pour 500 € tout inclus", "Pour 500 € y compris le courtage",
                    "I invest €500 including commissions", "I invest €500 including all brokerage fees",
                    "I invest €500 inclusive of fees", "I invest €500 commissions included",
                    "I invest €500 including brokerage", "I invest €500 with fees included"):
            with self.subTest(raw=raw):
                data = ask(raw, "--tarif", BRUSSELS)
                self.assertEqual(data.get("reason"), "amount")
                self.assertNotIn("debit", data)

    def test_total_before_fees_shared_across_whole_units_is_never_multiplied(self):
        for raw in ("Je mets en tout 500 € avant frais sur 10 actions",
                    "10 actions pour 500 € hors frais", "10 titres pour 500 EUR avant les frais",
                    "500 euros hors frais pour les 10 titres",
                    "10 shares for €500 before fees", "In total, €500 before fees for 10 fictional shares"):
            with self.subTest(raw=raw):
                result = ask(raw, "--tarif", BRUSSELS)
                self.assertEqual(result["state"], "ESTIMATE")
                self.assertEqual((result["quantity"], result["unit_price"], result["gross_entry"]), (10, 50, 500))
                self.assertEqual((result["debit"], result["break_even_price"]), (502, 50.4))
        raw = "Je mets en tout 500 € avant frais sur 10 actions à Bruxelles chez Saxo Belgique, quelle hausse pour être à zéro ?"
        self.assertEqual(ask(raw).get("missing"), ["tier"])
        self.assertEqual(ask(raw + " Bronze")["debit"], 502)
        self.assertEqual(ask("J’investis en tout 500 € avant frais", "--tarif", BRUSSELS)["debit"], 502)

    def test_never_infer_a_price_from_rounding_or_conflicting_amount_labels(self):
        for raw in ("3 actions pour 500 € hors frais", "500,01 € avant frais sur 10 actions",
                    "10 actions pour 500 € hors frais pièce", "10 shares for €500 before fees each",
                    "500 € avant frais pour 10 actions à 49 €", "10 actions à 500 € en tout",
                    "10 actions pour 500 €", "10 actions pour 500 € frais inclus",
                    "Budget de 500 € avant frais sur 10 actions", "10 actions pour 500 € hors frais × 2",
                    "500 € avant frais sur 10 actions et 3 titres", "10 actions pour 500 € hors frais par titre"):
            with self.subTest(raw=raw):
                result = ask(raw, "--tarif", BRUSSELS)
                self.assertEqual(result["state"], "INCOMPLETE")
                self.assertNotIn("gross_entry", result)
                self.assertNotIn("debit", result)

    def test_punctuation_and_total_labels_cannot_multiply_the_purchase(self):
        for suffix in ("(total hors frais)", ", total avant frais", "— prix total", "pour la ligne",
                       "pour toute la ligne", "la position entière", "pour l’ensemble des titres",
                       "(total before fees)", "for the full position", "for the entire lot", "all together",
                       "au global", "montant global", "la ligne complète", "pour le groupe", "pour toutes",
                       "pour tout", "pour toutes les actions", "pour le paquet", "for the group", "for the lot",
                       "for the bundle", "for all ten", "pour mes dix titres", "les dix actions ensemble"):
            with self.subTest(suffix=suffix):
                data = ask("10 actions à 500 € " + suffix, "--tarif", BRUSSELS)
                self.assertEqual(data.get("reason"), "total")
                self.assertNotIn("gross_entry", data)

    def test_spelled_counts_keep_their_unit_and_ambiguous_quantities_stop(self):
        for raw, count in (("dix actions à 500 € hors frais", 10), ("Ten shares at €500 before fees", 10),
                           ("Si j’achète deux actions fictives à 500 €", 2),
                           ("If I buy three fictional shares at €500", 3),
                           ("Je mets en tout 500 € avant frais sur dix actions", 10)):
            with self.subTest(raw=raw):
                result = ask(raw, "--tarif", BRUSSELS)
                self.assertEqual(result.get("quantity"), count)
                self.assertEqual(result["gross_entry"], 500 if "en tout" in raw else 500 * count)
        for raw in ("quatre-vingt-dix actions à 500 € hors frais", "cent dix actions à 500 € hors frais",
                    "two hundred ten shares at €500 before fees", "twenty-one shares at €500 before fees",
                    "vingt et une actions à 500 € hors frais", "un millier d’actions à 500 € hors frais",
                    "quelques actions à 500 € hors frais", "500 € avant frais pour quinze actions",
                    "dix actions et 3 titres à 500 €", "actions à 500 € hors frais"):
            with self.subTest(raw=raw):
                self.assertEqual(ask(raw, "--tarif", BRUSSELS)["state"], "INCOMPLETE")

    def test_a_spending_cap_is_never_passed_as_principal(self):
        for raw in ("Je peux investir 500 € au maximum", "J’investis 500 € max.", "Pour 500 € au plus",
                    "J’investis 500 € sans dépasser mon plafond", "Je peux mettre 500 € grand maximum",
                    "I can invest €500 at most", "I could invest €500 max", "Up to €500 before fees",
                    "500 € hors frais si possible, plafond ferme", "10 actions à 50 € budget tout inclus",
                    "Pour 10 € frais d’achat compris", "Pour 10 € frais de transaction inclus",
                    "J’investis 10 € en comprenant les frais d’entrée", "Pour 10 € commission de courtage incluse",
                    "J’investis 10 €, les frais sont inclus", "Pour 10 €, frais à l’achat compris",
                    "Pour 10 € tous frais inclus", "I invest €10 including purchase fees",
                    "I invest €10 including entry commissions", "I invest €10 with brokerage costs included",
                    "I invest €10, trading costs included", "I invest €10 inclusive of purchase charges"):
            with self.subTest(raw=raw):
                result = ask(raw, "--tarif", BRUSSELS)
                self.assertEqual(result["state"], "INCOMPLETE")
                self.assertNotIn("debit", result)

    def test_a_verb_is_not_proof_of_broker_entity_or_venue(self):
        for raw in ("What would the fees be for 10 shares at €50 with Saxo Bronze in Brussels?",
                    "Would I be in profit on 10 shares at €50 with Saxo Bronze in Brussels?",
                    "Will it be expensive to invest €500 with Saxo Gold in Paris?"):
            with self.subTest(raw=raw):
                result = ask(raw)
                self.assertEqual(result.get("missing"), ["entity"])
                self.assertNotIn("gross_entry", result)
        for label in ("Saxo BE Bronze", "Saxo Belgium Bronze", "Saxo Bank BE Bronze"):
            self.assertEqual(ask("10 shares at €50 with " + label + " in Brussels")["tariff"]["id"], BRUSSELS)
        for raw in ("10 actions à 50 €, combien de frais en tout ?", "10 actions à 50 € pièce, frais au total ?",
                    "10 shares at €50 each. What are the total fees?", "10 shares at €50, what is the total commission?"):
            with self.subTest(raw=raw):
                result = ask(raw, "--tarif", BRUSSELS)
                self.assertEqual(result.get("gross_entry"), 500)

    def test_follow_up_only_requests_missing_parts_and_reuses_the_purchase(self):
        q = "J’investirais 500 € hors frais sur une action à Bruxelles avec mon compte en EUR chez Saxo Belgique"
        incomplete = ask(q)
        self.assertEqual(incomplete["reason"], "tariff")
        self.assertEqual(incomplete["missing"], ["tier"])
        self.assertNotIn("tariff", incomplete)
        self.assertNotIn("debit", incomplete)
        for text, keys in (("10 actions à 50 € chez Saxo Belgique Bronze", ["market"]),
                           ("10 shares at €50 with Saxo Silver in Brussels", ["entity"]),
                           ("10 actions à 50 € chez Saxo Belgique", ["tier", "market"]),
                           ("10 shares at €50 with Bolero", ["market"])):
            self.assertEqual(ask(text)["missing"], keys)
        with patch("sys.stdin.isatty", return_value=True), \
                patch("builtins.input", side_effect=[q, "Bronze"]) as read, contextlib.redirect_stderr(io.StringIO()):
            data = ask()
        self.assertEqual(read.call_count, 2)
        self.assertEqual((data["quantity"], data["gross_entry"], data["debit"]), (None, 500, 502))
        self.assertEqual(data["break_even_value"], 504)
        self.assertFalse(list(self.d.iterdir()))

    def test_natural_question_without_an_instrument_or_profile(self):
        for text in (EXAMPLE["fr"], EXAMPLE["en"], "10 titres à 50,00 euros chez Saxo Belgique Bronze à Bruxelles",
                     "10 × 50 € SAXO-BE-BRU-BRONZE", "10x50€ avec le tarif saxo-be-bru-bronze",
                     "Chez Saxo Belgique Bronze à Bruxelles, j’achète 10 actions au prix de 50 EUR. Quels frais ?"):
            with self.subTest(question=text):
                result = ask(text)
                self.assertEqual(result["state"], "ESTIMATE")
                self.assertTrue(result["paper_only"])
                self.assertEqual(result["version"], RELEASE)
                self.assertEqual((result["quantity"], result["unit_price"], result["gross_entry"]), (10, 50, 500))
                self.assertEqual((result["entry_commission"], result["unchanged_net"], result["debit"]), (2, -4, 502))
                self.assertEqual(result["tariff"]["id"], BRUSSELS)
                self.assertNotIn("sim", result)

    def test_single_share_and_the_sale_price_are_valid_questions(self):
        for text in ("Si j’achète une action à 50 € quel prix de vente couvre les frais ?",
                     "Un titre à 50 euros", "If I buy a share at €50 what are the fees?"):
            with self.subTest(text=text):
                self.assertEqual(ask(text, "--tarif", BRUSSELS)["quantity"], 1)

    def test_notional_is_explicitly_before_fees_and_has_no_made_up_quantity(self):
        for text in ("J’investis 1 000,50 €", "Pour 1\u202f000,50 EUR hors frais", "1000.50 euros d’actions",
                     "Si je mets 1000,50 € avant les frais ?", "J’achète 1000,50 € d’actions"):
            result = ask(text, "--tarif", BRUSSELS)
            self.assertEqual(result["gross_entry"], 1000.5)
            self.assertIsNone(result["quantity"])
            self.assertIsNone(result["unit_price"])
            self.assertEqual(result["debit"], 1002.5)

    def test_ask_for_missing_data_no_default_tariff_no_guessed_price(self):
        for text, reason in (("10 actions", "price"), ("50 € par action", "quantity"),
                             ("10 actions à 50 €", "tariff"), ("10 actions à 50 € chez Saxo", "tariff"),
                             ("10 actions à 50 € chez Saxo Bronze à Bruxelles", "tariff"),
                             ("10 actions à 50 € chez Saxo Belgique à Bruxelles", "tariff"),
                             ("10 actions à 50", "currency"), ("10 actions à 50 USD", "currency"),
                             ("500 € frais inclus", "amount"), ("10 actions pour 500 €", "amount"),
                             ("Un prix de 50 € pour couvrir les frais", "amount"),
                             ("Un budget de 500 € hors frais", "amount"),
                             ("10 actions à 50 € sur compte SEK", "currency")):
            with self.subTest(text=text):
                result = ask(text)
                self.assertEqual(result["reason"], reason)
                self.assertNotIn("debit", result)
                self.assertNotIn("tariff", result)

    def test_never_silently_discard_extras_or_conflicts(self):
        for text in ("10 actions à 50 € puis 20 à 40 €", "10 actions à 50 € avec 2 € de frais",
                     "10 actions à 50 € et 3 %", "10 actions à 50 € chez Bolero", "10 actions à 50 € à Paris",
                     "10 actions à 50 € GOLD", "10 actions à 50 € chez Saxo ou Bolero",
                     "10 actions à 50 € BOLERO-DE", "10 actions à 50 € le 2026-12-22",
                     "0 action à 50 €", "1,5 action à 50 €", "1 action à 0 €", "1 action à 1,000 €",
                     "2 actions à -10 €", "2 actions à 1e4 €", "2 actions à 15,33.20 €", "9"*550):
            with self.subTest(text=text):
                self.assertEqual(ask(text, "--tarif", BRUSSELS)["state"], "INCOMPLETE")

    def test_total_is_never_silently_multiplied_by_quantity(self):
        for suffix in ("au total", "en tout", "pour les dix", "in total", "pour l’ensemble",
                       "le lot", "les dix", "total", "for all"):
            with self.subTest(suffix=suffix):
                result = ask("10 actions à 500 € " + suffix, "--tarif", BRUSSELS)
                self.assertEqual(result["reason"], "total")
                self.assertNotIn("gross_entry", result)
        for text in ("pour 50 € pièce", "10 actions à €50M", "10 actions à €50k", "10 actions à €50.00M",
                     "10 actions à 50 € frais de courtage inclus", "10 titres à 50 € après frais",
                     "10 actions à 50 € avec commission incluse", "pour 500 € l’action", "pour 500 € tout compris",
                     "10 actions à €50 k", "10 actions à 50 €k", "pour 50 €/action", "pour 50 € le titre",
                     "10 actions à 50 € TTC", "10 actions à 50 € net de frais", "pour 500 € commissions incluses"):
            with self.subTest(text=text):
                self.assertEqual(ask(text, "--tarif", BRUSSELS)["state"], "INCOMPLETE")

    def test_online_only_and_one_order_without_expert_market_or_foreign_plans(self):
        result = ask("10 actions à 50 € chez Bolero sur Euronext Expert Market à Bruxelles")
        self.assertEqual(result["reason"], "service")
        for extra in ("par téléphone", "au guichet", "en deux ordres", "via AutoInvest", "en agence",
                      "sur le Nasdaq", "chez DEGIRO", "via Trade Republic", "chez Saxo France", "chez Saxo Bank UK",
                      "sur un compte en THB", "en CFDs", "en ETFs", "en vente à découvert", "avec formule VIP",
                      "en deux fois", "par mois", "sur compte en yens", "chez eToro", "chez AUTRE"):
            with self.subTest(extra=extra):
                result = ask("10 actions à 50 € " + extra, "--tarif", BRUSSELS)
                self.assertEqual(result["state"], "INCOMPLETE")
                self.assertNotIn("rise_eur", result)

    def test_beginner_can_ask_about_a_loss_in_plain_language(self):
        questions = ("Si le prix ne bouge pas, combien est-ce que je perds pour 500 € hors frais ?",
                     "Je mets 500 euros d’actions. Que me coûte la revente au même prix ?",
                     "Si j’achète 10 actions à 50 € pièce, combien me coûte l’aller-retour ?",
                     "If I buy 10 shares at €50 a share, what would I lose at the same price?")
        for text in questions:
            with self.subTest(text=text):
                result = ask(text, "--tarif", BRUSSELS)
                self.assertEqual((result["gross_entry"], result["unchanged_net"]), (500, -4))

    def test_advice_leverage_and_order_requests_never_reach_the_pricer(self):
        with patch("before_buy.resolve", side_effect=AssertionError):
            for text in ("Achète 10 actions à 50 €", "Dois-je acheter 10 actions à 50 € ?",
                         "Passe un ordre pour 10 actions à 50 €", "10 actions à 50 € avec levier",
                         "Pour 500 € en CFD", "10 actions à 50 € sur marge", "Pour 500 € de crypto"):
                self.assertEqual(ask(text, "--tarif", BRUSSELS)["reason"], "scope")

    def test_unknown_unsupported_and_undated_schedules_stop(self):
        for code, reason in (("NONE", "unknown"), ("SAXO-BE-NASDAQ-BRONZE", "currency"),
                             ("IBKR-BE-EUR", "source")):
            result = ask("10 actions à 50 €", "--tarif", code)
            self.assertEqual(result["state"], "INCOMPLETE")
            self.assertEqual(result["reason"], reason)

    def test_the_catalogue_is_the_only_tariff_source(self):
        row, ref = find("equity", BRUSSELS)
        result = ask("--demo")
        self.assertTrue(result["synthetic"])
        source = result["tariff"]
        self.assertEqual(source["url"], ref["url"])
        self.assertEqual(source["dated"], "2025-10-01")
        self.assertEqual(source["consulted_on"], "2026-12-21")
        self.assertIsNone(source["effective_until"])
        self.assertFalse(source["live_verified"])
        self.assertEqual(row["fee"], source["fee"])
        for field, value in (("url", ""), ("url", "file:///x"), ("version", None),
                             ("consulted_on", ""), ("effective_from", "2026-02-29"),
                             ("effective_from", None), ("scope", ""), ("effective_from", "2027-01-01")):
            with self.subTest(field=field), patch("fee_question.find", return_value=(row, {**ref, field: value})):
                invalid = ask("--demo")
                self.assertEqual(invalid["reason"], "source")
                self.assertNotIn("gross_entry", invalid)

    def test_no_backdating_or_fabricated_day_for_a_monthly_edition(self):
        result = ask("10 actions à 50 € chez Bolero à Paris")
        self.assertEqual(result["tariff"]["id"], "BOLERO-PAR")
        self.assertIsNone(result["tariff"]["effective_from"])
        self.assertEqual(result["tariff"]["dated"], "2026-01")
        self.assertIn("unknown_effect", result["tariff"]["issues"])
        for invalid in ("2025-10-01", "2026-12-20", "2026-02-29", "yesterday"):
            self.assertEqual(ask(EXAMPLE["fr"], "--date", invalid)["reason"], "when")
        self.assertIn("review_due", ask(EXAMPLE["fr"], "--date", "2027-03-21")["tariff"]["issues"])

    def test_private_text_is_not_in_the_response_or_a_file(self):
        marker = "TEST_MARKER"
        with patch("socket.socket.connect", side_effect=AssertionError), \
                patch("sqlite3.connect", side_effect=AssertionError), \
                patch("engine.simulate", side_effect=AssertionError):
            result = ask(EXAMPLE["fr"] + " " + marker)
            self.assertEqual(result["state"], "ESTIMATE")
            self.assertNotIn(marker, json.dumps(result))
        bad = call(self.d, "frais", "IBAN " + marker, "--json")
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn(marker.encode(), bad.stdout+bad.stderr)
        self.assertFalse(list(self.d.iterdir()))

    def test_both_launchers_and_an_interactive_followup(self):
        for cmd in ("frais", "fee-check"):
            for skill in (False, True):
                result = call(self.d, cmd, "--demo", "--json", skill=skill)
                self.assertEqual(result.returncode, 0)
                self.assertEqual(json.loads(result.stdout), ask("--demo"))
        with patch("sys.stdin.isatty", return_value=True), \
                patch("builtins.input", side_effect=["10 actions à 50 €", BRUSSELS]), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(ask()["tariff"]["id"], BRUSSELS)
        self.assertFalse(list(self.d.iterdir()))

    def test_prompt_clarifies_a_price_or_quantity_and_stops_on_a_conflict(self):
        for inputs in (["10 actions", "50", "Saxo Belgique Bronze à Bruxelles"],
                       ["50 € par action", "10", BRUSSELS], ["10 actions", "50 euros", BRUSSELS]):
            with self.subTest(inputs=inputs), patch("sys.stdin.isatty", return_value=True), \
                    patch("builtins.input", side_effect=inputs) as read, contextlib.redirect_stderr(io.StringIO()):
                result = ask()
                self.assertEqual(read.call_count, len(inputs))
                self.assertEqual(result["gross_entry"], 500)
        with patch("sys.stdin.isatty", return_value=True), \
                patch("builtins.input", side_effect=["10 actions à 50 €", "50 €"]), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(ask()["reason"], "conflict")

    def test_demo_cannot_fill_in_or_replace_user_inputs(self):
        for args in (("10 actions à 50 €",), ("--date", "2026-12-21"), ("--tarif", BRUSSELS)):
            self.assertEqual(ask("--demo", *args)["state"], "INCOMPLETE")
        with contextlib.redirect_stderr(io.StringIO()):
            for option in ("--out", "--journal", "--download", "--profile"):
                with self.assertRaises(SystemExit):
                    parser().parse_args(["frais", "--demo", option])
