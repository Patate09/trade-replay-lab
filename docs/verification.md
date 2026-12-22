# Verify a revision · Vérifier une révision

**Paper research only.** Use a clean, trusted Git checkout with Python 3.10+, Node.js 22+, Git and local IANA time zone data. No package setup or network access is needed for the command. From the repository root run

```sh
python3 -B tools/verify.py --revision HEAD
```

On Windows use the path to your existing Python interpreter instead of `python3`. Progress goes to standard error. Keep the final JSON only on success (exit 0). It identifies the commit, execution context, software versions, observed test counts, extended checks, FICT result and two SHA-256 digests. The field `context.runner` is `local` by default. A hosted run includes its run ID and attempt number. Confirm these against GitHub before citing the run. A missing result or nonzero exit means the revision has not passed. A local result cannot establish that a hosted run succeeded.

## Ce que vérifie la commande

1. **Révision.** Le commit doit être celui de la copie de travail propre. Le contrôle refuse les fichiers supplémentaires suivis ou non ignorés, les fichiers manquants, les liens, les différences de contenu et les doublons. Les fins de ligne CRLF et LF sont équivalentes. Les fichiers ignorés restent en dehors de la copie de test. Aucun objet Git manquant n’est téléchargé.
2. **Tests.** Une copie temporaire issue des objets Git exécute les tests Python et Node, puis les six programmes `tools/check_p0.py` à `tools/check_p5.py`. P5 utilise `--stress`. Les suites vides, en échec ou avec tests ignorés sont refusées. Tous les exercices utilisent des données fictives ou les hypothèses livrées.
3. **Vérificateur et fiche FICT.** Les copies propres du laboratoire et du skill doivent donner les mêmes résultats à la question sur les frais en français et en anglais, sans paquet tiers. Le contrôle vérifie la source et les dates, le centime précédent, le premier seuil et les deux scénarios de perte. Les [tests du premier écran](../tests/test_first_minute.py) comparent la commande du README à la fiche explicite et aux [exemples autonomes](fict.md#tests). La source et les deux distributions doivent afficher le même texte en français et en anglais, produire le même JSON et garder leurs fichiers intacts. Le contrôle porte sur le logiciel et ne mesure aucune durée de compréhension. Le 3 mars 2025, de 10 h 15 à 15 h 55 à New York, cinq unités à 101,50 USD immobilisent 465,180149 EUR avec frais. À 1,10 USD par EUR, le brut vaut `5 × (103,45 − 101,50) / 1,10`. Après 7,546967 EUR de coûts aller-retour, le net vaut 1,316670 EUR avant affichage au centime. La limite couvre les coûts à 103,16 USD, le marché à 103,19 USD. Le stop à 100,20 USD donne −13,50 EUR. Le gap à 95,19 USD donne −36,13 EUR pour 35 EUR de budget. Le stress combiné porte la perte à 39,44 EUR. Le verdict attendu est **BLOCK**. Ce scénario ne borne pas la perte. Pour seulement deux issues, `perte / (net cible + perte)` vaut 91,12 % avec le stop et 96,48 % avec le gap. Une sortie à échéance modifierait le calcul.
4. **Comparaison et rejeu.** Le [profil fictif](../.agents/skills/trade-replay/assets/example.json) suppose un taux annuel de 2 % le 3 mars 2025, sans frais ni impôts sur l’épargne. Le calcul `465,180149 × 0,02 × 340 / 525600` donne 0,00601831 EUR. Le profil suppose 8 points de base de commission avec un minimum de 1 USD par sens, 25 points de base de change et une taxe hypothétique de 35 points de base plafonnée à 1 600 EUR par opération. Le glissement de 3 points de base s’applique à l’entrée et aux sorties au marché. La fiscalité personnelle reste inconnue. Les [barèmes datés](../.agents/skills/trade-replay/references/FEES.md) ne sont pas actualisés. Le rejeu de 10 000 trajectoires est un test logiciel. La fiche précède toute interprétation et aucun résultat ne constitue une prévision.
5. **Archives.** La version des deux README et de SKILL.md doit correspondre aux lanceurs. Le contrôle reconstruit les ZIP, compare les octets et les sommes puis compare `report.json`, `report.html` et `bars.json` entre les deux distributions et la révision Git. Il teste aussi les quatre extensions et le lot de 25 instruments.
6. **[Exercices de réutilisation](reuse.md#français).** Le contrôle exécute la leçon à partir des huit champs Python, dans un dossier isolé, sans importer le laboratoire. Il compare le HTML français et anglais entre la révision et le laboratoire extrait et contrôle douze commissions sur six montants fictifs. La suite Node compare aussi les pages issues des deux moteurs. Le champ `release.reuse.independent_use_verified` reste faux. Les essais internes ne démontrent aucun usage extérieur.

La [liste des questions et des réponses attendues](validation.md#skill-0110) sert aussi à tester le skill sans terminal dans Codex. L’invocation proposée dans `agents/openai.yaml` doit produire le même calcul de 502 € que l’exemple en lançant le skill depuis un dossier vide. Les contrôles hors ligne portent sur le code et l’interface fournie. L’activation dans un client installé et la qualité des réponses en conversation se vérifient séparément.

La vérification actuelle couvre les cinq [ateliers bilingues](validation.md#skill-0110). Elle exécute les commandes des deux README et compare aussi les résultats entre la révision Git, le laboratoire et le skill extraits. Les contrôles Python et JavaScript distinguent les montants versés, les coûts déjà débités, les plafonds de trésorerie, les bases de perte lors d’un choc de portefeuille et l’option fiscale. Les pages HTML sont reconstruites depuis les seules sources incluses. Le contrôle automatisé ne remplace pas un essai d’accessibilité ou de compréhension.

## Trois listes fermées

[Le constructeur](../tools/package.py) énumère chaque chemin. Pour chaque changement, vérifier le rôle du fichier avant de modifier la liste concernée.

| Périmètre 0.11.1 | Fichiers | Composition |
| --- | ---: | --- |
| Skill | 96 | `FILES` dans le dossier du skill |
| Laboratoire | 197 | Skill et `TOP` avec documentation, outils et tests |
| Révision Git | 202 | Laboratoire et `REPOSITORY_ONLY` avec trois modèles de signalement, un modèle de revue et le workflow |

Les sorties, bases SQLite et fichiers associés, registres, historiques, identifiants et archives locales ne font partie d’aucune liste. Le contrôle teste 50 chemins privés contre les exclusions du dépôt. Inspecter aussi les ajouts et l’historique avant tout partage. Un contrôle de chemins et de motifs ne suffit pas à exclure tout contenu confidentiel.

## GitHub and release evidence

The workflow is defined at `.github/workflows/offline.yml`. It runs the command above on pushes, pull requests and manual dispatch. The sole action is [checkout v7.0.1](https://github.com/actions/checkout/commit/3d3c42e5aac5ba805825da76410c181273ba90b1) pinned to its full commit, with read access to repository contents and no persisted credentials. See [GitHub’s security guidance](https://docs.github.com/en/actions/reference/security/secure-use) and [workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax). The hosted runner checks out code over the network. The verification command uses local runtimes and bundled inputs. No job uploads archives or publishes a release.

For [pull requests](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request), the tested SHA can identify a temporary merge commit. Record the base, head, tested SHA and actual run URL separately. On a tag, the name must equal `v` plus the launcher version. A merged commit or changed base needs its own check. Keep a hosted result unconfirmed until a run on the intended SHA is visible in [Actions](https://github.com/Patate09/trade-replay-lab/actions).

To prepare local release files, choose a **new** output directory. With the exact target commit checked out, run

```sh
python3 -B tools/package.py --out dist/0.11.1
python3 -B tools/release_check.py --archives dist/0.11.1 --revision HEAD
```

Compare both ZIP digests with `SHA256SUMS.txt` and the verification JSON from the same commit and build environment. Python and zlib versions can affect compression. Investigate any discrepancy before distributing anything. From an extracted lab without Git, omit `--revision HEAD` and use the [individual tests](validation.md). This checks the distributions only.

For a separate migration rehearsal, append `--legacy-dir dist` to the release check **only** if all seventeen pinned local lab ZIPs from 0.4.0 through 0.11.0 are available. The default result is `legacy_checked: false`. Never insert private journals or claim a public migration test from a local run. Read [upgrade and rollback](install.md) before changing any local research files.

After explicit approval, link the review, exact merged commit, successful hosted run, version tag and [release](https://github.com/Patate09/trade-replay-lab/releases). Attach only `trade-replay.zip`, `trade-replay-lab.zip` and `SHA256SUMS.txt`. Verify the displayed README, skill version and downloadable bytes separately. Keep the previous source and closed backups. If a check fails, suspend distribution and either restore a verified earlier copy or reproduce the failure on isolated generated data.
