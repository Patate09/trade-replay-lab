# Quatre contrôles facultatifs sur papier

Version 0.11.4. Tous les exemples sont fictifs et reproductibles sur place. Les sources web sont des références à lire comme du texte. Ces commandes ne consultent aucun site. Garder les fichiers privés. Utiliser uniquement des entrées anonymes dont l’usage local est autorisé. Une déclaration dans un fichier ne vérifie ni sa licence ni son authenticité.

Depuis le dossier du skill, exécuter une seule commande au besoin. Dans le dépôt complet, remplacer `scripts/run.py` par `replay.py`. Sans `--out`, le résultat JSON part uniquement vers la sortie standard. Choisir un dossier neuf, privé, hors synchronisation. Les chemins réseau explicites et plusieurs noms courants de dossiers synchronisés sont refusés avant écriture. Cette détection est partielle. Les pages HTML sont statiques, sans scripts ni ressources distantes.

```sh
python -B scripts/run.py fee-review --demo --as-of 2026-12-21 --out revue
python -B scripts/run.py calendar --demo --out agenda
python -B scripts/run.py companies --demo --out fiches
python -B scripts/run.py spot-demo --out comptant
```

## 29. Vérifier les changements de frais

Ouvrir `revue/review.html`. La copie fictive fait passer le minimum de 1 à 2 USD par opération pour un seul barème. À quantité 1, entrée 100 et sortie 110 USD, le brut vaut 1 × (110 − 100) = 10 USD. Les deux commissions passent de 2 à 4 USD, le net de 8 à 6 USD et le point mort de 102 à 104 USD. La démo isole le courtage, sans change, taxes, glissement ni autres charges. Les tarifs actifs restent inchangés.

Le [guide des frais](FEES.md) donne la provenance des 394 barèmes. Pour une revue réelle du fichier, ne lire que les copies déjà disponibles et autorisées. `--as-of` indique la date de la revue. Elle doit être au moins égale à la date du catalogue et à celle de la proposition.

```sh
python -B scripts/run.py fee-review --as-of 2026-12-21
python -B scripts/run.py fee-review --as-of 2026-12-22 --candidate proposition.json --policy frequences.json --cases cas.json --previous revue/review.json --out relecture
```

- `--candidate` accepte une copie complète du [catalogue](../assets/fee-book.json) au format `trade-fees/2`. La comparaison porte sur les identifiants, les champs et les sources. Un changement de source entraîne le recalcul des tarifs liés. Les dates de la proposition ne repoussent jamais celles du fichier actif. `--demo` et `--candidate` sont exclusifs.
- `--policy` accepte par exemple `{"SAXO-BE": 10, "BINANCE": 15}`. Chaque valeur est un nombre entier de 1 à 365 jours. Les hypothèses internes par défaut sont de 30 jours pour les sources avec comptant et 90 jours pour les autres. L’échéance est la première des dates connues parmi consultation + fréquence, prochaine relecture déclarée et fin d’effet. Le jour même, la source est à relire. Une échéance non atteinte ne garantit aucune validité.
- Les champs `policy_due` et `next_review` conservent la date interne et celle du catalogue. `due` et `due_sources` indiquent la première date et toutes ses causes, y compris une fin d’effet connue. Pour le comptant, `spot --date` calcule le même état à la date du scénario avec la politique par défaut. Le réglage `--policy` reste local à la revue. Une consultation tardive, une période inconnue ou une échéance déjà dépassée le jour du calcul restent signalées.
- `--cases` accepte jusqu’à 1 000 hypothèses anonymes de calcul. N’ajouter aucun identifiant de personne ou de compte. Pour les actions, indiquer une quantité entière et les cours dans la devise du barème. Pour le comptant, on peut aussi fournir `buy`, `sell`, `base_asset`, `buy_fee_asset`, `sell_fee_asset`, `quantity_step`, `min_quantity` et `min_notional`. Employer des chaînes pour les décimales précises. Exemple de fichier de contrôle ci-dessous.

```json
[
  {"tariff":"SAXO-BE-NASDAQ-BRONZE","quantity":2,"entry":50,"exit":51.5,"tick":0.01,"quote":"USD"}
]
```

Avec la variation fictive du minimum, 2 × (51,50 − 50) = 3 USD de brut. Le net passe de +1 à −1 USD. `sign_changed` signale aussi les passages par zéro. Seuls les cas affectés sont rejoués. Sans cas ciblé, une hypothèse simple est générée par tarif touché. Les cas ajoutés, retirés, sans devise commune ou devenus impossibles restent sans écart chiffré. Une variation du change, d’une condition d’accès ou d’un coût exclu exige une relecture même si ce contrôle isolé donne zéro d’écart.

`review.json` contient les échéances, les différences, les calculs, les éléments à relire et deux empreintes du contenu. `--previous` reprend la chronologie d’une revue locale jusqu’à 500 références. Une empreinte détecte une modification accidentelle et ne prouve pas l’identité de l’auteur. Conserver les originaux séparément. La revue exige une lecture humaine. Aucune activation, synchronisation, publication ou tâche planifiée.

### Comparer deux marges de change dans la devise du compte

Pour un contrôle d’action avec conversion, ajouter un objet `profile` au cas fictif dans `--cases`. Exemple au comptant, EUR pour le compte, USD pour la cotation.

```json
[
  {
    "tariff": "SAXO-BE-NASDAQ-BRONZE", "quantity": 5, "entry": 101.5, "exit": 103.45,
    "quote": "USD", "tick": 0.01,
    "profile": {
      "base": "EUR", "as_of": "2025-03-03", "per_base": 1.1,
      "tax_bps": 35, "tax_cap_base": 1600, "slippage_bps": 3
    }
  }
]
```

Enregistrer cet exemple sous `cas-eur.json` et préparer `change-fictif.json` à partir d’une copie locale du catalogue en modifiant seulement `sources.SAXO-BE.fx_bps` de 25 à 50. Garder les fichiers dans un dossier privé non synchronisé.

```sh
python -B scripts/run.py fee-review --as-of 2026-12-21 --candidate change-fictif.json --cases cas-eur.json --out comparaison-eur
```

Le profil fixe la devise, le cours en unités de cotation par unité du compte, la taxe par sens, son plafond dans la devise du compte (0 si non plafonnée) et le glissement d’entrée. L’objectif suppose une sortie limite. Les paramètres facultatifs sont `as_of` au plus tard à la date de revue, `exit_per_base` (par défaut le taux d’entrée), `spread_bps` (demi-écart appliqué à l’entrée), `buy_levy_bps` et `sell_levy_bps` (zéro par défaut). Le taux de taxe est une hypothèse fictive. Fiscalité personnelle exclue, pays inconnu.

La marge de conversion vient de `sources[...].fx_bps` dans chacune des deux grilles. Ainsi, remplacer uniquement 25 par 50 pb sur une **copie fictive** de la famille SAXO-BE ajoute (5 × 101,50 × 1,0003 + 5 × 103,45) × 0,0025 / 1,10 ≈ 2,329323 EUR. Avec 8 pb de courtage et 1 USD de minimum par sens, le net passe de +1,316670 à −1,012654 EUR et le premier cours d’équilibre de 103,16 à 103,68 USD. Vérifier `previous_tick_net`, `break_even_net` et le net à l’objectif si la grille comporte des paliers. La date d’effet du 1er octobre 2025 est postérieure au cas du 3 mars 2025. Ce calcul illustre une sensibilité, sans établir le tarif pratiqué ce jour-là.

- `scope=commission_only` conserve le calcul de courtage en devise de cotation. `fx.status=not_evaluated` et `fx.delta_cost=null` distinguent un change non évalué d’un effet nul.
- `scope=account` recalcule les deux sens dans la devise du compte. `evaluated` indique une hypothèse chiffrée, `not_applicable` une devise identique. Un change inconnu entre devises distinctes donne `unavailable`. Le montant et l’écart non calculables restent à `null`.
- Chaque cas précise les postes non testés, les exclusions et les réserves de date des sources. `entry_charges` et `exit_charges` ventilent les frais. Net = crédit de sortie − débit d’entrée. Ne pas déduire une seconde fois les frais déjà compris dans les flux.

## 30. Séparer annonce, horaire prévu et publication

`calendar` utilise le fuseau, le symbole et les heures du [plan](FORMATS.md). Il complète le calendrier des séances et le flux d’actualités, qui restent distincts. Avec `--plan` seul, l’information est inconnue. Utiliser `--file` pour le calendrier local.

```sh
python -B scripts/run.py calendar --plan assets/example.json --file annonces.json --out calendrier-local
python -B scripts/run.py demo --event-calendar annonces.json --out lecture
```

`--event-calendar` est également disponible avec `test`, `quick`, `reference` et `events`. Un objet `trade-calendar/1` contient jusqu’à 5 000 révisions. Une heure inclut la date, la minute et le décalage explicite correspondant au fuseau IANA. Une heure de marché ambiguë ou inexistante est refusée. Utiliser la base de fuseaux locale. En son absence, laisser cette extension de côté ou demander une autorisation distincte pour ajouter les données nécessaires.

```json
{
  "schema":"trade-calendar/1","synthetic":true,
  "events":[
    {"id":"RESULTS","symbol":"FICT","revision":1,"kind":"earnings","status":"scheduled",
     "source":"SYNTHETIC","timezone":"Europe/Brussels","announced_at":"2025-03-03T13:00+01:00",
     "scheduled_for":"2025-03-03T16:30+01:00","published_at":null,"collected_at":"2025-03-03T13:05+01:00"},
    {"id":"RESULTS","symbol":"FICT","revision":2,"kind":"earnings","status":"scheduled",
     "source":"SYNTHETIC","timezone":"Europe/Brussels","announced_at":"2025-03-03T15:40+01:00",
     "scheduled_for":"2025-03-03T17:00+01:00","published_at":null,"collected_at":"2025-03-03T15:45+01:00"}
  ]
}
```

- Types possibles · `earnings`, `meeting`, `dividend`, `halt`, `macro`, `disclosure`. Chaque révision concerne un seul symbole. La source est une adresse publique HTTPS sans identifiants, paramètres ni fragment, ou `SYNTHETIC` pour un exemple fictif.
- Les révisions connues commencent à 1 et se suivent sans trou. Conserver le même identifiant et la même nature. Une nouvelle ligne atteste chaque changement. `scheduled` demande une heure prévue. `cancelled` conserve l’historique. Seul `published` porte une heure de publication effective.
- Le calcul compare les instants en UTC. Une publication ou collecte postérieure à la coupe n’apparaît ni dans le contenu ni dans les totaux. Une échéance dépassée sans publication vérifiée est `unconfirmed`. Une source absente ou sans ligne admissible donne `unknown`. La couverture visible reste `partial`.
- Dans la démo, à 10 h 15 à New York le 3 mars 2025, la publication décalée de 16 h 30 à 17 h à Bruxelles est seulement prévue. L’heure de publication réelle fictive de 17 h 02 reste invisible tant que la collecte de 17 h 03 n’a pas eu lieu.
- Le rapport `trade-replay/12` fige les révisions visibles dans `evidence.calendar`. Une suspension publiée le jour même et collectée au plus tard à la coupe bloque le cas. Le [flux CSV](EVIDENCE.md) applique la même limite temporelle. Une collecte absente en CSV laisse la publication sans confirmation. Un événement attendu pendant l’horizon, déjà publié le jour même ou non confirmé entraîne une relecture. Le mode fictif reste signalé. L’absence de flux d’actualités demeure indépendante. Le résumé expurgé ne contient aucune révision.

## 31. Lire une à dix fiches d’entreprise

Ouvrir `fiches/companies.html` puis une fiche individuelle. La démo distingue 10 sociétés fictives, 11 titres et 12 cotations après élimination d’un doublon. Parmi les 40 indicateurs possibles, 31 sont calculables et 9 indisponibles. L’existence déclarée de 9 séries ne démontre ni leur couverture intrajournalière ni la liquidité. Aucune série n’a été vérifiée sur un marché réel.

```sh
python -B scripts/run.py companies --file societes.json --as-of 2025-03-03T15:15Z --out lecture-fiches
```

Le fichier `trade-companies/1` doit déclarer `use` égal à `local_paper`. Utiliser cette mention uniquement si l’usage local est permis. La coupe est exprimée en UTC. Une référence doit identifier la publication et sa collecte, avec une date, une minute et un fuseau pour les deux. Une identité encore inconnue est omise. Des comptes non disponibles à cette date ne participent à aucun ratio. Les champs absents peuvent être explicitement indiqués par `null` comme dans cet exemple.

```json
{
  "schema":"trade-companies/1","synthetic":true,"use":"local_paper",
  "sources":{
    "ID-A":{"url":"SYNTHETIC","timezone":"UTC","published_at":"2024-01-03T08:00Z","collected_at":"2024-01-03T09:00Z"},
    "A-2024":{"url":"SYNTHETIC","timezone":"UTC","published_at":"2025-02-14T08:00Z","collected_at":"2025-02-14T09:00Z"},
    "A-2023":{"url":"SYNTHETIC","timezone":"UTC","published_at":"2024-02-14T08:00Z","collected_at":"2024-02-14T09:00Z"}
  },
  "cards":[{
    "issuer":{"id":"PAPER-A","name":"Société fictive A","source":"ID-A"},
    "listings":[{"security_id":"UNIT-A","symbol":"LABA","venue":"XTST","currency":"EUR","source":"ID-A","series":null}],
    "current":{"source":"A-2024","frequency":"annual","start":"2024-01-01","end":"2024-12-31","currency":"EUR","scale":1000,"revenue":12000,"operating_profit":1800},
    "prior":{"source":"A-2023","frequency":"annual","start":"2023-01-01","end":"2023-12-31","currency":"EUR","scale":1000000,"revenue":10,"operating_profit":1}
  }]
}
```

- Pour des sources déclarées non fictives, fixer `synthetic` à `false` et renseigner des références HTTPS publiques sans paramètres ni identifiants. Le logiciel n’en vérifie pas le contenu. Aucun nom de particulier, numéro de compte, identifiant de connexion ou donnée personnelle.
- Utiliser des identifiants stables en majuscules pour la société, le titre, la place et la référence. Un symbole peut être réutilisé sur une autre place. Un même titre ne peut pas être rattaché à deux sociétés. Une cotation identique est comptée une fois. Les versions incompatibles sont refusées. Maximum de 20 lignes de cotation par fiche.
- Une série peut être décrite par `{"source":"PRIX-A","through":"2025-02-27","observations":240,"currency":"EUR","adjustment":"split_adjusted"}`. Ajouter la référence datée correspondante. Les ajustements reconnus sont `raw`, `split_adjusted` et `total_return`. La date de fin ne doit pas dépasser la publication de la source. Une devise incertaine (`null`) ou différente rend la série indisponible.
- Indiquer la devise des comptes indépendamment de celle des cours. Les unités prises en charge sont EUR, USD, GBP, CHF, JPY, CAD, SEK, NOK, DKK, AUD, NZD, HKD, CNY, SGD, INR, BRL et PLN. Multiplicateurs acceptés · 1, 1 000, 1 000 000 ou 1 000 000 000. Privilégier les chaînes décimales pour les montants précis.
- Chiffre d’affaires et résultat d’exploitation = montant déclaré × multiplicateur. Marge = 100 × résultat d’exploitation / chiffre d’affaires positif. Variation annuelle = 100 × (chiffre d’affaires actuel / chiffre d’affaires antérieur positif − 1). Les deux chiffres d’affaires sont normalisés dans la même devise. Aucun change implicite. Dans cet exemple, 1 800 000 / 12 000 000 × 100 = 15 % et (12 000 000 / 10 000 000 − 1) × 100 = 20 %. Ces ratios décrivent les comptes passés.
- Les contrôles internes portent sur les durées calendaires inclusives de 330 à 390 jours pour `annual` et de 77 à 105 jours pour `quarter`. Comparer la même fréquence, avec un écart annuel de 347 à 383 jours entre débuts et entre fins, et au plus dix jours de différence de durée. Au-delà de 450 ou 135 jours depuis la clôture, la fiche signale l’ancienneté. Les seuils sont des hypothèses de contrôle, sans valeur réglementaire.
- Le lecteur `facts` utilise le même contrôle. L’écart entre les débuts de deux trimestres fictifs peut n’être que de 337 jours alors que les fins sont distantes de 347 jours. Dans ce cas, conserver les recettes de 100 et 125 USD avec leurs périodes et expliquer le refus de calculer la croissance. Pour deux trimestres comparables, 100 × (125 / 100 − 1) = 25 %.

Les données sont dans `companies.json`. Chaque indicateur porte sa formule, son unité, les périodes, les références et la date de coupe, ou un motif d’indisponibilité. Avant tout passage à 100 sociétés, faire relire les identités, conditions d’usage, unités, doublons, échéances et anomalies. Attendre une décision explicite. L’intérêt éventuel de 1 000 fiches reste à établir.

## 32. Calculer le comptant fractionné

Ce calcul séparé reste en `REVIEW`. Il ne produit aucun ordre, ne passe jamais dans le journal des actions et ne modélise aucun emprunt, dérivé ou effet de levier. Les frais réels, la disponibilité géographique et l’exécution restent à vérifier.

```sh
python -B scripts/run.py spot --tariff CUSTOM --base-asset UNIT --quote EUR --entry 100 --exit 110 --quantity 1 --tick .01 --maker-bps 0 --taker-bps 100 --buy taker --sell taker --buy-fee-asset base --sell-fee-asset quote --quantity-step .1 --min-quantity .1 --min-notional 1 --date 2025-03-03
```

`base` désigne l’actif et `quote` la devise de cotation. Indiquer un rôle par opération. Un apport de liquidité (`maker`) et une prise de liquidité (`taker`) peuvent avoir des frais différents. Un ordre à cours limité peut prendre de la liquidité. Par défaut, les deux rôles sont `taker`, les frais en `quote`, les minimums, le glissement et les autres frais à zéro. Un minimum nul ou un pas absent correspond à une contrainte non modélisée. Les frais en actif exigent un pas de quantité. Aucun arrondi propre à une plateforme n’est supposé sur les commissions.

Pour les formules, q désigne la quantité d’entrée, e et t les prix d’entrée et de sortie, p le pas de quantité et g le pas de prix. Diviser les points de base par 10 000 pour obtenir les taux d’entrée m, de sortie n et de glissement s. Choisir mₐ = m si les frais d’entrée portent sur l’actif, zéro sinon, et mᵈ = m − mₐ pour la devise. Même séparation pour n.

1. Quantité disponible A = q × (1 − mₐ). Quantité de sortie Q = p × plancher(min(q, A) / ((1 + max(0, nₐ)) × p)). Sans pas et avec les deux commissions en devise, Q = q. Une remise éventuelle en actif ne finance pas la sortie.
2. Solde R = A − Q × (1 + nₐ). Un débit de frais de sortie en actif est réservé **en plus** de Q. Débit D = q × e × (1 + s) × (1 + mᵈ). Encaissement C = Q × t × (1 − s) × (1 − nᵈ). Le minimum de quantité s’applique à q et Q. Le minimum de montant M s’applique aux deux valeurs exécutées après glissement, avant commission.
3. Brut = q × (t − e). Net en liquidités = C − D − autres frais en devise. Les frais en actif sont valorisés au prix t pour expliquer l’écart. Glissement = (q × e + Q × t) × s. Coûts hors solde = glissement + commissions valorisées + autres frais. Valeur indicative du solde = R × t. Elle reste hors trésorerie. `friction` = brut − net en liquidités, solde inclus. `net_with_marked_residual` = net en liquidités + R × t, avant frais d’une éventuelle revente.
4. Point mort en liquidités = g × plafond(max((D + autres frais) / (1 − nᵈ), M) / (Q × (1 − s) × g)). Un prix hors grille, une sortie nulle, un minimum non atteint ou une précision non représentable entraînent un refus.

Dans `spot-demo`, **100 EUR** engagés pendant **15 minutes** le 3 mars 2025 donnent les hypothèses suivantes. Frais de 1 % en actif à l’entrée, 1 % en devise à la sortie, glissement et autres frais nuls, fiscalité non modélisée, pays inconnu, aucun change.

| Hypothèse | Brut | Coûts hors solde | Solde indicatif | Net en liquidités | Point mort |
|---|---:|---:|---:|---:|---:|
| Cible 110 | +10,00 | 2,09 | 9,90 | −1,99 | 112,24 |
| Stop 90 | −10,00 | 1,71 | 8,10 | −19,81 | 112,24 |
| Gap 90 × 0,95 | −14,50 | 1,6245 | 7,695 | −23,8195 | 112,24 |

Avec 0,99 unité disponible et un pas de 0,1, Q = 0,9 et R = 0,09. Les deux sorties cible et stop donnent un net en liquidités négatif. Aucun taux de réussite binaire n’équilibre ces flux. Le gap illustré ne borne pas la perte. L’[épargne fictive](../assets/example.json) du 3 mars 2025, en EUR sans frais ni impôt supposés, donne 100 × 0,02 × 15 / 525 600 ≈ 0,00005708 EUR sur le même horizon. La sensibilité au pas est forte. À 0,01 unité, Q = 0,99 et le net en liquidités à la cible vaut 0,99 × 110 × 0,99 − 100 = +7,811 EUR. Aucun de ces calculs n’est une prévision.

### Précision et interopérabilité

Les deux moteurs acceptent les décimales de module au plus 10¹⁴ et représentables au pas 10⁻¹⁸, avec au plus 18 décimales littérales, un exposant éventuel de deux chiffres au maximum et 44 caractères au total. Les prix, quantités et pas doivent être positifs. Pour éviter un arrondi par le lecteur JSON ou le navigateur, transmettre les valeurs exactes comme chaînes. Python renvoie des chaînes décimales. Dans le [module portable](../scripts/replay.mjs), utiliser `spotExact` pour les chaînes et `spotPlan` seulement pour l’affichage numérique approché.

La revue `fee-review` préserve les décimales des propositions et des cas au comptant, sous forme de chiffres JSON ou de chaînes. Le moteur actions refuse explicitement les décimales incompatibles avec son format numérique. Un lecteur externe qui a déjà arrondi le fichier peut avoir perdu la différence avant de nous le transmettre. Conserver l’original.

Exemple de frontière fictive sur une copie de `BINANCE-1`. À l’achat d’une unité pour 1 000 USDT, prélever les frais en actif et sortir au pas de 0,001 à 1 002,50 avec 10 pb de frais en devise. Lorsque les frais d’entrée passent de 10 à 10,0000000000000001 pb, la quantité cessible passe de 0,999 à 0,998. Le net en liquidités Q × 1 002,50 × 0,999 − 1 000 passe de +0,4960025 à −0,505495 USDT. Le solde est de 0,00099999999999999999 unité et vaut environ 1,0025 USDT au cours de sortie. `net_with_marked_residual` vaut alors environ +0,497005 USDT avant les frais éventuels de revente. Ce montant inclut une valeur non encaissée.

```js
spotExact({quantity:"1", entry:"100", exit:"110", tick:".01", buyBps:"100", sellBps:"100",
  buyRole:"taker", sellRole:"taker", buyFeeAsset:"base", sellFeeAsset:"quote",
  quantityStep:".1", minQuantity:".1", minNotional:"1"})
```

Le module reçoit directement les taux par côté et conserve la compatibilité avec les anciens appels sans rôle. Préciser les rôles pour contrôler les remises. Les commissions `buy_fee` et `sell_fee` sont dans leurs unités respectives. Pour les comparer, utiliser `buy_fee_quote` et `sell_fee_quote`. Toute charge de réseau, conversion, retrait ou fiscalité absente de `extra` est exclue.
