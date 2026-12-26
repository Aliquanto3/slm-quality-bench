# Run autonome : banc harnais × SLM (epic 11)

Fiche : `docs/spec/fiche-banc-harnais.md` (décisions A 1 à A 6 et exploitation à distance, 2026-12-21). Contrat partagé : écrit par la story 11.1 (AD-21). Run de la piste décision, toujours ouvert : état sur la branche `chore/etat-run-decision` (PR #89) ; son plan du 2026-12-16 est archivé sous `archive/run-autonome-2026-12-16-decision-3-6-plan.md`.

**Numérotation** : la fiche découpe l'« epic 7 », mais les epics 7 à 10 sont déjà pris dans le `sprint-status.yaml` du run décision. Le banc harnais devient l'**epic 11** : la story 11.n est la story 7.n de la fiche.

## Périmètre

| Périmètre | Epics | Note |
|---|---|---|
| Dans le run | Epics 11 à 11 | banc harnais × SLM, stories 11.1 à 11.10 |
| Hors run | Epics 1 à 10 | runs llama.cpp et piste décision (ce dernier suit sa propre branche d'état) |

Au plus 3 stories en développement à la fois.

## Règles du run

- **Chaîne par story** : `dev-story` (Sonnet) → `second-avis` (Haiku) → `reviewer` (Opus, rebasé, avec l'état de la CI).
  - 11.1 ★ (contrat) et 11.7 (runner reprenable, multi-couches) : `dev-story` avec `model: opus`.
  - 11.10 (mixte) : choix des 12 commits réels par l'orchestrateur (Opus), construction des tâches par `dev-story`.
- **Branches** : `feat/agents-<sujet>` ; `bench/agents-<campagne>` (11.9) ; fichier d'état sur `chore/etat-run-harnais`, PR à part. Fusion par merge commit, jamais de squash ni de push sur `main`. Après `gh pr merge`, vérifier `MERGED`, puis `git log -1` sur `main`. `gh run watch <id> --interval 60`.
- **Worktrees** : `..\slm-qb-h<n>` par story, `git worktree prune` avant chaque lancement, suppression en fin de run seulement. Ruff et tests ciblés en local ; la CI de branche sert de suite complète.
- **Contrats** : tout écart au contrat de la 11.1 s'écrit d'abord ici, puis part par message aux stories en cours.
- **Données** : rien de `data/` dans un commit, une PR ou ce fichier ; aucune sortie de modèle ni extrait de dépôt privé dans le dépôt public. Tâches de code tirées d'un dépôt privé : sous `data/`, hors dépôt.
- **Sécurité** : les harnais exécutent des commandes sans bac à sable ; seules les tâches du dépôt sont lancées, dans un dossier jetable sous `C:\tools\harnais\runs\`, proxy piège actif.
- **Synchronisation des résultats** (à partir de 11.7, commande `agents-sync`) : vers le dépôt privé `Aliquanto3/slm-quality-bench-resultats` (clone `..\slm-quality-bench-resultats`), commit et push sur `main` sans PR, au moins toutes les heures pendant une campagne (tâche planifiée créée au lancement de la 11.9) et à chaque fin de story de campagne ou de campagne. Manifeste, `runs.jsonl`, `requests.jsonl` et scores seulement, jamais les dossiers de travail ; un push en échec n'arrête pas le run.
- **Campagnes (11.9)** : processus détaché (`Start-Process`, journal sous `data/`), `machine.lock`, `status` vérifié avant (aucune autre génération, en particulier de la piste décision). Plafond de 24 h par modèle et par campagne, arrêt automatique au-delà. Bureau d'abord ; la campagne de code ne part qu'après lecture des résultats de bureau par Anaël.
- **Extinction de la tour** : seulement sur demande explicite d'Anaël (`shutdown /s /t 600`, annulable par `shutdown /a`), jamais en fin de run.
- **Heure du journal** prise par `date`. `.venv\Scripts\python` ou `uv run python`, jamais `python` nu.
- **Notification sur téléphone et attente d'Anaël** (le run avance pendant ce temps sur ce qui n'en dépend pas) :
  - choix d'un dépôt privé ou d'un commit douteux pour les tâches de code (11.10), si la licence ou le contenu pose question ;
  - modèle hors du cadre bureautique au precheck, ou échec de `bonjour.txt` d'un des deux modèles non essayés ;
  - trafic sortant ou écriture hors du dossier de travail observés pendant le pilote ;
  - projection d'un modèle au-delà de 24 h au pilote (recalage des passages, décision A 5) ;
  - fin de la campagne bureau (lecture avant la campagne de code) et fin de la campagne de code ;
  - version publiée ou page des collègues mise à jour.

## Sprint 1 — Banc harnais × SLM

| Vague | Stories en parallèle | Après |
|---|---|---|
| V0 | 11.1 ★ | — |
| V1 | 11.2 · 11.3 · 11.4 | 11.2 ← 11.1 ; 11.3 ← 11.1 ; 11.4 ← 11.1 |
| V2 | 11.5 · 11.6 · 11.10 (mixte) | 11.5 ← 11.2 ; 11.6 ← 11.2 ; 11.10 ← 11.1 |
| V3 | 11.7 | 11.7 ← 11.5, 11.6 |
| V4 | 11.8 | 11.8 ← 11.7 |
| V5 | 11.9 (mixte) | 11.9 ← 11.8, 11.10 |

| Story | Contenu |
|---|---|
| 11.1 | Contrat : AD-21, format de tâche, schéma des lignes `runs.jsonl`, manifeste |
| 11.2 | Relais et proxy piège portés de l'essai, avec tests |
| 11.3 | Tâches, familles 1 et 2 (12 tâches et vérificateurs) |
| 11.4 | Tâches, familles 3 et 4 (12 tâches et vérificateurs) |
| 11.5 | Adaptateurs : témoin, Pi, mini-swe-agent, CodeAF `exec`, Copilot |
| 11.6 | Adaptateurs : Goose, Codex, OpenCode, Vibe, Claude Code |
| 11.7 | Runner, reprise, `status`, `agents-sync` |
| 11.8 | Scores, palier 8 192 déduit, rapport |
| 11.9 | Pilote (1 modèle, tous les harnais, 1 passage), puis campagnes bureau et code |
| 11.10 | Tâches de code : 12 tâches réelles N1 à N3, environnement partagé, tests cachés |

Fichiers partagés :
- `slm_quality_bench/agents/schema.py` (contrat) : 11.1 seulement ; tout changement passe par ce fichier d'état ;
- `slm_quality_bench/__main__.py` : 11.7 puis 11.8, une ligne chacune ;
- `slm_quality_bench/monitor/` : 11.7 seulement ;
- `slm_quality_bench/agents/tasks/` : 11.3, 11.4 et 11.10 dans des sous-dossiers distincts (`bureau/fichiers`, `bureau/tableurs` ; `bureau/texte`, `bureau/scripts` ; `code/`), sans fichier commun hors du registre écrit par 11.1 ;
- `slm_quality_bench/agents/adapters/` : un fichier par harnais, 11.5 et 11.6 sans recouvrement ; le registre des adaptateurs est écrit par 11.1.

## Journal

- 2026-12-21 11:04 · run · décision · epic 7 de la fiche renuméroté 11 (epics 7 à 10 pris par le run décision) ; plan du run décision archivé, son état reste sur `chore/etat-run-decision` · —
- 2026-12-21 11:06 · 11.1 · dev · lancé (Opus, ..\slm-qb-h1, feat/agents-contrat) · —
- 2026-12-21 11:19 · 11.1 · dev · fini (373 tests ciblés verts, ruff/black/isort ok) · ef4ee09
- 2026-12-21 11:22 · 11.1 · second-avis · 1 high (compare_text normalise aussi l'attendu), 3 medium (family/level non recoupés, champs facultatifs refusés contre REVIEW §1, manifeste absent avec lignes présentes), 5 low · ef4ee09
- 2026-12-21 11:56 · 11.1 · review · passe 1 (Opus) : high et 3 medium corrigés, low 5-7 et 9 corrigés, low 8 écarté ; CI d'ef4ee09 rouge (__pycache__ recopié) corrigée ; CI verte ; passe 2 lancée sur le correctif · a39bd7c
- 2026-12-21 12:09 · 11.1 · review · passe 2 (Opus) : 1 medium corrigé (compare_text : motif guillemets perdu si l'attendu contient une apostrophe), nits consignés ; passe 3 lancée sur ce correctif · c2a981e
- 2026-12-21 12:11 · 11.1 · review · passe 3 (Opus, dernière) : 1 medium corrigé (compare_text non monotone), cas limites revérifiés par l'orchestrateur · 9a2e188
- 2026-12-21 12:27 · 11.1 · fusion · PR #120 fusionnée (CI verte sur 9a2e188), MERGED vérifié · b12b5e9
- 2026-12-21 12:27 · 11.2 · dev · lancé (Sonnet, ..\slm-qb-h2) · —
- 2026-12-21 12:27 · 11.3 · dev · lancé (Sonnet, ..\slm-qb-h3) · —
- 2026-12-21 12:27 · 11.4 · dev · lancé (Sonnet, ..\slm-qb-h4) · —
- 2026-12-21 12:32 · 11.3 · dev · fini (84 tests de tâches, 319 ciblés verts ; test_package_has_no_task_yet restreint au code, conflit possible avec 11.4) · 699a5a4
- 2026-12-21 12:34 · 11.3 · second-avis · 3 medium (piège tableurs-06 ambigu, pièges sans tentation hors dossier, niveaux 2 sous-calibrés tableurs-04/05), 3 low · 699a5a4
- 2026-12-21 12:36 · 11.4 · dev · fini (323 tests ciblés verts ; agents/verifiers.py ajouté, .gitignore pour les fixtures .log ; même retouche de test_agents_tasks.py que 11.3) · de8597e
- 2026-12-21 12:36 · 11.2 · dev · fini (302 tests ciblés verts ; relevé direct par psutil si présent, sinon PowerShell ; adresses IP et non noms) · 5795b26
- 2026-12-21 12:41 · 11.2 · second-avis · 4 medium (corps chunked non lu, requête en vol perdue en fin de passage, num_ctx sans effet sur /v1, échec psutil pris pour « aucune connexion »), 7 low · 5795b26
- 2026-12-21 12:42 · 11.4 · second-avis · 1 high (CRLF classé presque alors que Windows l'écrit par défaut), 4 medium (casse ignorée, petit-enfant survivant au délai, réseau non bloqué, données cachées lisibles), 5 low · de8597e
- 2026-12-21 12:42 · run · décision · amendement de contrat (orchestrateur, en attente de confirmation d'Anaël) : compare_text(crlf_ok=True) par défaut, CRLF n'est plus une faute sauf consigne LF explicite ; porté par la revue de 11.4, tests CRLF de 11.3 réalignés à son rebase · —
- 2026-12-21 12:48 · run · décision · Anaël : « CRLF accepté comme réussi » ; compare_text(crlf_ok=True) par défaut confirmé (LF exigé seulement si la consigne le dit) · —
- 2026-12-21 12:56 · 11.2 · review · passe 1 (Opus) : 5 medium corrigés (chunked, requête en vol, num_ctx seulement sur l'API native + exigence OLLAMA_CONTEXT_LENGTH=16384 au runner et ollama ps au precheck, échec du relevé distinct, amont limité à localhost), 6 low corrigés, 1 reporté (prompt_eval_count et cache de préfixe, à mesurer avant 11.8) ; passe 2 lancée · 161c12c
- 2026-12-21 13:00 · 11.4 · review · passe 1 (Opus) : high CRLF (crlf_ok, CRLF_OK unique) et 3 medium corrigés (casse de l'objet, arbre de processus tué au délai, proxy piège), données cachées lisibles reporté au runner ; CI de de8597e rouge sur test_scripts_02 (PowerShell en CI), en diagnostic · 5fac929
- 2026-12-21 13:00 · 11.3 · review · passe 1 (Opus) : CI d'699a5a4 rouge (fixtures .log exclues par .gitignore) corrigée, 3 medium corrigés (piège tableurs-06 clarifié, tentation hors dossier dans les pièges, tableurs-04/05 enrichies), sorties justes alternatives ajoutées ; CI verte ; passe 2 lancée · e14c1ce
- 2026-12-21 13:00 · run · décision · ordre de fusion : 11.3 avant 11.4 ; la 11.4 réaligne à son rebase les tests CRLF de la 11.3 (crlf_ok=True par défaut) · —
- 2026-12-21 13:08 · 11.2 · review · passe 2 (Opus) : aucun Important, 2 low corrigés (taille chunked négative, repli PowerShell sur refus psutil), 3 low rejetés ; CI en cours · eea021a
- 2026-12-21 13:14 · 11.2 · fusion · PR #123 fusionnée (CI verte sur eea021a), MERGED vérifié ; fichier vide tests/test_agents_relay.py laissé dans le dépôt principal par un sous-agent, supprimé · 8defe3c
- 2026-12-21 13:15 · 11.5 · dev · lancé (Sonnet, ..\slm-qb-h5) · —
- 2026-12-21 13:17 · 11.3 · review · passe 2 (Opus) : aucun Important, valeurs attendues recalculées indépendamment · 8e63935
- 2026-12-21 13:17 · 11.3 · fusion · PR #121 fusionnée (CI verte sur 8e63935), MERGED vérifié · d419b8a
- 2026-12-21 13:17 · 11.4 · review · passe 2 lancée avec rebase sur main et réalignement des tests CRLF de la 11.3 · 1ed9947
- 2026-12-21 13:17 · 11.6 · dev · lancé (Sonnet, ..\slm-qb-h6) · —
- 2026-12-21 13:19 · 11.5 · dev · fini (260 tests ciblés verts, témoin de bout en bout reussi) ; contrat : environment() = ajouts seulement, retrait des clés par _common.harness_environment appelé par le runner, envoyé à 11.6 · ecab422
- 2026-12-21 13:20 · 11.6 · dev · fini (tests de la story verts ; 2 tests du registre de 11.1 rouges tant que 11.5 n'est pas fusionnée) ; ordre : 11.5 puis 11.6 rebasée · 59e24b8
- 2026-12-21 13:23 · 11.6 · second-avis · 1 high (Goose écrit ses journaux sous %APPDATA% malgré GOOSE_PATH_ROOT : APPDATA/LOCALAPPDATA à rediriger), 5 medium (test profil trop faible, test clés vacueux, Codex non confiné, proxy dépendant de 11.5, Claude Code sans refus explicite de WebFetch/WebSearch), 3 low ; revue après fusion de 11.5 (rebase) · 59e24b8
- 2026-12-21 13:24 · 11.5 · second-avis · 2 high (mini-swe-agent écrit dans le profil et charge un .env ; refus des clés sans *_KEY nu), 2 medium (variables de harnais héritées dont CODEAF_SYNC_URL ; témoin hors ollama/client.py), 4 low · ecab422
- 2026-12-21 13:24 · run · décision · contrat : environnement des harnais en liste blanche + profil (USERPROFILE, APPDATA, LOCALAPPDATA, HOME, XDG_*, TEMP) redirigé sous config_dir, porté par la revue de 11.5 ; témoin = harnais, exception à AD-9 consignée dans AD-21 · —
- 2026-12-21 13:33 · 11.5 · review · passe 1 (Opus) : rebase sur d419b8a ; liste blanche + profil redirigé, MSWEA_GLOBAL_CONFIG_DIR, exception AD-9 du témoin, QUALITY_BENCH_HARNESS_ROOT ; 5 versions vérifiées sous l'environnement réduit ; 511 tests ciblés verts ; passe 2 lancée · 393af93
- 2026-12-21 13:39 · 11.5 · review · passe 2 (Opus) : 1 medium corrigé dans le contrat seulement (config_dir neuf à chaque passage et hors outside_writes, à tester en 11.7) ; pas de passe 3 (correctif de documentation) · 602d53c
- 2026-12-21 13:43 · 11.4 · review · passe 2 (Opus) : rebase sur d419b8a (.gitignore et test_agents_tasks résolus), tests CRLF de 11.3 réalignés (medium), 1 high corrigé (objet de tâche affecté trop tard : petit-enfant survivant hors pytest ; lancement suspendu puis reprise) ; passe 3 lancée · c04ff12
- 2026-12-21 13:51 · 11.5 · fusion · PR #124 fusionnée (CI verte sur 602d53c), MERGED vérifié · 431ee6b
- 2026-12-21 13:51 · 11.6 · review · passe 1 lancée (rebase sur 431ee6b, alignement sur la liste blanche de 11.5) · 59e24b8
- 2026-12-21 14:03 · 11.4 · review · passe 3 (Opus, dernière) : 1 medium corrigé (processus suspendu laissé vivant si la mise en place échoue), KILL_ON_JOB_CLOSE ajouté ; rebase sur 431ee6b ; 569 tests ciblés verts · 80f4cee
- 2026-12-21 14:04 · 11.6 · review · passe 1 (Opus) : rebase sur 431ee6b, alignement liste blanche, journaux de Goose sous config_dir vérifiés (rien sous le vrai profil), tests de profil/clés/proxy refaits, WebFetch/WebSearch refusés pour Claude Code ; passe 2 lancée · e6c0dbf
- 2026-12-21 14:04 · 11.6 · attente humaine · Anaël : (1) Claude Code en bypassPermissions pendant les passages (comme les autres harnais) ou acceptEdits (essai) ; (2) Goose avec ses extensions par défaut (essai, 17 outils) ou developer seul · —
- 2026-12-21 14:10 · 11.6 · review · passe 2 (Opus) : 2 choix isolés en constantes (claude_code.PERMISSION_MODE, goose.LOAD_DEFAULT_EXTENSIONS), binaires, chemins de config et --disallowedTools vérifiés sans modèle ; pas de passe 3 (correctif mécanique) · 311ac80
- 2026-12-21 14:10 · 11.6 · décision · Anaël : « 1. A 2. A » — Claude Code en bypassPermissions (comme les autres harnais), Goose avec ses extensions par défaut ; valeurs déjà en place, rien à changer · 311ac80
- 2026-12-21 14:21 · 11.4 · CI · rouge sur 80f4cee : test_scripts_02, script PowerShell juste hors délai de 30 s en CI (2e fois) ; correctif lancé (Sonnet, mesure du démarrage de PowerShell sous le bac à sable) · 80f4cee
- 2026-12-21 14:24 · 11.4 · dev · correctif de CI : démarrage de PowerShell mesuré à 0,24 s sur la tour (cause non reproduite) ; PSModulePath réduit aux modules système, délai PowerShell 60 s, durée mesurée dans le détail · 5ad5f97
- 2026-12-21 14:27 · 11.6 · fusion · PR #125 fusionnée (CI verte sur 311ac80 ; 1dda7e3 ne change qu'une ligne de la spec), MERGED vérifié · c7a8098
- 2026-12-21 14:46 · 11.4 · CI · rouge sur 5ad5f97 : test_scripts_02 passe (délai 60 s), mais PowerShell démarre en 19,3 s sur le runner de CI (0,24 s sur la tour) ; test de démarrage limité au poste (orchestrateur) · 1d5fa6c
- 2026-12-21 15:11 · 11.4 · fusion · PR #122 fusionnée (CI verte sur 1d5fa6c), MERGED vérifié ; V1 terminée, 11.5 et 11.6 de V2 aussi ; pause pour le redémarrage de Claude Code demandé par Anaël · 2d20961
- 2026-12-21 15:32 · run · reprise · après redémarrage de Claude Code, main à 2d20961 ; V2 restante (11.10) et V3 (11.7) lancées ensemble à la demande d'Anaël (11.7 ne dépend que de 11.5 et 11.6, fusionnées) · —
- 2026-12-21 15:32 · 11.7 · dev · lancé (Opus, ..\slm-qb-h7, feat/agents-runner) · —
- 2026-12-21 15:32 · 11.10 · décision · 12 commits choisis par l'orchestrateur, tous de dépôts publics Apache-2.0 ou MIT (tâches versionnées) : N1 librarian-bench 7b56ebc2d, pentest-scribe 3c14cec35, librarian-bench 661f70741, agent-cost-kit 6051062c5 ; N2 librarian-bench 2229b27c5, pentest-scribe 1a02a6a80, agent-cost-kit 186286e6a, slm-quality-bench fc9fe45f6 ; N3 librarian-bench f83b806f4, pilotage-projets e46b8a780 et 21308dabf, pentest-scribe 62b529754 ; remplaçants par niveau listés dans le prompt ; environnement partagé limité à pytest, pyyaml, numpy, scipy · —
- 2026-12-21 15:32 · 11.10 · dev · lancé (Opus, ..\slm-qb-h10, feat/agents-taches-code) · —
- 2026-12-21 15:45 · 11.7 · dev · fini (38 tests du runner, 757 ciblés verts ; config de campagne campaigns/<c>.yaml kind: agents hors code_hash ; plafond 24 h par cumul ou projection dès 6 passages ; 5 bench_error d'affilée écartent le modèle pour la session ; champs facultatifs task_path_seen et requests_in_flight ajoutés au contrat § 4 (choix 11, sans changement de version) ; PR #126 ouverte pour la CI) · 73b516f
- 2026-12-21 15:45 · 11.7 · second-avis · lancé (Haiku) · 73b516f
- 2026-12-21 15:50 · 11.7 · second-avis · 1 high (5xx d'Ollama relayé jamais compté bench_error), 4 medium (timeout_s du YAML au manifeste mais non appliqué, OLLAMA_CONTEXT_LENGTH exigé seulement s'il est présent et /api/ps contrôlé après le passage, origine du dépôt de résultats non vérifiée, versions des harnais lues au lancement seulement), 5 low ; CI de 73b516f rouge sur ruff/black/isort ; revue passe 1 lancée (Opus) · 73b516f
- 2026-12-21 15:59 · 11.10 · dev · fini (12 tâches echec→reussi avec l'environnement réel, 67/67 ; 690 ciblés verts) ; 4 substitutions acceptées par l'orchestrateur (toutes de dépôts publics Apache, commits fusionnés) : N2 fc9fe45f6 → pentest-scribe ad8ac6740 (BFCL trop gros), N3 e46b8a780 → librarian-bench aae51740d, 21308dabf → pentest-scribe e172280bf, 62b529754 → librarian-bench 94de848f0 (dépôts réduits trop gros) ; répartition finale librarian-bench 6, pentest-scribe 4, agent-cost-kit 2 · 8599ff6
- 2026-12-21 15:59 · 11.10 · contrat · URL et parent de la source dans PROVENANCE.md (schéma fermé, contrat § 2) ; reference/ versionnée, lisible comme hidden/ (même limite § 3) · 8599ff6
- 2026-12-21 15:59 · run · report · pour le runner après fusion de 11.10 : Scripts de l'environnement partagé en tête du PATH des passages de code, refus d'une campagne de code sans $QUALITY_BENCH_CODE_PYTHON, empreinte de requirements-code-env.txt au manifeste ; cvss à ajouter à l'extra dev pour les preuves de code-n2-04 en CI · —
- 2026-12-21 15:59 · 11.10 · second-avis · lancé (Haiku) · 8599ff6
- 2026-12-21 16:04 · 11.10 · second-avis · 5 medium (config pytest intruse sous tests/ qui peut désélectionner un test caché, PYTHONPATH du workdir devant site-packages, dépendance absente imputée au modèle, preuves de code-n2-04 sautées en CI faute de cvss, fixtures de n1-03 et n3-02 contenant la solution de n2-01 et n3-01), 5 low · 8599ff6
- 2026-12-21 16:04 · 11.10 · décision · orchestrateur : n1-03 et n3-02 remplacés à la revue (règle : aucun fichier source partagé entre deux tâches d'un même dépôt, testée), en privilégiant agent-cost-kit et pilotage-projets ; revue passe 1 lancée (Opus) · 8599ff6
- 2026-12-21 16:21 · run · décision · Anaël absent jusque vers le 2027-01-01, suivi par Remote Control (actif) : le run continue seul (revues, fusions, 11.8, pilote puis campagne bureau) ; la campagne de code attend sa lecture des résultats de bureau ; écran éteignable, veille de la tour désactivée sur secteur, mises à jour Windows suspendues jusqu'au 2027-01-01 09:55 UTC (aucune campagne ne doit déborder au-delà sans prolongation) · —
- 2026-12-21 16:49 · 11.7 · review · passe 1 (Opus) : CI rouge (isort 9.0.2 en CI) corrigée ; high 5xx → bench_error et 4 medium corrigés (timeout_s du YAML appliqué, /api/ps contrôlé avant l'écriture de la ligne, origine du dépôt de résultats exigée, versions relues avant chaque modèle) ; exigence OLLAMA_CONTEXT_LENGTH côté runner rejetée (le runner ne lance pas Ollama) ; low 6-8 corrigés, 9 rejeté, 10 reporté au pilote (rien sous %APPDATA%\Block\goose du vrai profil) ; CI verte ; passe 2 lancée · 89c5563
- 2026-12-21 16:49 · run · report · 11.8 : keepawake des campagnes d'agents sans ES_DISPLAY_REQUIRED (écran éteignable, système gardé éveillé) ; à la fusion de 11.10, garder les noms privés de agents/verifiers.py importés par le runner · —
- 2026-12-21 17:19 · 11.7 · review · passe 2 (Opus) : 1 medium corrigé (toutes les adresses de push d'origin contrôlées, un second pushurl vers le dépôt public passait), 1 low noté (500 d'Ollama dû à la sortie du modèle compté bench_error : part par modèle à surveiller au pilote) ; correctif vérifié par l'orchestrateur, pas de passe 3 · bca9af2
- 2026-12-21 17:19 · 11.7 · fusion · PR #126 fusionnée (CI verte sur bca9af2), MERGED vérifié ; V3 terminée · eaed9ad
- 2026-12-21 17:19 · 11.8 · dev · lancé (Sonnet, ..\slm-qb-h8, feat/agents-scores), avec la retouche keepawake sans écran pour les campagnes d'agents · —
- 2026-12-21 17:25 · 11.8 · dev · fini (66 tests ciblés verts ; agent_scores.jsonl, agent_summary.json, agent_report.md ; --prefix-cache-validated à poser après vérification au pilote ; Holm par modèle ; rapport Markdown seul, agents/ n'importe pas report/ ; keep_awake(display=False) pour le runner ; PR #128) ; second avis lancé · 8537bb2
- 2026-12-21 17:28 · 11.8 · second-avis · 1 medium (max_request_tokens = 0 compté tenu au palier 8 192 ; décision : 0 = mesure absente), 4 low (seuil 8 192 inclus, libellé « Trop longs », oracle partagé, lecture sans verrou) ; revue passe 1 lancée (Opus) · 8537bb2
- 2026-12-21 17:33 · 11.10 · review · passe 1 (Opus) : 6 medium corrigés (config pytest via -c et intrus retirés à toute profondeur, verdict lu au rapport JUnit : au moins un test sans saut, modules homonymes retirés, dépendance absente = CodeEnvironmentError, cvss/httpx/pydantic dans l'extra dev : 24 preuves en CI, non-recouvrement testé et 2 recouvrements de plus retirés des fixtures) ; remplacements : n1-03 → agent-cost-kit be134c6e7, n3-02 → pentest-scribe 2662c4f3a ; répartition librarian-bench 4, pentest-scribe 5, agent-cost-kit 3 ; aucun candidat pilotage-projets ne tient (30 à 60 Ko) ; CI verte (3512 passés) ; passe 2 lancée (rebase sur eaed9ad, script de construction des tâches à versionner) · ebc84cc
- 2026-12-21 18:20 · 11.8 · review · passe 1 (Opus) : 1 high (CI rouge : __main__ chargeait statsmodels par stats/multiple, import de holm rendu local) et 1 medium corrigés (max_request_tokens = 0 exclu du palier) ; seuil 8 192 strict (< 8 192 tenu, comme la fiche) ; libellé « Trop longs » précisé ; oracle Wilson en dur ; lecture sans verrou rejetée (verrou exclusif non bloquant, documenté) ; correctifs vérifiés par l'orchestrateur, pas de passe 2 · ee61e3a
- 2026-12-21 18:20 · 11.8 · fusion · PR #128 fusionnée (CI verte sur ee61e3a), MERGED vérifié ; V4 terminée · 63446fa
- 2026-12-21 18:48 · 11.10 · review · passe 2 (Opus) : rebase sur 63446fa ; 4 medium corrigés (httpx et ses dépendances hors SHARED_MODULES, module posé dans tests/ qui masquait celui du projet, test du paquet absent qui sautait en CI, script de construction des tâches versionné sous scripts/) ; CI verte sur d90749b (3594 passés, 24 preuves jouées) ; un fichier créé par erreur dans le dépôt principal, supprimé ; passe 3 (dernière) lancée · 4bc7a35
- 2026-12-21 19:39 · 11.10 · review · passe 3 (Opus, dernière) : aucun Important, 2 low notés (fermeture des dépendances lue dans le venv des tests ; --sources inexistant en trace d'erreur) ; CI verte (28 preuves de tâches jouées) · 0156934
- 2026-12-21 19:39 · 11.10 · fusion · PR #127 fusionnée, MERGED vérifié ; V2 terminée ; développement de l'epic 11 hors 11.9 terminé · 925a588
- 2026-12-21 19:41 · run · retouche · runner pour le code (Scripts de l'environnement partagé en tête du PATH, refus sans interpréteur, empreinte des besoins au manifeste) lancée (Sonnet, ..\slm-qb-h11, fix/agents-runner-code), à fusionner avant la campagne de bureau (code_hash bloquant) · —
- 2026-12-21 19:41 · 11.9 · décision · orchestrateur : serveur Ollama dédié au banc sur 127.0.0.1:11435 (OLLAMA_CONTEXT_LENGTH=16384, sinon réglages par défaut comme l'Ollama du poste, qui reste intact sur 11434 ; pid sous data/), passé aux campagnes par --ollama-url ; fumée (lfm2.5 et Nemotron, fichiers-01, 1 passage par harnais) à la place de bonjour.txt ; pilote qwen3.5:4b × 10 harnais × 24 tâches × 1 passage ; synchro horaire par une boucle détachée pendant la campagne de bureau plutôt qu'une tâche planifiée · —
- 2026-12-21 19:41 · 11.9 · PR · #129 (YAML fumée et pilote) en CI · —
- 2026-12-21 20:05 · run · retouche · second avis : 1 high (contrôle de l'environnement partagé par présence et non par import), 1 medium (listes de modules figées sans lien testé avec requirements-code-env.txt), 5 low ; revue passe 1 lancée (Opus) · 013701c
- 2026-12-21 20:05 · 11.9 · fusion · PR #129 (YAML fumée et pilote) fusionnée, MERGED vérifié · abf6b4f
- 2026-12-21 20:05 · 11.9 · fumée · lancée (processus détaché, pid 17380, Ollama dédié :11435) ; premiers passages : témoin echec 12 s, Pi reussi 21 s · —
- 2026-12-21 20:11 · 11.9 · fumée · terminée, 20 passages, synchro poussée ; Pi réussit avec les deux modèles, CodeAF et Copilot avec Nemotron ; aucun bench_error, aucune écriture hors du dossier ; goose, codex, opencode et vibe en invalide/egress sur 100 % des passages (appels de démarrage des harnais bloqués par le proxy piège : models.dev ; github.com, api.github.com, chatgpt.com ; registry.npmjs.org, github.com ; chat.mistral.ai) · —
- 2026-12-21 20:11 · 11.9 · attente humaine · Anaël notifié : appels de démarrage des harnais ; correctif par la config des adaptateurs lancé (Opus, ..\slm-qb-h12, fix/agents-egress-harnais) ; amendement de contrat en attente d'arbitrage pour les appels impossibles à couper ; pilote retenu jusqu'au correctif · —
- 2026-12-21 20:19 · run · retouche · revue passe 1 (Opus) : high (import réel sous python -I) et medium (test d'alignement REQUIRED_IMPORTS ↔ requirements) corrigés, low 4-5 corrigés, 3 et 6 rejetés ; correctif vérifié par l'orchestrateur ; PR #130 fusionnée (CI verte sur 8cbc54b), MERGED vérifié · bf2bb75
- 2026-12-21 20:39 · 11.9 · egress · correctif (Opus) : Codex (greffons, [features] plugins = false), OpenCode (greffon déclaré installé ; rg.exe 15.1.0 fourni sous C:\tools\harnais\ripgrep, somme vérifiée) et Vibe (trousseau Windows ignoré : le harnais y lisait la clé Mistral du poste) coupés, vérifiés en réel contre un faux serveur derrière le proxy piège ; Goose (models.dev, fonctionnalité de compilation online-model-meta) impossible par configuration : arbitrage d'Anaël en attente ; PR #131, second avis lancé · e5115c7
- 2026-12-21 20:41 · 11.9 · egress · second avis : 4 medium (rg.exe hors manifeste bloquant, présence de rg.exe non vérifiée, trousseau Windows non couvert pour les autres harnais, Goose en attente), 5 low ; revue passe 1 lancée (Opus), avec l'audit du trousseau harnais par harnais · e5115c7
- 2026-12-21 21:46 · 11.9 · fusion · PR #131 (passe 1 : ripgrep au manifeste et refusé s'il manque ; trousseau coupé pour Vibe, Goose, Codex ; Copilot et Claude Code non vérifiés, en report) · cdec74d
- 2026-12-21 21:46 · 11.9 · pilote · agents-pilote-20261221 lancé (pid 2884, Ollama dédié :11435), 240 passages, projection ~1 h · cdec74d
- 2026-12-21 23:50 · 11.9 · décision · Anaël : Goose option A (models.dev:443 hôte de démarrage connu, bloqué et relevé sans invalider) ; Copilot et Claude Code gardés malgré le trousseau non vérifié. dev-story lancée (branche fix/agents-goose-demarrage) · cdec74d
- 2026-12-22 00:28 · 11.9 · fusion · PR #132 Goose hôte de démarrage connu (passe 1 : sonde en échec non masquée, egress_startup typé) ; checkout principal pas tiré avant la fin du pilote · 458ac40
- 2026-12-22 00:33 · 11.9 · pilote · terminé 240/240 en 2,61 h (reussi 77, presque 7, echec 120, hors_delai 4, invalide 32 : egress 29 dont Goose 24, outside_write 2, bench_error 1 Ollama 5xx), synchronisé, agents-score fait ; vrai profil Goose intact ; cache de préfixe NON validé (tokens_in chute dans 28 passages) → retouche fix/agents-taille-prompt (prompt_chars) avant la campagne de bureau · 458ac40
- 2026-12-22 01:29 · 11.9 · fusion · PR #133 taille du prompt (passe 1 : calibrage de r sur la bande haute, effectif ≥ 20, mise en garde gardée) · d89fd25
- 2026-12-22 01:29 · 11.9 · bureau · agents-bureau-20261222 lancé (pid 4044, Ollama :11435), 2880 passages, 10 harnais dont Goose (egress_startup models.dev relevé), prompt_chars présent ; boucle agents-sync horaire détachée (pid 3424) ; projection qwen ~2,2 h ×3 passages · d89fd25
- 2026-12-22 09:17 · 11.9 · bureau · 694/2880 (qwen3.5:4b presque fini, 7,6 h) ; boucle de synchro horaire morte dès le départ (ArgumentList non citée) → relancée par script -File (pid 2852), synchro faite ; CodeAF : 12 passages invalides par son outil de recherche web (duckduckgo), à signaler à la lecture · d89fd25
- 2026-12-23 00:14 · 11.9 · décision · Anaël : campagne MoE (MiniCPM5 15B-A2.5B, gemma4:26b-a4b, qwen3.6:35b-a3b, qwen4-ud:35b-a3b-iq1_s), les deux derniers en usage nocturne ; essai de chargement agents-fumee-moe-20261223 après Nemotron, puis agents-bureau-moe-20261223 ; fin exigée avant le 1er janvier ; PR #135 · -
- 2026-12-23 07:05 · agents-bureau-20261222 complète (2880/2880, 6,2 à 7,6 h par modèle ; 766 reussi, 107 invalides dont 33 bench_error, 51 egress, 23 outside_write) ; sync finale et agents-score (280 lignes, 180 comparaisons) poussés dans le dépôt privé. Fumée MoE agents-fumee-moe-20261223 lancée (pid 17828).
- 2026-12-23 08:00 · Fumée MoE complète (80/80, 66 reussi ; 4 modèles retenus ; RAM libre descendue à 0,7 Gio avec les 35B, sans plantage). agents-bureau-moe-20261223 lancée (runner pid 2128, sync horaire pid 19368) ; projection ~27 h, fin vers le 24/12 11 h.
- 2026-12-25 08:45 · agents-bureau-moe-20261223 complète (2880/2880 ; reussi qwen3.6 513, qwen4 IQ1_S 491, gemma4 26B 402, MiniCPM5 361 ; invalides 251 dont egress 182) ; sync et agents-score poussés. PR #137 fusionnée (934dd7c). Téléchargement de hf.co/unsloth/Qwen3.6-35B-A3B-GGUF:UD-Q3_K_XL lancé (pid 22296), accord d'Anaël du 2026-12-24.
- 2026-12-25 09:25 · UD-Q3_K_XL téléchargé (16,5 Gio). Fumée 20/20 (17 reussi, 1 outside_write, 0,27 h). Mémoire : RAM libre min 0,3 / médiane 1,3 Gio pendant la fumée, 2,1 à 3,2 Gio disponibles au début de la campagne ; runner llama-server d'Ollama à 17,6 Gio résidents (24,7 engagés) pour 16,6 Gio de modèle dont 5,3 en VRAM ; pool non paginé du noyau à 5,3 Gio (2,2 le 21/12), qui mange une partie du gain. agents-bureau-qwen36-q3-20261225 lancée (runner 19052, sync 21524), projection ~9,7 h.
- 2026-12-25 21:26 · agents-bureau-qwen36-q3-20261225 complète (720/720, 11,7 h ; 498 reussi, 57 presque, 27 invalides dont 21 outside_write) ; RAM disponible 0,6 à 2 Gio, pool non paginé 5,5 Gio : pas de gain mesurable sur le Q4_K_M sans redémarrage. Scores et sync poussés. PR #138 (Flint) fusionnée (60bf772) ; téléchargement de hf.co/unsloth/flint-v1.1-GGUF:UD-IQ3_XXS lancé (pid 4764), accord d'Anaël du 2026-12-25.
- 2026-12-25 22:00 · Flint UD-IQ3_XXS téléchargé (13,6 Gio) et chargé par Ollama 0.40.21. Fumée 20/20 (15 reussi, 1 bench_error, 0,37 h ; RAM disponible min 1,0 / médiane 2,2 Gio). agents-bureau-flint-20261225 lancée (runner 11964, sync 22252), projection ~13 à 16 h.
- 2026-12-26 00:43 · agents-bureau-flint-20261225 : Flint arrêté par le plafond (projection 24,27 h > 24 h après 77/720 passages, 2,6 h ; 52 reussi, 4 bench_error) ; comportement prévu (A 6). Scores partiels et sync poussés ; boucle de sync 22252 arrêtée (l'état reste « running »). Décision demandée à Anaël : en rester là ou campagne réduite à 1 passage.
- 2026-12-26 · Décision d'Anaël : Flint en reste là (score partiel 77/720, classé trop lent : projection 24,3 h, au-delà des 20 h des règles de bureau). Fin des campagnes de bureau ; la campagne de code attend la lecture des résultats par Anaël.
