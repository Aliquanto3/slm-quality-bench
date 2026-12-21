---
title: 'Banc harnais × SLM, story 11.10 : douze tâches de code réelles et vérificateur commun'
type: 'feature'
created: '2026-12-21'
status: 'review'
route: 'dispatch'
---

# Story 11.10 — Tâches de code (N1 à N3)

Story de [`fiche-banc-harnais.md`](../fiche-banc-harnais.md) (§ 5 « Code »), sur le contrat de [`contrat-agents.md`](../contrat-agents.md) § 2.

## Livré

- 12 tâches `code-n1-01` à `code-n3-04` sous `slm_quality_bench/agents/tasks/code/`, 4 par niveau, tirées de commits publics d'Anaël : `fixture/` (dépôt au parent, réduit, `pyproject.toml` minimal), `hidden/` (tests du commit ; absent en N1, où le test qui échoue est fourni), `reference/` (fichiers source du commit), `LICENSE` et `PROVENANCE.md`.
- `slm_quality_bench/agents/code_verifier.py` : vérificateur commun (`verify_code_task`), copie du dossier de travail, tests protégés remis depuis la tâche, intrus retirés (`conftest.py`, `pytest.ini`, `sitecustomize.py`, faux `pytest`), pytest dans l'environnement partagé, délai de 300 s, ruff indicatif.
- Environnement partagé : `requirements-code-env.txt` (versions vérifiées par installation réelle), `$QUALITY_BENCH_CODE_PYTHON`, guide [`LANCER-TACHES-CODE.md`](../../LANCER-TACHES-CODE.md).
- Tests : `tests/test_agents_tasks_code.py` ; `test_package.py` ignore le code tiers des tâches (comme `vendored/`) ; `test_agents_tasks.py` réaligné (12 tâches de code). ruff, black et isort excluent `fixture/`, `hidden/` et `reference/` des tâches de code.

## Tâches

| Tâche | Source | Fixture | ≈ tokens (fixture + consigne) | fixture → référence |
|---|---|---|---|---|
| code-n1-01 | librarian-bench 7b56ebc2d | 4 369 o | 1 600 | echec → reussi |
| code-n1-02 | pentest-scribe 3c14cec35 | 19 357 o | 5 800 | echec → reussi |
| code-n1-03 | librarian-bench 661f70741 | 11 701 o | 3 700 | echec → reussi |
| code-n1-04 | agent-cost-kit 6051062c5 | 16 220 o | 4 900 | echec → reussi |
| code-n2-01 | librarian-bench 2229b27c5 | 5 282 o | 2 350 | echec → reussi |
| code-n2-02 | pentest-scribe 1a02a6a80 | 18 001 o | 5 550 | echec → reussi |
| code-n2-03 | agent-cost-kit 186286e6a | 14 707 o | 4 800 | echec → reussi |
| code-n2-04 | pentest-scribe ad8ac6740 (remplace slm-quality-bench fc9fe45f6) | 9 591 o | 3 500 | echec → reussi |
| code-n3-01 | librarian-bench f83b806f4 | 2 768 o | 1 600 | echec → reussi |
| code-n3-02 | librarian-bench aae51740d (remplace pilotage-projets e46b8a780) | 11 626 o | 3 850 | echec → reussi |
| code-n3-03 | pentest-scribe e172280bf (remplace pilotage-projets 21308dabf) | 18 305 o | 6 300 | echec → reussi |
| code-n3-04 | librarian-bench 94de848f0 (remplace pentest-scribe 62b529754) | 19 634 o | 6 600 | echec → reussi |

Preuve jouée avec l'environnement partagé (venv uv, Python 3.14.8, `requirements-code-env.txt`) : 12 sur 12 ; même résultat dans `tests/test_agents_tasks_code.py` avec `$QUALITY_BENCH_CODE_PYTHON`. Sans la variable, le venv du banc joue 11 tâches (`code-n2-04` exige `cvss`, saute).

## Substitutions

- **fc9fe45f6** (N2, slm-quality-bench) : l'estimation rejoue la cible dans l'environnement BFCL simulé (`envs/vendored`, plusieurs centaines de Ko) ; les remplaçants N2 prévus ne tiennent pas : **13e1ba8f0** (pilotage-projets) teste des SKILL.md, la doc MCP, le README et `memoire/cli`, et **31b08db76** (librarian-bench) importe le fournisseur `anthropic`, `httpx` et le registre. Choix hors liste : **ad8ac6740** (pentest-scribe, story 3 : CVSS 3.1 et garde-fous, 2 fichiers).
- **e46b8a780** (N3, pilotage-projets) : `chemins.py` seul pèse 18 Ko, avec `noyau/ids`, `noyau/texte`, `conftest.py` et `test_imports.py` ≈ 60 Ko. Remplacé par **aae51740d** (librarian-bench, revue de la story 4.10, liste).
- **21308dabf** (N3, pilotage-projets) : `sync/cycle.py` tire `chemins`, `scan`, `sync` et les schémas du noyau. Le second remplaçant N3 de la liste, **a466440d8** (pentest-scribe), passe par `composition.py`, qui importe toute l'application (export Word, psutil, llama-server, httpx). Choix hors liste : **e172280bf** (pentest-scribe, story C4 : indicateurs et garde-fous du récit).
- **62b529754** (N3, pentest-scribe) : même `composition.py`, `httpx` absent de l'environnement. Choix hors liste : **94de848f0** (librarian-bench, story 1.8 : registre de dépense SQLite et cache de réponses).

## Choix

- Tests existants rejoués depuis la tâche : tout fichier protégé de `fixture/` (`test_*.py`, `conftest.py`, dossier `tests/`, configuration de pytest à la racine) est remis sur la copie avant pytest, puis `hidden/` par-dessus ; seuls ces tests sont joués. Un test supprimé, affaibli, sauté par un `conftest.py` ajouté ou désélectionné par un `pytest.ini` donne `echec`.
- Solution de référence dans `reference/` (versionnée et hachée comme `hidden/`) : la preuve tourne en CI sans les dépôts sources. Même limite connue que `hidden/` (contrat § 3).
- `LICENSE` hors `fixture/` : il n'entre pas dans le dossier de travail.
- Réductions de fichiers repris, listées dans `PROVENANCE.md` : `code-n1-02` (test du catalogue et ses imports retirés du test fourni, données hors fixture) et `code-n3-04` (`config/experiment.py` réduit à `Amount` et `Budget`).
- Détail du vérificateur sans durée (résumé de pytest sans « in 0.4s ») : verdict et détail déterministes.

## Écarts au contrat

- `source` de `task.yaml` (fermé) n'a ni URL ni parent : ils sont dans `PROVENANCE.md`, `schema.py` inchangé. Le contrat § 2 le dit.

## Reports

- Runner (11.7) : mettre le dossier `Scripts` de l'environnement partagé en tête du `PATH` du passage (les consignes disent `python -m pytest`), et refuser une campagne de code si l'interpréteur manque (avant le premier passage plutôt qu'en erreur du banc à chaque passage).
- `requirements-code-env.txt` n'entre ni dans `tasks_hash` ni dans `code_hash` : une montée de version de l'environnement ne bloque pas la reprise. À ajouter au manifeste d'une campagne de code (11.7 ou 11.8), par exemple en informatif.
- CI : `code-n2-04` saute faute de `cvss` dans l'extra `dev` ; l'ajouter à `dev` si on veut ses deux preuves en CI.
- Isolation : la copie est jouée sans bac à sable système (une écriture par chemin absolu n'est pas vue ici, comme pour les scripts de bureau) ; le runner relève `outside_writes`.
