# Trade Replay Lab

[English](README.md) · [Calcul détaillé](docs/fict.md#français) · [Test de l’exemple](tests/test_first_minute.py)

## Si je revends au même prix, combien est-ce que je perds ?

[**Défi · le cours monte de 1 %**](https://patate09.github.io/trade-replay-lab/#defi) · [Démo expérimentale](https://patate09.github.io/trade-replay-lab/) · [Ouvrir la page autonome dans le dossier du projet](docs/index.html)

Sans installation ni compte. Sur la page, choisissez « Garder hors ligne » pour conserver le seul fichier HTML nécessaire. Aucun montant ne quitte le navigateur. Aucun conseil financier.

**4 € de perte sur un achat fictif de 500 €.** Dix actions à 50 € coûtent 502 € avec le courtage. Au même cours, la revente ne rend que 498 €. Pour retrouver les 502 € dépensés, il faut une hausse de **4 € au total, soit 0,80 % ou 0,40 € par action**.

| Prix par action | Hausse brute totale | Courtage aller-retour | Résultat |
|---|---:|---:|---:|
| 50,00 € | 0,00 € | 4,00 € | **−4,00 €** |
| 50,39 € | +3,90 € | 4,00 € | −0,10 € |
| **50,40 €** | +4,00 € | 4,00 € | **0,00 €** |

**50,40 € est le premier prix qui couvre le courtage.** Au pas supposé de 0,01 €, le centime précédent laisse une perte. La hausse de 0,80 % correspond à `4 ÷ 500 × 100`. Aucune hausse n’est prévue. Si les actions tombent à zéro sans revente ni récupération, la perte serait de **502 €** dans cet exemple.

L’exemple s’adresse aux [débutants qui découvrent les frais en Belgique](docs/public.md). Actions entières au comptant, un achat et une revente en ligne, compte et cours EUR. [Saxo Belgique Bronze à Bruxelles, p. 2](https://www.home.saxo/-/media/documents/regional/fr-be/liste-des-tarifs-negocier.pdf?revision=0e03e61d-fc44-405b-b811-b7d62c5b9205), effet au 1er octobre 2025, catalogue consulté le 21 décembre 2026. Pour chaque transaction, retenir le plus élevé entre 2 € et 0,08 % du montant. Recalculer à la revente. Tarif à vérifier. Fiscalité personnelle inconnue. Taxes, écarts de prix, glissement et autres frais exclus. Aucun ordre ni conseil financier.

### Que puis-je demander au skill ?

Dans [Codex avec le projet ouvert](docs/install.md#codex), essaie cette phrase. L’assistant lance le calcul. Tu peux aussi garder la page seule et déplier **Et si le cours bouge ?** pour tester un prix fictif.

> $trade-replay J’achète sur papier dix actions ordinaires à 50 € en ligne chez Saxo Belgique Bronze à Bruxelles, au comptant, compte et cours en euros. Que reste-t-il si je revends cinq actions à 51 € et cinq à 50 €, en deux opérations facturées séparément ?

**Je revends 5 € plus cher au total et je perds 1 €.** Les ventes donnent `5 × 51 + 5 × 50 = 505 €` avant courtage. J’ai payé 502 €. Deux commissions de vente ramènent les recettes à 501 €. Le résultat vaut `5 − (2 + 2 + 2) = −1 €`. Si les deux ventes avaient le même prix, le premier seuil serait **50,60 €** par action, soit +6 € au total (+1,20 %). Une seule revente théorique au même brut donnerait +1 € net. Rien ne garantit ce prix. Le calcul ne s’applique pas aux exécutions partielles d’un même ordre.

| Essai sur papier à demander à `$trade-replay` | Ce que tu peux vérifier |
|---|---|
| « Fais-moi deviner le résultat du défi à +1 %. » | Deux actions de 50 €. Réponse après ton choix. [Jouer sans compte](https://patate09.github.io/trade-replay-lab/#defi). |
| « Montre-moi le vrai prix moyen de l’exercice à deux achats. » | 49,60 € avant frais, 50 € payés et 50,20 € pour couvrir aussi la revente. |
| « Dans l’exercice de risque, mon budget suffit-il si le stop est dépassé ? » | Il manque 1 € à l’entrée. La perte après le gap dépasse la limite de 14 €. |
| « Compare dix petits achats et un seul au même prix. » | Les minimums de courtage ajoutent 18 € dans l’exemple. |
| « Explique la série fictive avec trois hausses sur quatre. » | 6 € bruts moins 16 € de commissions donnent −10 € nets. |
| « Que manque-t-il pour comparer avec l’épargne ? » | Même débit, mêmes dates, taux et source datés, dates de valeur, fiscalité et frais. |
| « Le chiffre d’affaires de PAPER-E a-t-il progressé ? » | Le trimestre et l’année des deux fiches fictives ne sont pas comparables. |

Ces exercices de courtage reprennent les hypothèses en euros ci-dessus. Les autres barèmes ont leurs [propres dates et limites](.agents/skills/trade-replay/references/FEES.md). [Reproduire chaque exercice](docs/validation.md#skill-090) · [Voir les formats anonymes](.agents/skills/trade-replay/references/BRIEF.md). Aucune position réelle ni document privé à fournir.

### Poser sa question hors ligne

La version **0.9.0** utilise Python 3.10 ou plus récent, sans paquet supplémentaire. Depuis le dossier du laboratoire, lance `python -B replay.py frais` et réponds aux questions, ou écris une seule phrase.

```console
$ python -B replay.py frais "Si j’achète 10 actions à 50 € chez Saxo Belgique Bronze à Bruxelles, quelle hausse couvre les frais ?"
Courtage seul · hausse minimale +0,80 % (+4,00 € au total) · seuil 50,40 € par action · à prix inchangé −4,00 € · à zéro sans revente −502,00 € · SAXO-BE-BRU-BRONZE, effet 2025-10-01
```

Avec `python -B replay.py frais --demo --details`, retrouve les formules et la source. Pour un montant hors frais seul, écris « pour 500 € chez Saxo Belgique Bronze à Bruxelles ». Le seuil est alors une valeur de revente théorique de **504 € pour l’ensemble**, sans prix unitaire inventé. Si la formule du compte, la place ou la date du tarif manquent, le calcul s’arrête. [Barèmes et limites](.agents/skills/trade-replay/references/FEES.md) · [Test de l’exemple](tests/test_fee_receipt.py).

## Lire un achat fictif sur cet ordinateur

Essaie `python -B replay.py frais --demo-releve --details`. L’exemple intégré contient les deux lignes suivantes.

```csv
date;sens;quantite;prix_unitaire;devise;courtage;taxes;autres_frais;tarif
2026-12-21;ACHAT;10;50,00;EUR;2,00;0,00;1,00;SAXO-BE-BRU-BRONZE
```

Le relevé fictif indique 2 € de courtage à l’achat, 0 € de taxes saisies et 1 € d’autres frais fictifs. Ce dernier montant sert à tester le calcul. Il ne représente aucun tarif. L’achat débite `500 + 2 + 0 + 1 = 503 €`. À prix inchangé, la revente rend `500 − 2 = 498 €`, soit **−5 €**. Le [barème daté de Bruxelles](.agents/skills/trade-replay/references/FEES.md) ne sert qu’à la revente. Le premier prix qui couvre ces coûts est **50,50 € par action, soit +5 € au total ou +1 %**. À zéro sans revente, la perte serait de 503 €. Aucune taxe de sortie ni fiscalité personnelle n’est calculée.

Pour lire la même structure depuis un fichier local, utilise `python -B replay.py frais --releve "chemin/essai.csv" --ligne 2 --details`. Utilise seulement un **extrait anonyme** conforme au [modèle local](docs/releve.md), hors du dépôt et des dossiers synchronisés. Aucun envoi de fichier sur le site, à un assistant ou dans un ticket. L’import ne prend pas de PDF ni de relevé bancaire brut.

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
