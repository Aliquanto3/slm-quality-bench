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
6. **`OLLAMA_CONTEXT_LENGTH`** : refus si l'environnement du runner porte une autre valeur que 16 384 ; puis `/api/ps` lu après chaque passage, un `context_length` différent arrête la campagne (`RunnerError`, code 1, passage écrit). Le precheck (11.9) reste le contrôle avant campagne.
7. **`outside_writes`** : état (taille, mtime) avant et après le passage sous le dossier des passages de la campagne, les dossiers de tâches (dépôt et racine privée, `__pycache__` exclus) et les dossiers `watch` du YAML, hors `work/`, `config/` et `harness.log` du passage ; création, modification et suppression comptent.
8. **Erreurs du banc** : préparation, lancement ou relevé en échec, requête sans réponse de l'amont (`http_status` nul au relais : Ollama injoignable), relevé du trafic en échec sans trafic vu, vérificateur qui lève → `invalide`/`bench_error`, jamais `echec`.
9. **Limite « données cachées lisibles »** : champ facultatif `task_path_seen` (journal complet du harnais qui cite le dossier de la tâche ou une racine de tâches, sans casse ni distinction de séparateur), journalisé, sans invalider. Second champ facultatif `requests_in_flight`. Écrits au contrat § 4 (choix 11 : pas de changement de version).
10. **Requête déjà écrite** (passage rejoué après un arrêt brutal entre une ligne de requête et la ligne de passage) : la ligne de la tentative interrompue garde sa clé, la nouvelle n'est pas écrite (avertissement), elle reste comptée au bilan du passage.
11. **`agents-sync`** : fichiers de premier niveau `*.json`, `*.jsonl`, `*.md` du dossier de campagne (JSONL coupé à la dernière ligne complète), commit limité à `agent-campaigns/<c>/`, push `HEAD:main` ; dépôt du banc et branche autre que `main` refusés ; verrou dans le dossier git du clone. Codes : 0 (push en échec compris, avertissement), 1, 2.
12. **Version des harnais** lue au lancement pour tous les harnais de la campagne (avant tout passage), sous l'environnement d'un passage (profil redirigé jetable).

## Limites et reports

- Une écriture par chemin absolu hors des racines relevées (profil réel, autre disque) n'est pas vue : pas de relevé du disque entier (coût et bruit d'autres processus). Racines de plus : clé `watch` du YAML.
- La lecture d'une donnée cachée par un harnais n'est vue que si son journal cite le chemin ; `requests.jsonl` ne porte aucun contenu (contrat), il ne peut pas servir à ce contrôle.
- Synchro horaire : tâche planifiée de 11.9.
- Vérification WSL non faite : la CI de tests tourne sous Windows seulement (le lint sous Ubuntu) ; les chemins POSIX du runner (`start_new_session`, `killpg`) ne sont pas exercés.
