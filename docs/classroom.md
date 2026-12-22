# Votre compte a gagné 430 €, avez-vous gagné de l’argent ?

[Français](#français) · [English](#english) · 8 min · [MIT](../LICENSE)

## Français

[Imprimer une page sans corrigé](https://patate09.github.io/trade-replay-lab/lab.html#worksheet) · Pour une séance de 10 min, la fiche autonome reprend A et B puis ajoute le cas C sur le portefeuille. Elle utilise des données fictives fixes, même si d’autres montants ont été saisis dans les ateliers. Le corrigé ci-dessous peut rester fermé. Pour une séance de 8 min, arrêtez-vous à B.

**Pour la personne qui anime.** Prévoyez une feuille et un crayon par binôme. Imprimez uniquement la fiche élève, jusqu’au trait. Lisez le titre et faites voter à main levée avant de montrer les chiffres. L’objectif est de savoir expliquer un résultat en euros, d’abord après un versement, puis après courtage.

### Fiche élève · Deux enquêtes indépendantes

Tout est fictif. Gardez vos réponses sur papier. N’utilisez aucun chiffre personnel.

**A · Le compte a gagné 430 €. Avez-vous gagné de l’argent ? · 2 min**

| Date | Valeur du compte | Versement extérieur juste après |
|---|---:|---:|
| 2026-01-02 | 1 000 € au départ | — |
| 2026-01-30 | 800 € | +500 € |
| 2026-02-27 | 1 430 € | 0 € |

Il n’y a aucun autre mouvement d’argent extérieur. Soulignez l’argent ajouté par la personne. Combien y a-t-il **juste après** le versement ? Quel est le résultat du placement sur toute la période ? Vérifiez en additionnant les résultats avant et après le versement.

**B · Trois hausses sur quatre · 3 min**

Dans chaque colonne, imaginez un nouvel achat de **10 actions à 50 € pièce**, puis une revente des 10. Le courtage est de **2 € à l’achat et 2 € à la revente** dans chaque cas. Remplissez les cases en euros. Un résultat nul compte à part.

| Opération | A | B | C | D |
|---|---:|---:|---:|---:|
| Revente par action | 50,20 € | 51,00 € | 49,00 € | 50,40 € |
| Brut · quantité × variation du prix | … | … | … | … |
| Net · brut moins les deux commissions | … | … | … | … |

Combien de résultats sont strictement positifs avant et après courtage ? Quel est le net total ? Entourez la revente qui couvre exactement les commissions.

**À deux · 1 min.** Expliquez à votre partenaire pourquoi « le compte a monté » et « trois prix sur quatre ont monté » ne suffisent pas à établir un gain. Citez le montant à vérifier dans chaque enquête.

*© 2026 Trade Replay Lab contributors · MIT · Fiche préparée avec l’aide de l’IA. Exercice sur papier, sans prévision ni conseil financier.*

---

<details>
<summary><strong>Corrigé et évaluation · 2 min</strong></summary>

**A · Le placement perd 70 €.** Le solde change de +430 €. Le versement extérieur est de 500 €. Après le versement, le compte vaut 800 + 500 = **1 300 €**.

| Vérification | Calcul en euros |
|---|---:|
| Sur toute la période | 1 430 − 1 000 − 500 = −70 |
| En deux temps | (800 − 1 000) + (1 430 − 1 300) = −200 + 130 = −70 |

Les mêmes sommes conservées en espèces aux mêmes dates, sans intérêt ni frais, laisseraient **1 500 €**. Les frais déjà prélevés sont inclus dans les soldes. Faute de ventilation, le brut et les coûts restent inconnus. Il manque un taux daté et sourcé, les dates de valeur, les frais et la fiscalité pour comparer une épargne réelle.

**B · Trois gains bruts, un gain net sur quatre.** Chaque achat débite 502 €. Pour D, la revente rapporte 504 € avant courtage, puis 502 €. Le premier prix qui couvre le courtage est **50,40 €** par action au pas supposé de 0,01 €.

| En euros | A | B | C | D | Total |
|---|---:|---:|---:|---:|---:|
| Brut | +2 | +10 | −10 | +4 | +6 |
| Courtage | 4 | 4 | 4 | 4 | 16 |
| Net | −2 | +6 | −14 | 0 | −10 |

**Si le groupe va vite.** Retirez une fois le meilleur résultat net. Il reste −10 − 6 = **−16 €**. Cette vérification décrit ces quatre opérations uniquement.

**C · Le point de départ change la conclusion.** Sur la fiche imprimable, les 500 € d’espèces sont déjà disponibles. Avant la baisse, le solde brut est de 500 + 30 × 100 + 10 × 50 = **4 000 €**. Le courtage par ligne vaut le maximum entre 2 € et 0,08 % du montant. Le net après une revente à ces cours serait de 4 000 − 2,40 − 2 = **3 995,60 €**. Avec les cours à 80 € et 40 €, le solde brut devient **3 300 €** et le net vaut 3 300 − 2 − 2 = **3 296 €**. L’écart est de **699,60 €** depuis le net courant, sous la limite de 700 €, mais de **704 €** depuis le brut affiché. Les deux reventes sont des hypothèses alternatives. Ne cumulez ni frais passés ni frais des deux scénarios. Un choc plus important reste possible.

**Évaluation orale.** Chacun doit pouvoir isoler le versement de 500 €, retrouver les −70 € par les deux méthodes et expliquer pourquoi D reste à zéro. En cas d’hésitation, demandez « Combien y avait-il juste après le versement ? » ou « Combien revient après la commission de vente ? ».

</details>

**Pour rejouer.** Ouvrir [l’atelier sur les apports](https://patate09.github.io/trade-replay-lab/lab.html#flows). Hors ligne, les deux exemples du [skill](../.agents/skills/trade-replay/SKILL.md) sont `apports --demo` et `robustesse --demo`. [Méthode des apports](../.agents/skills/trade-replay/references/FLOWS.md) · [Détail des quatre opérations](../.agents/skills/trade-replay/references/AUDIT.md).

**Hypothèses.** Compte et cours en euros, sans change. Pour B et C, actions entières au comptant, opérations successives sans capitalisation, courtage ordinaire en ligne Saxo Belgique Bronze à Bruxelles. [FEES.md](../.agents/skills/trade-replay/references/FEES.md) indique une prise d’effet le 2025-10-01 et une consultation du catalogue le 2026-12-21. Fin inconnue, tarif à vérifier. Fiscalité personnelle inconnue. Taxes, écart acheteur-vendeur, glissement et autres frais exclus. Aucune durée de détention n’est fournie pour B. Pour C, le [choc](../.agents/skills/trade-replay/references/SHOCK.md) est instantané. Le même net de 3 995,60 € resterait inchangé en espèces sans intérêt ni frais.

## English

### Your balance rose by €430. Did you make money?

[Print one page without answers](https://patate09.github.io/trade-replay-lab/lab-en.html#worksheet) · For a ten-minute session the offline handout includes A and B plus a portfolio exercise C. The sheet always uses fixed fictional amounts, regardless of earlier edits. The answer key below stays folded. For eight minutes stop after B.

**For the facilitator.** Give each pair a pencil and a sheet of paper. Print only the student sheet down to the horizontal line. Read the question aloud and take a show of hands before revealing the figures. The goal is to explain a result in euros after accounting for a deposit, then for brokerage.

### Student sheet · Two independent cases

All figures are fictional. Keep your answers on paper. Use no personal information.

**A · Your balance rose by €430. Did you make money? · 2 min**

| Date | Account value | External deposit immediately afterwards |
|---|---:|---:|
| 2026-01-02 | €1,000 opening balance | — |
| 2026-01-30 | €800 | +€500 |
| 2026-02-27 | €1,430 | €0 |

There were no other transfers into or out of the account. Underline the money the person added. What was the balance **immediately after** the deposit? What was the investment result over the whole period? Check by adding the results before and after the deposit.

**B · Three rises out of four · 3 min**

For each case, imagine buying **10 shares at €50 each** and then selling all 10. Each purchase and each sale costs **€2 in brokerage**. Complete the table in euros. Count zero separately.

| Trade | A | B | C | D |
|---|---:|---:|---:|---:|
| Resale per share | €50.20 | €51.00 | €49.00 | €50.40 |
| Gross · shares × price change | … | … | … | … |
| Net · gross less both commissions | … | … | … | … |

How many results are strictly positive before and after brokerage? What is the total net result? Circle the resale price that exactly covers brokerage.

**In pairs · 1 min.** Explain to your partner why a higher balance and three rising prices are insufficient evidence of a gain. Identify the amount to check in each case.

*© 2026 Trade Replay Lab contributors · MIT · Prepared with AI assistance. Paper exercise, no forecast or financial advice.*

---

<details>
<summary><strong>Answer key and assessment · 2 min</strong></summary>

**A · The investment lost €70.** The balance changed by +€430. The external deposit was €500. Immediately after the deposit, the account held 800 + 500 = **€1,300**.

| Check | Calculation in euros |
|---|---:|
| Whole period | 1,430 − 1,000 − 500 = −70 |
| Two periods | (800 − 1,000) + (1,430 − 1,300) = −200 + 130 = −70 |

Holding the same cash amounts on the same dates with no interest or fees would leave **€1,500**. The balances already reflect any charges deducted. Gross result and costs are unknown without a breakdown. A savings comparison would require a dated rate and source, value dates, fees and tax terms.

**B · Three gross gains, one net gain out of four.** Each purchase debits €502. In D the sale brings in €504 before brokerage and €502 afterwards. On the assumed €0.01 grid, **€50.40** per share is the first price covering brokerage.

| In euros | A | B | C | D | Total |
|---|---:|---:|---:|---:|---:|
| Gross | +2 | +10 | −10 | +4 | +6 |
| Brokerage | 4 | 4 | 4 | 4 | 16 |
| Net | −2 | +6 | −14 | 0 | −10 |

**If time permits.** Remove the best net result once. That leaves −10 − 6 = **−€16**. This check describes only these four trades.

**C · The starting point matters.** The printed sheet starts with €500 cash already available. Gross before the shock is 500 + 30 × 100 + 10 × 50 = **€4,000**. Each commission is the greater of €2 and 0.08% of the sale. Current net proceeds including cash would be 4,000 − 2.40 − 2 = **€3,995.60**. At €80 and €40 the gross value becomes **€3,300** and the net is 3,300 − 2 − 2 = **€3,296**. The loss is **€699.60** from current net, below the €700 limit, and **€704** from displayed gross. Do not combine costs from the two alternatives or deduct past charges again. A larger shock is possible.

**Oral assessment.** Each learner should identify the €500 deposit, reconcile the €70 loss both ways and explain why D breaks even. If needed, ask “What was the balance right after the deposit?” or “How much comes back after the selling commission?”

</details>

**Replay.** Open the [interactive cash flow exercise](https://patate09.github.io/trade-replay-lab/lab-en.html#flows). The [skill](../.agents/skills/trade-replay/SKILL.md) includes `flows --demo` and `robustness --demo` for offline use. [Cash flow method](../.agents/skills/trade-replay/references/FLOWS.md) · [Four-trade example](../.agents/skills/trade-replay/references/AUDIT.md).

**Assumptions.** Account and prices in euros, no FX. B and C use whole cash shares. B uses consecutive trades without compounding. The ordinary online Saxo Belgium Bronze schedule for Brussels in [FEES.md](../.agents/skills/trade-replay/references/FEES.md) took effect on 2025-10-01. The catalogue records consultation on 2026-12-21. End date unknown, verify terms. Personal tax status unknown. Tax, bid–ask spread, slippage and other costs excluded. No holding period is given for B. The [shock in C](../.agents/skills/trade-replay/references/SHOCK.md) is instantaneous. The same €3,995.60 held as cash without fees or interest would be unchanged.

## Réutilisation · Reuse

© 2026 Trade Replay Lab contributors. Conservez la [licence MIT](../LICENSE) et la mention de droits avec les copies. Keep the copyright and [MIT permission notice](../LICENSE) with copies. Cette fiche et sa traduction ont été rédigées avec l’aide de l’IA. AI assisted with drafting and translation.
