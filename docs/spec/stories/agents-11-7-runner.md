---
title: 'Banc harnais × SLM, story 11.7 : runner de campagne reprenable, status, agents-sync'
type: 'feature'
created: '2026-12-21'
status: 'review'
route: 'dispatch'
---

# Story 11.7 — Runner, reprise, `status`, `agents-sync`

Story de [`fiche-banc-harnais.md`](../fiche-banc-harnais.md) (7.7), sur le contrat de [`contrat-agents.md`](../contrat-agents.md) § 3 à 8. Guide d'exploitation : [`docs/LANCER-AGENTS.md`](../../LANCER-AGENTS.md).

## Livré

- `agents/runner.py` : `agents-run --campaign <c>` (YAML `slm_quality_bench/campaigns/<c>.yaml`, `kind: agents`), `machine.lock` et verrou de campagne tenus, manifeste bloquant (`ensure_manifest`, lignes sans manifeste refusées), `check_harness_versions` au lancement, reprise par clé, `STOP`, plafond par modèle, synchro en fin de campagne.
- `agents/sync.py` : `agents-sync --campaign <c> [--repo]` vers le clone du dépôt privé de résultats (`$QUALITY_BENCH_RESULTS_REPO`).
- `monitor/agent_status.py` et `monitor/commands.py` : `status` reconnaît `kind: agents` (passages faits/prévus par modèle, verdicts, projection face au plafond, `--json` `qb.agent_status/1`, `--watch`).
- `__main__.py` : deux entrées (`AGENTS_RUN`, `AGENTS_SYNC`). Exemple versionné : `campaigns/agents-bureau-20261222.yaml` (10 harnais, 4 modèles A 4, toutes les tâches de bureau, 3 passages, 24 h).
- Tests : `tests/test_agents_runner.py` (témoin réel et faux harnais `tests/agents_fake_harness.py`, Ollama simulé, deux tâches de bureau réelles copiées, git réel sur un remote nu local).

## Choix (consignés ici et dans la docstring du runner)

1. **YAML dans `campaigns/` avec `kind: agents`**, comme `kind: decision` : hors `agents/`, sinon un nouveau YAML changerait `code_hash` (bloquant) des campagnes en cours. Clés inconnues refusées.
2. **`status` n'importe pas `agents/`** (contrat § 1) : chemins et champs du contrat recopiés dans `monitor/agent_status.py`. Passages prévus lus dans `informative.runs_expected` du manifeste (`null` avant le premier lancement).
3. **Ordre de jeu** : modèle, passage, tâche, harnais ; un modèle arrêté par son plafond garde une couverture égale des harnais et des tâches.
4. **Plafond (A 6)** : durée cumulée (`wall_s`, reprises comprises) ou projection `cumul / faits × prévus` dès 6 passages ; au-delà de `model_cap_h`, modèle arrêté, journalisé, campagne qui continue au modèle suivant. Recalculé depuis les lignes à chaque reprise (aucun état de plus).
5. **Seuil d'erreurs du banc** (choix 1 du contrat, laissé à 11.7) : `bench_error_limit` (5) `bench_error` d'affilée écartent le modèle pour la session ; ses passages manquants sont rejoués à la reprise.
6. **`OLLAMA_CONTEXT_LENGTH`** : refus si l'environnement du runner porte une autre valeur que 16 384 (sa présence n'est pas exigée : le runner ne lance pas Ollama, sa propre variable ne dit rien du serveur) ; puis `/api/ps` lu après chaque passage et **avant l'écriture de sa ligne** : un `context_length` différent arrête la campagne (`RunnerError`, code 1) sans écrire le passage, rejoué à la reprise (ses lignes de requêtes restent, choix 10). Le precheck (11.9) reste le contrôle avant campagne.
7. **`outside_writes`** : état (taille, mtime) avant et après le passage sous le dossier des passages de la campagne, les dossiers de tâches (dépôt et racine privée, `__pycache__` exclus) et les dossiers `watch` du YAML, hors `work/`, `config/` et `harness.log` du passage ; création, modification et suppression comptent. `watch` non vide entre au bloc bloquant du manifeste (`blocking.watch`, champ facultatif omis sinon) : il change les verdicts.
8. **Erreurs du banc** : préparation, lancement ou relevé en échec, requête sans réponse de l'amont (`http_status` nul au relais : Ollama injoignable), requête rendue en 5xx par Ollama (panne du processus du modèle, mémoire), relevé du trafic en échec sans trafic vu, vérificateur qui lève → `invalide`/`bench_error`, jamais `echec`. Un 4xx (requête mal formée par le harnais) reste au harnais. Limite : un 500 d'Ollama sur un gabarit qui casse sur une requête du harnais compterait aussi en erreur du banc (visible au compte des `bench_error`, jamais caché en `echec`).
9. **Limite « données cachées lisibles »** : champ facultatif `task_path_seen` (journal complet du harnais qui cite le dossier de la tâche ou une racine de tâches, sans casse ni distinction de séparateur), journalisé, sans invalider. Second champ facultatif `requests_in_flight`. Écrits au contrat § 4 (choix 11 : pas de changement de version).
10. **Requête déjà écrite** (passage rejoué après un arrêt brutal entre une ligne de requête et la ligne de passage) : la ligne de la tentative interrompue garde sa clé, la nouvelle n'est pas écrite (avertissement), elle reste comptée au bilan du passage.
11. **`agents-sync`** : fichiers de premier niveau `*.json`, `*.jsonl`, `*.md` du dossier de campagne (JSONL coupé à la dernière ligne complète), commit limité à `agent-campaigns/<c>/`, push `HEAD:main` ; dépôt du banc, adresse de push de `origin` qui ne nomme pas `slm-quality-bench-resultats` (autre clone ou worktree du dépôt public) et branche autre que `main` refusés ; verrou dans le dossier git du clone. Codes : 0 (push en échec compris, avertissement), 1, 2.
12. **Version des harnais** lue au lancement pour tous les harnais de la campagne (avant tout passage), puis avant chaque modèle suivant (un harnais mis à jour en cours de campagne l'arrête : `ManifestMismatchError`, code 1), sous l'environnement d'un passage (profil redirigé jetable, proxy piège).
13. **Délai** : celui du `task.yaml` s'il y est écrit, sinon `timeout_s` du YAML de campagne (bloquant), sinon le défaut du type.

## Limites et reports

- Une écriture par chemin absolu hors des racines relevées (profil réel, autre disque) n'est pas vue : pas de relevé du disque entier (coût et bruit d'autres processus). Racines de plus : clé `watch` du YAML.
- La lecture d'une donnée cachée par un harnais n'est vue que si son journal cite le chemin ; `requests.jsonl` ne porte aucun contenu (contrat), il ne peut pas servir à ce contrôle.
- Synchro horaire : tâche planifiée de 11.9.
- Vérification WSL non faite : la CI de tests tourne sous Windows seulement (le lint sous Ubuntu) ; les chemins POSIX du runner (`start_new_session`, `killpg`) ne sont pas exercés.

## Revue

### Passe 1 (2026-12-21, SHA revu 73b516f, CI verte)

CI de 73b516f : job « Qualité du code » rouge, jugé après correctif sur b825eca (CI verte : qualité et tests Windows) (isort 9.0.2 de la CI : ligne vide en trop après les imports de `runner.py`, non vue en local faute de la même version) ; corrigé avec `isort==9.0.2`, `black==26.10.1` et `ruff==0.17.1` épinglés comme la CI. Branche déjà à jour d'`origin/main` (pas de rebase). Second avis (Haiku, statique) repris point par point.

- Important, high, second avis 1 : un 5xx d'Ollama relayé n'était pas une erreur du banc (seul `http_status` nul l'était) : un OOM devenait un `echec` du modèle (AD-21). Corrigé : `RequestSink.server_errors` (statut ≥ 500), `bench_error: "Ollama en erreur : n requête(s) en 5xx"` ; 4xx laissé au harnais (Ollama rend 400 sur requête mal formée, 500 sur panne du runner). Tests 500 et 400.
- Important, medium, second avis 2 : `timeout_s` du YAML écrit au manifeste bloquant mais jamais appliqué. Corrigé : `task_timeouts` (délai propre du `task.yaml`, sinon celui de la campagne, sinon celui du type), passé à `RunContext` et à `process.wait`. Tests.
- Important, medium, second avis 3 : passage joué au mauvais contexte écrit comme valide. Corrigé : `/api/ps` contrôlé avant l'écriture de la ligne, passage rejoué à la reprise ; test de reprise. Exiger la variable dans l'environnement du runner : rejeté (le runner ne lance pas Ollama, sa variable ne prouve rien ; `/api/ps` est le contrôle réel, le precheck 11.9 l'autre).
- Important, medium, second avis 4 : `agents-sync` acceptait un autre clone ou un worktree du dépôt public (seul `REPO_ROOT` était refusé) : `runs.jsonl` porte des sorties de modèles (REVIEW § 1). Corrigé : adresse de push de `origin` qui doit nommer `slm-quality-bench-resultats` ; tests sans réseau (refus avant tout push).
- Important, medium, second avis 5 : versions des harnais lues au lancement seulement. Corrigé : relues avant chaque modèle après le premier (10 lancements de `--version` par modèle, négligeable face aux heures d'un modèle) ; test d'un harnais mis à jour entre deux modèles.
- Nit, low, second avis 6 : `read_version` sans proxy piège. Corrigé (`TrapProxy`).
- Nit, low, second avis 7 : `watch` hors du bloc bloquant alors qu'il change `outside_write`. Corrigé (`blocking.watch` si non vide) ; `bench_error_limit`, `sync`, `watch` en `informative` (sans effet sur les verdicts). Test.
- Nit, low, second avis 8 : après le seuil d'erreurs du banc, campagne dite « terminée ». Corrigé : `set_aside` distinct de `capped`, journal « incomplète… rejoués par la même commande » ; code de sortie 0 gardé (arrêt voulu, `status` montre les manquants).
- Nit, low, second avis 9 : ligne de requête en vol au-delà de `DRAIN_S` perdue après fermeture de `requests.jsonl`. Rejeté : le relais se ferme (`_http.close()` coupe les flux en cours, ligne écrite) avant la fermeture du fichier, dans `run()` ; fenêtre résiduelle d'un fil de gestion lent, déjà couverte par `in_flight` (contrat § 8).
- Pre-existing, low, second avis 10 : Goose (Rust, crate `dirs`) peut lire le dossier connu de Windows plutôt que `%APPDATA%` et écrire dans le vrai profil, hors des racines relevées. Adaptateur de 11.5/11.6 ; reporté : vérifier sur un vrai passage Goose qu'aucun fichier n'apparaît sous `%APPDATA%\Block\goose` du vrai profil.
- Second avis 11 (tests manquants) : 5xx, `timeout_s` du YAML, contexte, egress prioritaire sur le relevé en échec ajoutés ; absence de `OLLAMA_CONTEXT_LENGTH` sans objet (point 3 rejeté).
- Nit, low, revue : le runner importe des noms privés de `agents/verifiers.py` (`_CREATE_SUSPENDED`, `_kill_tree`, `_remove_tree`, `_windows_job`) ; la story 11.10 modifie ce fichier en parallèle : à garder à la fusion (non touché ici).
- Complexité : 0 constat (lignes et clés en ensembles, relevé `tree_state` borné au passage courant ; avec `--keep-workdirs`, les dossiers gardés sont reparcourus à chaque passage, mode de diagnostic seulement).

### Passe 2 (2026-12-21, SHA revu 89c5563, CI verte)

Relecture des correctifs de la passe 1 (`git diff 73b516f..89c5563`) ; branche à jour d'`origin/main`.

- Important, medium, revue : `agents-sync` ne lisait que la première adresse de push (`git remote get-url --push`) alors que `git push origin` pousse vers chaque `pushurl` : un second `pushurl` vers le dépôt public passait le contrôle (vérifié avec git). Corrigé : `get-url --push --all`, toutes les adresses doivent nommer `slm-quality-bench-resultats` (lignes, pas de découpe aux espaces : chemins locaux). Test.
- Vérifié sans constat : 5xx suivi de requêtes réussies → `bench_error` (compteur par passage, voulu : panne du processus du modèle) ; 5xx dans un passage `hors_delai` → `bench_error` (priorité § 3, idem avant `egress`/`outside_write`) ; `task_timeouts` appliqué à `RunContext` et `process.wait`, `timeout_s` de campagne au bloc bloquant ; `/api/ps` avant l'écriture, `RunnerError` qui sort de la session (pas de boucle, chaque reprise rejoue le passage puis s'arrête tant que le contexte reste faux) ; versions relues avant chaque modèle (`ManifestMismatchError`, code 1, premier modèle à jouer exempté car lu au lancement) ; `read_version` sous `TrapProxy` ; `blocking.watch` seulement si non vide ; `set_aside` distinct de `capped`. `remote_repo_name` : ssh/https, `.git`, casse, `-public`/`-copie` et `slm-quality-bench` refusés.
- Nit, low, revue : un 500 d'Ollama dû à la sortie du modèle (gabarit, appel d'outil illisible selon la version d'Ollama) compte en `bench_error`, exclu du score ; limite déjà écrite (critère 8). À surveiller au premier passage réel : part des `bench_error` « Ollama en erreur » par modèle.
- Complexité : 0 constat (`server_errors` vidé par passage).
