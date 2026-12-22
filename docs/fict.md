# FICT · Why BLOCK? / Pourquoi BLOCK ?

[English](#english) · [Français](#français) · [Tests](#tests) · [Python](../examples/costs.py) · [JavaScript](../examples/costs.mjs)

## English

**The €35 loss budget is exceeded even before the additional stress.** A stop at USD 100.20 is a trigger. If the next price is USD 95.19, the model uses that lower price and recalculates the costs. The €1.32 target gain belongs to a different outcome. It cannot offset the €36.13 gap loss.

From the lab root run `python -B replay.py example`. From the extracted skill run `python -B scripts/run.py example`. Add `--json` to see the full card. No account, quote service, saved output, journal or simulation is involved. A successful calculation exits with code 0 even when the paper verdict is BLOCK.

### Recreate the card

1. **Inputs.** The [fictional profile](../.agents/skills/trade-replay/assets/example.json) is dated 3 March 2025, 10:15–15:55 New York time. Five units at USD 101.50, USD prices, EUR account, 1.10 USD per EUR both ways. The entry debit is €465.180149 including costs. All exits assume full execution for arithmetic. Capacity is unknown.
2. **Gross and costs.** Gross in EUR is `5 × (exit − 101.50) / 1.10`. For each side let `N = 5 × price` in USD. Use `M = N × 1.0003` on entry, `M = N` at the limit target and `M = N × 0.9997` for market exits. At rate `r` USD per EUR, charge commission `max(1, M × 0.0008) / r`, conversion `M × 0.0025 / r`, hypothetical transaction tax `min(1600, M × 0.0035 / r)` and slippage `abs(M − N) / r`. Spread is zero. Deduct each cost once from gross. At the target, €8.863636… less €7.546966… gives €1.316669… before rounding.
3. **Break-even.** With a price tick of USD 0.01, the limit net goes from −€0.038785 at USD 103.15 to +€0.006397 at USD 103.16. The market net goes from −€0.043095 at USD 103.18 to +€0.002073 at USD 103.19. Recheck the target separately whenever a fee changes in steps.
4. **Budget.** The stop nets −€13.503238. A gap to `100.20 × 0.95 = 95.19` nets −€36.132538. The excess is `36.132538 − 35 = 1.132538` EUR. The gap adds €22.63 of loss compared with the stop. This explains `gap_budget`. A more severe gap could cost more.
5. **Stress.** Increase slippage from 0.03% to 0.28% on market legs and the exit rate to `1.10 × 1.0025 = 1.10275`. Recompute gross as `5 × (exit / 1.10275 − 101.50 / 1.10)` and use each leg’s rate for costs. The limit target now nets −€1.01, the gap −€39.44. The latter exceeds the same budget by €4.44 and explains `stress_budget`. These scenarios are alternatives.
6. **Threshold.** With only target and stop, the fraction needed to break even is `13.503238 / (1.316670 + 13.503238) ≈ 91.12%`. Replacing the stop with the gap gives 96.48%. Neither predicts actual outcomes. Timed exits or missed fills change the model.

**Sources and limits.** The [fee guide](../.agents/skills/trade-replay/references/FEES.md) records an inherited consultation date of 21 December 2026. A similar schedule starts on 1 October 2025, after the fictional session. These rates are illustrative and may be stale. Personal taxes, regulatory, venue and custody fees and any per-charge rounding are excluded. No tax residence is inferred.

**Same money, same time.** The profile assumes 2% yearly from 10:15 to 15:55 on the same day. With immediate linear accrual, zero fees and zero tax on interest, `€465.180149 × 0.02 × 340 / 525600 ≈ €0.00601831` gross and net. Next-day accrual or unremunerated cash gives €0. No current rate is assumed.

## Français

**La perte dépasse les 35 € autorisés avant même le choc supplémentaire.** Le stop à 100,20 USD sert de seuil. Si le prix suivant est 95,19 USD, le calcul repart de ce prix et recalcule les frais. Le gain de 1,32 € à la cible appartient à une autre issue. Il ne compense donc pas les 36,13 € de perte.

Depuis le laboratoire, lance `python -B replay.py example --lang fr`. Depuis le dossier du skill extrait, lance `python -B scripts/run.py example --lang fr`. Remplace `--lang fr` par `--json` pour voir la fiche complète. Aucun compte, cours externe, fichier de sortie, journal ni simulation. Le code de sortie 0 indique que le calcul a réussi, même si le verdict est BLOCK.

### Retrouver les chiffres

1. **Hypothèses.** Le [profil fictif](../.agents/skills/trade-replay/assets/example.json) couvre le 3 mars 2025 de 10 h 15 à 15 h 55 à New York. Cinq unités à 101,50 USD, compte en EUR, change de 1,10 USD par EUR dans les deux sens. Le débit d’achat atteint 465,180149 € frais inclus. L’exécution intégrale est une hypothèse. La quantité réellement exécutable reste inconnue.
2. **Brut et coûts.** Brut en euros = `5 × (sortie − 101,50) / 1,10`. Pour chaque sens, pose `N = 5 × prix` en dollars. Le montant exécuté vaut `M = N × 1,0003` à l’entrée, `M = N` à la cible limite ou `M = N × 0,9997` à la sortie au marché. Au taux `r` USD par EUR, compte le courtage `max(1, M × 0,0008) / r`, le change `M × 0,0025 / r`, une taxe fictive `min(1600, M × 0,0035 / r)` et le glissement `abs(M − N) / r`. Écart achat-vente nul. Retire chaque coût une seule fois du brut. À la cible, 8,863636… € moins 7,546966… € donne 1,316669… € avant arrondi.
3. **Point mort.** Au pas de 0,01 USD, le net en limite passe de −0,038785 € à 103,15 USD à +0,006397 € à 103,16 USD. Au marché, il passe de −0,043095 € à 103,18 USD à +0,002073 € à 103,19 USD. En présence de paliers, vérifie aussi la cible elle-même.
4. **Budget.** Le stop donne −13,503238 €. Un saut à `100,20 × 0,95 = 95,19` USD donne −36,132538 €. Le dépassement vaut `36,132538 − 35 = 1,132538` €. Ce saut ajoute 22,63 € de perte par rapport au stop. C’est le motif `gap_budget`. Un saut plus important peut coûter davantage.
5. **Choc.** Le glissement passe de 0,03 % à 0,28 % sur chaque opération au marché. Le taux de sortie monte à `1,10 × 1,0025 = 1,10275`. Le brut devient `5 × (sortie / 1,10275 − 101,50 / 1,10)`. Recalcule les coûts au taux de chaque opération. La cible limite donne −1,01 € et le gap −39,44 €. Cette dernière perte dépasse le même budget de 4,44 €. C’est le motif `stress_budget`. Les deux scénarios ne s’additionnent pas.
6. **Seuil.** Avec la cible et le stop comme seules sorties, il faut `13,503238 / (1,316670 + 13,503238) ≈ 91,12 %` de cibles pour atteindre l’équilibre. Remplacer le stop par le gap donne 96,48 %. Aucun de ces seuils ne prédit une fréquence. Une sortie à échéance ou une limite non exécutée change le calcul.

**Sources et limites.** Le [guide des frais](../.agents/skills/trade-replay/references/FEES.md) reprend une consultation du 21 décembre 2026. Un barème similaire prend effet le 1er octobre 2025, après la séance fictive. Ces hypothèses peuvent être périmées. Fiscalité personnelle, frais réglementaires, frais de place et de garde et arrondis par opération sont exclus. Aucun pays de résidence n’est supposé.

**Même somme, même durée.** Le profil suppose 2 % annuels de 10 h 15 à 15 h 55 le même jour. En calcul linéaire immédiat, sans taxe ni frais sur les intérêts, `465,180149 € × 0,02 × 340 / 525600 ≈ 0,00601831 €` bruts et nets. Les intérêts seraient nuls avec prise d’effet le lendemain ou en liquidités non rémunérées. Aucun taux actuel n’est utilisé.

## Python

Use an existing Python 3.10+ interpreter. If `python` is unavailable, substitute its full path, or `python3` or `py -3` where available. To run the Node test, set `PYTHON` to the path of that executable if it differs from the default. The standalone JavaScript example needs only Node 22+.

Utilise un interpréteur Python 3.10 ou plus récent déjà présent. Si `python` ne fonctionne pas, indique son chemin complet ou utilise `python3` ou `py -3` selon le système. Pour le test Node, définis la variable `PYTHON` avec le chemin de l’exécutable si la commande par défaut ne convient pas. L’exemple JavaScript autonome nécessite uniquement Node 22 ou plus récent.

## Tests

[First screen / Premier écran](../tests/test_first_minute.py) · [Card / Fiche](../tests/test_verification.py) · [Python and JavaScript](../tests/portable.test.mjs) · [Full verification / Vérification complète](verification.md)

```sh
python -B -m unittest discover -s tests -p test_first_minute.py -v
node --test --test-name-pattern "FICT examples" tests/portable.test.mjs
```

The Python test uses the same fixed arguments as the [README](../README.md). Node 22+ compares the eight shared fields. Both examples retain the two blocking reasons. JavaScript computes local costs and limits only. Python supplies the full paper card, including savings and source checks.

Le test Python reprend les paramètres du [README français](../README.fr.md). Node 22+ compare les huit champs communs. Les deux exemples conservent les deux motifs de blocage. JavaScript calcule ici les coûts et les limites. La fiche Python ajoute l’épargne et les contrôles de sources. Les tests mesurent le logiciel. La compréhension en moins d’une minute reste à vérifier auprès de lecteurs volontaires.
