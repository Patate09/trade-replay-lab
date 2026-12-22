# Trade Replay Lab

**Ton objectif de vente est atteint. Combien te reste-t-il vraiment ?**

Dans [l’exemple historique Tesla](.agents/skills/trade-replay/references/ORIGIN.md), l’action passe de 364,18 $ à 370,04 $ dans le scénario de vente. Pour une action et les frais belges retenus, tu obtiens **5,21 € de gain brut, 5,69 € de coûts et 0,48 € de perte**. Il faut atteindre **370,59 $** pour couvrir ces coûts. Une sortie au stop coûterait environ 10,84 €. Le prix réel d’exécution peut être moins favorable.

[English](README.md) · [Installation](docs/install.md) · [Barèmes](.agents/skills/trade-replay/references/FEES.md) · [Validation](docs/validation.md) · [Vérifier un commit](docs/verification.md)

Depuis une copie Git sans changement local, `python3 -B tools/verify.py --revision HEAD` contrôle le commit, les tests Python et Node, le cas fictif, P0 à P5 et les deux ZIP. Voir [les prérequis, les empreintes SHA-256 et les exclusions](docs/verification.md). Le contrôle des migrations nécessite des archives locales distinctes.

### Premier essai

Depuis le dossier du projet, lance la commande ci-dessous avec Python 3.10 ou plus récent. La démo fonctionne avec les fichiers fournis.

```sh
python replay.py card --profile .agents/skills/trade-replay/assets/example.json --symbol FICT --entry 101.50 --stop 100.20 --target 103.45 --qty 5 --out fiche1
python replay.py rehearse
python replay.py demo --out run1
```

Ouvre `fiche1/card.html` pour voir les coûts avant toute simulation. `rehearse` déroule un autre cas fictif jusqu’au rapprochement de la sortie papier, en mémoire, sans journal. `run1/report.html` contient le rejeu de recherche. Utilise un dossier neuf pour chaque calcul enregistré.

**La démo bloque le scénario malgré un net positif à l’objectif.** Pour cinq unités fictives, elle donne 8,86 € bruts, 7,55 € de coûts et 1,32 € nets après calcul avant arrondi. Le premier prix limite couvrant les coûts est de 103,16 USD. Le stop représente une perte de 13,50 €. Une sortie 5 % plus bas coûte 36,13 €, au-delà des 35 € de budget. Ce test ne borne pas la perte maximale.

La version **0.7.7** recalcule la trésorerie et les plafonds de perte sous cinq chocs distincts quand il y a du change. Avec 0,25 point de glissement supplémentaire à l’entrée et un taux de sortie majoré de 0,25 %, le net à l’objectif devient **−1,01 €**. Avec le même surcoût au retour au marché, la perte retenue pour le gap atteint **39,44 €**. La décision précède l’arrondi. Le calcul couvre les paliers entre le prix du gap et la cible, sortie à échéance comprise.

Dans le [test fictif à paliers](docs/validation.md), une clôture qui passe de 100 € à 100,01 € déclenche 25 € de frais. Le net passe de +1 € à −23,99 €. La fiche bloque un budget de 10 €. Le journal distingue un manque de trésorerie du dépassement de risque, même sans ligne ouverte. Après un refus, une acceptation pour la même occasion et la même règle exige `--replaces` avec l’identifiant du refus initial avant toute observation. Recalculer les anciens rapports avant une nouvelle décision.

La fiche de coût, le copilote et le panier signalent les horaires hors séance et bloquent les jours déclarés fermés. Une estimation reste lisible pour vérifier les frais. Le panier applique le plafond de capital à chaque choc et conserve ensemble les motifs de trésorerie et de risque.

Un dossier peut respecter ses limites seul et dépasser le budget commun. Lors d’un refus, le [journal](.agents/skills/trade-replay/references/JOURNAL.md) conserve les deux verdicts et les montants manquants. Un ancien refus sans preuve collective garde cette information inconnue. Le refus reste hors solde.

Le [filtre journalier](.agents/skills/trade-replay/references/COVERAGE.md) distingue les cours historiques déclarés des exercices et des origines inconnues à partir des 24 séances retenues. Le [rejeu portable](.agents/skills/trade-replay/references/FORMATS.md) affiche les blocages de la source et ceux calculés localement. Il ne peut jamais valider un dossier.

Si la vente coûte plus que son produit, la trésorerie requise inclut le débit de sortie. Le calcul compare les flux aux taux de change déclaré, constant et stressé. Le journal et les bilans distinguent dépassement de ligne, dépassement réalisé sur la journée et risque encore réservé. Les deux historiques partent des mêmes signaux de prix. Un signal hors du barème courant reste examiné avec son profil daté.

Le rapport indique la date de chaque hypothèse, les incertitudes sur les barèmes, l’unité des cours et les exclusions. Un historique interrompu suspend les alertes ordinaires. Un flux absent ne permet aucune conclusion sur les événements. Le calendrier et l’épargne de la démo sont fictifs.

Le rapport distingue le contact avec la cible et l’exécution simulée. Une capacité inconnue ou un volume insuffisant laisse le net étayé inconnu. La variante de remplissage intégral et le diagnostic fondé sur le volume seul restent hors solde. Même un volume suffisant ne garantit aucune exécution. Pour les anciennes analyses, relance le calcul à partir des entrées dans un nouveau dossier. Les [formats de fichiers](.agents/skills/trade-replay/references/FORMATS.md) ont changé.

### De la fiche à la sortie papier

Le [guide du journal](.agents/skills/trade-replay/references/JOURNAL.md) détaille les commandes. `coach` produit une réponse en français. `card` vérifie le scénario et peut lire les réservations. `decide` fige sur demande une hypothèse, son invalidation et le motif du choix. Seul un dossier PAPER explicitement confirmé pour son identifiant complet réserve le budget. Les rejets restent à part. `track` suit les bougies clôturées sur demande, sans surveillance. `ledger` restitue l’historique, les soldes et les écarts entre le plan et la sortie.

**PAPER** permet de consigner une étude après confirmation explicite. La fiche et le journal distinguent les signaux théoriques, ceux chiffrés aux frais du scénario et les cas finançables puis chiffrés avec des profils datés. Ils indiquent aussi combien de sorties restent compatibles avec les volumes après le signal. Le test exploratoire porte sur la série théorique. L’efficacité de la méthode reste non établie.

À l’échéance, `close-unknown` permet sur accord explicite de classer une issue indéterminée. Les fonds et le risque restent réservés. Une séance indépendante dans le même journal ne peut utiliser que le disponible résiduel. `resolve-unknown` exige une nouvelle confirmation et des observations locales compatibles avec le plan. Les deux commandes exigent l’empreinte courante et l’identifiant complet.

Le journal requiert le module standard SQLite de Python et les horaires locaux de la base IANA. Garde les sorties dans des dossiers locaux privés hors synchronisation. Les chemins réseau explicites et plusieurs noms usuels de dossiers synchronisés sont refusés avant écriture. D’autres services peuvent passer inaperçus. N’utilise que des montants fictifs. L’exercice fourni ne peut jamais devenir une décision retenue.

### Relire la semaine ou l’année

```sh
python replay.py weekly --demo --week 2025-W10 --out semaine-test
python replay.py annual --demo --year 2025 --out annee-test
```

Ouvre `semaine-test/weekly.html` ou `annee-test/annual.html`. Le 3 mars 2025, l’exercice fictif T13 donne **50 % de sorties positives et −2 € au total**. Deux unités indépendantes à 100 € donnent +10 et −10 € bruts. Avec 0,50 € par sens et aucun autre coût, il reste +9 et −11 €. Point mort à 101 €, équilibre binaire à 11 ÷ (9 + 11) = 55 %. Une ouverture à 90 × 0,95 donne −15,50 € par unité. La perte peut être supérieure. À 2 % annuels fictifs, le [profil du 3 mars 2025](.agents/skills/trade-replay/assets/example.json) donne (201 × 5 + 100,50 × 5) × 0,02 ÷ 525 600 ≈ 0,00005736 € d’épargne comparable. Pays et impôt personnel inconnus.

Le [guide du bilan](.agents/skills/trade-replay/references/REVIEW.md) explique comment contrôler les frais, le change et les écarts répétés. Les deux refus de +12 et −7 € et le dossier ouvert restent hors bilan. `replay-reject` examine un refus sur demande. Seul `--record` conserve le rejeu. Pour lire un journal local, remplace `--demo` par `--journal DOSSIER_LOCAL`. Sans `--out`, seul le JSON privé s’affiche. L’export annuel est fictif et ne constitue pas une déclaration fiscale. Une autre graine de simulation ne crée aucune observation supplémentaire. Les variantes et les notes rétrospectives restent accessibles à part.

### Vérifier la méthode et la fiche

```sh
python replay.py study-demo --out etude-fictive
python replay.py pilot --rounds 7 --out exercices
```

- **Quelles entrées étaient finançables ?** La démo garde ses 49 entrées théoriques. Sans profil connu à chaque signal, aucune entrée finançable n’est démontrée et le taux reste inconnu. Avec 49 profils datés à zéro de trésorerie, le contrôle exclut les 49 cas pour manque de liquidités. Utilise `--history-profiles` pour justifier les hypothèses de chaque date.
- **Les volumes suffisaient-ils ensuite ?** Dans un autre test fictif, les 49 plans finançables conservent leurs 22 nets positifs et 27 négatifs quand tous les volumes après le signal sont nuls. Le bilan d’exécution affiche alors 0 sortie étayée sur 49, sans moyenne ni fréquence. Un volume suffisant ne prouve aucune exécution.
- **Un net affiché à zéro est-il nul ?** Les deux moteurs classent les montants avant arrondi, avec une [tolérance numérique](.agents/skills/trade-replay/references/METHOD.md) autour de zéro. Le [contrôle R23](docs/validation.md) illustre la différence.
- **Le score permet-il une conclusion ?** Les 20 premières séances fictives fixent la méthode. Sur les 40 suivantes, 9 sont sans signal et les 31 résultats évalués sont négatifs ou nuls. Le score de Brier nul sur une seule classe reste non concluant.
- **La fiche aide-t-elle à repérer les erreurs ?** Ouvre `exercices/pilot.html` pour voir le corrigé et le temps de calcul sur six cas. Le gain de temps pour une personne reste inconnu. Le [protocole](.agents/skills/trade-replay/references/VALIDATION.md) sépare les essais techniques de tout essai avec volontaires, soumis à accord préalable. Chaque cas a le même poids dans la comparaison des durées.
- **Comment revenir en arrière ?** Suis la [procédure sur copie](docs/install.md). Les anciens journaux de 0.4.0 à 0.7.6 restent lisibles. Un ancien rapport doit être recalculé et toute nouvelle décision confirmée pour son identifiant complet.

### Avant les simulations

```sh
python replay.py cost --plan .agents/skills/trade-replay/assets/price-check.json
python replay.py basket --plans a.json b.json
```

La première commande lit le plan historique fourni. La seconde attend deux plans fictifs locaux avec trois prix explicites, la même période et un budget commun. Le [guide des entrées](.agents/skills/trade-replay/references/FORMATS.md) décrit les paramètres.

- Vérifie le coût d’entrée, le point mort, les pertes au stop et en cas de gap. Le plafond de quantité exprime une contrainte de budget et ne garantit aucun bénéfice.
- Le seuil de réussite vaut `perte nette / (gain net + perte nette)` si les deux seules sorties sont l’objectif et le stop. Pour la démo, cela donne 91,12 %. Ce seuil ne mesure aucune probabilité de réussite.
- Le rapport teste séparément puis ensemble un glissement d’entrée supplémentaire de 0,25 point et un taux de change de sortie majoré de 0,25 %. Il compare également les mêmes séances avec et sans exécution à l’objectif.
- La comparaison porte sur le même débit, dans la même devise et sur la même durée. Le [profil fictif du 3 mars 2025](.agents/skills/trade-replay/assets/example.json) donne 465,180149 € × 2 % × 340 / 525 600 ≈ 0,00601831 €, avec frais et taxe sur les intérêts supposés nuls. Si les intérêts commencent le lendemain, ils valent 0 €. Sans taux utilisable, seul le scénario de liquidités non rémunérées est chiffré.

Pour produire sur demande un résumé expurgé, utilise `python replay.py redact --report run1/report.json --out resume-1`. Le nouveau dossier contient uniquement `summary.json` et ses huit champs. Aucun envoi automatique. Garde le rapport détaillé, les cours et le journal privés, hors des dossiers partagés ou synchronisés. Voir les [précautions](SECURITY.md).

Après avoir installé le skill, tu peux lui parler directement.

> Refais le calcul de Tesla pour une action. Montre le prix d’équilibre, la perte au stop et la part du change. Précise ce qui manque avant de conclure.

### Trois usages

- **Comparer les frais.** Les 209 configurations actions couvrent 27 devises et tiennent compte des niveaux de compte, des minimums, des plafonds et de certaines tarifications par paliers. Indique séparément le change et les taxes applicables. Une commission nulle peut laisser d’autres coûts.
- **Tester les scénarios.** Compare 10 000 trajectoires à des fins de séance entières et à des signaux historiques rejoués au premier prix de la bougie suivante. Un objectif touché peut donner une perte après les frais. Les résultats passés ne garantissent rien.
- **Calculer un aller-retour crypto au comptant.** Les 185 tarifs de 17 plateformes distinguent les ordres qui apportent de la liquidité et ceux qui en consomment. Tu peux aussi saisir ton propre tarif. Quantités fractionnaires acceptées, sans levier.

```sh
python replay.py fees --search Saxo --asset equity
python replay.py compare --plan .agents/skills/trade-replay/assets/price-check.json --tariff SAXO-BE-NASDAQ-BRONZE LIGHTYEAR-US
python replay.py spot --tariff BITVAVO-A-1 --quote EUR --entry 80000 --exit 80400 --quantity 0.001 --tick 0.01 --buy maker --sell taker
```

Les taux sont des hypothèses à vérifier sur la grille officielle de ton compte. Les prix de l’exemple Tesla proviennent d’un historique public. Le scénario suppose un compte en euros, une taxe sur les opérations de bourse de 0,35 % par sens, un change fixe et aucun glissement. La fiscalité finale est exclue.

### Quatre contrôles facultatifs hors ligne

```sh
python -B replay.py fee-review --as-of 2026-12-21 --demo --out revue
python -B replay.py calendar --demo --out agenda
python -B replay.py companies --demo --out fiches
python -B replay.py spot-demo --out comptant
```

- **Frais** · Dans `revue/review.html`, porter le minimum de 1 à 2 USD par sens sur une copie réduit le net fictif de 8 à 6 USD. Le catalogue actif reste inchangé. Les [références locales](.agents/skills/trade-replay/references/FEES.md) du 21 décembre 2026 peuvent être périmées. Sans profil de compte, le change reste explicitement non évalué. Le [format des cas anonymes](.agents/skills/trade-replay/references/EXTENSIONS.md) permet aussi de comparer les marges de change dans la devise du compte et de vérifier les quantités exactes au comptant. Pour les 22 sources avec barèmes au comptant, la revue interne tombe le 20 janvier 2027 et le rappel du catalogue le 21 mars 2027. Aucune de ces dates ne garantit la validité d’un tarif.
- **Calendrier** · Dans `agenda/calendar.html`, une annonce décalée reste prévue tant que sa publication et sa collecte ne sont pas connues. Une source absente donne une information inconnue. Le CSV exige aussi une heure de collecte pour confirmer un fait. Les rapports restent au format `trade-replay/12`. Recalculer les anciens rapports à partir de leurs entrées, même à format identique.
- **Entreprises** · Ouvrir `fiches/companies.html` pour parcourir dix sociétés fictives, leurs sources, les cotations multiples et les données manquantes. La croissance reste indisponible lorsque les deux périodes ne sont pas comparables. Les deux lecteurs contrôlent les dates de début et de fin.
- **Comptant fractionné** · Dans `comptant/spot.html`, 1 % de frais en actif laisse 0,99 unité sur une unité initiale. Un pas de 0,1 permet de céder 0,9 unité et laisse 0,09 unité en portefeuille fictif. La page sépare frais, solde détenu et net en liquidités, puis compare l’épargne sur la même durée et le même capital.

Le [guide des quatre contrôles](.agents/skills/trade-replay/references/EXTENSIONS.md) donne les formules et des fichiers locaux d’exemple. Les [tests hors ligne](docs/validation.md) ne nécessitent ni compte ni téléchargement de cours.

### Pour aller plus loin

Tu peux examiner des milliers de fiches, charger tes historiques locaux et vérifier les publications des entreprises à la date du scénario. Le [test de charge](docs/validation.md) a traité 11 000 symboles fictifs. L’outil précise les données manquantes et les exclusions. Aucun abonnement de cours en temps réel n’est inclus.

[Proposer un barème manquant](https://github.com/Patate09/trade-replay-lab/issues/new?template=fee-schedule.md) avec un lien public et un ordre fictif aide tous les utilisateurs. Garde tes données privées sur ton appareil.

Simulation uniquement. Aucun ordre ne peut être envoyé par le skill. Projet indépendant sous [licence MIT](LICENSE). Merci à Jake Schincariol pour [le projet de référence](https://github.com/Jakeschincariol/day-trader-skill).
