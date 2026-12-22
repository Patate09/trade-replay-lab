# Vérifier l’historique et l’utilité de la fiche

Ce guide concerne la recherche sur papier. Lire d’abord la [fiche de coût](JOURNAL.md), les [hypothèses de frais](FEES.md) et la comparaison passive. Une étude de prix ne lève aucun blocage. Aucune commande ci-dessous ne contacte de service externe.

Les commandes partent du dossier du skill. Dans le dépôt complet, remplacer `python scripts/run.py` par `python replay.py`. Choisir des dossiers de sortie privés, neufs et non synchronisés. Conserver les entrées, rapports et registres privés hors dossiers partagés ou synchronisés. Les exemples n’utilisent ni relevé ni compte réel.

Sur une fiche, lire `method_evidence` et ses dénominateurs. Les signaux théoriques et les profils datés répondent à deux questions différentes. Le test chronologique du rapport porte sur les entrées théoriques chiffrées. Il reste exploratoire, même avec 60 cas finançables sur 60 et 40 dates de validation dans l’exercice fabriqué. Aucun nombre de tirages ne transforme cet exercice en preuve. Les protocoles à période réservée ci-dessous restent distincts.

## Deux lectures du même historique

```text
python scripts/run.py demo --out essai-1
python scripts/run.py test --plan plan.json --bars cinq-minutes.csv --history-profiles profils-dates.json --out essai-2
```

La première commande suffit pour observer l’absence de justificatifs datés. La seconde suppose des [fichiers locaux](FORMATS.md) et la règle de franchissement de la plage d’ouverture. Un plan manuel n’a pas d’historique de règle équivalent.

| Champ de `report.json` | Question et dénominateur |
|---|---|
| `history.sessions`, `signals`, `trades`, `omissions` | Combien de séances complètes, de signaux valides d’après les cours et horaires, d’entrées chiffrables au barème du scénario et d’omissions par motif ? Une estimation indisponible peut concerner un résultat chiffré. |
| `history.n`, `positive_net`, `mean_net` | Que donne la règle à quantité, barème et change du scénario constants ? Fréquence descriptive = nets strictement positifs ÷ entrées chiffrées à ce barème. Aucun filtre de budget. `n` + `omitted.unpriced` (zéro si absent) = nombre de signaux. |
| `history.fundable.considered`, `n`, `excluded`, `primary`, `reasons` | Combien de signaux passent les contrôles avec leur profil daté ? Retenus + exclus = tous les signaux, y compris ceux hors du barème du scénario courant. Un seul motif principal par exclusion. Les autres motifs peuvent se cumuler. |
| `priced`, `unpriced`, `win_rate`, `mean_net` dans `fundable` | Fréquence = nets positifs ÷ sorties chiffrées. Moyenne = somme des nets ÷ sorties chiffrées. Si aucune sortie n’est chiffrée, les deux valeurs restent `null`. Les cas non chiffrables peuvent biaiser ces résultats. |
| `history.assumptions` et `history.fundable.cases` | Vérifier origine, fuseau, prix, calendrier, quantité, barème, taxes, change, volumes et contrôles à la clôture du signal puis à l’ouverture suivante. Les profils inutilisés figurent dans `unused_snapshots`. |
| `history.fundable_execution` | Le groupe de départ comprend exactement `fundable.n` plans. Combien de sorties sont chiffrées et compatibles avec les volumes d’entrée et de sortie ? Combien restent incertaines ? |

Le fichier `profils-dates.json` est un objet indexé par jour local de marché, avec au plus 500 entrées. Chaque valeur contient exactement `known_at` au format `AAAA-MM-JJTHH:MM` et `profile`, objet complet du même format que le champ `profile` de [l’exemple](../assets/example.json). Le fragment Python suivant décrit la structure à partir d’un profil fictif déjà justifié pour cette séance.

```python
profils = {"2025-01-06": {"known_at": "2025-01-06T09:00", "profile": profil_du_jour}}
```

- Ne jamais recopier a posteriori le budget, le change ou les frais d’aujourd’hui. Une trésorerie actuelle nulle ne prouve rien sur un ancien solde. Un jour sans profil est exclu comme `no_snapshot`. Un profil connu après le signal donne `future_snapshot`.
- Garder règle, quantité, horizon, heures, pas de cotation, devises, unité et ajustement identiques. Justifier un calendrier couvrant le jour, les plafonds et la capacité de remplissage datés, les taxes de transaction et un barème `CUSTOM` complet connu et applicable ce jour. Pour deux devises, préciser les deux cours et sources du jour. Le change de sortie est une hypothèse fixée au signal. Aucun cours futur réalisé ne doit la remplacer. Vérifier aussi la coupe et la sortie face aux pauses et clôtures anticipées. Avec un calendrier absent, postérieur ou expiré, laisser la disponibilité inconnue.
- Le volume total de la bougie achevée du signal peut écarter un cas. Le volume ultérieur et l’issue du mouvement ne servent jamais à sélectionner les plans. Revérifier au premier prix de la bougie suivante. Un gap peut invalider les niveaux ou dépasser les budgets. Pour les séances intactes, séparer `execution.assumed` avec capacité déclarée et volumes compatibles, de `execution.volume_only.assumed` sous hypothèse de capacité suffisante. Zéro sortie étayée laisse la moyenne inconnue.
- Contrôler le débit maximal avec frais, la trésorerie après réserve, le capital déclaré, le plafond par ligne et les budgets de perte sous les [chocs modélisés](METHOD.md). À la coupe et à l’ouverture suivante, vérifier les paliers entre le gap et la cible, y compris les sorties à échéance. Un objectif déficitaire reste visible si la ligne est finançable. Le verdict de la fiche peut toujours être BLOCK. Une sortie hors barème reste inconnue. Le disponible de chaque choc suit la même formule que le panier. Retenir le plus petit du capital déclaré et des liquidités après réserve, avec plancher à zéro.
- Chaque jour est isolé. Aucune capitalisation, file d’attente, exécution réelle, fiscalité personnelle ou réservation dans un journal. Les déclarations datées restent des hypothèses à justifier.

Dans le dépôt complet, `python -B tools/check_p4.py` recalcule indépendamment les cours et les limites fictives du cas T12. Sur les 60 séances de l’exemple, 49 entrées théoriques restent visibles avec zéro de trésorerie à chaque date. Les 49 exclusions de trésorerie donnent zéro entrée finançable et aucun taux calculable. Les 49 absences de justificatif par défaut ont une cause différente.

**Contrôle après le signal.** Les compteurs `entry_volume` et `exit_volume` répartissent chacun le groupe finançable en volumes absents, nuls, insuffisants ou suffisants pour un sens. Dans `cases`, `entry_bar` et `exit_bar` indiquent le début local des bougies de cinq minutes. Retenir la première bougie de sortie du modèle de prix, y compris au-delà du stop ou à l’échéance. Deux sens sur la même bougie demandent au moins deux fois la quantité. `shared_volume_shortfall` compte les cas où un seul sens serait couvert. Aucun report vers un autre prix.

- `considered = assumed + unconfirmed`. Les cas incertains comprennent `without_liquidity` (volume suffisant non établi) et `unpriced` (volumes compatibles, tarif de sortie inconnu). `missed_target` est le sous-ensemble des cibles touchées dont l’aller-retour manque de volume établi.
- La moyenne et la fréquence positive conditionnelles divisent par `assumed`. Si ce nombre est nul, les deux champs restent `null`. Les volumes agrégés ne prouvent ni le prix disponible ni une exécution. Cette sélection après coup peut biaiser les résultats.
- Dans le contrôle fictif R20, les 49 profils finançables du test ont une commission de 0,05 USD par sens et un change de 1,10 USD par EUR. Annuler les volumes après le signal laisse 22 nets positifs et 27 négatifs dans le premier bilan. Dans le second, 0 sortie sur 49 est étayée et les 22 cibles touchées sont incertaines. Le premier bilan reste intact.
- `unsupported_price_results` conserve le nombre de gains, de pertes et de résultats nuls et la somme théorique des nets chiffrés sans volume suffisant établi. Si les volumes manquent seulement pour les 27 cas perdants, il reste 22 gains sur 22 cas étayés. Cette fréquence conditionnelle masque 27 pertes pour un total théorique de 38,18 EUR. La fiche signale ces pertes. Le contrôle indépendant de P4 croise 25 couples de volumes avec les 49 dates.

## Une période réservée par protocole

```text
python scripts/run.py study-demo --out etude-fictive
```

La démo n’ouvre aucun registre. Les 20 premières séances fictives servent à la mise au point. Parmi les 40 suivantes, 9 n’ont aucun signal et 31 donnent un net négatif ou nul. Le score de Brier du modèle est nul sur cette classe unique. L’étude reste **non concluante**.

Pour une étude locale demandée explicitement, enregistrer le protocole avant le premier examen des dates réservées. Les dates suivantes sont des exemples de syntaxe. Utiliser uniquement des périodes et des entrées autorisées, anonymes et disponibles localement.

```text
python scripts/run.py study-plan --registry registre-prive --plan plan.json --train-from 2024-12-09 --train-through 2025-01-03 --test-from 2025-01-06 --test-through 2025-02-28 --paths 1000 --seed 19
python scripts/run.py study-run --registry registre-prive --id EMPREINTE_COMPLETE --bars cinq-minutes.csv --out etude-1
```

1. Le plan de règle sans niveaux manuels fixe symbole, paramètres, profil, quatre bornes inclusives, nombre de tirages, graine, version et critères. La mise au point doit se terminer avant le début du test. La commande renvoie l’empreinte complète et ne lit aucun cours. Un exercice enregistré après le début du test reste rétrospectif.
2. Attendre la fin du dernier jour dans le fuseau du marché. Employer un CSV local de bougies complètes de cinq minutes, horodatées au début, avec `synthetic`, `price_unit` et `adjustment`. Le nombre total de séances est limité à 500. Déclarer honnêtement la provenance. Les prix et paramètres fictifs interdisent toute conclusion favorable. L’étude utilise les métadonnées des seules séances complètes retenues. Une séance écartée reste signalée. Sa provenance ne peut pas qualifier les autres. Une déclaration explicite est requise pour compléter les marques manquantes.
3. Le registre local `studies.sqlite3` inscrit l’ouverture avant la lecture. Une donnée invalide peut laisser `failure.json`. En cas d’interruption, conserver également tout dossier incomplet. Même si la lecture échoue, cette période est consommée. Deux suites possibles sont de relire le résultat existant ou de figer un nouvel essai sur des dates strictement postérieures. Aucun changement de paramètre, de graine ou de symbole ne permet de réutiliser ces dates dans le même registre.
4. Le registre ne prouve pas l’absence d’un examen préalable ailleurs. Préserver le même registre, l’horodatage et les échecs. Ne jamais présenter comme indépendante une période consultée par un autre moyen, une copie restaurée ou des données ayant servi à régler la méthode. Aucun registre local ne peut détecter toutes ces situations.

### Interpréter le rapport

`study.html` résume les résultats. `study.json` conserve le protocole, les hypothèses, les dates de mise au point, les deux classes, les exclusions, les observations et les comparaisons. Une méthode évaluée sur des prix garde ses hypothèses de taille, coûts et change constantes. Le résultat ne décrit pas une suite de positions finançables.

- À chaque signal, les blocs et les références sont construits uniquement sur la tranche de mise au point figée. L’observation vaut 1 si le net de l’entrée à l’ouverture suivante est strictement positif, sinon 0. Le score de Brier est la moyenne des carrés de la différence entre fréquence estimée et observation.
- Comparer sur les mêmes jours à la fréquence passée lissée `(positifs + 1) / (effectif + 2)`, à la règle de coût et aux séances intactes. La règle de coût donne zéro si la cible au signal ne couvre pas les coûts. Sinon elle emploie la fréquence lissée des cibles historiquement viables. Voir [la méthode](METHOD.md).
- Pour chaque référence, écart = score du modèle − score de la référence. L’intervalle descriptif à 95 % repose sur 5 000 rééchantillonnages appariés par blocs circulaires de cinq dates, graine 918. Les observations du même jour restent ensemble. L’intervalle de Wilson sur la fréquence positive suppose l’indépendance. La dépendance, le choix des séries et la répétition des essais limitent l’interprétation.
- Les seuils de contrôle sont des choix de méthode. Il faut au moins 20 séances et 5 signaux de mise au point, les deux classes pendant la mise au point, 30 dates évaluées et 5 dates par classe en test. Une classe absente ou rare, un doublon, une fuite temporelle, des frais conditionnels, un calendrier incomplet ou une borne haute d’écart supérieure ou égale à zéro face à une seule référence suffisent à suspendre la conclusion.
- `supported` porte uniquement sur les trois écarts de score de cette période. Il n’autorise aucune opération. Le diagnostic ordinaire `history.validation` et `tools/evaluate.py` élargissent progressivement leur fenêtre passée. Ils demeurent exploratoires ou non concluants. Des milliers de tirages ne créent aucune séance supplémentaire.

## Mesurer les erreurs et le temps

```text
python scripts/run.py pilot --rounds 7 --out exercices
```

Le dossier contient douze pages statiques, six cas A à F avec et sans fiche, et un corrigé séparé `pilot.html` avec son détail `pilot.json`. Ne montrer le corrigé qu’après le dernier essai. La référence décimale est indépendante du calcul de la fiche. Les deux témoins dans les limites restent en vérification. Trois cas dépassent un budget et un cas manque de cible. Aucun cas fictif ne peut donner lieu à une acceptation.

Les durées techniques correspondent à la médiane des six médianes par cas. L’ordre alterne, le calcul seul étant comparé au calcul avec génération HTML en mémoire. La commande `tools/check_p4.py` du dépôt mesure aussi le lancement de Python, la lecture du cas B et la production du résultat, avec écriture de la fiche en mode assisté. Le temps de compréhension d’une personne reste inconnu.

### Essai avec volontaires, uniquement sur accord explicite

Aucun participant n’est requis pour les tests techniques. Avant tout essai humain, obtenir l’accord de l’utilisateur puis le consentement des volontaires. Aucun contact, nom, identifiant, texte libre, enregistrement d’écran, compte, position ou relevé. Un essai proposé porte sur trois volontaires et six situations par personne. Montrer une seule version de chaque cas par personne.

| Passage | Ordre et mode, avec + ou sans − |
|---|---|
| 1 | A+ · C− · E+ · B− · F+ · D− |
| 2 | D+ · F− · B+ · E− · C+ · A− |
| 3 | C− · B+ · A− · D+ · E− · F+ |

Démarrer à l’affichage du cas et arrêter à la réponse sur le budget, le motif et le net cible. Coder les omissions. Fixer avant l’essai les critères techniques proposés de zéro blocage manqué, zéro faux blocage sur les témoins et une fiche complète affichée en dix secondes au plus. Séparer cette dernière durée du temps de réflexion. Examiner toute confusion critique. Trois personnes ne suffisent pas à établir un avantage général.

Uniquement après accord, `python scripts/run.py pilot-score --answers reponses.json` lit un tableau JSON local anonyme de 1 000 lignes au maximum, sans identifiant de passage. Les six champs autorisés sont les suivants.

| Champ | Valeurs |
|---|---|
| `case`, `mode` | A à F et `with` ou `without` |
| `verdict` | `within` dans les limites, `blocked` bloqué, `unknown` indéterminé ou `omit` sans réponse |
| `cause` | `none`, `cash`, `gap`, `stress`, `daily`, `missing` ou `omit` |
| `net`, `elapsed_ms` | Net cible en EUR ou `null` si inconnu ou omis, durée strictement positive en millisecondes |

Seul un agrégat est renvoyé. Ne conserver que les résultats agrégés. Un cas dangereux présenté comme acceptable est compté séparément parmi les blocages manqués. Les oublis, les cas indécidables tranchés à tort et les erreurs de net ou de motif peuvent se recouper. Diviser les blocages manqués par les cas à bloquer et les fausses alertes par les témoins dans les limites. Aucun taux sans dénominateur. Dans chaque mode, calculer une médiane par cas A à F, puis la médiane de ces six valeurs (`balanced_median_ms`). L’écart `median_difference_ms` vaut la médiane ainsi pondérée sans fiche moins celle avec fiche. Si un cas manque dans un mode, l’écart reste `null`. Les médianes globales `median_ms` décrivent seulement les réponses de chaque mode. Signaler les effectifs inégaux et les effets d’ordre. L’outil ne certifie jamais qu’un test humain a eu lieu.

L’exercice R21 attribue de 1 à 6 secondes aux six cas dans chaque mode. Six répétitions de F sans fiche et six de A avec fiche donnent deux médianes globales de 6 et 1 secondes. Les deux médianes à poids égaux valent 3,5 secondes, soit un écart nul. Aucune personne n’a participé. `pilot` mesure le logiciel. `pilot-score` traite des réponses anonymes de provenance non vérifiée. Le champ `human_time_saved_ms` reste inconnu.
