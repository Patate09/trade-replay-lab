# Install the skill

[English](../README.md) · [Français](../README.fr.md)

Use the single-skill archive `trade-replay.zip`. It contains one directory, `trade-replay/`, with `SKILL.md` and the code, sample data, licenses and reference guides it needs. Do not upload a brokerage statement or the entire repository. Inspect the scripts and the included [fee book](../.agents/skills/trade-replay/assets/fee-book.json) before use. To package locally run `python tools/package.py --out dist`.

## Codex

Open the project root. [Codex](https://developers.openai.com/codex/skills/) discovers `.agents/skills/trade-replay/SKILL.md` from the repository. For personal use across projects copy the extracted `trade-replay` directory into `~/.agents/skills/`. Reopen the session if required. Ask for `$trade-replay` by name.

## ChatGPT

Only where a workspace enables [Skills in ChatGPT](https://help.openai.com/en/articles/20001066-skills-in-chatgpt). Use the Skills area under Plugins, choose Add and upload the single-skill ZIP from your computer. Review any scan or administrator requirements. If the interface does not offer skills, run the CLI locally and use a redacted report for discussion. Uploading a report shares its contents with that service. Review it first.

## Claude

With [custom skills and code execution](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills) available, upload the same single-directory ZIP in the Skills area. For Claude Code, copy the folder into `.claude/skills/trade-replay/` in the chosen project. Network access is optional and environment dependent.

## Acceptance test

> Run the offline trade-replay demo in a fresh directory. Tell me the symbol, bar cutoff, number of paths, net at target, first break-even limit price and the reason to wait. Give me the HTML report. Do not connect to a broker.

Expected with version 0.1.0: FICT, 2025-03-03, 10:15 local, 10,000 simulated paths. The review must identify the synthetic data and separate target profit from the average after costs. If execution is unavailable, the assistant should report that limitation.

## Installation en français

1. Choisis l’archive du skill seul, `trade-replay.zip`. Elle ne contient aucune donnée personnelle.
2. **Codex** détecte le skill quand tu ouvres le projet. Pour l’utiliser ailleurs, place le dossier extrait dans `~/.agents/skills/`.
3. **ChatGPT** accepte l’import dans Plugins, Skills, puis Ajouter si ton espace propose cette option. Les offres et contrôles administrateur peuvent varier. Pour **Claude**, active les compétences et l’exécution de code, puis importe la même archive. Pour **Claude Code**, copie le dossier sous `.claude/skills/`.
4. Demande « Lance la démo hors ligne de trade-replay, explique les frais en français et donne-moi la fiche HTML ». Vérifie que le titre est FICT et que les données sont identifiées comme fictives.
5. Pour ne transmettre aucune donnée sensible à une plateforme, travaille avec la commande Python hors ligne. Garde les rapports et les historiques sur ton appareil.

Package structure and local commands can be verified without a hosted account. A format check does not certify platform approval or guarantee a particular subscription's access.
