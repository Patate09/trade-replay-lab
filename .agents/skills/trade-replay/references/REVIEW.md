# Comprendre le bilan du journal papier

**Un bilan mesure des scénarios simulés. Il ne prouve aucun revenu et ne sert pas de déclaration fiscale.** Le programme ne contacte aucun service et ne modifie aucune règle. Garder les montants fictifs et les libellés anonymes.

Depuis le dossier du skill, utiliser Python 3.10 ou plus récent. Depuis la racine du dépôt, remplacer `python scripts/run.py` par `python replay.py`. Toutes les commandes sont ponctuelles. Voir le [guide du journal](JOURNAL.md) pour le format des bougies, les réservations et les décisions.

## 1. Lire les chiffres sur un exemple isolé

```text
python scripts/run.py weekly --week 2025-W10 --demo
python scripts/run.py annual --year 2025 --demo
```

Le test T13 génère cinq dossiers en mémoire le 3 mars 2025, heure de Bruxelles. Il ne crée aucun journal et ne rend aucun scénario fictif admissible. Les deux sorties de test portent chacune sur une unité à 100 EUR. L’hypothèse de courtage vaut 0,50 EUR par sens. Change EUR/EUR à 1. Les autres coûts modélisés valent zéro par construction. Pays et impôt personnel inconnus.

| Dossier | Sortie | Brut EUR | Coûts EUR | Net EUR | Point mort EUR |
|---|---|---:|---:|---:|---:|
| LAB-A | Cible à 110 | +10 | 1 | +9 | 101 |
| LAB-B | Stop à 90 | −10 | 1 | −11 | 101 |
| Ensemble des deux clôtures | 1 positive sur 2 | 0 | 2 | −2 | 101 par unité |

Le net vaut sortie − 100 − 2 × 0,50. Le point mort est le premier pas couvrant les coûts. Entre ces deux seules issues, le seuil d’équilibre vaut 11 ÷ (9 + 11) = 55 %. Le taux constaté vaut 1 ÷ 2 = 50 %. Un gap de 5 % sous le stop donne 90 × 0,95 = 85,50 puis 85,50 − 100 − 1 = −15,50 EUR. La perte peut être plus grande. Ce seuil binaire ne couvre ni les gaps, ni les sorties à échéance, ni les exécutions incertaines.

Le débit est de 100 + 0,50 = 100,50 EUR par dossier. Les deux débits sont simultanés pendant cinq minutes, puis seul le second reste mobilisé cinq minutes. Le capital maximal est 201 EUR. La comparaison passive utilise (201 × 5 + 100,50 × 5) × 0,02 ÷ 525 600 ≈ 0,00005736 EUR. Source de l’hypothèse annuelle fictive de 2 % le 3 mars 2025, [profil de démonstration](../assets/example.json), sans frais ni impôt d’épargne. Avec valeur au lendemain, l’intérêt brut intrajournalier serait nul.

Les deux refus restent séparés. LAB-C aurait donné 113 − 100 − 1 = +12 EUR malgré un budget de 10 EUR déjà inférieur à la perte de 11 EUR au stop. LAB-D aurait donné 94 − 100 − 1 = −7 EUR après un choix volontaire. LAB-E est ouvert, son net est inconnu. Aucun des trois ne change le net de −2 EUR. Deux sorties ne permettent aucune estimation de performance future.

## 2. Examiner un refus sur demande

```text
python scripts/run.py replay-reject --journal DOSSIER_LOCAL --id ID_COMPLET --bars suite.csv --through 2025-03-03T10:25
```

La commande relit un refus actif avec son plan figé. Par défaut, elle renvoie un aperçu sans écriture. Ajouter `--record` uniquement sur demande explicite de conserver ce rejeu pour ce dossier. Le journal enregistre alors un événement séparé sous `counterfactual`. Répéter la même observation ne crée aucun doublon. Une issue déjà soldée et les bougies mémorisées ne peuvent pas être remplacées. Un refus ne débite rien, ne réserve rien et ne devient jamais une clôture retenue.

- Utiliser le même symbole, la même date, le même fuseau, le même ajustement et la même unité de prix. Le champ `synthetic` vaut `true` pour un plan à cours fictifs ou `false` pour les cours historiques correspondants. Une origine inconnue ne suffit pas.
- Respecter les bougies de cinq minutes clôturées à la limite locale demandée, les interruptions et l’échéance du plan. En ouverture sous le stop, utiliser le cours d’ouverture. Si les deux seuils peuvent avoir été franchis en premier, retenir le stop et indiquer l’incertitude. Une donnée absente suspend l’observation. Ne pas avancer au-delà.
- Une capacité ou un volume insuffisant ou inconnu laisse le net indéterminé. Un contact avec la cible ne prouve aucune exécution. La variante `without_target` reste hors bilan. Pour le change de sortie distinct, utiliser ensemble `--exit-per-base`, `--fx-source` et `--fx-at` avec une source publique autorisée et un instant dans la fenêtre. Aucune récupération automatique.
- Lire `decision_context`, `category`, `blocks`, `reason`, `budget_breach` et `classification`. Les motifs individuels et collectifs figés priment sur la raison choisie. Avec une projection connue et sans blocage, un choix explicite ou le refus d’un dossier PAPER est volontaire. Une autre réserve reste à examiner. Quand la projection manque, conserver tout blocage documenté et laisser le reste inconnu. `budget_breach: null` ne compte pas comme un respect du budget. Les quatre issues sont favorable, défavorable, neutre et indéterminée. Un refus favorable ne prouve pas une fausse alerte.
- Après enregistrement, `coach --intent followup --journal DOSSIER_LOCAL --id ID_COMPLET` explique le résultat hors bilan. Aucun nouveau choix à une coupe antérieure à une observation de refus enregistrée pour le même symbole, la même date et le même fuseau. Un aperçu sans trace et les données déjà vues ailleurs restent indétectables.

### Une seule observation par occasion et par règle

- `opportunity.id` associe symbole, devise de cotation, fuseau, date et coupe. `rule_id` distingue devise du compte, nature fictive ou déclarée, méthode, convention d’entrée et échéance. Pour ORB, la durée de la plage initiale et le multiple de risque font aussi partie de la règle.
- Changer la graine, le nombre de trajectoires, la quantité ou les frais ne produit aucune observation supplémentaire. Le premier refus actif reste la référence. Après un refus, toute acceptation de la même occasion et de la même règle exige une révision explicite du refus initial avec `--replaces` avant observation. Dans l’autre sens, le refus suivant une acceptation reste une variante hors décompte. Si un ancien journal a enregistré les deux comme initiaux, le résultat de l’acceptation garde son statut comptable et le refus passe dans `variants` à la lecture. Après observation des prix du même symbole au-delà de la coupe dans ce journal, un nouveau refus devient une note rétrospective, même si sa règle change. Un aperçu sans enregistrement ne laisse aucune trace.
- Seuls les refus initiaux alimentent `rejected`, les effectifs, les motifs et les incidents. Les autres calculs restent dans `variants` avec `counted=false`, leur rôle et, si elle existe, la référence initiale. Un résultat confirmé pour une variante ne remplace jamais l’issue inconnue du premier choix. Deux dates différentes restent deux occasions.
- Pour une capacité inconnue, lire `fill_status` et le scénario `full_fill` séparément. Exemple fictif des tests, une cible touchée donne +1,316670 EUR sous hypothèse de remplissage intégral. Le net étayé reste inconnu. Ni la fréquence de réussite ni le solde ne reçoivent ce montant.

## 3. Produire un bilan privé

```text
python scripts/run.py weekly --journal DOSSIER_LOCAL --week 2025-W10
python scripts/run.py annual --journal DOSSIER_LOCAL --year 2025 --expect-head EMPREINTE_CONSERVEE
```

Choisir soit un journal existant, soit `--demo`. Les lectures vérifient la chaîne du journal. L’option `--expect-head` contrôle la présence d’une empreinte conservée séparément. Elle accepte les événements ultérieurs. Le résultat indique le dernier `head` lu. Un journal absent ou incohérent ne donne aucun total.

La commande renvoie le JSON privé `trade-review/1`. Chaque dossier reprend le résumé `method_evidence` figé à la décision. Le volet « Portée du test » distingue les signaux théoriques, les cas finançables, les résultats chiffrés et les sorties compatibles avec les volumes disponibles. Les effectifs inconnus des anciennes versions restent à `null`. Ne pas additionner ces échantillons entre dossiers. Sur demande d’export, ajouter `--out DOSSIER_NEUF` pour produire `weekly.json` et `weekly.html`, ou `annual.json` et `annual.html`. Le HTML est statique, sans script ni ressource distante. Les deux formats contiennent les identifiants des scénarios, les montants, les dates et les références. Ils ne sont pas expurgés. Utiliser un dossier local privé, non synchronisé et hors dépôt. Ne pas transmettre les sorties. Les contrôles de chemins ne détectent pas tous les partages.

### Périmètre et rapprochement

- Semaine ISO du lundi au dimanche, année civile du 1er janvier au 31 décembre inclus. Une semaine ISO peut chevaucher deux années civiles. La date de clôture est celle de la fin de la bougie dans le fuseau de la séance. La date d’écriture du journal ne sert pas au classement. Le modèle est intrajournalier.
- Les autres dossiers sont rattachés à la date du plan. Il s’agit de l’état connu à la lecture, sans reconstituer ce qu’on savait à l’époque. Un refus rejoué aujourd’hui peut donc apparaître dans un bilan ancien recalculé. Conserver l’empreinte et la date de chaque export.
- `closed` contient uniquement les sorties retenues, complètes et rapprochées. Le bilan revérifie les deux flux et le change. Les listes `open`, `unresolved`, `unpriced`, `rejected`, `cancelled` et `revised` expliquent les exclusions. Un net inconnu vaut `null`. Sans clôture valide, aucun taux ni net n’est annoncé. Une version remplacée ne compte pas une seconde fois.
- Les [classements à échéance](JOURNAL.md) apparaissent dans `unresolved` pour la période d’origine. Les réservations antérieures toujours en attente apparaissent dans `carried`, hors effectifs. Les montants retenus restent dans `plan_risk`. Une preuve complémentaire validée rattache la clôture à sa date locale, avec `administrative` et `resolution` pour retracer les deux étapes. La variante sans cible reste hors solde.
- `coverage` récapitule par devise et par version les effectifs et identifiants de chaque état, ainsi que les motifs et les issues des refus. Une devise avec des exclusions seules reste visible ici, sans solde inventé.
- `currencies` sépare les devises de référence. Dans chaque devise, `dates` et `rules` ventilent les mêmes clôtures selon deux axes. Ne pas additionner les deux ventilations. La règle regroupe version du moteur, méthode, convention d’entrée, échéance et paramètres d’ouverture applicables. Les identifiants permettent de retrouver les plans et les hypothèses individuelles.
- Net = crédit − débit = brut − courtage − taxes de transaction − frais de change − demi-écarts − glissement, sur les deux sens. Les taux de conversion entrent dans le brut. Les sommes précèdent l’arrondi. Pour distinguer zéro d’un résidu numérique, le seuil vaut 8 × précision machine × maximum des valeurs absolues des deux flux. Aucun arrondi au centime avant classement.
- Réussite = nombre de nets strictement positifs ÷ nombre de sorties chiffrées, neutres incluses. Les moyennes portent séparément sur les gains et les pertes signées. Dépassement = maximum entre zéro et perte nette moins budget de la ligne. Les bilans hebdomadaire et annuel séparent ce montant du dépassement de séance.
- Dans `currencies[devise].dates[jour].daily_risk`, additionner les pertes sans déduire les gains. Comparer au budget journalier après engagements externes. Le risque encore ouvert ne modifie pas les pertes réalisées. `daily_overrun_count` et `daily_overrun_amount` comptent une seule fois chaque séance de clôture présentant un dépassement réalisé, par devise. Contrôler `daily_unknown` pour les journées de clôtures chiffrées dont le budget est incohérent ou une autre sortie non chiffrée. Les totaux ne couvrent que les séances vérifiables. Les dossiers non chiffrés restent distincts. `carried_ids` permet d’identifier les réserves antérieures incluses dans le risque du jour. Une résolution tardive préserve ces réserves pour les séances intermédiaires.
- Les taux et barèmes [figés](FEES.md) peuvent être périmés. Un rapport ne confirme pas leur applicabilité actuelle. Les taxes de transaction simulées ne déterminent aucun impôt personnel, résidence, déduction ou report de perte.

### Comparaison passive

Les flux datés utilisent la coupe et la fin de la bougie de sortie. L’instant d’exécution précis reste inconnu. Pour chaque intervalle, additionner uniquement les débits encore engagés. Un débit libéré et réutilisé à la même minute ne compte qu’une fois. Ne pas additionner les pics des différentes séances. La comparaison couvre ces périodes d’immobilisation, sans rémunérer le capital libre entre deux dossiers.

Intérêt simple brut par jour = somme des capitaux actifs × leurs durées en minutes × taux annuel en % ÷ 100 ÷ 525 600. La convention utilise 365 jours. Si la date de valeur tombe le lendemain, le brut vaut zéro pour ces opérations intrajournalières. Net d’épargne = brut − impôt d’épargne déclaré − frais fixes supposés une fois par journée et devise. Écart = net des clôtures − net d’épargne. La référence en liquidités sans rémunération vaut zéro.

Vérifier la source, la date, la durée de validité, la devise et les frais sous `passive.days`. Des hypothèses incompatibles, un taux absent, une séance non couverte ou un impôt inconnu empêchent un net comparable sur la période. Ne jamais extrapoler les jours manquants.

## 4. Vérifier ce qui se répète

`incidents` regroupe les observations par règle, version, devises, fuseau et nature des données. Chaque occasion compte au plus une fois par règle. Une observation est isolée. Deux occasions concernées dans le même contexte ou davantage donnent une répétition descriptive. Aucun seuil de certitude statistique.

Lire les preuves `evidence`, les dossiers évaluables `eligible_ids`, le dénominateur, les inconnus `missing_ids`, l’effet éventuel et `next_check`. Les refus ont leur propre population. Une perte respectant le plan ne prouve aucune erreur. Seule une incohérence avec la règle figée est signalée comme telle. Les contrôles de données reflètent le dernier état disponible.

Les effets isolables comparent le net au brut, au stop avec le même change ou au même prix avec le change prévu. Pour les dépassements, l’effet est la part de perte excédentaire, en valeur positive. Ces montants peuvent se recouper. Ne pas les additionner, en déduire une causalité ou ajuster automatiquement la stratégie.

## Compatibilité

Dans `currencies[devise].dates[date].daily_risk`, comparer `realized_cash_shortfall` après les pertes, `cash_shortfall` avec les réservations et `available_cash` au disponible du [journal](JOURNAL.md). Le plafond est commun à toutes les lignes. Une perte antérieure confirmée ce jour réduit les liquidités une fois. Le résultat et le risque réalisé restent imputés à la séance d’origine. Un disponible nul peut masquer un manque, même si le budget de perte suffit. Les montants ne sont connus que pour les séances de clôture vérifiables.

La version 0.11.0 relit les journaux 0.4.0 à 0.10.0 en conservant la version originale de chaque dossier. Utiliser une copie privée du journal fermé et garder séparément son empreinte finale. Un événement `replay_reject` exige au minimum le lecteur 0.5.0. Les événements `close_unknown` et `resolve_unknown` exigent au moins la version 0.7.3. Le regroupement des anciens refus est calculé dans l’ordre des événements, en lecture seule. Pour revenir en arrière, rouvrir une copie de la sauvegarde intacte avec son lecteur d’origine, après avoir isolé les ajouts plus récents. Vérifier les identifiants, les états, les montants et l’empreinte. Recalculer les anciens rapports de simulation avant toute nouvelle décision. Aucun choix n’est reconduit.
