# Trade Replay Lab

**Ton objectif de vente est atteint. Combien te reste-t-il vraiment ?**

Dans [l’exemple historique Tesla](.agents/skills/trade-replay/references/ORIGIN.md), l’action passe de 364,18 $ à 370,04 $ dans le scénario de vente. Pour une action et les frais belges retenus, tu obtiens **5,21 € de gain brut, 5,69 € de coûts et 0,48 € de perte**. Il faut atteindre **370,59 $** pour couvrir ces coûts. Une sortie au stop coûterait environ 10,84 €. Le prix réel d’exécution peut être moins favorable.

[English](README.md) · [Installation](docs/install.md) · [Barèmes](.agents/skills/trade-replay/references/FEES.md) · [Validation](docs/validation.md)

### Premier essai

[Télécharge le projet](https://github.com/Patate09/trade-replay-lab/archive/refs/heads/main.zip), extrais le ZIP et ouvre un terminal dans le dossier. Avec Python 3.10 ou plus récent, exécute la commande ci-dessous. Sur Windows, tu peux remplacer `python` par `py -3`.

```sh
python replay.py demo --out run1
```

Ouvre `run1/report.html`. Cet exemple fictif fonctionne hors ligne. Il ne demande ni connexion au courtier, ni clé API, ni abonnement. Choisis un nouveau dossier pour chaque essai.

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

### Pour aller plus loin

Tu peux examiner des milliers de fiches, charger tes historiques locaux et vérifier les publications des entreprises à la date du scénario. Le [test de charge](docs/validation.md) a traité 11 000 symboles fictifs. L’outil précise les données manquantes et les exclusions. Aucun abonnement de cours en temps réel n’est inclus.

[Proposer un barème manquant](https://github.com/Patate09/trade-replay-lab/issues/new?template=fee-schedule.md) avec un lien public et un ordre fictif aide tous les utilisateurs. Garde tes données privées sur ton appareil.

Simulation uniquement. Aucun ordre ne peut être envoyé par le skill. Projet indépendant sous [licence MIT](LICENSE). Merci à Jake Schincariol pour [le projet de référence](https://github.com/Jakeschincariol/day-trader-skill).
