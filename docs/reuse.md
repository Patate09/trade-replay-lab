# Three offline exercises · Trois exercices hors ligne

[English](#english) · [Français](#français) · [Commission references](#sources) · [MIT](../LICENSE)

## English

**Can one exercise work in both a Python classroom and a JavaScript project?** The [Python](../examples/costs.py) and [Node](../examples/costs.mjs) examples produce the same eight fields. A teacher can use either output for a worksheet and keep both reasons to stop. No dependency on accounts, market feeds, private histories or a running service.

Start in a trusted, already extracted lab. Use Python 3.10+ and optionally Node 22+. Use the interpreter available on your machine, such as `python3` or `py -3`. These exercises use fictional inputs only. They place no orders and make no recommendations or forecasts.

### A · Reproduce the result on another system

```sh
python -B replay.py --version
python -B replay.py example
```

With only the skill, replace `replay.py` with `scripts/run.py` in its own directory. A successful calculation exits with code 0 and prints **BLOCK**. The [example](fict.md#english) leaves **+1.32 EUR** at the target. At a 5% gap the loss of **36.13 EUR** exceeds the **35 EUR** budget by **1.13 EUR**. The adverse execution and FX scenario also breaches that limit. A larger loss is possible. Explain why touching a target cannot guarantee a fill. Compare the same 340 minutes of assumed savings before considering a simulation.

### B · Use the eight fields in a lesson

Choose one producer. Each line prints an answer key without creating a file.

```sh
python -B examples/costs.py | python -B examples/lesson.py
node examples/costs.mjs | python -B examples/lesson.py
```

The [worksheet](../examples/lesson.py) is a standalone Python consumer. In a separate teaching project, use its existing path on the right of the pipe and retain the MIT notice when reusing the file. Append `--html` on the right for a self-contained UTF-8 page on standard output. The loss budget is visible before opening any of the four answers. No scripts or form submission. No student response is collected.

**Teach the difference between a positive target and an affordable loss.** Find the excess with `−gap_5_net − risk_budget`. Calculate the two-outcome threshold with `−stop_net / (target_net − stop_net)`. Discuss why another exit changes it. Use the supplied net field. Subtracting separately rounded outputs can shift the last digit.

The worksheet accepts only the exact bundled example. The contract is seven numbers (`gross_target`, `target_friction`, `target_net`, `break_even_limit`, `stop_net`, `gap_5_net`, `risk_budget`) and `blocks` containing `gap_budget` and `stress_budget`. Amounts are EUR, the limit price is USD. The date, prices, FX and savings assumptions are fixed in the [exercise](fict.md#english). Those inputs cannot be inferred from eight fields alone. A missing veto, extra field or altered value stops the lesson. Never pipe a report, journal or arbitrary trading data into this example. The worksheet cannot authorize a paper decision or authenticate the source of its input.

### C · Check a commission with a dated reference

```sh
python -B examples/commission.py
```

Compute the amounts in the [table below](#sources) before reading the output. Compare the manual figure with the engine for entry and exit separately. The [script](../examples/commission.py) evaluates one fictional unit, with the account in the quote currency and conversion at 1. It isolates commission. Taxes, venue charges, FX costs, slippage and invoice rounding are excluded. Both sides must match in all six rows. This checks stored arithmetic only. Current applicability is unknown.

**Using the [v0.7.8 lab](https://github.com/Patate09/trade-replay-lab/releases/tag/v0.7.8)?** A and both JSON producers are already available. The worksheet and commission scripts start in 0.7.9. With 0.7.8 alone, run the left side of either pipe, work out B by hand and use `python -B replay.py fees --search SAXO-BE-NASDAQ-BRONZE` and `python -B replay.py fees --search BOLERO-DE` for C. A schedule lookup alone does not test the engine.

### What would count as independent use?

An outside team reproduces A when it runs and explains the example. For B, an integration must actually consume the output in a different project. A concrete discrepancy in C includes the boundary, expected charge and observed value. A second use requires a distinct dated occurrence. A copied script, a CI run or a download does not establish adoption.

No response is required. Only with permission, report **version**, **exercise and result**, and **technical difference if any**. No attachments, real amounts, names, account data or logs. A public response does not imply consent to cite it. See [contribution guidance](../CONTRIBUTING.md) and [privacy](../SECURITY.md).

## Français

**Un enseignant peut-il garder le même exercice en passant de Python à JavaScript ?** Les exemples [Python](../examples/costs.py) et [Node](../examples/costs.mjs) produisent les mêmes huit champs. L’exercice conserve les deux motifs de blocage. Il fonctionne sur papier, sans ordre, compte, conseil ou prévision.

Utiliser une copie de confiance déjà extraite et Python 3.10 ou plus récent. La seconde variante de B utilise Node 22 ou plus récent. Selon le poste, remplacer `python` par `python3` ou `py -3`.

### A · Reproduire sur un autre système

```sh
python -B replay.py --version
python -B replay.py example --lang fr
```

Pour le skill seul, remplacer `replay.py` par `scripts/run.py` depuis son dossier. Le code de sortie 0 indique que le calcul a réussi. Le résultat attendu est **BLOCK**. La cible laisse **+1,32 €**. Le stop donnerait **−13,50 €**. Un gap de 5 % porte la perte à **36,13 €** pour **35 €** de budget. Le choc combiné de change et d’exécution dépasse aussi ce budget. Une perte plus importante est possible. Expliquer pourquoi un prix touché ne garantit aucune exécution. Comparer les mêmes 340 minutes d’épargne fictive avant toute simulation. Les [hypothèses et calculs](fict.md#français) permettent de retrouver les résultats.

### B · Réutiliser les huit champs dans un cours

Chaque ligne produit le même corrigé, sans créer de fichier. En choisir une.

```sh
python -B examples/costs.py | python -B examples/lesson.py --lang fr
node examples/costs.mjs | python -B examples/lesson.py --lang fr
```

La [leçon](../examples/lesson.py) peut vivre dans un autre projet. Indiquer son chemin à droite du tube et conserver la licence MIT en cas de copie. Ajouter `--html` à droite pour obtenir le texte d’une page autonome en UTF-8. Le budget de perte est visible avant d’ouvrir les quatre corrigés. Aucun script, envoi ni collecte de réponses.

**À résoudre avant de lire le corrigé.** Calculer le dépassement avec `−gap_5_net − risk_budget`, puis le seuil d’équilibre avec `−stop_net / (target_net − stop_net)`. Expliquer pourquoi le second calcul suppose deux sorties seulement. Utiliser le champ net fourni. Les arrondis séparés peuvent modifier la dernière décimale.

La leçon accepte uniquement les sept nombres de cet exemple et le champ `blocks` contenant `gap_budget` et `stress_budget`. Les montants sont en EUR et le point mort en USD. Les hypothèses de date, de prix, de change et d’épargne viennent de la [fiche FICT](fict.md#français). Les huit champs ne suffisent pas à les déduire. Une valeur modifiée, un champ supplémentaire ou un motif absent interrompt l’exercice. Ne jamais fournir un rapport, un journal ou un cas personnel. Ce contrôle ne prouve ni la provenance des données ni l’autorisation d’une décision.

### C · Vérifier une commission avec une source datée

```sh
python -B examples/commission.py
```

Calculer à la main les six cas du [tableau](#sources). Le [script](../examples/commission.py) compare le résultat du moteur à la formule pour chaque sens, soit douze contrôles. Chaque montant correspond à une unité fictive. Compte et cotation dans la même devise, change à 1. Seule la commission est évaluée. La fiscalité, les frais de place et de change, le glissement et les arrondis de facturation sont exclus. L’applicabilité actuelle reste inconnue.

**Avec le [laboratoire v0.7.8](https://github.com/Patate09/trade-replay-lab/releases/tag/v0.7.8)**, A et les deux exemples JSON fonctionnent déjà. Les scripts de leçon et de commission commencent en 0.7.9. Avec la seule 0.7.8, utiliser la partie gauche de l’une des commandes de B et faire le calcul à la main. Pour C, consulter les lignes avec `python -B replay.py fees --search SAXO-BE-NASDAQ-BRONZE` et `python -B replay.py fees --search BOLERO-DE`. La lecture du catalogue seule ne teste pas le moteur.

### Qu’est-ce qu’une utilisation indépendante ?

Une équipe extérieure reproduit A si elle exécute et explique le cas. Pour B, une intégration consomme effectivement le résultat dans un autre projet. Un écart technique sur C indique le seuil, la commission attendue et celle obtenue. La réutilisation exige une nouvelle occurrence datée. Une copie de code, les contrôles du dépôt et les téléchargements ne démontrent aucune adoption.

Le retour reste facultatif. Avec accord, se limiter à la **version**, à **l’exercice et son résultat** et à **l’écart technique éventuel**. Aucun fichier, montant réel, nom, identifiant ni journal. Une réponse publique ne vaut pas autorisation de la citer. Voir les [contributions](../CONTRIBUTING.md) et la [confidentialité](../SECURITY.md).

## Sources

| Stored schedule / Barème local | Fictional notional / Montant fictif | Commission per side / Commission par sens |
| --- | ---: | ---: |
| SAXO-BE-NASDAQ-BRONZE | 1 249.99 USD | 1.000000 USD |
| SAXO-BE-NASDAQ-BRONZE | 1 250.00 USD | 1.000000 USD |
| SAXO-BE-NASDAQ-BRONZE | 1 250.01 USD | 1.000008 USD |
| BOLERO-DE | 999.99 EUR | 5.00 EUR |
| BOLERO-DE | 1 000.00 EUR | 5.00 EUR |
| BOLERO-DE | 1 000.01 EUR | 15.00 EUR |

- [Saxo Belgium · pp. 2–3, 5](https://www.home.saxo/-/media/documents/regional/fr-be/liste-des-tarifs-negocier.pdf?revision=0e03e61d-fc44-405b-b811-b7d62c5b9205). `max(1, N × 8 / 10 000)` USD. Effective from / applicable à partir du **2025-10-01**. Later than FICT / postérieur à FICT (**2025-03-03**).
- [Bolero S101 · p. 2](https://www.bolero.be/uploads/media/667ecf16b9522/101-tarifs-fr.pdf). **2026-01**. Exact start unknown / début exact inconnu. `250 < N ≤ 1 000 → 5 EUR`, `1 000 < N ≤ 2 500 → 15 EUR`. A one-cent increase at this boundary adds 10 EUR in fees / un centime au-dessus de ce seuil ajoute 10 € de commission.
- [FEES.md](../.agents/skills/trade-replay/references/FEES.md) · [fee-book.json](../.agents/skills/trade-replay/assets/fee-book.json). Inherited consultation / consultation héritée **2026-12-21**. No new source check. Unknown end dates. Terms may be stale. Aucune actualisation externe. Dates de fin inconnues. Barèmes potentiellement périmés.
- [Offline tests / Tests hors ligne](../tests/test_reuse.py) · [Python and Node parity / Comparaison Python et Node](../tests/portable.test.mjs) · [Full verification / Vérification complète](verification.md).
