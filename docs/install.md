# Install the skill

[English](../README.md) · [Français](../README.fr.md)

## Sans terminal · No terminal required

Ouvrir la [démo expérimentale](https://patate09.github.io/trade-replay-lab/) et choisir « Garder hors ligne ». Sur téléphone, utiliser l’icône de téléchargement dans l’en-tête. On peut aussi ouvrir directement `docs/index.html` dans le dossier du laboratoire. Le calcul s’exécute dans le navigateur, sans paquet, sans connexion à un courtier et sans envoi des valeurs. Le fichier enregistré contient l’exemple initial. Les saisies ne sont pas sauvegardées. Une copie hors ligne conserve ses tarifs datés. Avant toute réutilisation, vérifier leur actualité.

Open [the standalone HTML](index.html) locally in a modern browser with JavaScript and BigInt. The page has no external assets, analytics or statement import. The local file stays on its original catalogue snapshot. Check the publication date and your own terms before relying on an example.

### Les cinq ateliers · Five workshops

Ouvrir [lab.html](lab.html) ou [lab-en.html](lab-en.html) depuis une copie du projet. Les cinq exercices fonctionnent dans chacun des deux fichiers. Sur le [site expérimental](https://patate09.github.io/trade-replay-lab/lab.html#flows), choisir « Garder hors ligne » ou son icône de téléchargement. La fiche à imprimer fait partie de chaque fichier. Conserver `lab.html`, `lab-en.html` et `index.html` dans un même dossier pour utiliser les liens entre les deux langues et le calcul rapide. Les liens externes vers les sources et le corrigé restent facultatifs.

For the [English workshop](https://patate09.github.io/trade-replay-lab/lab-en.html#flows), choose **Save offline** or its download icon. The five calculators and a printable worksheet are in a single HTML file. Keep `index.html`, `lab.html` and `lab-en.html` together to use all links between the offline pages. The saved file and the public links always start from fictional defaults. Links to references, GitHub and the other language are optional. [Reproduce all five demos in Python](validation.md#skill-0110) with code 0.11.4. No fees or tax rates are updated over the network.

## Vérifier les frais sans installer de paquet

Avec une copie du laboratoire contenant `replay.py`, ouvrir un terminal dans ce dossier. Le vérificateur ne requiert que Python 3.10+ déjà présent. Aucune clé d’accès, aucune connexion à un courtier. Employer uniquement des exemples anonymes.

| Où suis-je ? | Premier essai en français |
|---|---|
| Windows, si le lanceur Python est disponible | `py -3 -B replay.py frais --demo` |
| macOS ou Linux avec Python 3 | `python3 -B replay.py frais --demo` |
| Dossier du skill extrait, à côté de `SKILL.md` | `python -B scripts/run.py frais --demo` |

Le [cas fictif du README](../README.fr.md) donne 4 € de perte à prix inchangé et un seuil de 50,40 € par action. Remplace `--demo` par une question entre guillemets, ou retire-le pour répondre dans le terminal. Ajoute `--details` pour voir comment le tarif est appliqué. Si la commande est inconnue, vérifie `--version` à la place de `frais --demo`. La question de courtage existe depuis le code 0.8.0. Les bilans, lots, séries et résumés courts demandent le code 0.9.0. Les quatre premiers ateliers demandent le code 0.10.0 et le choc de portefeuille le code 0.11.0. Une ancienne archive de publication peut ne pas l’inclure.

## Check brokerage without a package install

From the full lab, run `python -B replay.py fee-check --demo`. From a standalone extracted skill use `python -B scripts/run.py fee-check --demo`. Both work without third-party packages. Use an existing Python 3.10+ command as above. The [English example](../README.md) shows a €4 loss at the original price. Add `--details` to see the schedule and calculation. Avoid personal inputs.

## Try the example first

From the full lab directory, run `python -B replay.py example`. From the extracted skill directory, run `python -B scripts/run.py example`. With Python 3.10+ and the supplied files, both give **BLOCK**. The gap exceeds the fictional budget by €1.13. No installation, account, network or output file is needed for this check. Use `--lang fr` for French or `--json` for the [full calculation](fict.md#english). The short command starts with 0.7.8. For 0.7.7 use the explicit `card --profile` command in the [README](../README.md).

The [three teaching exercises](reuse.md) use the full lab. The standalone skill supports reproduction with the first command only. Neither lesson generation nor commission checks require an account or a new journal.

## Archive

Use the single-skill archive `trade-replay.zip`. It contains one directory, `trade-replay/`, with `SKILL.md` and the code, sample data, licenses and reference guides it needs. Do not upload a brokerage statement or the entire repository. Inspect the scripts and the included [fee book](../.agents/skills/trade-replay/assets/fee-book.json) before use. To package locally run `python tools/package.py --out dist/0.11.4` in a checkout with no folder at that destination.

## Codex en français

**Un premier contrôle avec deux quantités.** [Voir le calcul dans le navigateur](https://patate09.github.io/trade-replay-lab/lab.html#rebound) ou ouvrir dans Codex le dossier vérifié qui contient `replay.py` et `.agents`. Le scénario utilise uniquement des actions fictives, sans compte de courtage.

1. Vérifie que le dossier examiné contient `.agents/skills/trade-replay/SKILL.md`. Les cinq ateliers sont dans la [branche de travail](https://github.com/Patate09/trade-replay-lab/tree/verificateur-frais). Une archive plus ancienne peut porter le même nom. Vérifie le champ `metadata.version` du skill. Le choc de portefeuille nécessite au moins le code `0.11.0`.
2. Ouvre **ce dossier de projet** dans Codex, après avoir examiné le code. Un projet contenant déjà ce chemin n’exige aucune copie globale ni installation de paquet. Le calcul demande Python 3.10 ou plus récent. Si une copie isolée est nécessaire, place uniquement le dossier `trade-replay/` de l’archive vérifiée dans `.agents/skills/` du projet voulu. Garde une seule copie active. Rouvre la session si nécessaire.
3. Pose cette question dans le projet ouvert.

> $trade-replay Vérifie la version du lanceur de ce projet, puis rejoue la démo fictive du rebond sans créer de fichier. Pourquoi +25 % ne suffit-il pas ? Refais le calcul avec deux actions au lieu de dix.

Sur cette branche, vérifie que le lanceur et `metadata.version` correspondent. Le scénario de base nécessite au moins le code `0.11.2`. Le [contrôle à deux quantités](validation.md#skill-0113) doit donner −104 € puis −24 € à 40 € l’action. Le premier prix qui couvre le courtage passe de 50,40 € à 52 €. Aucune saisie personnelle nécessaire.

Depuis le terminal du laboratoire, `python -B replay.py --version` puis `python -B replay.py bilan --demo rebond` testent le programme. Dans le seul dossier du skill, remplace `replay.py` par `scripts/run.py`. Une commande qui fonctionne ne prouve pas à elle seule que Codex a découvert le skill. [Comment Codex découvre les skills](https://developers.openai.com/codex/skills/).

## Codex

**First check with two share counts.** [Check the result in a browser](https://patate09.github.io/trade-replay-lab/lab-en.html#rebound) or open the reviewed folder containing `replay.py` and `.agents`. The sample uses only fictional shares and needs no brokerage account.

The [working branch](https://github.com/Patate09/trade-replay-lab/tree/verificateur-frais) contains all five workshops. Check `metadata.version` in `SKILL.md` first. The portfolio shock exercise requires code `0.11.0` or newer. A file named `trade-replay.zip` alone does not establish its version. After [building the archives](verification.md) from this revision, the skill is at `dist/0.11.4/trade-replay.zip` and the full project is at `dist/0.11.4/trade-replay-lab.zip`. Compare both SHA-256 digests with `SHA256SUMS.txt` from the same verified build.

Open the **folder that contains** `.agents/skills/trade-replay/SKILL.md`. [Codex](https://developers.openai.com/codex/skills/) looks upward to the repository root. Opening a parent folder that contains several repositories can leave this skill undiscovered. With an existing checkout, no extra copy is necessary. For just one project with the standalone ZIP, place its single `trade-replay/` folder under that project's `.agents/skills/` after inspecting it. Keep only one active copy per project. Reopen the session if required.

Try this in Codex.

> $trade-replay Check the project launcher version, then run the fictional rebound demo without writing a file. Why is a 25% rise insufficient? Recalculate with two shares instead of ten.

For the [two sample quantities](validation.md#skill-0113), a €40 exit should give −€104 and −€24. Break-even changes from €50.40 to €52. The base exercise requires at least `0.11.2`. In the lab, run `python -B replay.py --version` and `python -B replay.py brief --demo rebound`. From inside the standalone skill use `python -B scripts/run.py --version` and `python -B scripts/run.py brief --demo rebound`. Ensure the reported version matches the skill metadata. A successful command checks the code independently of whether a client discovered it. See [nine exercises](validation.md#skill-090).

### Exercice sur demande

Dans un projet équipé du skill 0.11.4, choisis une seule question.

- `$trade-replay Teste-moi sur les frais après une baisse.`
- `$trade-replay Je tiens déjà un portefeuille. Donne-moi un exercice sur les versements.`
- `$trade-replay Propose un cas difficile sur un changement de palier.`

Le skill présente un cas fictif avec des chiffres différents de ceux de la démo, puis attend ta réponse. « Un indice » laisse la solution cachée. « Donne-moi le calcul » passe au corrigé. Tu peux aussi poser ta question habituelle pour obtenir directement le résultat. Le programme ne sauvegarde aucun score. La conversation reste soumise aux règles de l’application utilisée.

### Optional practice

With skill 0.11.4 active in the project, ask for a single problem.

- `$trade-replay Quiz me on fees after a drop.`
- `$trade-replay Give me a new exercise on deposits versus gains.`
- `$trade-replay Quiz me on tricky commission tiers.`

The skill should wait for an answer. “Just a hint” should leave the solution hidden. Ask for the calculation to skip straight to the explanation. Regular questions still receive a direct answer. The calculator stores no quiz responses. Use the fixed fictional figures only. The chat is subject to the host’s own retention settings.

### Vérification facultative · Optional check

Avec une copie de confiance du skill 0.11.4, depuis le dossier contenant `SKILL.md`, essayer `python -I -S -B scripts/run.py bilan --demo rebond`. Le lanceur retrouve ses propres modules même depuis un autre dossier si son chemin complet est fourni. Le mode isolé de Python ne constitue pas un bac à sable.

For a trusted standalone copy, run `python -I -S -B scripts/run.py brief --demo rebound` from the folder containing `SKILL.md`. In another folder, use the absolute path to the script. The launcher explicitly loads its packaged modules from the resolved script directory. Python ignores `PYTHON*` environment variables in [isolated mode](https://docs.python.org/3/using/cmdline.html#cmdoption-I). This check cannot establish that untrusted code is safe.

## ChatGPT

Only where a workspace enables [Skills in ChatGPT](https://help.openai.com/en/articles/20001066-skills-in-chatgpt). Use the Skills area under Plugins, choose Add and upload the single-skill ZIP from your computer. Review any scan or administrator requirements. If the interface does not offer skills, run the CLI locally and use a redacted report for discussion. Uploading a report shares its contents with that service. Review it first.

## Claude

With [custom skills and code execution](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills) available, upload the same single-directory ZIP in the Skills area. For Claude Code, copy the folder into `.claude/skills/trade-replay/` in the chosen project. Network access is optional and environment dependent.

## Acceptance test

> Run the FICT example offline. Explain why the loss budget is exceeded even though the target covers costs. Compare savings. Do not write a file or open a journal.

Check the two reasons in `example --json` and the [prompt examples](validation.md#skill-selection). The first example runs no simulation. For a separate, explicitly requested research replay with local files, try the following prompt.

> Run the offline trade-replay demo in a fresh private directory. Tell me the symbol, bar cutoff, number of paths, net at target, first break-even limit price and why the verdict is BLOCK. Give me the local HTML path. Do not connect to a broker.

For version 0.11.4 expect FICT on 2025-03-03 at 10:15 local, 10,000 simulated paths and BLOCK. Verify the €35 budget against the €36.13 reference gap loss and €39.44 under the combined two-sided shock. The review must identify the synthetic data and separate target profit from the average after costs. If execution is unavailable, the assistant should report that limitation. Keep demo outputs in a private local folder outside synced directories. If the checkout itself is synced, supply an absolute private output path.

For an upgrade, keep old research files separate. Run the new version on the original inputs in a fresh directory. Reports keep schema 12. The reader also checks the application version, so regenerate reports even from 0.11.3. The expiry check can raise cash and loss reservations. A recognized shortfall remains visible even with no open case. Supply the collection timestamp with each confirmed CSV publication. The [portable reader](../.agents/skills/trade-replay/references/FORMATS.md) accepts tape versions 3 and 4 and always produces a partial scenario in version 6. Version 3 has no source veto list. The [paper journal](../.agents/skills/trade-replay/references/JOURNAL.md) is local SQLite and requires IANA time zone data for follow-up. Recompute older simulation reports before any new decision. Journals from 0.4.0 through 0.11.3 remain readable. An old refusal without a recorded projection has unknown collective context. Older open holds are checked against the corrected cash and loss calculation. A hold may increase or block new reservations while its funding is unknown. The reader preserves the frozen original entries. Missing method evidence from old journals remains unknown. Keep a separate copy of the closed database before appending any new event. A recorded rejection replay requires at least 0.5.0. An administrative closure or resolution requires 0.7.3 or later. Compare initial refusals and variants together when matching IDs to an older journal. If using the portable module, keep `scripts/replay.mjs` and `assets/fee-book.json` in the same directory structure as in the skill. The Python demo runs without Node.

For a second offline acceptance test, run `python scripts/run.py weekly --demo --week 2025-W10` and `python scripts/run.py annual --demo --year 2025`. Check two closures, EUR −2 net, two rejected and one open. Neither command needs a journal. See [private reviews](../.agents/skills/trade-replay/references/REVIEW.md).

For the [optional extensions](../.agents/skills/trade-replay/references/EXTENSIONS.md), try `spot-demo` and check 0.90 units sold and 0.09 retained. Include `fee-review --demo --as-of 2026-12-21`, `calendar --demo` and `companies --demo` in acceptance testing. The calendar requires local IANA time zone data. No package is installed by these commands.

## Rehearse locally before switching

From the full lab source, build the archives in a fresh directory, then run `python -B tools/release_check.py --archives dist/0.11.4`. It checks the closed file list, rebuilds both archives, compares bytes and CRCs, opens clean temporary copies and compares both demos. It also reproduces every file of the four optional examples in both builds. It checks each symbol and its path count on a 25-instrument load. Exact ZIP reproduction assumes the same Python and compression environment.

In a local development checkout, append `--revision HEAD` or specify the selected commit ID. The checker compares the complete Git tree to the [repository manifest](verification.md) including the five GitHub files excluded from both ZIPs, verifies the private export exclusions, reads regular local blobs, normalizes line endings and reconstructs both archives in a clean temporary directory. It compares all archive bytes and the checksum list and runs the release exercises from that copy. See the manifest table for exact file counts. Both must produce identical English and French terminal views and the complete JSON card without changing the extracted files. An incomplete revision, extra path, link or different source fails the check. No remote is queried. Omit the option for a ZIP without Git metadata.

Add `--legacy-dir dist` only when all twenty known local lab archives from 0.4.0 through 0.11.3 are present. The tool requires the pinned hashes, generates six fictional cases per old version in a temporary directory, tests the new reader on copies, rejects stale or altered confirmations and reopens separate clean copies with their original readers. Three additional 0.7.5 journals in `limit_cases` exercise a raised reservation, a cash deficit after exit and a refusal followed by an acceptance. The checker verifies each event history and the bytes of both copies. Without that argument, `legacy_checked` is false. No actual user journal is read. The check never installs, downloads or publishes the skill.

## Installation en français

Avant toute installation, depuis le laboratoire, lance `python -B replay.py example --lang fr`. Depuis le dossier du skill seul, utilise `python -B scripts/run.py example --lang fr`. Le résultat attendu est **BLOCK**, avec un dépassement de 1,13 €. La commande courte existe à partir de la version 0.7.8. Pour la version 0.7.7, utilise la commande `card --profile` du [README français](../README.fr.md).

1. Choisis l’archive du skill seul, `trade-replay.zip`. Elle ne contient aucune donnée personnelle.
2. **Codex** lit les skills en remontant du dossier de travail à la racine du dépôt. Ouvre le dossier qui contient directement `.agents/skills/trade-replay/SKILL.md`. Si le code y figure déjà, aucune installation supplémentaire. Pour un autre projet, après vérification, place le seul dossier `trade-replay/` de l’archive dans le dossier `.agents/skills/` de ce projet. Évite les copies concurrentes. Si nécessaire, rouvre la session et cherche `$trade-replay`.
   Demande « $trade-replay Explique l’exercice des deux reventes, sans créer de fichier. » La réponse doit distinguer 5 € de hausse, 6 € de courtage et 1 € de perte. [Autres questions à essayer](validation.md#skill-090).
3. **ChatGPT** accepte l’import dans Plugins, Skills, puis Ajouter si ton espace propose cette option. Les offres et contrôles administrateur peuvent varier. Pour **Claude**, active les compétences et l’exécution de code, puis importe la même archive. Pour **Claude Code**, copie le dossier sous `.claude/skills/`.
4. Demande « Avec $trade-replay, explique le blocage de FICT sans enregistrer de fichier. » Vérifie le coût de chaque sortie, les deux dépassements et la comparaison avec l’épargne dans le [calcul détaillé](fict.md#français).
5. Pour ne transmettre aucune donnée sensible à une plateforme, travaille avec la commande Python hors ligne. Garde les rapports et les historiques sur ton appareil. Pour générer un résumé anonyme local à partir d’un rapport compatible, utilise `python scripts/run.py redact --report run1/report.json --out resume-1`. Chaque calcul crée son propre dossier. Le journal utilise un fichier SQLite distinct. Pour tester tout le parcours sans écriture de journal, utilise `python scripts/run.py rehearse`. Les données fictives restent exclues de toute acceptation.

Package structure and local commands can be verified without a hosted account. A format check does not certify platform approval or guarantee a particular subscription's access.

Les [trois exercices pédagogiques](reuse.md#français) utilisent le laboratoire complet. Le skill autonome suffit pour reproduire le premier exercice. Aucun compte ni journal nécessaire.

## Passage à la version 0.11.4 et retour arrière

1. **Avant tout changement**, arrêter les écritures et fermer les lecteurs. Conserver l’ancienne version, une copie intégrale du dossier privé fermé et l’empreinte finale `head` dans un emplacement séparé. Ne jamais copier une base SQLite en cours d’écriture. Conserver les fichiers associés et les éventuels registres de recherche. Garder les anciennes décisions sur fichiers antérieures à 0.4.0 à part.
2. **Contrôler la sauvegarde** sur une première copie avec l’ancien programme. Exécuter `python scripts/run.py ledger --journal COPIE --expect-head EMPREINTE`. Vérifier que le champ `head` renvoyé est exactement celui conservé. L’option confirme la présence de l’empreinte dans la chaîne, y compris si des événements ont été ajoutés depuis. Relever les identifiants par état, le nombre d’événements, les réservations et les nets par devise.
3. **Essayer dans un dossier distinct** avec le nouveau programme et une deuxième copie du journal. Vérifier la version, les deux démos et la même commande de lecture avant toute écriture. Vérifier que les identifiants, les états, les événements, les montants réalisés et l’empreinte sont identiques. Les réservations des lignes ouvertes peuvent augmenter après réévaluation. Documenter les écarts et conserver le blocage si le chiffrage est incomplet. Les journaux de 0.4.0 à 0.11.3 restent lisibles sans réécriture. La mention `legacy_unknown` signale un ancien refus sans projection collective conservée. La version 0.4.0 ignore les événements de rejeu des refus ajoutés en 0.5.0 et refuse de les lire. Pour les anciens refus, rapprocher les identifiants en réunissant `rejected` et `variants`. Les effectifs peuvent diminuer si plusieurs graines décrivaient la même occasion ou si un ancien refus était aussi compté avec l’acceptation correspondante. Un solde nul peut désormais montrer un déficit. Les sorties à échéance peuvent accroître la perte réservée. Les classements `close_unknown` et les rapprochements `resolve_unknown` exigent la version 0.7.3 ou ultérieure.
4. **Recalculer les rapports antérieurs** à partir des entrées d’origine dans des dossiers neufs. Le format reste `trade-replay/12`. La version de l’application est aussi vérifiée, y compris pour un rapport 0.11.3. Les nouvelles fiches comportent un résumé de la portée du test. Les écritures de 0.7.4 gardent leurs effectifs initiaux. Les nouveaux compteurs de volume restent inconnus pour ces dossiers. Pour un événement CSV, conserver l’heure de collecte d’origine ou indiquer qu’elle manque. Le lecteur portable accepte `trade-bars/3` sans décision source et `trade-bars/4`. Son résultat `trade-scenario/6` reste partiel. Ne modifier ni l’empreinte ni l’ancien rapport. Comparer prix, coûts, change, calendrier, hypothèses datées et verdict. Demander une nouvelle confirmation explicite pour l’identifiant complet avant toute nouvelle décision. Aucun import, fusion ou rejeu automatique.
5. **Si un écart apparaît**, suspendre les décisions concernées. Isoler la copie modifiée avec tous les événements postérieurs, sans écraser la sauvegarde. Deux possibilités restent ouvertes. Revenir au lecteur précédent sur une autre copie intacte et répéter le point 2, ou rester en démonstration isolée pendant l’analyse de l’écart. Une restauration antérieure ne contient pas les événements plus récents. Les conserver séparément pour rapprochement. Ne jamais effacer les traces d’une période réservée déjà ouverte pour la réutiliser.

Le [guide de validation](../.agents/skills/trade-replay/references/VALIDATION.md) décrit les commandes locales. Les [résultats de contrôle](validation.md) portent sur des archives et des journaux fictifs. Toute installation réelle ou publication reste une décision distincte.
