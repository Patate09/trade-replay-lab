# Trade Replay Lab

[English](README.md) · [Calcul détaillé](docs/fict.md#français) · [Test de l’exemple](tests/test_first_minute.py)

## Combien me coûtent les frais avant un achat ?

La version **0.8.0** utilise Python 3.10 ou plus récent. À la racine du laboratoire, pose une question en français. Aucune connexion, installation ou donnée personnelle requise.

```console
$ python -B replay.py frais "Si j’achète 10 actions à 50 € chez Saxo Belgique Bronze à Bruxelles, quelle hausse couvre les frais ?"
Courtage seul à prix inchangé · 4,00 € aller-retour · SAXO-BE-BRU-BRONZE · 2025-10-01
```

Achat fictif au comptant, compte et cours en euros. Fournis une quantité et un prix ou un montant hors frais, par exemple « pour 500 € ». Précise le courtier, la formule et la place. [Barème daté et limites](.agents/skills/trade-replay/references/FEES.md).

## Vérifier aussi le risque de perte

**BLOCK · La cible couvre les frais, mais le risque dépasse le budget de 1,13 €.**

Trade Replay Lab vérifie hors ligne le coût et le risque d’un scénario sur papier avant toute simulation. Dans l’exemple fictif FICT, la cible laisserait **1,32 € nets**. Si le prix tombe directement 5 % sous le stop, la perte atteint **36,13 € pour 35 € de budget**.

Lance la fiche fictive complète hors ligne, sans créer de fichier.

```sh
python -B replay.py example --lang fr
```

| Sortie fictive | Brut | Coûts aller-retour | Net |
|---|---:|---:|---:|
| Cible limite à 103,45 USD | +8,86 € | 7,55 € | **+1,32 €** |
| Stop à 100,20 USD | −5,91 € | 7,59 € | −13,50 € |
| Gap à 95,19 USD | −28,68 € | 7,45 € | **−36,13 €** |

**Point mort** à 103,16 USD en limite et 103,19 USD au marché. Le calcul avant arrondi donne `8,863636… − 7,546966… ≈ 1,316670 €`. Avec un change et une exécution moins favorables, la cible passe à **−1,01 €** et le gap à **−39,44 €**. La perte peut être plus élevée.

[Calcul pas à pas](docs/fict.md#français) · [Profil fictif](.agents/skills/trade-replay/assets/example.json) · [Lanceur Python](docs/fict.md#python) · [Skill](docs/install.md#installation-en-français)

## Ce que les chiffres veulent dire

- **Coût.** Cinq unités à 101,50 USD immobilisent 465,180149 € avec frais. À 1,10 USD par euro, le brut vaut `5 × (sortie − 101,50) / 1,10`. Le net retranche courtage, taxe fictive, conversion et glissement. La fiscalité personnelle est inconnue et exclue. Les [barèmes datés](.agents/skills/trade-replay/references/FEES.md) peuvent être périmés.
- **Équilibre.** Si les seules issues étaient la cible et le stop, il faudrait `perte / (gain + perte) = 91,12 %` de cibles pour équilibrer les pertes. Ce seuil ne prédit rien. Une sortie à échéance change le calcul.
- **Épargne.** Le [profil du 3 mars 2025](.agents/skills/trade-replay/assets/example.json) suppose 2 % annuels fictifs sur les mêmes 340 minutes, sans taxe ni frais. Le calcul `465,180149 € × 0,02 × 340 / 525600` donne environ 0,00601831 €. Avec une prise d’effet le lendemain, il donne 0 €.

## Vérifier ou réutiliser le calcul

La commande suivante donne la même fiche JSON que `python -B replay.py example --json` avec tous les paramètres de prix visibles. Si tu as le [laboratoire v0.7.7](https://github.com/Patate09/trade-replay-lab/releases/tag/v0.7.7), utilise cette commande longue.

```sh
python -B replay.py card --profile .agents/skills/trade-replay/assets/example.json --symbol FICT --entry 101.50 --stop 100.20 --target 103.45 --qty 5
```

Les deux exemples autonomes lisent le même profil. Lance celui qui correspond à ton environnement.

| Moteur | Commande depuis la racine | Fonction appelée |
|---|---|---|
| [Python 3.10+](examples/costs.py) | `python -B examples/costs.py` | `Profile.assess` |
| [JavaScript sous Node 22+](examples/costs.mjs) | `node examples/costs.mjs` | `pricePlan` |

Les deux renvoient huit champs identiques, dont `target_net = 1.31667`, `gap_5_net = -36.132538` et les motifs `gap_budget` et `stress_budget`. Le module JavaScript ne peut autoriser aucune décision. [Comparer les deux résultats](tests/portable.test.mjs) ou [exécuter le test ciblé](docs/fict.md#tests).

[Trois exercices hors ligne](docs/reuse.md#français) permettent de reproduire le résultat, de réutiliser les huit champs dans une leçon ou de vérifier un seuil de commission. La leçon accepte chacun des deux exemples ci-dessus.

## Avec un assistant

> Avec $trade-replay, lance FICT hors ligne. Pourquoi le budget est-il dépassé alors que la cible couvre les frais ? Compare avec l’épargne sur la même durée. Ne crée aucun fichier.

Le [skill](.agents/skills/trade-replay/SKILL.md) reste sur papier. Aucun ordre, accès à un courtier, conseil sur un titre ou rendement promis. Les simulations servent à la recherche. Un prix touché ne garantit aucune exécution.

| Pour aller plus loin | Guide |
|---|---|
| Tester d’autres hypothèses, un panier ou le comptant fractionné | [Entrées et formats](.agents/skills/trade-replay/references/FORMATS.md) · [Frais](.agents/skills/trade-replay/references/FEES.md) |
| Suivre un cas fictif ou relire une semaine | [Journal local](.agents/skills/trade-replay/references/JOURNAL.md) · [Bilans](.agents/skills/trade-replay/references/REVIEW.md) |
| Examiner des historiques et les limites des simulations | [Méthode](.agents/skills/trade-replay/references/METHOD.md) · [Couverture](.agents/skills/trade-replay/references/COVERAGE.md) · [Validation](docs/validation.md) |
| Examiner un calendrier, des sociétés ou un tarif | [Quatre exercices](.agents/skills/trade-replay/references/EXTENSIONS.md) · [Sources](.agents/skills/trade-replay/references/EVIDENCE.md) |

[Vérifier une révision](docs/verification.md) · [Mise à niveau](docs/install.md) · [Contribuer](CONTRIBUTING.md) · [Confidentialité](SECURITY.md)

Garde les données privées hors du dépôt et des dossiers synchronisés. Aucun relevé ni identifiant. Toute installation, collecte ou publication exige un accord distinct.

[Licence MIT](LICENSE) · L’[exemple historique](.agents/skills/trade-replay/references/ORIGIN.md) crédite Jake Schincariol et [day-trader-skill](https://github.com/Jakeschincariol/day-trader-skill). [Licence d’origine](.agents/skills/trade-replay/references/LICENSE-UPSTREAM.txt).
