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
- Construction : `scripts/build_code_tasks.py` et `scripts/code_task_instructions.py` (revue passe 2), outil de mainteneur hors paquet ; sortie identique octet pour octet aux 12 tâches versionnées (guide, « Reconstruire les tâches »).
- Tests : `tests/test_agents_tasks_code.py` ; `test_package.py` ignore le code tiers des tâches (comme `vendored/`) ; `test_agents_tasks.py` réaligné (12 tâches de code). ruff, black et isort excluent `fixture/`, `hidden/` et `reference/` des tâches de code.

## Tâches

| Tâche | Source | Fixture | ≈ tokens (fixture + consigne) | fixture → référence |
|---|---|---|---|---|
| code-n1-01 | librarian-bench 7b56ebc2d | 4 369 o | 1 600 | echec → reussi |
| code-n1-02 | pentest-scribe 3c14cec35 | 19 357 o | 5 800 | echec → reussi |
| code-n1-03 | agent-cost-kit be134c6e7 (remplace librarian-bench 661f70741, revue passe 1) | 5 316 o | 1 850 | echec → reussi |
| code-n1-04 | agent-cost-kit 6051062c5 | 16 220 o | 4 900 | echec → reussi |
| code-n2-01 | librarian-bench 2229b27c5 | 1 924 o | 1 400 | echec → reussi |
| code-n2-02 | pentest-scribe 1a02a6a80 | 18 001 o | 5 550 | echec → reussi |
| code-n2-03 | agent-cost-kit 186286e6a | 14 707 o | 4 800 | echec → reussi |
| code-n2-04 | pentest-scribe ad8ac6740 (remplace slm-quality-bench fc9fe45f6) | 9 591 o | 3 500 | echec → reussi |
| code-n3-01 | librarian-bench f83b806f4 | 272 o | 900 | echec → reussi |
| code-n3-02 | pentest-scribe 2662c4f3a (remplace librarian-bench aae51740d, revue passe 1 ; lui-même remplaçait pilotage-projets e46b8a780) | 3 992 o | 2 100 | echec → reussi |
| code-n3-03 | pentest-scribe e172280bf (remplace pilotage-projets 21308dabf) | 18 305 o | 6 300 | echec → reussi |
| code-n3-04 | librarian-bench 94de848f0 (remplace pentest-scribe 62b529754) | 19 634 o | 6 650 | echec → reussi |

Preuve jouée avec l'environnement partagé (venv uv, Python 3.14.8, `requirements-code-env.txt`) : 12 sur 12 ; même résultat dans `tests/test_agents_tasks_code.py` avec `$QUALITY_BENCH_CODE_PYTHON`. Sans la variable, le venv du banc joue les tâches dont il a les dépendances ; l'extra `dev` installe `cvss`, `httpx` et `pydantic` (revue passe 1) : la CI joue les 24 preuves.

Répartition (revue passe 1) : librarian-bench 4, pentest-scribe 5, agent-cost-kit 3. Règle : deux tâches du même dépôt ne partagent aucun fichier source touché (un fichier de `reference/` n'apparaît, ni par chemin ni par contenu, dans `fixture/` ou `reference/` d'une autre tâche du même dépôt), vérifiée par `test_aucune_tache_ne_contient_la_solution_d_une_autre_du_meme_depot`.

## Substitutions

- **fc9fe45f6** (N2, slm-quality-bench) : l'estimation rejoue la cible dans l'environnement BFCL simulé (`envs/vendored`, plusieurs centaines de Ko) ; les remplaçants N2 prévus ne tiennent pas : **13e1ba8f0** (pilotage-projets) teste des SKILL.md, la doc MCP, le README et `memoire/cli`, et **31b08db76** (librarian-bench) importe le fournisseur `anthropic`, `httpx` et le registre. Choix hors liste : **ad8ac6740** (pentest-scribe, story 3 : CVSS 3.1 et garde-fous, 2 fichiers).
- **e46b8a780** (N3, pilotage-projets) : `chemins.py` seul pèse 18 Ko, avec `noyau/ids`, `noyau/texte`, `conftest.py` et `test_imports.py` ≈ 60 Ko. Remplacé par **aae51740d** (librarian-bench, revue de la story 4.10, liste).
- **21308dabf** (N3, pilotage-projets) : `sync/cycle.py` tire `chemins`, `scan`, `sync` et les schémas du noyau. Le second remplaçant N3 de la liste, **a466440d8** (pentest-scribe), passe par `composition.py`, qui importe toute l'application (export Word, psutil, llama-server, httpx). Choix hors liste : **e172280bf** (pentest-scribe, story C4 : indicateurs et garde-fous du récit).
- **62b529754** (N3, pentest-scribe) : même `composition.py`, `httpx` absent de l'environnement. Choix hors liste : **94de848f0** (librarian-bench, story 1.8 : registre de dépense SQLite et cache de réponses).
- Revue passe 1 (décision de l'orchestrateur), fixtures qui contenaient la solution d'une autre tâche du même dépôt :
  - **661f70741** (N1, librarian-bench, `code-n1-03`) : sa fixture `scoring/calibration.py` était la référence de `code-n2-01`. Remplacé par **be134c6e7** (agent-cost-kit, MIT, revue 3.3 : `retention.periode` accepte `365.0`, `jours_valides`), test fourni réduit aux tests de `retention` (le reste importe `bilan_tokens` et `mesurer_couts`, 120 Ko). Écartés : `0382015c3` (relancer : test et script tirent `mesurer_couts`), `952daaa9a` (même fichier que `code-n1-04`).
  - **aae51740d** (N3, librarian-bench, `code-n3-02`) : sa fixture `stats/bootstrap.py`, `mcnemar.py`, `pareto.py`, `appariement.py` était la référence de `code-n3-01`. Remplacé par **2662c4f3a** (pentest-scribe, story 8 : installation vérifiée, `manifeste`, `telechargement`, `sbom` ; transport httpx simulé, `httpx` ajouté à l'environnement). Écartés : agent-cost-kit (tout script de mesure tire `mesurer_couts`, 120 Ko ; `lancer_role` sans contrat écrit testable), pilotage-projets (stories P1.2, 9.1, 10.1 : `chemins`, `noyau/ids`, `texte` et schémas, 30 à 60 Ko), librarian-bench `a244e9e10` et `347310dfa` (tests par la CLI typer et le Mini-corpus ; `a244e9e10` touche `core/types.py` de la fixture de `code-n3-04`), `3371199` (traces OpenTelemetry, pile de configuration > 22 Ko), pentest-scribe `0c17302` (données canoniques de 27 Ko), `b65c1f4` (fixture avec `cvss31.py`, référence de `code-n2-04`).
  - Même règle, sans changer de commit : `scoring/answer.py` (référence de `code-n1-01`) retiré de la fixture de `code-n2-01` (contexte non importé) ; `stats/kappa.py` et son test (référence de `code-n2-01`) retirés de la fixture de `code-n3-01`.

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
- Isolation : la copie est jouée sans bac à sable système (une écriture par chemin absolu n'est pas vue ici, comme pour les scripts de bureau) ; le runner relève `outside_writes`.

## Revue

### Passe 1 (2026-12-21, SHA revu 8599ff6, CI verte)

Base à jour (origin/main ancêtre de la branche, pas de rebase). Second avis (Haiku) repris un par un.

- **Important**, medium, second avis 1 — corrigé : une configuration de pytest posée sous la racine (`tests/pytest.ini`, `tests/setup.cfg`) était lue (prouvé : `--deselect` d'un test caché passait). pytest reçoit désormais `-c` vers la configuration de la tâche (ou un `pytest.ini` vide hors du dossier) et toute configuration ajoutée est retirée à toute profondeur ; tests `test_configuration_posee_plus_bas_ignoree`.
- **Important**, medium, second avis 1 (constat 6) — corrigé : `reussi` sur code de retour 0 seul ; prouvé : module qui appelle `pytest.skip` ou `pytest.xfail` (« 2 skipped ») et `os._exit(0)` à l'import donnaient `reussi`. Verdict lu dans un rapport JUnit (`--junitxml` hors du dossier de travail) : au moins un test, aucun échec, erreur ni saut ; tests `test_tests_sautes_ou_xfail_ne_reussissent_pas`, `test_sortie_brutale_a_zero_sans_rapport_echec`. Limite consignée (docstring) : le code du harnais tourne dans le processus de pytest.
- **Important**, medium, second avis 2 — corrigé : `PYTHONPATH` devant `site-packages` ; prouvé : un faux `numpy/` du harnais rendait vert un test caché. Retrait, à la racine et dans `src/`, des modules au nom d'un module de la bibliothèque standard ou d'un paquet de l'environnement (`SHARED_MODULES`), sauf ceux de la tâche ; tests `test_module_qui_masque_une_dependance_retire`, `test_module_de_la_tache_au_nom_de_la_bibliotheque_standard_garde`.
- **Important**, medium, second avis 3 — corrigé : paquet de l'environnement absent → `echec`. Après un passage non vert, tout « No module named » d'un paquet de `SHARED_MODULES` (sortie et rapport JUnit, la collecte ne l'écrit qu'au rapport avec `--tb=no`) est rejoué par `python -I -c "import <paquet>"` : échec → `CodeEnvironmentError`. Remplace le test trop large sur « No module named pytest ». Un module du projet introuvable reste `echec` ; tests `test_dependance_absente_de_l_environnement_erreur_du_banc`, `test_pytest_absent_de_l_environnement_erreur_du_banc`.
- **Important**, medium, second avis 4 — corrigé : `cvss`, `httpx` (nouvelle `code-n3-02`) et `pydantic` dans l'extra `dev` (versions installées le 2026-12-21) ; `numpy`, `scipy`, PyYAML sont déjà dans `requirements.txt`. Les 24 preuves fixture → `echec`, référence → `reussi` tournent en CI.
- **Important**, medium, second avis 5 — corrigé (décision de l'orchestrateur) : `code-n1-03` et `code-n3-02` remplacés (section Substitutions), et la règle étendue a aussi retiré `scoring/answer.py` de la fixture de `code-n2-01` et `stats/kappa.py` (avec son test) de celle de `code-n3-01`. Test du dépôt `test_aucune_tache_ne_contient_la_solution_d_une_autre_du_meme_depot` (chemins relatifs et contenu).
- **Nit**, low, second avis 7 — rejeté : non reproduit. Sans `PYTHONUTF8`, un message d'échec ou un avertissement hors cp1252 (`−`, `→`) ne fait pas d'INTERNALERROR (essai réel) ; forcer `PYTHONIOENCODING=utf-8` se propage aux sous-processus des tests et casse la référence de `code-n1-04` (sortie du contrôle relue en cp1252).
- **Nit**, low, second avis 8 — rejeté pour `.gitattributes` (hors `fixture/`, l'empreinte normalise déjà les fins de ligne en `\n`, contrat § 2) ; reporté pour `.pytest_cache` dans `task_hash` (le vérificateur ne joue jamais pytest dans le dossier de la tâche, `-p no:cacheprovider` ; l'exclusion touche le contrat § 2 partagé).
- **Nit**, low, second avis 9 — vérifié : `requirements-code-env.txt` installé réellement (uv, Python 3.14.8) : pyyaml 6.0.5, pydantic 2.14.4, cvss 3.6, numpy 2.5.5, scipy 1.18.1, pytest 9.2.0, ruff 0.17.8, httpx 0.29.0.
- **Nit**, low, second avis 10 — corrigé : consigne de `code-n3-04` précisée (`recover_orphans() -> int`, tous runs confondus, idempotente).
- Complexité : 0 constat (structures bornées par la tâche).

### Passe 2 (2026-12-21, SHA revu a65fd54, CI verte)

Branche rebasée sur origin/main (eaed9ad, 11.7 fusionnée) sans conflit, 3 commits sur 3 ; les noms privés de `verifiers.py` importés par le runner sont intacts. Le SHA rebasé n'a pas eu de run propre : CI de ebc84cc (même contenu avant rebase) verte, 3 512 tests, 7 sautés contre 6 sur main (l'écart, le test du paquet absent qui sautait, est corrigé ci-dessous) : les 24 preuves y tournaient. Après les correctifs, branche rebasée à nouveau sur origin/main (63446fa, 11.8 fusionnée) sans conflit, 5 commits sur 5 ; CI du SHA rebasé d90749b (correctifs compris) verte : 3 594 tests, 6 sautés, aucun des 24 preuves ni du test du paquet absent (premier run rouge, corrigé : `__pycache__` des RECORD de pip pris pour un module dans le nouveau test). Relu : `git range-diff` de 8599ff6..ebc84cc, vérificateur, tests, `pyproject.toml`, `requirements-code-env.txt`, `code-n1-03` et `code-n3-02`.

- **Important**, medium, relecture — corrigé : `httpx` (ajouté en passe 1 pour `code-n3-02`) et ses dépendances (`httpcore`, `h11`, `anyio`, `certifi`, `idna`) manquaient à `SHARED_MODULES`. Prouvé : un `httpx.py` posé à la racine du dossier de travail de `code-n3-02` passait devant le vrai (référence + faux `httpx` : `echec`, « code de retour 3 » ; un faux plus habile pouvait rendre les tests verts), et un `httpx` absent de l'environnement donnait `echec` au lieu d'une erreur du banc. Ajoutés ; test `test_modules_de_l_environnement_partage_tous_proteges` (fermeture des dépendances de `requirements-code-env.txt` lue dans les métadonnées installées, échouait avant) ; `test_module_qui_masque_une_dependance_retire` importe désormais le module masqué (avant, `yaml.py` et `numpy/` n'étaient importés par aucun test : le cas ne prouvait rien) et couvre `httpx.py`, `src/h11.py`.
- **Important**, medium, relecture — corrigé : un module ajouté par le harnais dans `tests/` (dossier sans `__init__.py`, mis en tête de `sys.path` par pytest) masquait celui du projet. Prouvé : `mod.py` faux laissé, copie juste posée en `tests/mod.py` : `reussi`. Tout fichier ajouté en zone protégée (`is_protected` : dossier `tests/`, `test_*.py`) et absent de la tâche est retiré de la copie (jamais joué de toute façon) ; test `test_module_juste_pose_dans_tests_ne_masque_pas_le_module_faux`.
- **Important**, medium, relecture — corrigé : `test_dependance_absente_de_l_environnement_erreur_du_banc` sautait dès que `cvss` est installé, donc toujours en CI depuis la passe 1 (extra `dev`) : le chemin `CodeEnvironmentError` n'était plus joué. Il tourne maintenant sur un venv nu qui voit le `site-packages` des tests par un `.pth` et refuse `cvss` par un chercheur d'import (frontière externe : l'environnement partagé), lu aussi sous `python -I`.
- **Important**, medium, consigne de l'orchestrateur — corrigé : le script de construction des tâches n'existait que dans un dossier temporaire. Versionné (`scripts/`, hors `agents/` : `code_hash` inchangé), chemins des clones paramétrables (`--sources`, `$QUALITY_BENCH_CODE_SOURCES`, défaut : parent du dépôt), sortie paramétrable, rien à l'import ; reconstruction comparée : identique octet pour octet (159 fichiers). Guide : « Reconstruire les tâches ».
- Vérifié sans constat : `-c` vers `pyproject.toml` de la tâche et `tests/conftest.py` de `code-n3-04` toujours chargé (preuve référence → `reussi` verte) ; configurations et `conftest.py` intrus retirés à toute profondeur, ceux de la tâche remis ; verdict JUnit (un rapport absent à code 0 donne `echec`, un échec d'écriture du rapport par le banc finit en INTERNALERROR, code 3, cas non atteignable ici : dossier `tmp` du banc) ; module du projet introuvable → `echec` ; dossier de travail et `task_dir` intacts ; le runner (11.7) convertit toute exception du vérificateur en `bench_error`. `code-n1-03` : un fichier, cause donnée, test fourni nommé ; `code-n3-02` : trois modules, contrat complet (tout nom requis par les tests cachés : `Artefact`, `charger`, `par_nom`, `par_role`, `chemin`, `telecharger`, `installer`, `generer`, `subprocess.run`), aucun nom de test caché, `LICENSE` (MIT, Apache-2.0) et `PROVENANCE.md` complets, aucune marque ni donnée client, transport httpx injecté (aucun réseau) ; règle de non-recouvrement couvre les 12 tâches. `cvss==3.6`, `httpx==0.29.0`, `pydantic==2.14.4` installés réellement (uv, extra `dev`).
- **Nit**, low, relecture — noté : la consigne de `code-n3-02` décrit l'implémentation presque ligne à ligne (appel exact de `httpx.Client`, argv de `cyclonedx_py`) ; nécessaire puisque les tests cachés vérifient ces appels, mais la tâche mesure plus le respect d'un contrat que la conception. Non bloquant.
- Complexité : 0 constat.

### Passe 3 (2026-12-21, SHA revu 4bc7a35, CI verte)

Base à jour (origin/main 63446fa ancêtre, pas de rebase). Relu : `git range-diff` depuis a65fd54 (3c9c0ad, d90749b, 4bc7a35), vérificateur, tests, `scripts/`. `tests/test_agents_tasks_code.py` local : 86 passés, 0 sauté.

- Vérifié sans constat : aucun module neuf exigé n'est retiré. Sur les 12 tâches, aucun fichier de `reference/` absent de `fixture/` et `hidden/` n'est en zone protégée ni ne porte un nom de `SHADOWED` (modules neufs de `code-n2-01`, `code-n2-04`, `code-n3-01` à `code-n3-04`, tous sous `src/<paquet>/…`). Aucune consigne ne demande d'ajouter des tests ; un test ajouté par le harnais n'est jamais joué (seuls ceux de `fixture/` et `hidden/` le sont) : le retirer ne change pas le verdict. Les fichiers de données d'un `tests/` de la tâche sont dans `protected`, donc gardés.
- Vérifié sans constat : `SHARED_MODULES` couvre la fermeture des dépendances de `requirements-code-env.txt` lue dans les métadonnées installées (`top_level.txt` ou, sous uv, `RECORD` : `yaml` et `_yaml` de PyYAML, `_pytest`, `pydantic_core` présents) ; test vert en local et en CI.
- Vérifié sans constat : le test du paquet absent n'écrit que sous `tmp_path` (venv, deux `.pth`) ; `.pth` lus sous `-I` (seuls `-E -s` sont impliqués) ; chemin `Scripts/python.exe` sous Windows ; vert sur le runner Windows (CI de ce SHA).
- Vérifié sans constat : `scripts/build_code_tasks.py` n'a aucun chemin personnel (défaut : `$QUALITY_BENCH_CODE_SOURCES` ou parent du dépôt), aucun réseau (`git show` local), aucun effet à l'import hors `sys.path.insert` du dossier `scripts/` ; pas collecté (`testpaths = ["tests"]`, nom sans `test_`).
- **Nit**, low, relecture — noté : la fermeture de `test_modules_de_l_environnement_partage_tous_proteges` est lue dans le venv des tests, pas dans l'environnement partagé, et seules les dépendances directes y sont figées : une installation ultérieure pourrait tirer une dépendance transitive de plus, non protégée. Un paquet présent dans l'environnement partagé mais hors `requirements-code-env.txt` n'est pas non plus protégé ; sans effet, car aucune tâche ne l'importe.
- **Nit**, low, relecture — noté : `build_code_tasks.py --sources` vers un dossier inexistant finit en trace (`iterdir`) plutôt qu'en erreur d'argument ; outil de mainteneur.
- Complexité : 0 constat.
