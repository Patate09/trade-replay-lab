# Install the skill

[English](../README.md) · [Français](../README.fr.md)

Use the single-skill archive `trade-replay.zip`. It contains one directory, `trade-replay/`, with `SKILL.md` and the code, sample data, licenses and reference guides it needs. Do not upload a brokerage statement or the entire repository. Inspect the scripts and the included [fee book](../.agents/skills/trade-replay/assets/fee-book.json) before use. To package locally run `python tools/package.py --out dist/0.7.5` in a checkout with no folder at that destination.

## Codex

Open the project root. [Codex](https://developers.openai.com/codex/skills/) discovers `.agents/skills/trade-replay/SKILL.md` from the repository. For personal use across projects copy the extracted `trade-replay` directory into `~/.agents/skills/`. Reopen the session if required. Ask for `$trade-replay` by name.

## ChatGPT

Only where a workspace enables [Skills in ChatGPT](https://help.openai.com/en/articles/20001066-skills-in-chatgpt). Use the Skills area under Plugins, choose Add and upload the single-skill ZIP from your computer. Review any scan or administrator requirements. If the interface does not offer skills, run the CLI locally and use a redacted report for discussion. Uploading a report shares its contents with that service. Review it first.

## Claude

With [custom skills and code execution](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills) available, upload the same single-directory ZIP in the Skills area. For Claude Code, copy the folder into `.claude/skills/trade-replay/` in the chosen project. Network access is optional and environment dependent.

## Acceptance test

> Run the offline trade-replay demo in a fresh directory. Tell me the symbol, bar cutoff, number of paths, net at target, first break-even limit price and the reason to wait. Give me the HTML report. Do not connect to a broker.

For version 0.7.5 expect FICT on 2025-03-03 at 10:15 local, 10,000 simulated paths and BLOCK. Verify the €35 budget against the €36.13 reference gap loss and €39.44 under the combined two-sided shock. The review must identify the synthetic data and separate target profit from the average after costs. If execution is unavailable, the assistant should report that limitation. Keep demo outputs in a private local folder outside synced directories. If the checkout itself is synced, supply an absolute private output path.

For an upgrade, keep old research files separate. Run the new version on the original inputs in a fresh directory. Reports now use schema 11. Supply the collection timestamp with each confirmed CSV publication. The [portable reader](../.agents/skills/trade-replay/references/FORMATS.md) accepts tape versions 3 and 4 and always produces a partial scenario in version 5. Version 3 has no source veto list. The [paper journal](../.agents/skills/trade-replay/references/JOURNAL.md) is local SQLite and requires IANA time zone data for follow-up. Recompute older simulation reports before any new decision. Journals from 0.4.0 through 0.7.4 remain readable. An old refusal without a recorded projection has unknown collective context. Older open holds are checked against the corrected cash and loss calculation. A hold may increase or block new reservations while its funding is unknown. The reader preserves the frozen original entries. Missing method evidence from old journals remains unknown. Keep a separate copy of the closed database before appending any new event. A recorded rejection replay requires at least 0.5.0. An administrative closure or resolution requires 0.7.3 or later. Compare initial refusals and variants together when matching IDs to an older journal. If using the portable module, keep `scripts/replay.mjs` and `assets/fee-book.json` in the same directory structure as in the skill. The Python demo runs without Node.

For a second offline acceptance test, run `python scripts/run.py weekly --demo --week 2025-W10` and `python scripts/run.py annual --demo --year 2025`. Check two closures, EUR −2 net, two rejected and one open. Neither command needs a journal. See [private reviews](../.agents/skills/trade-replay/references/REVIEW.md).

For the [optional extensions](../.agents/skills/trade-replay/references/EXTENSIONS.md), try `spot-demo` and check 0.90 units sold and 0.09 retained. Include `fee-review --demo --as-of 2026-12-21`, `calendar --demo` and `companies --demo` in acceptance testing. The calendar requires local IANA time zone data. No package is installed by these commands.

## Rehearse locally before switching

From the full lab source, build the archives in a fresh directory, then run `python -B tools/release_check.py --archives dist/0.7.5`. It checks the closed file list, rebuilds both archives, compares bytes and CRCs, opens clean temporary copies and compares both demos. It also reproduces every file of the four optional examples in both builds. It checks each symbol and its path count on a 25-instrument load. Exact ZIP reproduction assumes the same Python and compression environment.

In a local development checkout, append `--revision HEAD` or specify the selected commit ID. The checker compares the complete Git tree to the 112-file lab manifest, verifies the private export exclusions, reads regular local blobs, normalizes line endings and reconstructs both archives in a clean temporary directory. It compares all archive bytes and the checksum list and runs the release exercises from that copy. The single skill contains 71 files. An incomplete revision, extra path, link or different source fails the check. No remote is queried. Omit the option for a ZIP without Git metadata.

Add `--legacy-dir dist` only when all eight known local lab archives from 0.4.0 through 0.7.4 are present. The tool requires the pinned hashes, generates six fictional cases per old version in a temporary directory, tests the new reader on copies, rejects stale or altered confirmations and reopens separate clean copies with their original readers. Without that argument, `legacy_checked` is false. No actual user journal is read. The check never installs, downloads or publishes the skill.

## Installation en français

1. Choisis l’archive du skill seul, `trade-replay.zip`. Elle ne contient aucune donnée personnelle.
2. **Codex** détecte le skill quand tu ouvres le projet. Pour l’utiliser ailleurs, place le dossier extrait dans `~/.agents/skills/`.
3. **ChatGPT** accepte l’import dans Plugins, Skills, puis Ajouter si ton espace propose cette option. Les offres et contrôles administrateur peuvent varier. Pour **Claude**, active les compétences et l’exécution de code, puis importe la même archive. Pour **Claude Code**, copie le dossier sous `.claude/skills/`.
4. Demande « Lance la démo hors ligne de trade-replay, explique les frais en français et donne-moi la fiche HTML ». Vérifie que le titre est FICT et que les données sont identifiées comme fictives.
5. Pour ne transmettre aucune donnée sensible à une plateforme, travaille avec la commande Python hors ligne. Garde les rapports et les historiques sur ton appareil. Pour générer un résumé anonyme local à partir d’un rapport compatible, utilise `python scripts/run.py redact --report run1/report.json --out resume-1`. Chaque calcul crée son propre dossier. Le journal utilise un fichier SQLite distinct. Pour tester tout le parcours sans écriture de journal, utilise `python scripts/run.py rehearse`. Les données fictives restent exclues de toute acceptation.

Package structure and local commands can be verified without a hosted account. A format check does not certify platform approval or guarantee a particular subscription's access.

## Passage à la version 0.7.5 et retour arrière

1. **Avant tout changement**, arrêter les écritures et fermer les lecteurs. Conserver l’ancienne version, une copie intégrale du dossier privé fermé et l’empreinte finale `head` dans un emplacement séparé. Ne jamais copier une base SQLite en cours d’écriture. Conserver les fichiers associés et les éventuels registres de recherche. Garder les anciennes décisions sur fichiers antérieures à 0.4.0 à part.
2. **Contrôler la sauvegarde** sur une première copie avec l’ancien programme. Exécuter `python scripts/run.py ledger --journal COPIE --expect-head EMPREINTE`. Vérifier que le champ `head` renvoyé est exactement celui conservé. L’option confirme la présence de l’empreinte dans la chaîne, y compris si des événements ont été ajoutés depuis. Relever les identifiants par état, le nombre d’événements, les réservations et les nets par devise.
3. **Essayer dans un dossier distinct** avec le nouveau programme et une deuxième copie du journal. Vérifier la version, les deux démos et la même commande de lecture avant toute écriture. Vérifier que les identifiants, les états, les événements, les montants réalisés et l’empreinte sont identiques. Les réservations des lignes ouvertes peuvent augmenter après réévaluation. Documenter les écarts et conserver le blocage si le chiffrage est incomplet. Les journaux de 0.4.0 à 0.7.4 restent lisibles sans réécriture. La mention `legacy_unknown` signale un ancien refus sans projection collective conservée. La version 0.4.0 ignore les événements de rejeu des refus ajoutés en 0.5.0 et refuse de les lire. Pour les anciens refus, rapprocher les identifiants en réunissant `rejected` et `variants`. Les statistiques peuvent diminuer si plusieurs graines décrivaient la même occasion. Les classements `close_unknown` et les rapprochements `resolve_unknown` exigent la version 0.7.3 ou ultérieure.
4. **Recalculer les rapports antérieurs** à partir des entrées d’origine dans des dossiers neufs. Le nouveau format est `trade-replay/11`. Les nouvelles fiches comportent un résumé de la portée du test. Les écritures de 0.7.4 gardent leurs effectifs initiaux. Les nouveaux compteurs de volume restent inconnus pour ces dossiers. Pour un événement CSV, conserver l’heure de collecte d’origine ou indiquer qu’elle manque. Le lecteur portable accepte `trade-bars/3` sans décision source et `trade-bars/4`. Son résultat `trade-scenario/5` reste partiel. Ne modifier ni l’empreinte ni l’ancien rapport. Comparer prix, coûts, change, calendrier, hypothèses datées et verdict. Demander une nouvelle confirmation explicite pour l’identifiant complet avant toute nouvelle décision. Aucun import, fusion ou rejeu automatique.
5. **Si un écart apparaît**, suspendre les décisions concernées. Isoler la copie modifiée avec tous les événements postérieurs, sans écraser la sauvegarde. Deux possibilités restent ouvertes. Revenir au lecteur précédent sur une autre copie intacte et répéter le point 2, ou rester en démonstration isolée pendant l’analyse de l’écart. Une restauration antérieure ne contient pas les événements plus récents. Les conserver séparément pour rapprochement. Ne jamais effacer les traces d’une période réservée déjà ouverte pour la réutiliser.

Le [guide de validation](../.agents/skills/trade-replay/references/VALIDATION.md) décrit les commandes locales. Les [résultats de contrôle](validation.md) portent sur des archives et des journaux fictifs. Toute installation réelle ou publication reste une décision distincte.
