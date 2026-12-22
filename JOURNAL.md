# Journal du vérificateur de frais

## 22 décembre 2026 · Reprise

Le point de départ est la question en français ou en anglais sur un achat fictif en euros. Le calcul à prix inchangé fonctionne. Il manque le premier prix qui couvre le courtage et un exemple directement utilisable. Les 52 tests ciblés de la première étape ne remplacent pas la suite complète.

Le journal des scénarios sur papier du [skill](.agents/skills/trade-replay/references/JOURNAL.md) reste distinct. Aucun compte, relevé ou résultat personnel ne figure dans ce suivi.

| Priorité | Preuve recherchée |
| --- | --- |
| Calcul | Premier prix au centime dont le net est positif ou nul, centime précédent négatif, y compris si le tarif change de tranche. |
| Question | Si plusieurs interprétations changent le coût, demander une précision avant tout montant. |
| Verdict | Donner la hausse sur le montant hors frais, son équivalent en euros au total et une perte possible explicitement définie. |
| Accès | Démarrer sans installation de paquet. Comparer les résultats sur ordinateur et dans le navigateur. |
| Démo | Exercice fictif sans collecte ni ordre. Vérifier la révision, le déploiement et la page publique. |
| Import | Lire un exemple minimal dans un dossier privé, refuser les colonnes sensibles, les montants ambigus et les données manquantes. |

## Calcul · seuil au centime

La première version affichait seulement la perte à cours constant. Le moteur recherche maintenant le premier prix par tranche et vérifie le net des deux centimes voisins avec une précision d’un millionième d’euro. Un saut de commission qui réintroduit une perte est signalé. Chute à zéro sans revente et revente au prix initial sont deux scénarios distincts.

Les [tests indépendants](tests/test_fee_threshold.py) résolvent directement les inégalités des 49 barèmes EUR datés. Sur 1 161 cas, aucun écart. Au total, 35 tests ciblés réussis. Une seconde vérification ponctuelle en entiers sur 18 873 cas a confirmé 18 541 seuils et 332 refus hors tranches. Exemple fictif du [barème Bruxelles Bronze](.agents/skills/trade-replay/references/FEES.md) pour 10 × 50 € en ligne, hors fiscalité. À 50,39 €, le net est −0,10 €. À 50,40 €, le net atteint 0 €.

## Question · distinguer un prix du total

La relecture a reproduit une erreur d’un facteur dix. « 10 actions à 500 € au total » était interprété comme 5 000 €. Désormais, la réponse demande de choisir entre un prix par action et le montant de la ligne. Les questions qui indiquent un marché spécial, un ordre téléphonique, plusieurs achats, un budget frais inclus ou une autre devise ne reçoivent pas le tarif en ligne ordinaire. Une précision remplace tout calcul ambigu.

Les [tests de saisie](tests/test_fee_question.py) comprennent des formulations françaises et anglaises, des unités abrégées, des contradictions entre la question et le code du tarif, et des réponses au terminal. Les 23 tests de saisie et de seuil ont réussi après la seconde relecture.

## Verdict · ce qu’on paie et ce qui revient

La [recherche sur le public](docs/public.md) oriente l’exemple vers les personnes qui découvrent le courtage en Belgique. La perte à prix inchangé est visible avant toute simulation. La ligne de réponse distingue la hausse totale et le prix final par action. Le détail sépare le débit de 502 € du crédit de 498 €, indique les hypothèses, les dates, les commissions et le risque à zéro.

La relecture a fait corriger une chaîne d’égalités trompeuse et la description des bornes de chaque tranche. Les deux README sont comparés aux sorties des deux lanceurs. Les 30 tests du vérificateur, les 11 tests de la fiche FICT et les 13 contrôles de distribution ont réussi. L’exercice de compréhension a des réponses vérifiables. Aucune personne extérieure n’a été interrogée.

## Accès · lancer sans installation de paquet

Le [guide de démarrage](docs/install.md) donne la commande selon l’environnement. Après la relecture, le contrôle d’installation utilise les deux archives dans un dossier temporaire, refuse les liens et exécute la démo sans paquets de site. Un contrôle actif rejette les opérations Python de réseau et de lancement d’un sous-processus. Il ne constitue pas un bac à sable pour du code tiers.

Les 23 contrôles ciblés passent. La suite lancée sur le jalon du verdict a également réussi avec 515 tests Python, 42 tests Node et les contrôles P0 à P5. Les contrôles complets seront rejoués sur la révision finale.

## Démo · une page autonome et expérimentale

Le [calculateur](docs/index.html) est un fichier HTML autonome. L’utilisateur peut choisir un prix et une quantité, ou un montant avant frais. Les [tests croisés](tests/test_fee_web.py) comparent 1 172 cas sur les 49 tarifs EUR à une seconde implémentation en entiers et rejettent 41 entrées invalides. La page n’accepte aucun relevé.

La relecture a notamment conduit à préserver la distinction entre hausse et prix final et à retirer les anciennes valeurs lorsqu’on change de mode. Un lecteur automatique a correctement restitué les montants à partir d’une capture. Ce contrôle ne remplace pas un essai humain.

Essais locaux sous Edge de 320 à 1 366 pixels, avec données fictives. Montant changé à 800 €, seuil théorique 804 €. Une quantité nulle suspend le calcul. Au palier allemand de Bolero, le prix de 1 000,01 € redonne une perte de 9,99 € sur une action à 990 €. La console ne présente aucune erreur. Seuls les chargements du document ont été observés dans les requêtes. Les 64 tests ciblés ont réussi. L’activation de la page reste conditionnée au contrôle de la révision complète.

### Vérification de la mise en ligne · 22 décembre 2026

La révision locale `7911bc0` et la révision GitHub `a10b433` ont le même arbre Git. Les identifiants sont différents parce que les commits ont été recréés sur la branche publique à partir des fichiers vérifiés. Les 525 tests Python, 42 tests Node, contrôles P0 à P5 et deux installations isolées ont réussi avant l’activation. Les [tests GitHub](https://github.com/Patate09/trade-replay-lab/actions/runs/51092126977) et le [déploiement](https://github.com/Patate09/trade-replay-lab/actions/runs/51092839161) sont passés. La [démo](https://patate09.github.io/trade-replay-lab/) a répondu en HTTP 200. Un essai automatisé dans Edge a changé le montant, puis restauré l’exemple. Une seule requête pour le document et aucune erreur de console pendant cet essai. La page est expérimentale. Le test de compréhension avec des personnes volontaires reste à organiser.

## Relevé local · distinguer un coût payé d’un tarif hypothétique

**Preuve recherchée.** Si un achat fictif de 500 € a déjà coûté 3 € de frais, le calcul doit conserver ces 3 € une seule fois et recalculer la commission de revente seule. Dans le [CSV de démonstration](docs/releve.md), les 503 € débités et les 498 € récupérés au même cours donnent −5 €. À 50,49 € par action, il manque 0,10 €. À 50,50 €, le résultat est nul après les coûts retenus. Le supplément fictif de 1 € ne provient pas d’un barème.

**Contrôles.** Le CSV reste dans le terminal. La relecture a révélé une option de ligne répétée qui pouvait remplacer un achat de 500 € par un autre de 5 000 €, ainsi qu’un risque de réaffichage du chemin lors d’une erreur de saisie. Les deux cas sont maintenant refusés sans afficher les arguments. Les lignes non sélectionnées sont également contrôlées. La contre-vérification a testé 16 refus et 2 démos en français et en anglais. Aucun extrait réel n’a été utilisé.

Les 85 tests ciblés ont réussi, dont un calcul indépendant portant sur 401 achats fictifs. La comparaison de la page avec le moteur couvre désormais 1 173 cas valides. Les contrôles de distribution vérifient la démo intégrée et un fichier fictif dans les deux installations, avec les accès réseau Python bloqués. Les [sources sur le public](docs/public.md) restent distinctes des essais techniques. Les trois brouillons d’annonce sont conservés localement, hors du dépôt publié.

## Skill conversationnel · 22 décembre 2026

**Diagnostic reproductible.** Le validateur de structure de `skill-creator` accepte déjà le dossier. Avec `skills/list` de Codex CLI 0.129.0 en environnement temporaire, il apparaît une fois dans le dépôt et depuis `docs`, sans apparaître dans le dossier parent. Ce test local ne fait intervenir ni modèle ni compte. La découverte d’un dossier et la qualité d’une réponse se mesurent séparément.

**Premier contrôle.** Deux relectures indépendantes ont révélé un montant de 500 € multiplié par dix malgré la mention « pour la totalité », des budgets tout compris transformés en montants hors frais et un texte d’invocation qui ne fonctionnait pas tel quel. Les trois nouvelles familles de tests ont d’abord produit 25 échecs. Elles couvrent l’invocation, les variantes françaises et anglaises, le refus des données ambiguës et une relance qui demande seulement la formule manquante. Les 46 tests ciblés passent après correction, y compris le relevé fictif. La suite intégrale sera rejouée sur la version finale.

## Comparer ce que plusieurs hypothèses changent au résultat

Le nouveau [bilan](.agents/skills/trade-replay/references/BRIEF.md) reçoit uniquement des hypothèses anonymes. Il sépare le coût d’entrée, les sorties à d’autres prix, le manque de liquidités, le dépassement d’une perte tolérée, les achats de même taille et un deuxième tarif sur la même place. Le calcul du seuil et les commissions viennent du moteur commun. Une comparaison d’épargne simple sans source datée valide reste indisponible. Le taux fourni n’est jamais vérifié en ligne par le calculateur.

Le lecteur indépendant a testé 700 cas sur les 49 tarifs EUR datés. L’oracle inclut 158 objectifs déficitaires au-dessus du premier point mort. La relecture a révélé un stress sous le premier centime qui effaçait à tort le coût de la revente. Le bilan signale désormais qu’aucun prix ne peut être chiffré sur la grille. Les dépassements du dernier palier sont distingués d’une erreur de saisie.

Les 100 tests ciblés du bilan, des comparaisons, des relevés, des commissions et de la page ont réussi. Les quatre exercices, le relevé fictif et l’exemple en français et anglais donnent les mêmes montants dans le code source et les deux dossiers extraits, sans paquets tiers ni accès aux sockets Python. Aucun test utilisateur externe à ce stade.

## Défi autonome sur le coût d’une hausse de 1 %

Le lien `#defi` affiche un exercice isolé, sans reprendre les champs du calculateur. Un achat fictif de deux actions de 50 € devient 101 € avant frais. Les deux commissions de 2 € portent le résultat à −3 €. La réponse et les formules n’apparaissent qu’après le choix. L’utilisateur peut refaire l’exercice ou revenir au calculateur.

Le premier essai mobile a révélé un mauvais positionnement après rechargement. La vue dédiée a ensuite été vérifiée dans Edge aux largeurs de 320, 375, 390 et 1 280 pixels. Les trois réponses, le clavier, le retour au premier bouton et le retour à l’exemple de 5 000 € fonctionnent. Aucun appel de données supplémentaire ni erreur de console pendant les interactions. Les cinq tests de la page et les trois contrôles JavaScript/Python ont réussi. L’aperçu local a été arrêté.

## Relevé de résultats fictifs et comptes publics

La [série](.agents/skills/trade-replay/references/BRIEF.md) isole la différence entre des clôtures positives avant frais et après frais. Trois hausses sur quatre peuvent coexister avec 6 € bruts, 16 € de commissions et −10 € nets. Le recul entre le pic des nets cumulés et le creux suivant atteint 14 € aux clôtures de cet exemple. Aucune fréquence n’est une prévision.

Les résumés en français et anglais distinguent la répétition fictive du suivi d’un vrai journal. L’exemple avec quatre actions et un gap à 95 USD laisse −29,96 EUR, sans écrire de décision. La vue de société isolée présente les périodes et refuse un rapprochement entre année et trimestre. Elle ne nomme que l’identifiant public validé.

Les 50 tests ciblés passent. Le contrôle des deux dossiers extraits et du code source a reproduit la série, le résumé de l’exercice et le cas de périodes non comparables avec les sockets Python bloqués.

## Deux essais indépendants du parcours de conversation

Deux agents ont lu le skill depuis le dossier parent. Ils ont reproduit les écarts entre dix achats et un seul, la série fictive, le gap, les comptes de PAPER-E et le refus d’un ordre. Le premier a relevé une relance superflue pour « en tout 500 € avant frais sur 10 actions ». Le second a relevé un défaut d’encodage de l’aide Windows et une demande de dates imprécise. Il s’agit d’essais logiciels, aucun débutant n’a été interrogé.

Les tests ont reproduit neuf échecs de lecture et une aide illisible sous une ancienne page de codes. La division d’un total hors frais par la quantité est désormais conditionnée à une formulation explicite et un prix exact au centime. Un prix contradictoire ou un reste de division suspend le calcul. Les tests ciblés passent ensuite, 59 sur les frais, 14 sur le bilan et 11 sur le premier exemple. Le point d’entrée du skill et le guide de recherche sont séparés pour lire uniquement la procédure utile.

## Vérifier l’invocation du skill et les résumés

Le contrôle de distribution vérifie l’interface et exécute la phrase affichée par le skill depuis un autre répertoire vide, avec le réseau Python bloqué et sans paquet tiers. Il compare le résultat au calcul de référence et refuse toute écriture dans ce répertoire ou modification de l’installation extraite. Codex local a reconnu le nom et l’invocation dans le dépôt et son sous-dossier de documentation. Le dossier parent ouvert dans l’éditeur ne contenait pas de skill à ce stade.

L’exercice du stop distingue le cours, l’exécution simulée, les 18,79 € de perte supplémentaire et la durée du plan utilisée pour l’épargne. PAPER-E affiche les deux chiffres d’affaires et les périodes incompatibles. Les 33 tests ciblés des résumés, de la réception des frais et de la distribution ont réussi, dont deux extractions hors ligne.

## Prix moyen et ventes facturées séparément

Le parcours `lots` distingue les achats à plusieurs prix, le montant réellement payé par action et le seuil qui recouvre aussi la revente. Les opérations portent sur une seule ligne fictive intégralement revendue. Chaque ticket représente un ordre supposé facturé séparément. La comparaison au même brut est indisponible si le prix moyen tombe entre deux centimes ou sort du barème.

Dans le deuxième exercice, le brut de 5 € laisse −1 € après deux reventes, contre +1 € après une seule revente théorique au même brut. Le test indépendant compare les montants à une autre méthode de recherche du premier prix commun. Ses 694 cas couvrent 49 tarifs datés en EUR, dont 168 cas construits autour d’un palier où une hausse supplémentaire réintroduit une perte. Ces fréquences de test ne décrivent aucun marché. Les 55 tests ciblés du parcours, du bilan, des séries et de la distribution passent.

## Explorer la revente dans le navigateur

La section « Et si le cours bouge ? » applique quatre variations ou un prix libre à l’achat de la page. Pour un montant seul, le prix devient une valeur totale. Le calcul à zéro exclut la revente. Un prix invalide ou hors barème efface le résultat du scénario, en gardant visible le calcul de départ lorsqu’il reste valable.

Pour les 49 tarifs, le test croisé a exercé 4 644 variations. Les 4 592 sorties chiffrées concordent avec Python, 52 sont hors barème. Neuf autres prix imposés ont été vérifiés. Les 11 tests ciblés de la page et du moteur passent. Dans Edge, le net apparaît maintenant avant les explications sur écran étroit. À 320 pixels, Bolero Allemagne affiche −9,99 € au prix de 1 000,01 € pour une action fictive à 990 €. La vérification inclut les boutons, le clavier, un débit de sortie, le mode montant seul et la remise à zéro. Aucune erreur de console. L’aperçu local a été arrêté.

## Préparer la vérification du skill 0.9.0

Les deux README proposent une question complète sur plusieurs reventes et des exercices à essayer dans Codex. Le guide de validation relie les demandes au calcul attendu. La documentation d’installation distingue la découverte dans le dépôt et l’utilisation du ZIP dans un autre projet. Les trois brouillons de diffusion restent privés, en dehors du manifeste. La compréhension et la réutilisation par de vrais débutants restent à observer.

Le catalogue est identique à ceux des douze archives locales épinglées de 0.6.0 à 0.8.0. Ce constat ne prolonge aucun tarif. La page publique des niveaux Saxo Belgique confirme les deux paramètres utilisés pour Euronext Bronze. La date d’effet et les limites restent celles de la référence datée de [FEES.md](.agents/skills/trade-replay/references/FEES.md).

Le validateur officiel de structure du skill et les 135 tests ciblés passent sur la préparation 0.9.0. Les contrôles intégraux sont à exécuter sur le commit propre avec [la procédure de vérification](docs/verification.md), sans fusion ni publication de version.

## Contrôle contradictoire du sens des montants

Une relecture indépendante a reproduit la confusion entre « dix actions à 500 € » et « 500 € pour les dix actions », des plafonds assimilés à du capital hors frais et des consignes anglaises ambiguës sur les unités. Le contrôle intégral en cours a refusé la différence entre Git et les modifications locales. Son résultat ne valide pas cette correction.

Le vérificateur garde une quantité isolée de un à dix écrite en français ou en anglais, demande une précision sur les totaux ambigus et suspend tout cas de plafond ou de frais inclus. Le verbe anglais « be » ne suffit plus à identifier une entité belge. Les trois parcours structurés précisent qu’un prix de 50 € s’écrit 50.00. Les nouvelles formulations ont d’abord échoué. Les 65 tests ciblés passent après les corrections. Les neuf exercices et les calculs des deux README ont aussi été relus à partir de données fictives. Ces vérifications ne prouvent pas que toutes les formulations possibles sont comprises.

## 2026-12-22 · Distinguer une hausse du solde d’un gain

Le cas d’essai devait retrouver une perte de 70 EUR malgré une hausse du compte de 430 EUR et un apport de 500 EUR. Les commandes `apports` et `flows` l’affichent, puis isolent le chemin d’une unité investie et l’écart avec les mêmes flux laissés en espèces sans intérêts. Les coûts manquants restent inconnus. Le routage commun des commandes anonymes protège aussi les erreurs d’arguments.

Le premier essai échouait en l’absence du module. Les 61 tests ciblés de flux, séries, ordres séparés, bilan et question passent ensuite. Les huit tests de flux couvrent entre autres 125 chemins comparés à un calcul rationnel indépendant, les retraits, les frais déjà prélevés et le risque de double compte. Les deux démos ont été lancées hors ligne. Cette vérification ne mesure pas la compréhension humaine.

## 2026-12-22 · Évaluer la fragilité d’un résultat

La démo `robustesse` / `robustness` vérifie que trois clôtures positives sur quatre avant frais ne suffisent pas. Une seule reste positive après frais. Les 6 EUR bruts soumis à 16 EUR de courtage deviennent −10 EUR. En retirant une seule meilleure clôture, il reste −16 EUR. On peut déclarer des coûts complets fictifs dans cinq devises ou utiliser le catalogue EUR. Un découpage décidé à l’avance et un surcoût facultatif permettent une recherche descriptive. Les deux démos et les 20 tests d’audit et de séries passent hors ligne. Aucune fréquence n’est une prévision.

## 2026-12-22 · Vérifier le calendrier des achats fictifs

`rythme` / `cadence` compare les mêmes versements sans emprunter sur ceux du mois suivant. Il faut refuser le premier découvert et expliquer le délai d’exposition. Pour 12 mois avec 102 EUR disponibles en fin de mois et deux actions à 50 EUR par mois, un cours constant et la même revente finale, les deux calendriers coûtent 26 et 10 EUR de courtage. Le regroupement par trois mois peut retarder un achat de deux mois, ce qui empêche d’assimiler les 16 EUR d’écart à un gain futur.

Les 17 tests de calendrier et d’ordres séparés passent, dont 147 comparaisons couvrant les 49 lignes datées. Les deux démos ont reproduit les seuils de 51,09 et 50,42 EUR. Les frais non modélisés et les dates manquantes excluent une comparaison réelle avec l’épargne.

## 2026-12-22 · Faire apparaître la taxe des deux côtés dans le seul cas éligible

Le module `tob` / `belgian-tax` exige la déclaration du périmètre belge décrit dans [TOB.md](.agents/skills/trade-replay/references/TOB.md). Pour dix actions fictives à 50 EUR, l’aller-retour inchangé coûte 4 EUR de courtage et 3,50 EUR de TOB. Les seuils de 50,75 et 50,76 EUR donnent respectivement −0,03 et +0,07 EUR. Il existe même un exemple proportionnel où le centime suivant le premier seuil redevient négatif après arrondi de la taxe.

Les démos française et anglaise ont reproduit ces montants et les pertes de 27,43 et 57,33 EUR aux sorties de 48 et 45 EUR. Les 19 tests ciblés de TOB, seuils et vérification indépendante passent. Aucun autre profil ou impôt n’est déduit du pays du courtier.

## 2026-12-22 · Corriger deux ambiguïtés après relecture

Une option saisie avant une commande anonyme permettait au message d’erreur de répéter un argument. Un indice strictement positif pouvait aussi s’afficher comme une perte totale. Les nouveaux cas ont d’abord produit 33 échecs et une erreur. La protection identifie maintenant chaque commande anonyme même après une option. Le calcul conserve le niveau de l’indice et un indicateur de perte totale. L’affichage donne une borne stricte si l’arrondi aurait masqué le solde restant. La comparaison avec les espèces et le niveau de départ du rebond sont précisés.

Les 107 tests ciblés passent après correction, y compris les deux ordres d’arguments erronés sur les 16 noms français et anglais. Une contre-vérification locale séparée a contrôlé 855 trajectoires de flux et 1 497 rejets. Ce sont des contrôles logiciels sur des données fictives.

## 2026-12-22 · Expliquer les risques et fournir un exercice réutilisable

La [fiche bilingue](docs/classroom.md) fait distinguer apport et résultat, puis vérifie trois hausses sur quatre avant commission. Elle contient une fiche élève, un corrigé replié et une évaluation orale. Huit minutes est la durée pédagogique proposée, sans mesure humaine. Le skill traite séparément une promesse de revenu, une demande de paiement suspecte et une question sur un stop.

Les 25 tests ciblés passent. Le lanceur du dépôt et celui du dossier du skill produisent les mêmes quatre exercices sous contrôle hors réseau. Ce contrôle est désormais inclus dans la vérification des distributions. Le validateur de structure du skill a réussi. Le Python local utilisé est 3.12.14. Une imbrication de guillemets incompatible avec les versions antérieures a été retirée. Les liens web de l’exercice restent à contrôler après le déploiement.

## 2026-12-22 · Contrôle croisé des calculs du navigateur

Les deux moteurs JavaScript isolent les calculs des interactions web. Le premier recalcule les commissions et la TOB sur les montants de chaque côté et contrôle la trésorerie des versements mensuels. Le second distingue les variations de portefeuille et les flux, puis mesure la fragilité des clôtures fictives dans une devise déclarée. Aucune conversion automatique.

Les 15 tests web de calcul passent. Les nouveaux tests comparent notamment 911 résultats de TOB et de calendrier à Python et contrôlent les refus, puis 39 cas de flux et d’audit et 85 entrées invalides. Ces parités ne prouvent ni le rendu dans un navigateur ni un usage extérieur.

## 2026-12-22 · Quatre ateliers accessibles depuis le navigateur

[Français](docs/lab.html) et [anglais](docs/lab-en.html) proposent chacun quatre exercices autonomes, sans dépendance distante. Chaque lien de partage désigne un exercice fixe sans les montants saisis. La TOB demande une case explicite. L’utilisateur peut masquer les sorties pour isoler les frais et renseigner des plafonds de trésorerie et de perte. Une vente peut coûter plus que ce qu’elle rapporte. Pour une action à 3 EUR avec 2 EUR de commission de chaque côté, une sortie à 0,01 EUR demande encore 1,99 EUR en plus du débit initial. Le calcul signale séparément chaque dépassement.

Les 28 tests web et la reconstruction des trois pages passent. L’aperçu local a été testé dans Edge en français et en anglais, entre 320 et 1 380 pixels de largeur. Un retrait impossible supprime le résultat et une nouvelle saisie valide le rétablit. Les valeurs 50,40 et 50,76 EUR, le besoin de 6,99 EUR sur le petit exemple, le manque de 0,01 EUR sur le calendrier et la série stressée à −12 EUR ont été observés. Les essais de navigation n’ont pas produit d’erreur de console. L’aperçu temporaire est fermé. Le déploiement public exige encore ses propres contrôles.

## 2026-12-22 · Donner plusieurs portes d’entrée au même calcul

Les README français et anglais relient chaque question à son atelier et à la commande hors ligne. Les guides expliquent les écarts entre résultat monétaire, indice et coûts, le besoin d’espèces en cas de revente à très bas prix et les limites de chaque barème. La [fiche de public](docs/public.md) distingue les personnes qui découvrent le courtage, les versements réguliers, la recherche, la formation et la réutilisation technique.

Les 40 tests ciblés sur les exemples, les réponses, les pages et la réutilisation passent. Les quatre commandes en français et en anglais produisent les mêmes données structurées. Ces tests vérifient les chiffres et les liens attendus dans les README. Ils ne mesurent ni la popularité du projet ni le temps de compréhension d’une personne.

## 2026-12-22 · Préparation du code 0.10.0

La version de travail contient 94 fichiers dans le skill, 187 dans le laboratoire et 192 dans la révision Git. Les trois pages autonomes ont été reconstruites. La comparaison hors ligne des 13 catalogues de 0.6.0 à 0.9.0 montre les mêmes 394 barèmes et 37 fiches sources. La page publique de Saxo confirme encore le minimum et le taux Bronze de l’exemple. Une nouvelle ouverture du PDF Saxo daté a échoué. Les tarifs peuvent changer et la fiscalité personnelle reste inconnue.

Le validateur du skill, les 27 tests ciblés de pages, de vérification et de fiche pédagogique ainsi que les quatre exercices sur les deux lanceurs ont réussi. L’empreinte du laboratoire 0.9.0 est ajoutée aux versions historiques pour la répétition de migration. La vérification complète du commit et des archives reste distincte. Cette préparation locale ne publie aucune version.

## 2026-12-22 · Retrouver le même exercice et conserver une copie

Avant cette correction, le lien « Voir le résultat » remplaçait le nom de l’exercice dans l’adresse. En la rouvrant, on retrouvait les versements même si on travaillait sur les frais. Le fichier du calcul rapide portait aussi un autre nom que celui attendu au retour des ateliers. Les raccourcis déplacent désormais le focus et gardent le nom de l’exercice. La saisie reste exclue du lien. Les fichiers proposés sont `index.html`, `lab.html` et `lab-en.html`. Chacun intègre la licence MIT et précise les voisins facultatifs hors ligne.

Deux nouveaux tests ont reproduit les défauts sur les pages générées. Après correction, les 12 tests de `test_lab_page.py` et `test_fee_page.py` passent. Les raccourcis sont vérifiés en JavaScript avec des cibles simulées. Les contrôles portent aussi sur les trois noms de fichier, les liens relatifs, la licence et les empreintes des scripts.

## 2026-12-22 · Une baisse simultanée de plusieurs lignes

Le panier des nouveaux engagements et le suivi des apports ne mesuraient pas la baisse hypothétique de positions déjà détenues. `choc` et `shock` comparent les deux reventes possibles d’un portefeuille fictif. Chaque ligne paie sa propre commission, recalculée au cours de chaque scénario. Les espèces sont comptées une fois. À zéro on suppose une perte totale sans vente. Pour un petit montant positif, le contrôle chiffre séparément les débits avant encaissements et le déficit final.

Dans [l’exercice des deux lignes](.agents/skills/trade-replay/references/SHOCK.md), 3 995,60 € nets aujourd’hui deviennent 3 296 € dans le scénario de baisse. La perte de 699,60 € depuis le net et l’écart de 704 € depuis le brut ne se comparent pas à la même limite. Le skill demande la base retenue. Les informations fiscales restent inconnues, le courtage est le seul coût de cette simulation instantanée en euros.

Les 12 tests sur les chocs et les 11 tests de flux et d’arguments passent. La vérification des cinq commandes avec les connexions Python désactivées reproduit la démo et ses deux écarts. La validation des archives après intégration du site reste à faire.

## 2026-12-22 · Cinquième atelier, exposer les deux bases de perte

Dans les pages française et anglaise, l’onglet Portefeuille permet de saisir jusqu’à douze lignes fictives sans nom de titre. Une saisie incompatible suspend le calcul et retire le chiffre précédent. Les valeurs sont conservées dans la page le temps de l’exercice. Le lien partagé rétablit les chiffres fictifs. Les débits avant encaissements sont isolés et ne sont jamais soustraits une seconde fois.

Les 38 tests ciblés de pages, de frais et de chocs passent, dont la comparaison de 270 portefeuilles sur 49 barèmes. Les 89 entrées invalides du navigateur sont refusées sans réaffichage du marqueur de test. La source publique Saxo et la page 2 de la fiche Bolero S101 ont été relues pour les exemples concernés. L’affichage du barème Bolero dans le texte Python donne une seule fois les frais de la tranche.

L’aperçu local a été contrôlé en français et en anglais à 320, 390 et 1 365 pixels. Les deux bases, l’ajout et le retrait d’une ligne, les prix nuls, la vente d’un titre à 0,01 € avec 1,99 € de débit et le rechargement après « Voir le résultat » ont été vérifiés. Les résultats restent hypothétiques, hors fiscalité, spread et glissement.

## 2026-12-22 · Donner l’exercice sans montrer les réponses

Les deux pages d’atelier disposent d’un lien fixe `#worksheet`. Les trois exercices de la fiche de dix minutes portent sur les versements, les commissions et les bases de perte du portefeuille. Ils se lisent sans compte et restent dans le fichier HTML. L’impression de la fiche isole les seules questions fictives, même après modification des champs du calculateur. Le [corrigé](docs/classroom.md) reste distinct et replié.

Les 17 tests de pages et de contenu pédagogique passent. Chaque langue a donné une page imprimée au format Letter dans le navigateur disponible. Le contenu a été extrait puis le rendu visuel vérifié. Chaque page contient la mention de licence, les dates, les hypothèses et le lien de la fiche. Les deux PDF locaux n’entrent pas dans le dépôt. La durée de dix minutes reste une proposition pédagogique.

## 2026-12-22 · De l’atelier au skill

Chaque atelier montre une question dans la langue de la page, une commande hors ligne et le résultat de référence. Le texte provient des cinq exemples fixes. Il ne contient pas les champs saisis et aucun bouton ne les envoie à un service. L’installation en français précise le dossier exact à ouvrir, la version attendue et la différence entre le lanceur local et la découverte du skill par Codex.

Les 18 tests ciblés passent. Après remplacement d’un solde fictif de 500 € par 337,82 €, la question Codex et le lien ont conservé l’exemple initial. L’impression de la fiche élève a produit le même texte que la fiche sans modification, sans le montant de contrôle. Les exemples des deux README ont donné les mêmes résultats structurés dans les deux langues. Le test ne mesure pas la compréhension d’une personne.

## 2026-12-22 · Code de travail 0.11.0

Le validateur du skill reconnaît la version de travail avec ses 96 fichiers. Le laboratoire en contient 191 et la révision Git 196. Les 44 tests ciblés de pages, d’exercices, de vérification et de chocs passent, ainsi que les cinq exemples du lanceur hors ligne. Les 457 liens relatifs relevés dans 38 documents pointent vers des chemins présents. Les contrôles ne prouvent pas que les pages externes restent accessibles.

La comparaison aux 14 catalogues locaux de 0.6.0 à 0.10.0 retrouve les 394 mêmes barèmes numériques et les 37 mêmes fiches sources. Cette identité ne rend pas les tarifs actuels. L’empreinte du laboratoire 0.10.0 permet de tester une seizième migration distincte. La vérification complète du commit et la validation sur GitHub sont séparées. Aucun tag ni publication de version ne résulte de cette préparation.

## 2026-12-22 · Vérification de la dernière révision 0.11.0

La branche `verificateur-frais` au commit GitHub `dd862d6` reproduit le même arbre que le commit local `1f2bb7d`. Les 689 tests Python et 42 tests Node sont passés, avec les deux archives reconstruites à l’identique et 16 migrations locales sur journaux fictifs. Les contrôles [de la branche](https://github.com/Patate09/trade-replay-lab/actions/runs/51132661301), [du brouillon](https://github.com/Patate09/trade-replay-lab/actions/runs/51132670615) et [du site](https://github.com/Patate09/trade-replay-lab/actions/runs/51132655710) ont réussi.

## 2026-12-22 · Lecture et correction sur téléphone

Objectif vérifiable, voir le net et l’hypothèse qui peut changer sa conclusion avant les détails. Les pages mettent le premier point mort, la perte à prix inchangé et le saut de frais au même endroit. Une sortie facultative incohérente suspend la partie concernée. Une incompatibilité de barème ou de taxe suspend tout le chiffrage. Les commandes sont utilisables au clavier, les mouvements facultatifs respectent la préférence de réduction des animations et les montants changent sans animation.

Une annulation en mémoire restitue une ligne retirée ou les entrées avant réinitialisation ou changement de devise. Deux réinitialisations successives ou deux changements de devise avant saisie gardent la première copie. Une nouvelle saisie, un changement d’exercice ou la fermeture de la page l’effacent. Aucune valeur saisie ne va dans le lien.

Les fiches distinguent le prix théorique du gap, le pas inférieur et la conversion qui fixe la perte de référence. Les tests incluent un gap à 93,10 € donnant −590 € mais une perte de 600 € au pas de 93 €, et un taux de sortie qui transforme un gain apparent en perte pour le budget. Les rapports expliquent un éventuel écart entre les colonnes arrondies et le net. Le bilan conserve les devises séparées.

## 2026-12-22 · Recalculer après la perte au palier

L’[exercice du centime](docs/validation.md#skill-0111) et les deux commandes donnent −0,01 €, 0 € puis −9,99 € pour une action fictive à 990 €. Le barème S101 de janvier 2026, page 2, a été relu le 22 décembre pour l’Allemagne. Le tarif exact d’une autre date reste à confirmer. Le premier prix qui recouvre de nouveau les frais donne 0 € à 1 010 €, après −0,01 € au centime précédent.

La clé `recovery` accompagne `later_loss`. Le moteur recherche le premier pas ultérieur où le net redevient positif ou nul dans le barème documenté. Pour deux ventes facturées séparément, les tests reproduisent +0,91 € à 5,02 € puis −5,10 € à 5,03 €. Un autre cas atteint le dernier prix chiffrable, puis laisse `recovery` vide. Chaque sortie demandée reste un calcul distinct.

Les 124 tests ciblés des pages, des contrôles de version et de risque sont passés. Le navigateur a contrôlé 16 vues sur 16 largeurs de 320 à 1 440 pixels. Aucun débordement horizontal de page observé. Les trois rapports fictifs ont aussi été contrôlés sur 11 largeurs. Ces essais logiciels ne mesurent ni la compréhension par des tiers ni une adoption.

Le code de travail 0.11.1 prépare 96 fichiers de skill, 197 de laboratoire et 202 dans Git. Le catalogue reste identique aux 15 versions locales de 0.6.0 à 0.11.0. Une dix-septième empreinte de migration est ajoutée. Les vérifications de la révision finale et des actions distantes restent distinctes. Aucun tag ni publication de version.

## 2026-12-22 · Relire la fiche hors écran

La première suite complète a signalé un libellé de formule absent. Après correction, les 52 tests ciblés sur les hypothèses, les rapports et les paliers passent. L’avertissement est vérifié avant le tableau et avant la formule. Les 17 migrations de la première révision ont conservé les nets sans perte ni doublon.

Le comparatif imprimable remplace les boutons par cinq prix recalculés, y compris le centime avant le nouveau seuil. Les PDF de contrôle des deux fiches, dans les deux langues et aux formats A4 et Letter, tiennent chacun sur une page. Les 124 tests ciblés des pages, des versions et du risque passent de nouveau. La suite intégrale et les migrations doivent être relancées sur ce dernier commit.

## 22 décembre 2026 · Retour à l’équilibre après une baisse

La branche 0.11.1 a passé 713 tests Python et 42 contrôles Node lors de la vérification hors ligne. Les 17 migrations ont conservé les résultats. Les contrôles GitHub sur la branche et le brouillon, puis la publication Pages, ont abouti. Ces vérifications prouvent la reproductibilité de l’exemple du centime. La compréhension par un tiers reste à vérifier.

La question de travail est « Une hausse de 25 % après une baisse de 20 % efface-t-elle ma perte ? ». Sur l’exemple fictif, 40 € → 50 € laisse −4 € après courtage. Le premier prix sans perte à partir de 40 € est 50,40 €, soit +26 % ou +104 € bruts pour dix actions. Compte et cours EUR à 1. Barème et limites dans [le contrôle détaillé](docs/validation.md#skill-0112).

Le calcul, la page et la contre-vérification ont été préparés dans trois copies locales séparées. La première comparaison sur 2 435 cas a révélé un écart. Au-delà du dernier seuil de récupération documenté pour une entrée Bolero Bruxelles à 249 360,01 €, le navigateur doit suspendre le calcul comme le skill. Après correction les deux moteurs ont concordé sur les 2 435 cas couvrant 49 barèmes. Le test permanent inclut ce rejet. Les 181 contrôles ciblés ont ensuite réussi.

La relecture a distingué la baisse du cours d’une baisse des commissions. Elle a aussi révélé qu’un cours à 0,02 € peut passer à 0,01 € au pas supposé, soit −50 % effectifs pour −20 % demandés. Le verdict signale désormais cet arrondi. Le scénario mobile a été vérifié aux prix 40, 50, 50,39, 50,40 et 0 €. La prochaine preuve attendue est la reproduction par une personne extérieure. Aucun chiffre personnel n’est nécessaire.

## 22 décembre 2026 · Refaire le calcul en deux langues

La vérification de la révision 0.11.2 a réussi sur [la branche](https://github.com/Patate09/trade-replay-lab/actions/runs/51150555776) et [la demande en brouillon](https://github.com/Patate09/trade-replay-lab/actions/runs/51150570634). 729 tests Python, 42 contrôles Node et 18 migrations réussies en local. Les empreintes des archives correspondent à celles de GitHub. Les 272 vérifications de mise en page locales concordaient avec la [page publiée](https://github.com/Patate09/trade-replay-lab/actions/runs/51150553073).

En essayant de passer du calcul de baisse à l’anglais, la relecture a trouvé un renvoi vers un autre cas fiscal. Depuis le calcul de variation, le lien ouvre maintenant le même exercice fictif en anglais. Le passage entre les deux langues conserve le choix des deux ou dix actions. Les entrées personnalisées restent dans le calculateur. Un retour à 50 € laisserait −4 € dans les deux exercices fictifs. Le changement de seuil de +26 % à +30 % s’explique par les 4 € de minimum rapportés à 400 € puis à 80 €.

Les tests refusent de convertir « 50 € par achat » en prix unitaire ou une baisse de la place boursière en variation du titre. Le skill reprend les hypothèses confirmées lors d’une relance. La première intégration a passé 194 contrôles ciblés. Les huit fiches du nouvel exercice tenaient sur une page, deux formats et deux langues pour chacune des quantités. [Reproduction et sources](docs/validation.md#skill-0113).

La progression de la notoriété reste à établir par des preuves extérieures. La priorité est de vérifier qu’une autre personne peut reprendre le même exercice et expliquer un changement de résultat. L’ensemble des contrôles internes ne suffit pas à démontrer cette utilisation.

## 22 décembre 2026 · Réutiliser le raisonnement avec de nouveaux chiffres

La révision précédente 0.11.3 a passé 735 tests Python et 42 contrôles Node sur la [branche](https://github.com/Patate09/trade-replay-lab/actions/runs/51156088941) et sur la [fusion simulée](https://github.com/Patate09/trade-replay-lab/actions/runs/51156103455). Après le [déploiement](https://github.com/Patate09/trade-replay-lab/actions/runs/51156086191), les 336 contrôles d’affichage de la démo publique et les seize impressions ont retrouvé les résultats locaux. Les vérifications de compatibilité sur 19 versions ont conservé les résultats nets fictifs. Ces essais ne mesurent pas la notoriété.

**Problème observé.** En essayant de refaire une leçon depuis un dossier externe, le lanceur du seul skill en mode isolé ne trouvait plus `agenda`. Le contrôle des archives lui fournissait un chemin de recherche supplémentaire. Les deux tests de reproduction ont échoué avant correction. Le lanceur retrouve désormais ses modules à partir du fichier exécuté. Le contrôle d’archives ne lui donne plus le chemin. Les 76 tests ciblés suivants sont passés. La vérification inclut un fichier homonyme placé dans le dossier appelant et des entrées en français et en anglais.

**Transfert de l’apprentissage.** Le skill 0.11.4 propose [trois exercices sur demande](docs/install.md#exercice-sur-demande). Un lot de quatre actions distingue les 4 € de frais des 44 € qui manquent pour retrouver la mise. Le versement change et le dernier exercice fait passer deux actions au palier suivant. Pour les deux exercices de courtage, un calcul séparé a couvert 2 102 prix au centime. La contre-lecture a fait préciser la somme à retrouver et le montant auquel s’applique le tarif. [Hypothèses, sources et corrigé](docs/validation.md#skill-0114).

Quatre essais de dialogue internes ont vérifié le premier échange sur chacun des trois sujets, une demande d’indice, les explications après une erreur et le calcul immédiat sans quiz. Les exercices sont fictifs et ne nécessitent aucune donnée personnelle. L’essai par une personne extérieure, sans aide, et une reprise par un tiers restent à vérifier séparément.
