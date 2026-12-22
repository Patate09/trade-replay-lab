# Monthly or grouped purchases · Achats mensuels ou groupés

Use this exercise for the cost of a **fixed number of whole cash shares per month** at one assumed price. It isolates brokerage. It cannot determine a suitable purchase frequency or model a changing price path. For a sequence of different prices, use [separate tickets](BRIEF.md#several-prices-on-one-position) and explain that they do not track funding over time.

## Un exemple sur papier

« Si les cours restent identiques, quel courtage paie-t-on en achetant deux actions fictives chaque mois ou six tous les trois mois ? »

Dans le dossier du skill, utiliser `python -B scripts/run.py rythme --demo` avec Python 3.10+ déjà installé. En anglais, utiliser `cadence --demo`. Ajouter `--json` pour voir chaque mois. Depuis le dépôt complet, `replay.py` remplace `scripts/run.py`. Pas d’autre installation, de connexion, de relevé ou d’écriture.

Avec 102 € apportés juste avant chaque fin de mois pendant 12 mois, les apports totalisent 1 224 €. Le solde initial est nul. Les achats se font au cours fictif constant de 50 € par action. Les deux scénarios aboutissent à 24 actions et à une seule revente, juste après le dernier achat. Chaque achat et la revente sont facturés séparément. Les exécutions partielles d’un même ordre sont exclues.

| À 50 € par action | 12 achats de 2 | 4 achats de 6 |
|---|---:|---:|
| Montant acheté hors frais | 1 200 € | 1 200 € |
| Courtage des achats | 24 € | 8 € |
| Débit total des achats | 1 224 € | 1 208 € |
| Espèces avant la revente | 0 € | 16 € |
| Revente après 2 € de courtage | 1 198 € | 1 198 € |
| Solde final, espèces comprises | 1 198 € | 1 214 € |
| Brut − courtage aller-retour = net | 0 − 26 = −26 € | 0 − 10 = −10 € |
| Perte si la valeur tombe à zéro, sans revente | 1 224 € | 1 208 € |
| Premier prix couvrant le courtage | 51,09 € | 50,42 € |
| Hausse brute totale au seuil | 26,16 € (2,18 %) | 10,08 € (0,84 %) |
| Net au seuil | +0,16 € | +0,08 € |
| Net au centime précédent | −0,08 € à 51,08 € | −0,16 € à 50,41 € |

**Le décalage d’exposition compte.** Les achats groupés ont lieu aux mois 3, 6, 9 et 12. Les deux premières contributions restent disponibles en espèces jusqu’au troisième mois. Après l’achat du troisième mois, il reste `3 × 102 − (6 × 50 + 2) = 4 €`. Les achats ont attendu de zéro à deux mois. Si le cours change, la même quantité peut ne plus être finançable et le résultat brut peut différer. Les 16 € d’écart de courtage ne prédisent aucun avantage futur.

Le barème [Saxo Belgique Bronze, Bruxelles, p. 2](https://www.home.saxo/-/media/documents/regional/fr-be/liste-des-tarifs-negocier.pdf?revision=0e03e61d-fc44-405b-b811-b7d62c5b9205) prend effet le 1er octobre 2025. Chaque opération coûte `max(2 €, montant × 0,08 %)`. Consultation du catalogue le 21 décembre 2026, fin de validité inconnue. [Barèmes datés et limites](FEES.md). Le maintien de ces conditions sur toute la durée est une hypothèse. Vérifier la formule, la place et le tarif applicable.

Compte et cotation EUR, conversion à 1. Actions entières au comptant, tarif ordinaire en ligne. Fiscalité personnelle inconnue. Taxes, droits de garde, frais de place, dividendes, écart acheteur-vendeur, glissement et arrondis du courtier exclus. Les espèces restent non rémunérées par hypothèse. Conserver les mêmes apports en espèces laisserait 1 224 € au terme, soit un net nul dans cet exemple. Une vraie comparaison d’épargne requiert les dates des apports, les dates de valeur, les taux datés et sourcés, les frais et la fiscalité. Aucun conseil ni prévision.

## Anonymous input and calculation checks

Use `rythme --stdin --json` or `cadence --stdin --json` with one literal UTF-8 JSON object, at most 8,192 bytes. These eight fields are required. Use only a hypothetical monthly cash limit **including** fees. Never request a real balance, identifier, statement or file. Do not silently use the demo values.

```json
{"account":"EUR","quote":"EUR","tariff":"SAXO-BE-BRU-BRONZE","months":12,"monthly_quantity":2,"unit_price":"50.00","monthly_budget":"102.00","group_months":3}
```

- `months` is 2 to 20, following the [ticket limit](BRIEF.md#several-prices-on-one-position). `group_months` is an integer from 2 to the horizon and must divide it exactly. Ask for clarification if a final block would be incomplete. No calendar date, past or future rate, or funding from a later month is inferred.
- `monthly_quantity` is a positive whole share count. `unit_price` is a positive price in euros. `monthly_budget` is the same nonnegative cash contribution every month in both plans. Express money in EUR to at most two decimals. Total shares cannot exceed 999,999,999. Total contributions and gross purchase value are each capped at €1,000,000,000. Dated tariff limits also apply.
- Require the exact applicable online equity `tariff`, EUR `account` and EUR `quote`. A tariff snapshot applies conditionally to every order. Tax, FX, market movement and other costs remain outside this brokerage-only calculation. The output lists the source dates and review flags. A consultation date does not establish entitlement or future validity.
- Each month starts with the previous uninvested cash plus one contribution, with no interest. Buy at month end only when due. Deduct price times shares plus that order’s commission. Each `schedule` row records the cash and share count **before** the final resale. `share_months` sums shares bought × remaining whole months. The example gives 132 versus 108. This measures timing only.
- An unfunded purchase ends the comparison with `INCOMPLETE`, the affected plan, month, stage, available cash, required debit and shortfall. A resale with negative proceeds also needs enough cash to cover that debit. No partial comparison or automatic adjustment. Missing required inputs are listed in `missing`.
- `cash_left` is uninvested cash just before the resale. `credit` is resale value less exit brokerage. `final_cash = cash_left + credit`. The unchanged-price `net = final_cash − total_budget`. The signed `cost_difference = monthly.costs − grouped.costs` can be positive, zero or negative. If the shares become worthless without a sale, uninvested cash remains available and `zero_value_net` equals minus purchase debits.
- For the threshold only, vary the final price on an assumed €0.01 grid. Recompute the sale commission on the full quantity for each trial. The first nonnegative net can exceed zero. Inspect `previous_tick`, `at_break_even` and `later_loss` for a return to loss at a higher fee band. After a `later_loss`, read `recovery` for the first new nonnegative net on the same grid. A null result after a loss means no new threshold in the documented range. Each plan has its own threshold. No target, stop, gap or success rate is assumed.

**Counterexample.** Two months of one share at €600 with `BOLERO-DE`, €605 contributed monthly and one two-month block. The two monthly purchases cost €605 each. The grouped purchase needs €1,215 when only €1,210 is available, so the comparison stops in month two. With €607.50 contributed monthly, both plans are funded and grouped brokerage is **€5 higher**. [Bolero S101, January 2026, p. 2](https://www.bolero.be/uploads/media/667ecf16b9522/101-tarifs-fr.pdf) gives €5 at €600 and €15 at €1,200. The exact start and end dates are unknown. Catalogue consultation was 2026-12-21.
