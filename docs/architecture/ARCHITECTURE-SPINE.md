---
name: 'Banc de qualité difficile (quality_bench)'
type: architecture-spine
purpose: build-substrate
altitude: feature
paradigm: 'pipes-and-filters : phases découplées par fichiers en ajout seul, noyau fonctionnel et coquille impérative'
scope: 'Banc de qualité difficile pour les SLM locaux de Frugal AI Workbench v1 : jeu de questions, génération Ollama, correction, jugement, statistiques et rapports'
status: final
created: '2026-10-10'
updated: '2026-10-17'
binds: [CAP-1, CAP-2, CAP-3, CAP-4, CAP-5, CAP-6, CAP-7, CAP-8]
sources:
  - ../spec/SPEC.md
  - ../spec/stories.yaml
companions:
  - ../spec/campagne-et-reprise.md
  - ../spec/pistes-et-questions.md
  - ../spec/juge-et-calibration.md
  - ../spec/statistiques.md
  - ../spec/modeles.md
  - ../../AGENTS.md
---

# Architecture Spine — Banc de qualité difficile (quality_bench)

## Design Paradigm

**Pipes-and-filters.** Six commandes, chacune une phase qui ne communique avec les autres **que par fichiers** : `build-set` → `generate` → `judge` → `grade` → `report` (dont `pilot` et `calibrate`). Aucune phase n'en appelle une autre en mémoire, et aucune commande n'en enchaîne plusieurs. Dans chaque phase, un **noyau fonctionnel** (schémas, correcteurs, environnements d'outils, statistiques : fonctions pures, sans I/O) est enveloppé par une **coquille impérative** (HTTP, fichiers, verrous, signaux, veille).

```mermaid
flowchart LR
  SRC[("sources : jeux publics, générateurs, questions privées")] --> SET["build-set"]
  SET -->|"questions.jsonl, tracks.json"| GEN["generate"]
  SET --> JUD["judge"]
  SET --> GRA["grade"]
  OLL[["Ollama 0.40.2 (localhost)"]] <--> GEN
  GEN -->|"generation.jsonl"| JUD
  GEN -->|"generation.jsonl"| GRA
  LOC[["serveur /v1/systemone (localhost)"]] <--> JUD
  CLOUD[["Haiku 5.5, MiMo (réseau)"]] <--> JUD
  JUD -->|"judgment.jsonl"| GRA
  GRA -->|"grading.jsonl"| REP["report, pilot, calibrate"]
  GEN -->|"tokens, durées, warmups"| REP
  JUD -->|"calibration"| REP
  REF[("indices AA datés, ancien banc, étiquettes humaines")] --> REP
  REP --> VERS[("benchmarks/quality (versionné)")]
```

| Couche | Répertoire (sous `slm_quality_bench/`) |
| --- | --- |
| Coquille : CLI | `__main__.py` |
| Coquille : I/O partagée | `common/` (canonique, jsonl, manifeste, verrous, arrêt, veille, chemins, configuration, schémas) |
| Coquille : HTTP Ollama | `ollama/` |
| Coquille : phases | `questions/` (construction du jeu), `generation/`, `judge/`, `report/` |
| Noyau pur | `questions/schema.py`, `envs/`, `grading/`, `stats/` |

## Invariants & Rules

### Sens des dépendances

```mermaid
flowchart TD
  main["__main__"] --> questions & generation & grading & judge & report & common & decision & agents
  report -.->|"section décider ou rédiger (AD-20)"| decision
  generation --> ollama & llamacpp & envs & questions & common
  llamacpp --> common
  grading --> envs & questions & common
  judge --> ollama & llamacpp & questions & common
  decision["decision (AD-20)"] --> ollama & llamacpp & questions & stats & common
  agents["agents (AD-21)"] --> ollama & stats & common
  report --> stats & questions & common
  questions --> common
  questions -.->|"multi_turn.py seul (AD-5)"| envs
  ollama --> common
  envs --> common
  stats["stats (aucun import du paquet)"]
```

Une flèche est une permission d'import ; toute autre est interdite. `generation/` n'importe jamais `grading/`, `judge/`, `stats/`, `report/` ni `questions/importers/`. Les phases se lisent par fichiers, jamais par import. `judge/` importe `llamacpp/` (story F de la piste décision, 2026-12-15) pour lancer et arrêter le `llama-server` d'un juge `systemone` `server: llamacpp` sans dupliquer le lancement, le Job Object ni l'arrêt ; jamais `generation/`.

### AD-1 — Emplacement, isolement, langue [ADOPTED]

- **Binds:** all
- **Prevents:** un couplage au banc de vitesse qui fausserait ses comparaisons, un module hors du contrôle AST de télémétrie, ou deux langues d'identifiants.
- **Rule:**
  - Tout le code vit dans le paquet `slm_quality_bench/` (avec `__init__.py`), lancé depuis la racine par `python -m slm_quality_bench <commande>`.
  - Aucun import de `scripts/benchmark_slm.py` ni de `src/`, à une seule exception : `from src.core.telemetry import disable_telemetry` (AD-15). Les fichiers de l'ancien banc (`benchmarks/results/*.json`) ne sont lus qu'en lecture.
  - Identifiants en anglais : paquets, fonctions, champs JSON, valeurs fermées, sous-commandes (AGENTS.md ; les JSON de `benchmarks/results/` ont déjà des clés anglaises). Docs, journaux et textes des rapports en français.

### AD-2 — Un seul écrivain par fichier

- **Binds:** CAP-1 à CAP-8
- **Prevents:** deux unités qui écrivent le même fichier, ou un lecteur qui modifie le fichier d'un autre.
- **Rule:** chaque fichier a un propriétaire unique, seul autorisé à l'écrire. Les chemins de données sont relatifs à `$QUALITY_BENCH_DATA` (défaut `data/quality_bench/`, déjà ignoré par git).

| Fichier | Propriétaire | Mode |
| --- | --- | --- |
| `sources/<slug>/…` (candidats) | l'importeur ou le générateur `<slug>`, un seul par slug | réécrit |
| `sets/<set>/questions.jsonl`, `tracks.json` ; `benchmarks/quality/sets/<set>/index.jsonl`, `manifest.json` | `questions/set_builder.py` | écrit une fois ; refus si le dossier existe |
| `campaigns/<c>/manifest.json`, `generation.jsonl`, `warmups.jsonl`, `memory.jsonl` | `generation/` | ajout seul + `fsync` |
| `campaigns/<c>/judgment-<judge>/manifest.json`, `judgment.jsonl`, `batches.jsonl` | `judge/` | ajout seul + `fsync` |
| `campaigns/<c>/grading.jsonl` | `grading/` | réécrit en entier (temporaire + `os.replace`) |
| `campaigns/<c>/log-<commande>.log` | la commande nommée | ajout |
| `benchmarks/quality/<c>/…`, `benchmarks/quality/calibration/…` | `report/` | réécrit en entier |
| `calibration/labels.jsonl` | Anaël (saisie manuelle) | ajout |

  - Seul `common/jsonl.py` touche aux JSONL. `read_jsonl(path)` est en lecture seule : il ignore un fragment final sans `\n`, s'arrête sur toute autre ligne illisible et ne modifie jamais le fichier. `open_for_append(path, lock)` est réservé au détenteur du verrou du fichier (AD-12).

### AD-3 — Le score ne vit que dans `grading.jsonl` [ADOPTED]

- **Binds:** CAP-2, CAP-4, CAP-5, CAP-7
- **Prevents:** deux sources de score (runner et recorrection) qui divergent après un correctif de correcteur.
- **Rule:**
  - `generation.jsonl` est brut : aucun score, aucune réponse analysée.
  - `grading/` est le seul producteur de `score` et de `success`, rédaction comprise (il lit les verdicts du juge retenu).
  - `stats/` et les rapports de campagne lisent `grading.jsonl`, plus `generation.jsonl` pour les tokens et les durées. Seul `report/calibration.py` lit `judgment.jsonl` et `labels.jsonl`.
  - La jointure par `key` redonne l'enregistrement complet d'une question.

### AD-4 — JSON canonique, clés, graines, empreintes

- **Binds:** all
- **Prevents:** des clés ou des empreintes calculées différemment par le jeu, le runner, le juge et le rapport.
- **Rule:**
  - **JSON canonique :** `json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)` encodé en UTF-8. Empreinte = `sha256` hexadécimal minuscule. Seule implémentation : `common/canonical.py`. Toute chaîne est normalisée en NFC à l'entrée du jeu. Une cible numérique est un entier ou une chaîne, jamais un flottant.
  - **Clé de génération :** `"{campaign}|{model}|{track}|{question_id}|{seed}"`. Aucun composant ne contient `|` (contrôle à la construction).
  - **Clé de jugement :** `"{generation_key}|{criterion}"`. Les étiquettes humaines utilisent la même clé.
  - `seed` est la graine **de requête** envoyée à Ollama, celle de la clé de reprise. `generator_seed` est la graine **du générateur** de la question.
  - K > 1 : `seed = seed_base + epoch`. Un rejeu à graine identique (stabilité du pilote) se fait dans une **campagne distincte** `<c>-replay`, jamais dans le même fichier.
  - `prompt_hash` = empreinte de `{messages, turns, tools, format, env, num_ctx}`. `target_hash` = empreinte de `{target, criteria}`. `question_hash` = empreinte de la ligne entière, champs d'empreinte exclus. L'empreinte du jeu porte sur `{questions: [[id, question_hash] triés par id], tracks: tracks.json}`.
  - `question_id` est opaque et ne dérive jamais du contenu (`<usage>/<source>/<numéro>`).

### AD-5 — Schéma de question `qb.question/1`

- **Binds:** CAP-1, CAP-2, CAP-4, CAP-5
- **Prevents:** un import public et un générateur privé qui produisent des questions que le runner ou un correcteur lisent différemment.
- **Rule:** une ligne de `questions.jsonl` par question, exactement ces champs, définis dans `questions/schema.py` :

```json
{
  "schema": "qb.question/1",
  "id": "tools/bfcl-multi/0042",
  "usage": "reasoning | instructions | tools | extraction | rag | abstention | writing",
  "group": "bfcl-multi/conv-17",
  "unit": "tools/bfcl-multi/0042",
  "source": "bfcl-multi",
  "license": "Apache-2.0 | MIT | CC-BY-4.0 | ODC-BY-1.0 | public-domain | private",
  "private": false,
  "generator": "oneruler_fr@1",
  "generator_seed": 1234,
  "num_ctx": 16384,
  "est_prompt_tokens": 12000,
  "messages": [{"role": "system", "content": "…"}],
  "turns": [[{"role": "user", "content": "…"}]],
  "tools": null,
  "format": null,
  "env": {"name": "bfcl_filesystem", "initial_state": {}},
  "grader": {"name": "bfcl_ast", "params": {}},
  "target": null,
  "criteria": [{"id": "c1", "question": "La réponse reste-t-elle en français ?"}],
  "question_hash": "…",
  "prompt_hash": "…",
  "target_hash": "…"
}
```

  - Les champs sans objet valent `null` : `generator` et `generator_seed` hors questions générées, `turns` hors multi-tours, `env` hors outils exécutés, `criteria` hors rédaction.
  - `unit` = unité de score : `id` par défaut. Pour VAR-MATH, toutes les variantes d'un problème partagent une `unit`, réussie seulement si toutes ses questions le sont (agrégation dans `stats/`, AD-17). Une `unit` ne franchit jamais un `group`.
  - `num_ctx` fait partie des `num_ctx_tiers` de la configuration, et `num_ctx ≥ est_prompt_tokens × 1,25 + plafond maximal de num_predict` (contrôle de `set_builder`).
  - **Multi-tours :** le runner renvoie tout l'historique à chaque appel, donc `est_prompt_tokens` d'une conversation compte, en plus de `messages`, `turns`, `tools` et `format`, **tous les messages accumulés jusqu'au dernier tour** : appels d'outils, résultats d'outils et réponses de chaque tour. L'importeur les estime en rejouant la cible dans l'environnement simulé (AD-11) et ajoute une réponse de 100 tokens par tour ; l'historique n'est pas écrit dans la question. Seul `questions/multi_turn.py` importe `envs/`, en lecture seule, pour ce rejeu. La règle est versionnée par le jeu (option `multi_turn_history` du YAML de jeu, vraie depuis set-v2) : `build-set` réestime les candidats, et set-v1 reste reconstructible à l'identique. Les réponses d'un modèle qui s'écarte de la cible, et sa réflexion renvoyée dans l'historique, restent couvertes par la marge de 1,25 et par `context_exceeded` (AD-7), que le pilote mesure.
  - `grader.name` n'a pas de version : la version vit dans le registre et dans `grading.jsonl` (AD-10).
  - Liste fermée des `source` (slugs) dans `questions/schema.py`, chacune avec un seul producteur, plus une liste des sources refusées (exclusions de `pistes-et-questions.md`). Une question dérivée (traduction, variante) garde le `group` de son origine.
  - `tracks.json` : `{"think_off": [ids], "think_on": [ids]}`, `think_on` ⊂ `think_off`, tirage stratifié par usage **par groupes entiers**, graine dans `sets/<set>.yaml`.
  - Les questions de rédaction, non privées, sont versionnées en entier dans `slm_quality_bench/questions/writing/`. Le YAML de jeu choisit le fichier de la source par la clé facultative `file` (`set-v1` : `writing-fr.yaml` ; `set-v2` : `writing-fr-v2.yaml`) : un jeu garde les questions qu'il a figées.
  - **Critères vérifiés par le code (2026-10-17) :** un critère de rédaction est `{id, question}` et, s'il demande de compter (mots, phrases, paragraphes, lignes, éléments de liste), porte en plus un `check` structuré (forme dans `questions/checks.py`, règles de comptage dans `questions/SOURCES.md`). `check` fait partie de `criteria`, donc de `target_hash`. Le juge ne reçoit pas ces critères (AD-16) ; le correcteur les vérifie (AD-10). Les critères ambigus restent au juge.

### AD-6 — Exports versionnés en liste blanche

- **Binds:** CAP-1, CAP-7
- **Prevents:** une question privée, une cible devinable ou une réponse brute qui fuit dans le dépôt public.
- **Rule:** seuls ces schémas fermés s'écrivent sous `benchmarks/quality/`, par `report/` et `set_builder` ; tout champ hors liste est une erreur.
  - `qb.set_index/1` : `id, usage, group, unit, source, license, private, question_hash`, plus `prompt_hash, target_hash` **pour les seules questions publiques**.
  - `qb.set_manifest/1` (amendement validé par Anaël, 2026-10-17) : un fichier `benchmarks/quality/sets/<set>/manifest.json` par jeu, écrit par `build-set` avec l'index. Champs : `set, set_hash` (empreinte du jeu, AD-4), `seed, counts` (`think_off`, `think_on`), `generators` (versions `name@n` des générateurs), `inputs` (par fichier d'entrée **public** : `source, kind` parmi `candidates` | `raw` | `house`, `path, sha256`), `index_sha256`, `commit` (dépôt à la construction) et `dirty` (fichiers suivis de `slm_quality_bench` modifiés à ce moment). Rien de privé : ni fichier privé ni son empreinte, ni texte de question, ni cible. Il rend vérifiables la provenance du jeu et ses entrées, que le seul journal `sets/log-build-set.log` (hors dépôt) ne conservait pas.
  - `qb.score/1` : `question_hash, model, digest, track, seed, status, score, success, metrics`, plus `context_limit` (`model` | `bench`) **pour les seules lignes `context_exceeded`** (amendement du 2026-10-17). `metrics` ne contient que des flottants finis. Fichiers découpés par modèle : `benchmarks/quality/<c>/scores/<model>.jsonl`.
  - `qb.results/1` (amendement du 2026-10-18, AD-18) : `benchmarks/quality/releases/<version>/slm-quality-results.json`, écrit par `export-release`, joint à la release GitHub.
  - Manifestes, agrégats et rapports ne contiennent ni texte de question ni sortie de modèle.
  - Un test de `tests/` parcourt tout `benchmarks/quality/` et vérifie les clés de chaque ligne.
  - Aucune clé d'API dans un fichier : clés par l'environnement (`ANTHROPIC_API_KEY`, `MIMO_API_KEY`).
  - Libellé de machine : seul un libellé public (`$QUALITY_BENCH_MACHINE`, table `PUBLIC_MACHINES`) sort ; un nom d'hôte refuse l'export. `relabel-machine --campaign <c> --label <libellé>` (`slm_quality_bench/relabel.py`) rattrape un libellé oublié : `blocking.machine` entrant dans l'empreinte du `blocking` (AD-8), il réécrit ensemble `manifest.json` et `generation.jsonl`, `warmups.jsonl`, `memory.jsonl`, `grading.jsonl`, et, par juge, `manifest.json`, `judgment.jsonl`, `batches.jsonl`, sous sauvegardes `*.avant-relabel`, sans phase en cours. L'opération est consignée dans `informative.relabels` (`{to, at}`, sans trace de l'ancien libellé, ni en clair ni hachée : ce manifeste est publié) et `log-relabel.log`. Elle ne contourne pas `harness_hash` : une reprise après coup suppose un code de harnais inchangé.

### AD-7 — Ligne de génération `qb.generation/1`

- **Binds:** CAP-2, CAP-3, CAP-8
- **Prevents:** un correcteur, un juge ou un rapport qui cherchent la réponse, les tokens ou la troncature à des endroits différents.
- **Rule:** une ligne par (modèle, piste, question, seed), exactement ces champs :

```json
{
  "schema": "qb.generation/1",
  "key": "pilot-20261015|qwen3.5:4b|think_on|tools/bfcl-multi/0042|0",
  "manifest": "<empreinte du bloc blocking>",
  "campaign": "pilot-20261015",
  "model": "qwen3.5:4b",
  "digest": "sha256:…",
  "track": "think_off | think_on",
  "question_id": "tools/bfcl-multi/0042",
  "usage": "tools",
  "group": "bfcl-multi/conv-17",
  "unit": "tools/bfcl-multi/0042",
  "prompt_hash": "…",
  "seed": 0,
  "epoch": 0,
  "think": true,
  "backend": "ollama",
  "ollama_version": "0.40.2",
  "num_ctx": 16384,
  "num_predict": 2048,
  "status": "ok | truncated | context_exceeded | error",
  "output": [
    {"turn": 0, "role": "assistant", "content": "…", "thinking": "…", "tool_calls": []},
    {"turn": 0, "role": "tool", "content": "…"},
    {"turn": 1, "role": "user", "content": "…"}
  ],
  "call_cap_reached": false,
  "tokens": {"prompt": 0, "prompt_cached": 0, "completion": 0, "thinking_est": 0, "answer_est": 0},
  "durations_ns": {"total": 0, "load": 0, "prompt_eval": 0, "eval": 0},
  "wall_s": 0.0,
  "calls": 1,
  "attempts": 1,
  "error": null,
  "created_at": "2026-10-15T08:12:03Z"
}
```

  - `context_limit` (`"model"` | `"bench"`, amendement du 2026-10-17 validé par Anaël) : champ fermé, **requis quand `status = context_exceeded`, interdit sinon** (une seule clé en plus ; aucune autre ligne ne change). Il dit à qui revient le dépassement :
    - `model` : le **prompt seul** ne tient pas dans le contexte maximal déclaré du modèle (`models_resolved[].context_length`, lu au préflight dans `/api/show`) moins une marge fixe de 256 tokens. Prompt mesuré par Ollama sur l'appel en dépassement, ou, pour un palier écarté sans requête, estimation `est_prompt_tokens` de la question (AD-5). Aucun palier ni aucun plafond de réponse n'aurait aidé : le modèle est impropre à l'usage ;
    - `bench` : le prompt tient, mais pas avec le plafond de réponse `num_predict`, le palier choisi ou le plafond `num_ctx_max` de la configuration. La cause ne dépend donc pas du plafond de réponse fixé par le banc (précision de la revue du 2026-10-17). Un contexte déclaré illisible (`context_length = null`) ne permet jamais d'établir une limite du modèle : `bench`.
  - `output` = tous les messages postérieurs à `messages`, tours utilisateur injectés compris, chacun annoté `turn`.
  - `call_cap_reached` = la borne `max_tool_calls_per_turn` a été atteinte.
  - `tokens.prompt`, `prompt_cached` et `completion` = sommes de `prompt_eval_count`, `prompt_eval_cached_count` et `eval_count` sur les appels de l'essai réussi (ils font foi). `thinking_est` et `answer_est` = fragments du flux comptés par champ : ce sont des estimations, car Ollama ne compte pas à part les tokens de réflexion (issue #17843).
  - `status = truncated` dès qu'un appel renvoie `done_reason == "length"`. `num_predict` est le plafond **par appel**.
  - `status = context_exceeded` si `prompt + prompt_cached ≥ num_ctx − num_predict` sur un appel, ou si le préflight (AD-9) a écarté le palier pour ce modèle (ligne écrite sans requête). La ligne porte alors `context_limit`. Depuis Ollama 0.40.5, un prompt plus long que `num_ctx` est refusé (400, « exceeds the available context size ») au lieu d'être tronqué ; ce refus donne la même ligne `context_exceeded`, cause calculée sur le nombre de tokens annoncé par Ollama, sans nouvel essai (constaté au pilote du 2026-10-17). Ce refus ne vaut que pour une partie des modèles : pour d'autres, Ollama 0.40.5 coupe le prompt de moitié sans rien signaler (constat du 2026-10-28) ; la ligne reste `ok` ou `truncated` et `grade` la reclasse (AD-10).
  - `think` = valeur envoyée, `null` seulement si le modèle n'a pas la capacité thinking.

### AD-8 — Configuration et manifeste `qb.manifest/1`

- **Binds:** CAP-3, CAP-5, CAP-6, CAP-8
- **Prevents:** une reprise qui mêle deux jeux, deux configurations, deux versions d'Ollama, un modèle retéléchargé ou un harnais modifié ; un choix de juge qui bloque la génération.
- **Rule:** seul `common/config.py` lit les YAML et produit une configuration résolue (valeurs par défaut appliquées). Seul `common/schemas.py` définit les schémas de ligne et de manifeste.
  - `slm_quality_bench/sets/<set>.yaml` décrit les sources, les effectifs et les graines du jeu.
  - `slm_quality_bench/judges.yaml` décrit chaque juge (identifiant, point d'accès, modèle, réglages, seuils, gabarit de prompt).
  - `slm_quality_bench/campaigns/<c>.yaml` contient deux sections :
    - `generation` : bloquante en entier ;
    - `grading` : non bloquante, elle désigne le juge retenu (`judge`), consigné avant la campagne complète.

```yaml
set: set-v1
generation:
  request: {temperature: 0, seed_base: 0, k: 1}
  caps: {think_on: {reasoning: 4096, default: 2048}, think_off: {default: 2048}}
  num_ctx_tiers: [4096, 8192, 16384, 32768]
  max_attempts: 3
  max_consecutive_errors: 5
  ollama_wait_s: 600
  max_tool_calls_per_turn: 8
  selection: null            # ou {ids: [...]} ou {sample: {per_usage: 20, seed: 7}}
  models:
    - {tag: "qwen3.5:4b", family: qwen, tracks: [think_off, think_on], think_off: false, think_on: true, num_ctx_max: 32768}
grading:
  judge: haiku
```

  - `manifest.json`, écrit au premier lancement puis comparé à chaque reprise :

```json
{
  "schema": "qb.manifest/1",
  "phase": "generation | judgment",
  "campaign": "pilot-20261015",
  "created_at": "2026-10-15T08:00:00Z",
  "blocking": {
    "set": {"id": "set-v1", "hash": "…", "n": {"think_off": 800, "think_on": 400}},
    "generation": {"hash": "…", "resolved": {}},
    "models_resolved": [{"tag": "qwen3.5:4b", "digest": "sha256:…", "family": "qwen", "capabilities": ["completion", "thinking", "tools"], "tracks": ["think_off", "think_on"], "think_off": false, "think_on": true, "num_ctx_max": 32768, "context_length": 40960}],
    "ollama_version": "0.40.2",
    "machine": "tour-rtx3050",
    "harness_hash": "…",
    "judge": null,
    "generation_manifest": null
  },
  "informative": {"python": "3.12.8", "packages": {}, "code_commit": "…", "nvidia_driver": "…", "ollama_env": {}, "checklist": {}, "prices": null}
}
```

  - `generation.hash` porte sur la section `generation` résolue (un commentaire ne bloque pas). `harness_hash` = empreinte du contenu de `common/`, `ollama/`, `generation/` et `envs/`.
  - `models_resolved` est figé au premier lancement depuis `/api/show` et `/api/tags`. `num_ctx_max` y est le maximum **effectif** (le plus petit du plafond configuré et du contexte déclaré) ; `context_length` garde le contexte déclaré seul (`null` s'il est illisible), pour distinguer la limite du modèle de celle du banc (AD-7). Si une piste de la configuration n'est pas permise par les capacités, le lancement est refusé, jamais une omission silencieuse.
  - Pour `phase = judgment` : `judge` = `{id, config_hash, endpoint, model, settings, prompt_template_hash, weights_sha256, server_version}` et `generation_manifest` = empreinte du `blocking` de génération lu.
  - Reprise refusée si une valeur de `blocking` diffère, avec le chemin JSON du premier champ différent dans le message (`blocking.models_resolved[3].digest`). `informative` ne bloque jamais.
  - Chaque ligne JSONL porte l'empreinte du `blocking` qui l'a produite. La version d'Ollama est relue après chaque retour du service : un changement arrête la campagne.
  - Modifier `generation` impose un nouvel identifiant de campagne.

### AD-9 — Hygiène de requête Ollama, propriété du seul client

- **Binds:** CAP-2
- **Prevents:** des requêtes construites à plusieurs endroits avec des paramètres implicites différents, ou une requête qui quitte la machine.
- **Rule:** seul `ollama/client.py` construit les requêtes. Amendée par AD-19 : `llamacpp/client.py` construit celles de `llama-server`, sous ses propres règles de transport.
  - **Transport :** `httpx2` synchrone, `POST /api/chat` en streaming, jamais `/v1`, jamais la bibliothèque `ollama`. URL de base limitée à `localhost` ou `127.0.0.1`.
  - **Paramètres :** chaque requête fixe explicitement `options.seed`, `options.temperature = 0`, `options.num_ctx`, `options.num_predict` (plafond de la piste et de l'usage) et `format` (schéma, ou `null` explicite).
  - **Préflight par modèle :**
    - lire `/api/show` ;
    - refuser un modèle distant (`remote_host` déclaré) ou sans `digest` dans `/api/tags` ;
    - exclure un modèle qui déclare `decision` ;
    - écarter les paliers au-delà du contexte maximal déclaré ou de `num_ctx_max` (AD-7), en consignant la cause (AD-7) : `model` si le prompt estimé ne tient pas dans le contexte déclaré moins 256 tokens, `bench` sinon.
  - **`think` :** envoyé seulement si la capacité `thinking` est déclarée, avec la valeur `think_off` en piste coupée et `think_on` en piste activée. Une valeur chaîne doit figurer parmi les valeurs déclarées.
  - **`tools` :** envoyé seulement si la capacité `tools` est déclarée.

### AD-10 — Contrat des correcteurs

- **Binds:** CAP-4, CAP-7
- **Prevents:** des correcteurs qui rendent des formes différentes, deux analyseurs de réponse, une recorrection non reproductible.
- **Rule:** tout correcteur est une fonction pure `grade(question, generation, verdicts=None) -> Grade`, enregistrée dans `grading/registry.py` sous `name@version`. Seul `grading/answer.py` extrait la réponse finale de `output` et décode le JSON (clôtures Markdown, balises de réflexion en ligne). Ligne `qb.grading/1` :

```json
{
  "schema": "qb.grading/1",
  "key": "…",
  "generation_manifest": "…",
  "judgment_manifest": null,
  "grader": "bfcl_ast@1",
  "status": "ok | truncated | non_compliant | context_exceeded | error | awaiting_judgment",
  "score": 1.0,
  "success": true,
  "metrics": {"f1": 0.92, "inline_thinking": 0.0}
}
```

| Usage | `success` (binaire) | `score` | Métriques continues |
| --- | --- | --- | --- |
| reasoning | réponse exacte ou numérique | = `success` | — |
| instructions | toutes les consignes vérifiées | = `success` | part de consignes vérifiées |
| tools | AST conforme ou état final attendu | = `success` | — |
| extraction | schéma valide et toutes les valeurs attendues | = `success` | F1 par champ |
| rag | correspondance exacte normalisée | = `success` | F1 |
| abstention | abstention correcte | = `success` | — |
| writing | `null` | moyenne des verdicts vrais sur **tous** les `criteria` : verdicts du code (`grading/counting.py`) pour les critères à `check`, du juge retenu pour les autres | — |

  - `truncated`, `non_compliant` (JSON hors schéma, appel d'outil invalide, `call_cap_reached`) : `score = 0`, `success = false` (rédaction : `null`). Ce sont des échecs du modèle, comptés à part.
  - `error` : `score = success = null`. Les statistiques retirent la question des comparaisons qui impliquent ce modèle et publient le compte.
  - `context_exceeded` suit la cause `context_limit` de la ligne de génération (AD-7), reprise dans `qb.grading/1` (champ requis dans ce seul statut, interdit sinon) ; amendement du 2026-10-17 validé par Anaël :
    - `model` : échec du modèle, impropre à cet usage. `score = 0`, `success = false` (rédaction : `null`), comme une troncature ; la question reste dans les comparaisons et dans leurs effectifs, `metrics = {}` ;
    - `bench` : erreur du banc. `score = success = null`, comme `error` : unité nulle, hors comparaisons, compte publié.
  - Prompt tronqué en silence (amendement du 2026-10-29, `grading/silent_truncation.py`) : une génération `ok` ou `truncated` en un appel dont `tokens.prompt` est dans `[num_ctx // 2, num_ctx // 2 + 8]`, alors que le prompt réel de la même question (plus grand `prompt + prompt_cached` mesuré en un appel dans la campagne, borné par `est_prompt_tokens`), majoré de 10 % pour l'écart entre tokenizers, dépasse `num_ctx − num_predict`, est notée `context_exceeded`, `context_limit = bench`, avec le champ facultatif `reclassified: "silent_prompt_truncation"` (permis sur ce seul cas) ; `grade` en journalise le compte. La ligne de génération n'est pas modifiée.
  - Versions : tous les correcteurs passent à la version suivante (`@2`, `json_schema@3`, `judge_criteria@3`) : leur sortie change pour une génération à `context_limit = model` (le code de chaque correcteur reste le même, l'étiquette `grader` dit quelle règle de statut a produit la ligne).
  - Rédaction : un critère **jugé** sans verdict donne `awaiting_judgment`, un verdict en erreur donne `error` ; une question dont tous les critères sont vérifiés par le code n'attend aucun juge. Un `check` mal formé donne `error`. `judge_criteria@2` (2026-10-17) remplace `@1`, qui ne connaissait que le juge. Un jugement d'un critère à `check` est refusé par `grade`.
  - La sortie JSON est validée contre le schéma côté client (`jsonschema`), jamais supposée conforme parce que `format` a été envoyé. `inline_thinking` = texte de réflexion trouvé dans `content`.
  - `grading/registry.py` fixe `langdetect.DetectorFactory.seed = 0` avant tout chargement. Le code emprunté ne télécharge rien à l'import. Corriger deux fois le même fichier donne des octets identiques (test).

### AD-11 — Outils exécutés : environnement simulé partagé

- **Binds:** CAP-2, CAP-4
- **Prevents:** un runner et un correcteur qui simulent les outils différemment, ou un correcteur qui lit un état connu du seul runner.
- **Rule:** les environnements d'outils (`envs/`, purs, déterministes, versionnés `name@version` dans le registre) exécutent les appels pendant la génération et sont **rejoués** par le correcteur depuis `output` pour reconstruire l'état tour par tour. Le runner ne persiste aucun état d'environnement.

### AD-12 — Verrous, écriture et reprise des JSONL

- **Binds:** CAP-3, CAP-5
- **Prevents:** des doublons de clé, des lignes collées après un arrêt brutal, un verrou orphelin, deux phases qui se disputent le GPU ou le réseau pendant la génération.
- **Rule:**
  - **Verrous :** verrous de fichier du système (`msvcrt.locking` sous Windows, `fcntl.flock` ailleurs), libérés à la mort du processus. PID et heure de début ne sont écrits qu'à titre d'information.
    - `campaigns/<c>/generation.lock` est pris par `generate` ;
    - `campaigns/<c>/judgment-<judge>/judgment.lock` est pris par `judge` ;
    - `$QUALITY_BENCH_DATA/machine.lock` est pris, en exclusif, par `generate`, `judge` local et `build-set` : jamais de téléchargement, d'appel réseau en rafale ni de second occupant du GPU pendant une génération. Exception : le juge cloud ne le prend pas (il n'occupe ni GPU ni Ollama, et ses appels réseau, rares, ne faussent pas les mesures de génération), pour juger une campagne finie pendant la suivante (décision d'Anaël du 2026-10-29) ; il garde `judgment.lock`. Tout juge refuse (code 1) une campagne dont `generation.lock` est tenu (sonde prise puis relâchée aussitôt), et un juge non local servi sur la machine (point d'accès `localhost` ou boucle locale) est refusé à la configuration (code 2) ;
    - `grade` et `report` ne prennent aucun verrou machine.
  - **Écriture :** une ligne canonique + `\n`, fichier ouvert en `"ab"`, `flush` puis `os.fsync` après chaque ligne.
  - **Reprise :**
    - à l'ouverture, le détenteur du verrou tronque physiquement un fragment final sans `\n` (journalisé), et sa question est rejouée ;
    - l'ensemble des clés présentes est chargé et toute clé présente est sautée ;
    - écrire une clé déjà présente lève une exception.
  - **Statut `error` :** il est définitif (rejeu : voir Deferred).

### AD-13 — Arrêt, panne d'Ollama, veille, exploitation

- **Binds:** CAP-3
- **Prevents:** un arrêt qui perd la question en cours, une panne durable transformée en erreurs définitives, une machine en veille ou mise à jour pendant la campagne.
- **Rule:**
  - **Arrêt propre :**
    - SIGINT et un fichier `STOP` (`campaigns/<c>/STOP` pour `generate`, `campaigns/<c>/judgment-<judge>/STOP` pour `judge`) lèvent seulement un drapeau, lu **entre deux questions** (ou deux lots) ;
    - l'unité en cours se termine et s'écrit, le modèle est déchargé (`keep_alive: 0`), puis le processus sort avec le code 0 et supprime `STOP` ;
    - un `STOP` présent au lancement est supprimé et journalisé ;
    - un lot cloud en attente n'est pas annulé : il sera relu depuis `batches.jsonl`.
  - **Panne d'Ollama :**
    - le runner ne redémarre pas Ollama ; si le service ne répond pas (connexion refusée, 5xx), il attend `/api/version` jusqu'à `ollama_wait_s`, revérifie la version (AD-8), puis refait **toute** la question ;
    - service toujours absent : sortie avec un code non nul, **sans écrire de ligne** ;
    - `error` est réservé à l'échec propre à une question, service vivant, après `max_attempts` ;
    - `max_consecutive_errors` erreurs de suite arrêtent la campagne.
  - **Veille :** `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)` est appelé depuis le thread principal au lancement de `generate` et de `judge`, et `ES_CONTINUOUS` seul dans un `finally`. Sans effet hors Windows.
  - **Avant campagne :** une liste de contrôle est consignée dans `informative.checklist` et affichée au lancement :
    - mises à jour automatiques d'Ollama coupées ;
    - Windows Update en pause pour la durée de la campagne ;
    - `OLLAMA_NUM_PARALLEL` absent ou à 1 ;
    - aucun autre usage du GPU ;
    - données NLTK et dépendances installées.

### AD-14 — Ordonnancement de la génération

- **Binds:** CAP-2, CAP-8
- **Prevents:** des rechargements à chaque question quand `num_ctx` change, des durées faussées par un chargement à froid, un rejeu dont l'ordre diffère de la campagne.
- **Rule:**
  - **Boucle :** modèle (ordre de la configuration) > piste (`think_off` puis `think_on`) > palier `num_ctx` croissant > question (ordre d'`id`), restreinte à `selection`.
  - **Mémoire de la machine :** `memory.jsonl` (`qb.memory/2` ; les lignes `/1` restent lues, champ `ram_available_min_mib` inconnu), une ligne par segment de mesure (point intermédiaire au plus tard toutes les 10 min, puis fin du déchargement ; reprise : nouvelles lignes, sans doublon) : référence au repos avant le chargement, pointe de RAM et de VRAM échantillonnée toutes les 2 s, minimum de RAM *disponible* de la machine entière (`ram_available_min_mib`, règle bureautique de 2 Gio, indépendante du moteur), pointes par `num_ctx`. Mesure de la machine entière, jamais bloquante (erreur : valeurs nulles et avertissement). Voir `docs/spec/campagne-et-reprise.md`.
  - **Chauffe :** une requête de chauffe, jetée et non écrite, à chaque nouveau couple (modèle, `num_ctx`). Elle est suivie d'une ligne dans `warmups.jsonl` : `{model, num_ctx, size, size_vram, prefill_tok_s, load_ns}` (lus dans `/api/ps` et la réponse). Un avertissement est journalisé sous un seuil de préremplissage de la configuration.
  - **Déchargement :** `keep_alive: 0` en fin de modèle.

### AD-15 — Réseau, télémétrie et données privées

- **Binds:** CAP-1, CAP-5, CAP-6
- **Prevents:** un appel réseau pendant la génération, une question privée envoyée à un juge cloud, une télémétrie émise.
- **Rule:**
  - **Bibliothèques réseau :** seul `judge/` importe `anthropic` ou `openai`. Seul `questions/importers/` importe `huggingface_hub` ou `datasets`, chaque fichier appelant `disable_telemetry()` (nom nu, niveau module) avant l'import et figurant dans `TELEMETRY_IMPORTERS` de `tests/unit/test_telemetry.py`. La story 2 y ajoute `datasets` à `TELEMETRY_ROOTS`.
  - **Test AST :** un test de `tests/` vérifie que les graphes d'import de `generation/` et de `grading/` n'atteignent ni `judge/`, ni `questions/importers/`, ni ces bibliothèques, ni `nltk.download`.
  - **Questions privées :** un juge cloud lève une exception sur toute question `private = true`, avant tout envoi.
  - **Téléchargements avant campagne :** jeux publics, données NLTK (`punkt`, `punkt_tab`, `stopwords`, `averaged_perceptron_tagger_eng`, sous `$QUALITY_BENCH_DATA/nltk_data`, que `nlp.bench_data()` lit directement ; la variable `NLTK_DATA` est ignorée à dessein, pour qu'un autre dossier de données NLTK ne s'y substitue pas) et poids du juge local (téléchargement manuel documenté, `sha256` comparé à `SHA256SUMS`).

### AD-16 — Phase de jugement

- **Binds:** CAP-5, CAP-6
- **Prevents:** un jugement qui re-juge après reprise, paie deux fois un lot cloud, juge des réponses inutiles ou dépend d'un serveur précis.
- **Rule:**
  - **Interface :** `Judge.judge(items) -> list[Verdict]`, avec une implémentation par entrée de `judges.yaml` : `winnow`, `mimo`, `haiku`, `decider` en repli. Lancement : `judge --campaign <c> --judge <id>`, un dossier `judgment-<id>/` par identifiant.
  - **Lignes jugées :** seulement celles où `usage = writing` et `status = ok`, une par critère **sans `check`** (un critère vérifié par le code n'est jamais soumis au juge, AD-5). `calibrate` et `calibrate-sample` les ignorent aussi. Ligne `qb.judgment/1` :

```json
{
  "schema": "qb.judgment/1",
  "key": "<generation_key>|c1",
  "generation_key": "…",
  "manifest": "…",
  "criterion": "c1",
  "judge": "haiku",
  "verdict": true,
  "probability": 0.91,
  "tokens": {"input": 0, "output": 0},
  "cost_usd": 0.0,
  "attempts": 1,
  "error": null,
  "created_at": "…"
}
```

  - **Local :** le juge est écrit contre le **contrat** `POST /v1/systemone` avec des questions `noul` (probabilité de vrai), sur une URL `localhost`, et non contre un serveur précis. Forme du contrat (corrigée le 2026-12-15 d'après l'OpenAPI TypeSafe 0.2.0, la doc Ollama ≥ 0.35 et llama-server PR #29818) : `{model, state, questions}` où `state` = message système, ligne vide, consigne et réponse, et `questions` est un objet indexé par l'id du critère (`{type: "noul", instructions, criteria: {true, false}}`, 1 à 64 par requête, au-delà la génération est découpée) ; réponse `{model, answers, usage}` avec `answers` indexé par les mêmes noms (noms manquants ou en trop : réponse illisible) et `usage.input_tokens`/`output_tokens`. Statut 501 (GGUF sans métadonnée de décision) ou 402/401/403/404 : arrêt de lancement ; 400, 413, 422 : échec de l'unité. `verdict = probability ≥ 0,5`. Il prend `machine.lock` (AD-12) et refuse de démarrer si `/api/ps` liste un modèle de génération chargé.
  - **Cloud :** Haiku 5.5 par le SDK `anthropic` (Message Batches, verdict par sortie structurée, effort et réflexion consignés dans `blocking.judge`, car la température n'est pas réglable) ; MiMo-V2.6-Pro par le SDK `openai` sur `https://api.xiaomimimo.com/v1`.
  - **Lots :** l'identifiant de chaque lot soumis et ses clés sont écrits dans `batches.jsonl` **avant** l'attente des résultats. Une reprise relit les lots en cours au lieu de les resoumettre.
  - **Cascade :** elle n'est pas un juge lancé. `report/calibration.py` la simule hors ligne depuis `judgment-winnow/` et `judgment-haiku/` pour régler ses seuils. Si elle est retenue, elle devient l'entrée `winnow-cascade-haiku@<seuils>` de `judges.yaml`.
  - **Juge retenu :** il est désigné par `grading.judge` du YAML de campagne. `grade` ne lit que le dossier de ce juge et écrit son empreinte dans `judgment_manifest`.

### AD-17 — Statistiques pures, unités, entrées hors ligne

- **Binds:** CAP-7, CAP-8
- **Prevents:** des tests calculés sur des unités différentes, un N gonflé par les seeds, un rapport publié sur une campagne incomplète ou qui dépend du réseau.
- **Rule:**
  - **Pureté :** `stats/` ne contient que des fonctions pures sur des tableaux, sans I/O, et n'importe que `numpy`, `scipy` et `statsmodels`. Toutes les méthodes de `statistiques.md` sont normatives, notamment :
    - McNemar exact par paire, avec différence, erreur-type appariée, IC à 95 % et corrélation entre modèles ;
    - Holm (`method="holm"`, explicite car la valeur par défaut est `'hs'`) sur les k−1 comparaisons au meneur ;
    - BH réservé à la matrice exploratoire ;
    - Wilson ;
    - erreurs-types groupées par `group` ;
    - bootstrap apparié à graine fixée pour les métriques continues ;
    - groupes indiscernables, rang approché et k̂_Bonferroni ;
    - taux de troncature publié à part ;
    - Spearman selon les règles de `statistiques.md` ;
    - ni Friedman/Nemenyi, ni test non apparié.
  - **Unité statistique :** (`model`, `track`, `unit`). Les questions d'une `unit` sont agrégées par minimum (score strict), puis les seeds par moyenne. La méthode (McNemar ou erreur-type appariée sur les moyennes) se choisit sur `generation.request.k`, jamais sur les lignes observées.
  - **Unités communes (amendement du 2026-10-17, validé par Anaël) :** pour chaque périmètre (piste en global, puis chaque usage), le **score, l'erreur-type, les IC, le rang approché, les groupes indiscernables, le meneur, les comparaisons au meneur (Holm), la matrice (BH), k̂_Bonferroni et le Spearman** portent sur les modèles **classés** du périmètre (couverture, unités définies sur unités évaluables, au moins égale à `common_min_coverage`, 0,9 par défaut ; précision de la revue du 2026-10-17) et sur les unités **définies pour chacun d'eux** ; un modèle non classé reste publié (`mean_all`, `n_all`, `coverage`, `eligible = false`) sans rang, groupe ni comparaison, et il est nommé dans le rapport. Un modèle privé d'unités par une erreur du banc ou une limite du banc (AD-10) ne peut donc plus être noté sur un sous-ensemble plus facile que ses concurrents. Le résumé publie à côté, par modèle, la moyenne sur **toutes ses unités définies** (`mean_all`) avec son effectif (`n_all`), les unités écartées (`excluded`), l'effectif commun du périmètre (`common_units`) et, séparément, les lignes `context_exceeded` de limite du modèle (`context_exceeded_model`, comptées comme des échecs) et de limite du banc (`context_exceeded_bench`, unités nulles). Le rapport du pilote reprend les mêmes comptes par source et par palier.
  - **Sources exclues des agrégats (amendement du 2026-10-29, décision d'Anaël) :** `report/campaign.py` (`EXCLUDED_SOURCES`, liste versionnée avec motif et date) retire une source de tous les périmètres, unités, couvertures, comparaisons et du Spearman, pour tous les modèles et toutes les campagnes ; ses lignes restent générées, notées (reclassement d'AD-7 compris) et exportées dans `scores.jsonl`. Publication : `method.excluded_sources` de `qb.report/1`, `set.excluded_sources` de `qb.results/1`, une phrase de méthode du rapport Markdown. Seule source exclue : `oneruler-fr-cwe` (prompts sous-estimés d'environ 27 % par `est_prompt_tokens`, contexte dépassé pour presque tous les modèles : la tâche ne mesure plus le modèle). Aucune configuration de campagne n'est modifiée (`generation_hash` inchangé).
  - **Complétude :** le rapport calcule les clés attendues (`models_resolved` × pistes × `selection` × seeds) et refuse de publier s'il en manque, s'il reste des `awaiting_judgment`, ou si les empreintes de manifeste ne concordent pas, sauf avec `--partial`, qui marque le rapport comme partiel.
  - **Jointure entre campagnes** (rejeu du pilote) : sur (`model`, `digest`, `track`, `question_id`, `seed`), avec `prompt_hash` égal.
  - **Références hors ligne :** indices AA lus dans `benchmarks/quality/references/aa-<AAAA-MM-JJ>.json` (`{tag, index, status: measured|estimated, variant: reasoning|non_reasoning}`). Le fichier de l'ancien banc lu par le pilote est consigné dans le rapport par chemin et empreinte.

### AD-18 — Publication des résultats `qb.results/1` et registre des modèles

Amendement du 2026-10-18 (décision d'Anaël : projets séparés, Frugal AI Workbench consomme un fichier publié).

- **Binds:** CAP-9, CAP-10
- **Prevents:** Frugal AI Workbench qui dépendrait du code ou des fichiers internes du banc ; une donnée privée dans l'asset ; des métadonnées de modèles divergentes d'un fichier à l'autre ; un consommateur cassé par un changement de format silencieux.
- **Rule:**
  - **Registre des modèles** `slm_quality_bench/models.yaml` (schéma `qb.models/1`, versionné, public) : par tag Ollama, `name, editor, family, moe, params_total_b, params_active_b, context_length, capabilities` (`chat`, `tools`, `thinking`…), `sources` (fiche Ollama ou Hugging Face, date du relevé), et `office_use` facultatif (`{fit, reason, decided}`, règle du 2026-10-29 : `fit: false` = modèle « hors usage », gardé au rapport, exclu des recommandations ; publié dans `models[].office_use`, `null` sans verdict). Rempli à la main depuis `ollama show` et les fiches publiques ; `family` y est la seule source (biais de famille du juge, AD-16). Il remplace le catalogue de Frugal AI Workbench pour tout nouveau modèle.
  - **Commande** `export-release --campaign <c>… --version X.Y.Z` (`report/`, hors ligne, sans Ollama ni verrou) : lit les fichiers des campagnes nommées (`grading.jsonl`, `generation.jsonl`, `warmups.jsonl`, `memory.jsonl`, manifestes), les statistiques d'AD-17 et le registre, et écrit `benchmarks/quality/releases/<version>/slm-quality-results.json`. Même entrée, même sortie à l'octet près (JSON canonique d'AD-4, sans horodatage de génération hors des champs datés des campagnes).
  - **Format** `qb.results/1`, décrit par `docs/schemas/qb.results-1.schema.json` (JSON Schema 2020-12) :
    - en tête : `schema`, `bench_version` (SemVer du paquet), `set` (`id`, `set_hash`), `campaigns[]` (`id`, `generation_hash`, `ollama_version`, `status` parmi `complete` | `partial`, `first_line_at`, `last_line_at`) ;
    - `machines[]` : `id`, `label`, `gpu`, `vram_mib`, `ram_mib`, `os` ;
    - `models[]` : les champs du registre, plus `digest` ;
    - `results[]`, une entrée par modèle × machine × campagne × piste : `model`, `digest`, `machine`, `campaign`, `track`, `complete` (toutes les clés attendues présentes) ;
      - `quality` : `global` et `usages.<usage>`, chacun avec `score`, `ci_low`, `ci_high` (Wilson ou erreur-type groupée selon AD-17), `n_units`, `coverage`, `truncation_rate`, `context_exceeded_rate` ; la rédaction porte `status` parmi `final` | `provisional` (juge) ;
      - `speed` : `decode_tok_s`, `prefill_tok_s` (au palier de référence), `load_time_ms` ;
      - `memory` : `ram_baseline_mib`, `ram_peak_mib`, `vram_baseline_mib`, `vram_peak_mib`, `model_size_mib`, `model_vram_mib`, `validated_ctx` ;
      - `energy` : `status` parmi `measured` | `unvalidated` | `unavailable`, `gpu_power_avg_w`, `gpu_wh_per_1k_tokens` (nuls hors `measured`).
  - Unités fixées par le nom du champ (`_mib`, `_ms`, `_tok_s`, `_w`, `_wh`). Une valeur inconnue vaut `null` ; aucune clé n'est omise.
  - **Compatibilité :** ajouter un champ facultatif garde `qb.results/1` ; renommer, retirer ou changer le sens d'un champ impose `qb.results/2` et une note de version.
  - **Release :** une release SemVer du projet par publication (campagne complète, ou partielle pour livrer vite les premiers modèles, `status: partial`). Le fichier y est joint sous `slm-quality-results.json` (URL stable `https://github.com/Aliquanto3/slm-quality-bench/releases/latest/download/slm-quality-results.json`) et sous `slm-quality-results-vX.Y.Z.json`.
  - Rien de privé (AD-6) : aucun texte de question, aucune sortie de modèle, aucun identifiant ni empreinte de question dans ce fichier ; seulement des agrégats par modèle.

### AD-19 — Second moteur : `llama-server` de llama.cpp, à côté d'Ollama

Amendement du 2026-12-09 (décisions d'Anaël : chantiers C et D de `docs/deferred-work.md` ; marque ‡ choisie au cadrage), relu avant code le même jour. Modifie AD-7, AD-8, AD-9, AD-13, AD-14 et AD-18 aux seuls points listés ici.

- **Binds:** CAP-2, CAP-3, CAP-8, CAP-9
- **Prevents:** des modèles qu'Ollama ne lit pas (architectures `olala`, `inkling2_loop`, formats PQ2_0 et PTQ1_0) laissés hors du banc ; des scores llama.cpp mêlés sans marque à ceux d'Ollama ; des requêtes construites hors d'un client ; un serveur oublié qui garde la VRAM ; une reprise qui mêle deux moteurs ou deux builds ; une campagne existante dont l'empreinte change.
- **Rule:**
  - **Compatibilité des empreintes (règle première) :** une campagne Ollama résout exactement le même dict qu'avant AD-19. Les clés `backend` et `llamacpp` de `generation`, `gguf` et `gguf_sha256` des modèles, `backend` et `backend_version` de `blocking` ne sont **émises que si `backend = llamacpp`** (absentes, jamais à leur valeur par défaut) ; `generation.hash`, `blocking` hors `harness_hash` et `blocking_hash` d'une campagne Ollama ne changent donc pas. `harness_hash` change à toute édition du harnais (AD-8, inchangé) : une campagne **en cours** ne se reprend pas sur un code modifié ; seules les campagnes finies (lecture par `grade`, `judge`, `report`, `export-release`) sont garanties.
  - **Un moteur par campagne :** `generation.backend: llamacpp` (absent = Ollama). Valeurs de `think` sous llama.cpp : booléen ou `null` seulement (une chaîne est refusée par `config.py`).
  - **Contrat partagé (`common/backend.py`, nouveau) :** `ChatResult` (déplacé d'`ollama/client.py`, qui le réexporte) et une hiérarchie d'erreurs neutre : `BackendError` > `BackendUnavailableError`, `BackendRequestError(message, status_code)` > `BackendContextExceededError(…, prompt_tokens, context_size)`, `BackendGoneError`, `BackendVersionChangedError`. Les erreurs `Ollama*` en héritent et gardent leur nom (juge, tests). Le runner ne connaît que les classes `Backend*`. Protocole `Backend` dans le même fichier, au plus près de ce qu'appellent `generation/runner.py` et `generation/commands.py` aujourd'hui :

    ```python
    class Backend(Protocol):
        name: str                    # "ollama" | "llamacpp"
        recover_limit: int | None    # relances par question : None (Ollama), 1 (llama.cpp)
        def version(self) -> str: ...                    # Unavailable si le service est mort
        def resolve_models(self, models: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]: ...
        def chat(self, model: str, messages: Sequence[Mapping[str, Any]], *, seed: int,
                 num_ctx: int, num_predict: int, capabilities: Collection[str],
                 format: Mapping[str, Any] | str | None = None, think: bool | str | None = None,
                 tools: Sequence[Mapping[str, Any]] | None = None) -> ChatResult: ...
        def loaded_models(self) -> list[dict[str, Any]]: ...   # forme /api/ps : name, size, size_vram
        def unload(self, model: str) -> None: ...
        def recover(self) -> str: ...    # rend la version ; BackendGoneError / BackendVersionChangedError
        def close(self) -> None: ...
    ```

    `OllamaClient` le satisfait par de minces adaptateurs (`resolve_models` = préflight actuel par `/api/show` et `/api/tags`, `loaded_models` = `ps()`, `recover` = `wait_for_ollama`), sans changer une requête. `generation/backend.py` ne porte que la fabrique `make_backend(campaign)` (seul endroit qui importe `ollama/` et `llamacpp/`). `llamacpp/client.py` (n'importe que `common/`) fournit `LlamaServerBackend`.
  - **Configuration (`common/config.py`) :** `generation.llamacpp: {binary, fork, build, ngl, extra_args, wait_s, sampling}`, obligatoire et seulement permis si `backend: llamacpp` ; `sampling: {top_k, top_p, min_p, repeat_penalty, repeat_last_n}` explicite (llama-server et Ollama n'ont pas les mêmes défauts, et une pénalité de répétition change la sortie même à `temperature: 0`) ; pour la calibration, valeurs relevées dans `/api/show` (`parameters`) du modèle Ollama et défauts documentés d'Ollama, consignées dans la campagne. Par modèle : `gguf` (chemin absolu sous `data/` ou blob Ollama) et `gguf_sha256`, obligatoires sous llama.cpp, refusés sous Ollama. Version attendue = `<fork>-<build>`. Un fichier de plusieurs parties est fusionné avant (`llama-gguf-split --merge`). Le `tag` s'écrit `llamacpp/<nom>:<quantification>` et figure dans le registre (AD-18).
  - **Transport :** `httpx2` synchrone vers `http://127.0.0.1:<port>` seulement ; `POST /v1/chat/completions` en streaming SSE (`data: {…}`, fin par `data: [DONE]` ; un flux coupé avant, un objet `error` dans le flux, un fragment illisible ou de forme inattendue sont `BackendUnavailableError` : anomalie du serveur, erreur du banc ; seul un refus HTTP 4xx de la requête est `BackendRequestError`), `GET /health`, `GET /props`. Le `jamais /v1` d'AD-9 ne vaut que pour Ollama. Chaque requête fixe `seed`, `temperature: 0`, `max_tokens` (= `num_predict`), `cache_prompt: false` et `sampling`. Traductions, toutes dans le client :
    - **sortie structurée :** `format` (schéma) → `response_format: {type: json_schema, json_schema: {schema}}`, `"json"` → `{type: json_object}` ;
    - **réflexion :** `chat_template_kwargs.enable_thinking` = `think` ; `reasoning_content` → `thinking` (AD-7). Amendement du 2026-12-10 (story 5.4) : un modèle dont le gabarit lit `reasoning_effort` (Olala) porte la clé facultative `reasoning_effort` (chaîne, sous llama.cpp, piste `think_on` seule avec `think_on: true`, émise seulement si présente : `generation.hash` des autres campagnes inchangé) ; une requête `think: true` envoie alors `chat_template_kwargs.reasoning_effort` = ce niveau, au lieu de `enable_thinking`, et la capacité `thinking` est déclarée si le gabarit lit `reasoning_effort` et que le modèle porte la clé (pour un tel modèle, un gabarit qui ne lit que `enable_thinking` ne donne pas `thinking` : refus au préflight ; `none` et `disabled` sont refusés à la configuration). Un niveau de raisonnement est un modèle du registre (mêmes poids, même `digest`, tags distincts) ;
    - **outils :** `tools` seulement si le gabarit les déclare (`/props`) ; les deltas `tool_calls` (par `index`, `arguments` en morceaux de chaîne) sont réassemblés en forme Ollama `{function: {name, arguments: <objet>}}` (des `arguments` non JSON restent une chaîne : appel mal formé pour `conversation.py`) ; à l'envoi, l'historique en forme Ollama est rendu en forme OpenAI (`arguments` sérialisés, `tool_call_id` stables `call_<tour>_<i>`, `reasoning_content`) ;
    - **fin et compteurs :** `finish_reason` `length` → `done_reason = "length"`, `stop` ou `tool_calls` → `"stop"`, absent ou autre → `BackendUnavailableError` ; `timings` du dernier fragment : `prompt_eval_count` = `prompt_n`, `prompt_eval_cached_count` = `cache_n`, `eval_count` = `predicted_n`, `durations_ns` = `{prompt_eval: prompt_ms × 10⁶, eval: predicted_ms × 10⁶, total: leur somme, load: temps lancement → /health prêt pour le premier appel après un lancement, 0 sinon}` ; `timings` absent : `BackendUnavailableError`. `chunks` compte les deltas par champ, comme sous Ollama.

    Les noms exacts sont vérifiés sur le build installé par un test d'intégration marqué `integration`.
  - **Cycle de vie du serveur :** le contexte est fixé au lancement (`-c`). `chat` lance paresseusement un `llama-server` par couple (modèle, `num_ctx`) — la chauffe d'AD-14 le déclenche donc — et arrête le précédent. Arguments : `-m <gguf> --jinja -c <num_ctx> -ngl <ngl> --parallel 1 --reasoning-format deepseek --cache-ram 0 --port <port libre> <extra_args>` (`--cache-ram 0` : llama-server active par défaut un cache de prompts en RAM de 8 192 Mio, inutile puisque le banc envoie `cache_prompt: false`, mais où il sauve les slots inactifs ; mesuré le 2026-12-10, working set de 12 Gio pour un GGUF de 6 Go entièrement sur GPU, RAM libre à 3,6 Gio, ce qui fausse la mesure de RAM de la story 2.1 ; `--cache-ram` et `-cram` sont réservés) ; journal sous `campaigns/<c>/llamacpp-<n>.log`. Processus **enfant non détaché**, rattaché sous Windows à un Job Object à arrêt automatique (il meurt avec le banc, même tué ou en veille prolongée) ; pid écrit dans `campaigns/<c>/llamacpp.pid` ; au lancement de `generate` ou `precheck`, un `llama-server` vivant qui porte ce pid est arrêté et journalisé (le `machine.lock` est détenu). Attente de `/health` bornée par `wait_s` : 503 (« loading model ») et connexion refusée = pas encore prêt, processus sorti = échec immédiat. Prêt : `/props` doit annoncer le même `model_path` et `n_ctx = num_ctx`, sinon arrêt et erreur du banc (survivant sur le port). Arrêt à `unload`, à la fin du couple, à l'arrêt propre (`STOP`, lu entre deux questions comme en AD-13 ; une attente en cours se termine d'abord, au plus `wait_s`) et dans un `finally`.
  - **Mémoire et chauffe (AD-14) :** la requête de chauffe reste. `loaded_models()` rend le serveur vivant, `size_vram` = VRAM utilisée relevée par `nvidia-smi` moins la référence au repos prise avant le lancement, `size` = taille du GGUF ; `load_ns` comme ci-dessus.
  - **Version et manifeste (AD-8) :** `version()` lit la version du serveur vivant dans `/props` (`BackendUnavailableError` sans serveur vivant) ; elle est comparée à `<fork>-<build>` à chaque lancement, un écart arrête la campagne (`BackendVersionChangedError`). `blocking` reçoit deux clés **facultatives** du schéma, émises sous llama.cpp seulement : `backend` (`"llamacpp"`) et `backend_version` ; `blocking.ollama_version` y vaut `null`. L'identité des poids passe par le champ existant `models_resolved[].digest = "sha256:<gguf_sha256>"` (aucun champ `gguf_sha256` dans `models_resolved`, objet fermé inchangé) ; `capabilities` (`completion`, `tools`, `thinking`) et `context_length` (`n_ctx_train`) viennent de `/props`. Le manifeste de jugement (`judge/commands.py`) recopie `backend` et `backend_version` quand ils existent. `harness_hash` couvre aussi `llamacpp/`.
  - **Ligne `qb.generation/1` (AD-7), même structure :** le schéma élargit deux domaines de valeur sans changer de version (exception motivée à la convention « un changement de champ incrémente `<n>` » : toutes les lignes existantes restent valides et gardent leur sens ; à confirmer par Anaël) : `backend` ∈ {`ollama`, `llamacpp`}, et `ollama_version` est `null` si et seulement si `backend = llamacpp` (`if/then`). `digest` = `sha256:<gguf_sha256>`. Les lecteurs qui supposent `ollama_version` non nul sont réalignés dans la même story. `tokens.prompt_cached` = somme des `cache_n` (0 avec `cache_prompt: false`).
  - **Préflight (AD-9) :** `resolve_models` lance chaque modèle brièvement (plus petit palier) pour lire `/props`, vérifie `gguf_sha256` contre le fichier, puis applique les mêmes refus et les mêmes causes de palier écarté. Dépassement de contexte : réponse 400 de `llama-server` traduite en `BackendContextExceededError` (`prompt_tokens` lus dans le message), cause calculée comme en AD-7.
  - **Panne (AD-13) :** erreur `BackendUnavailableError` et `version()` muet (serveur mort ou `/health` muet) → `recover()` : un relancement du serveur, puis toute la question refaite, essai non compté. Le runner compte les `recover()` par question ; au-delà de `recover_limit` (1 sous llama.cpp), ou si le relancement échoue, `BackendGoneError` : sortie non nulle sans écrire de ligne. Un 5xx serveur vivant compte un essai, comme sous Ollama ; `max_attempts` et `max_consecutive_errors` inchangés.
  - **Publication (AD-18) :** `campaigns[]` prend `backend` et `backend_version` : ajoutés aux `properties` de `qb.results-1.schema.json` mais pas à `required` (les fichiers publiés avant restent valides), toujours écrits par le producteur (`"ollama"` et la version d'Ollama pour une campagne Ollama). Le rapport et la page publique marquent **‡** tout résultat mesuré sous llama.cpp, sur la même frontière de Pareto, avec en note l'écart de calibration mesuré sur `gemma4:e4b-it-qat` (même blob, deux moteurs). Aucun score n'est corrigé par cet écart.
  - **Tests :** `tests/llamacpp_fake.py` simule `/health` (503 puis 200), `/props` et `/v1/chat/completions` en SSE par `httpx2.MockTransport` ; le lancement du processus, le Job Object, `nvidia-smi` et l'horloge sont injectés (aucun binaire lancé dans les tests) ; les journaux de serveur lus par `precheck` sont des fixtures écrites à la main.

### AD-20 — Piste décision : questions, lignes et campagnes à part [ADOPTED]

Adopté le 2026-12-16 (décisions 9 à 15 de `docs/spec/fiche-piste-decision.md`). Détail : `docs/spec/contrat-decision.md`.

- **Binds:** CAP-11 Décider ou rédiger (nouvelle).
- **Prevents:** une question de décision, qui n'a ni `messages`, ni correcteur, ni palier `num_ctx`, forcée dans `qb.question/1` ; une probabilité d'option portée par `qb.generation/1`, que tous les correcteurs et rapports lisent.
- **Rule:**
  - Schémas propres : `qb.decision_item/1` (un état et ses questions typées) et `qb.decision/1` (une ligne par modèle, appareil, item et mode). AD-5 et AD-7 sont inchangés.
  - Commandes propres : `build-decision-set`, `decide` et `score-decisions`, dans le sous-paquet `decision/`. `decide` prend `machine.lock` (AD-12) et suit AD-13.
  - Une requête hébergée (Gemini) ne part que de `decision/hosted.py`, comme celle d'un juge en ligne. Elle ne porte que des items `cloud_ok`, contrôlés par le code.
  - Les schémas de décision vivent dans `decision/` (`items.py`, `schema.py`) et non dans `common/schemas.py`. C'est une exception à REVIEW §2 : seuls `decision/` et `report/decision.py` les lisent.
  - `decision/` peut importer `stats/` (calcul des mesures). Les importeurs de décision vivent dans `decision/importers/` : `questions/` n'importe jamais `decision/`.
  - `HARNESS_DIRS` garde sa liste. Le manifeste de décision hache `common`, `ollama`, `llamacpp`, `stats` et `decision`.
  - Ce texte remplace l'« amendement d'AD-7 » qu'envisageait le découpage indicatif du 2026-12-15.

### AD-21 — Banc harnais × SLM : tâches, passages et campagnes à part [ADOPTED]

Adopté le 2026-12-21 (fiche `docs/spec/fiche-banc-harnais.md`, décisions A 1 à A 6). Détail : `docs/spec/contrat-agents.md`.

- **Binds:** CAP-12 Déléguer à un agent local (nouvelle).
- **Prevents:** un passage d'agent (harnais, tâche, dossier de travail, verdict d'un vérificateur) forcé dans `qb.generation/1` ou `qb.decision/1` ; un harnais, un modèle ou une tâche qui change au milieu d'une campagne ; un écart de forme compté comme une réussite ; un incident du banc compté comme un échec du modèle.
- **Rule:**
  - Sous-paquet `agents/` (le mot `harness` désigne déjà le code du banc, `harness_hash`). Il importe `common/`, `ollama/` (version, digest, déchargement) et `stats/` (scores) ; aucun autre sous-paquet ne l'importe, hors `__main__`.
  - Schémas propres, dans `agents/schema.py` et non dans `common/schemas.py` (exception à REVIEW §2, comme AD-20) : `qb.agent_task/1` (`task.yaml`), `qb.agent_run/1` (`runs.jsonl`, une ligne par passage, clé `<harnais>|<modèle>|<tâche>|<passage>`), `qb.agent_request/1` (`requests.jsonl`, métadonnées de chaque requête vue au relais, jamais de contenu) et `qb.agent_manifest/1`. Lignes et manifeste ignorent un champ inconnu (REVIEW §1 : un champ facultatif ajouté n'incrémente pas la version) ; `task.yaml`, écrit à la main, refuse un champ inconnu.
  - Verdicts fermés : `reussi`, `presque`, `echec` (vérificateur) ; `hors_delai`, `invalide` (runner seul). Seul `reussi` compte comme réussite dans le score principal (A 3) ; une erreur du banc est un `invalide` de motif `bench_error`, exclu du score et compté à part, jamais un échec du modèle.
  - Manifeste bloquant (AD-8, AD-12) : type de campagne, versions attendues des harnais, version d'Ollama, modèles et digests, `num_ctx` (16 384), passages (3), délai, plafond de 24 h par modèle (A 6), empreinte des tâches et empreinte du code (`common` et `agents`, sans les dossiers de tâches). `HARNESS_DIRS` garde sa liste. Des lignes de campagne sans `manifest.json` refusent la reprise.
  - Tâches versionnées sous `agents/tasks/bureau/<famille>/<id>/` et `agents/tasks/code/<id>/` ; tâches de code tirées d'un dépôt privé sous `$QUALITY_BENCH_DATA/agent-tasks/code/<id>/`, jamais dans le dépôt. Chaque tâche a un vérificateur déterministe en Python (`verify.py`), sans réseau ni modèle.
  - Adaptateurs : un module par harnais dans `agents/adapters/`, découvert par son objet `ADAPTER` ; ajouter un harnais ne touche aucun fichier commun.
  - Exception à AD-9 : le relais `agents/relay.py` transmet à Ollama (`localhost` seulement) les requêtes **construites par les harnais**, en réécrivant le modèle, `num_ctx` et la réflexion ; il n'en construit aucune lui-même. Le harnais témoin (`agents/temoin_harness.py`) est un harnais comme les autres : il construit ses requêtes et les adresse au relais seul, jamais à Ollama, hors de `ollama/client.py`. Le proxy piège (`agents/egress.py`) n'émet aucune requête sortante.
  - Données sous `$QUALITY_BENCH_DATA/agent-campaigns/<c>/` ; dossiers de travail jetables sous `C:\tools\harnais\runs\` (`$QUALITY_BENCH_AGENT_RUNS`), hors de tout dépôt. Un seul écrivain par fichier (AD-2) : le runner.

## Consistency Conventions

| Concern | Convention |
| --- | --- |
| Commandes | `python -m slm_quality_bench build-set --set <s>` ; `generate --campaign <c>` ; `judge --campaign <c> --judge <id>` ; `grade --campaign <c>` ; `report --campaign <c> [--partial]` ; `pilot --campaign <c> --replay <c>-replay` ; `calibrate --campaign <c>`. `pilot` et `calibrate` ne font que lire et rapporter. Identifiants : `pilot-AAAAMMJJ`, `full-AAAAMMJJ`, `<c>-replay`. |
| Valeurs fermées | `usage` et `track` comme en AD-5 et AD-7 ; `family` libre mais déclarée par modèle (biais Qwen = `family == "qwen"`) ; noms de correcteurs et d'environnements `name@entier` dans les registres. |
| Schémas | Chaque ligne et chaque manifeste porte `schema: "qb.<type>/<n>"`. Un changement de champ incrémente `<n>`, et le lecteur refuse un `<n>` inconnu. |
| Dates et unités | ISO 8601 UTC avec `Z`, à la seconde ; durées d'Ollama en ns, durée murale en s ; coûts en USD. |
| Encodage | Tout `open()` texte passe `encoding="utf-8"` ; la console et les journaux sont reconfigurés en UTF-8. |
| Journal | `logging` vers `campaigns/<c>/log-<commande>.log` et la console, en français ; jamais de contenu de question privée. |
| Erreurs | Erreur du banc (`error`, `context_exceeded` à `context_limit = bench`, exception) ≠ échec du modèle (`truncated`, `non_compliant`, `context_exceeded` à `context_limit = model`, mauvaise réponse). Aucun `except` ne transforme l'un en l'autre. |
| Code emprunté | `grading/vendored/<projet>/` avec `LICENSE`, `NOTICE` s'il existe, et `PROVENANCE.md` (dépôt, commit, fichiers, modifications, téléchargements retirés). M-IFEval : fichiers FR seulement, avec un registre réduit (sans spaCy). BFCL : lien vers `MODEL_CONFIG_MAPPING` retiré. |
| Tests | Dossier `tests/` (avec `__init__.py`), sans Ollama ni réseau : Ollama simulé par `httpx2.MockTransport`, arrêt brutal par un `subprocess` tué. Une fixture `autouse` fixe `QUALITY_BENCH_DATA` sur `tmp_path`. Échantillons sous `tests/samples/` (`fixtures/`, `data/` et `lib/` sont ignorés par git). Le `conftest.py` exclut le dossier par `collect_ignore_glob`, avec un message, si les dépendances manquent. Le marqueur `integration` est désactivé sauf `QUALITY_BENCH_INTEGRATION=1`. Commande : `.venv-quality\Scripts\python -m pytest tests`. |
| Dépôt | La story 1 ajoute `.venv-quality/` à `.gitignore`, exclut `benchmarks/quality/` de `detect-secrets` et `grading/vendored/` de black, isort et ruff (`.pre-commit-config.yaml`). |
| Git | Code : branche `feat/quality-bench-<sujet>`, commits `Feat:`. Résultats : branche `bench/quality-<campagne>`, commits `Bench:`, PR qui ne touche que `benchmarks/quality/`. Fusion par merge commit, jamais de squash. |
| Rendu | Un graphique ou une page HTML produits par `report/` suivent la charte générique (primaire `#1D5BC2`, icônes Material, aucun emoji décoratif). |

## Stack

| Name | Version |
| --- | --- |
| Python | ≥ 3.10, venv dédié `.venv-quality` |
| Ollama | 0.40.2, figé pour toute la campagne |
| httpx2 (client Ollama ; aussi tiré par les SDK) | ≥ 2.13.1 |
| numpy | ≥ 2.2 (2.2.6 dernière pour 3.10 ; 2.5.4 exige 3.12) |
| scipy | ≥ 1.15 (1.15.3 dernière pour 3.10 ; 1.18.1 exige 3.12) |
| statsmodels | ≥ 0.14.4 (dernière : 0.15.0) |
| jsonschema | ≥ 4.26.0 |
| pyyaml | ≥ 6.0.3 |
| python-dotenv (importé par `src/core/telemetry.py`) | ≥ 1.2.4 |
| pydantic, absl-py, langdetect, nltk, immutabledict, emoji, syllapy (IFBench, M-IFEval FR) | ≥ 2.14.0, ≥ 2.5.1, ≥ 1.0.9, ≥ 3.10.3, ≥ 4.3.1, ≥ 2.16.0, ≥ 0.8.0 |
| anthropic (Haiku 5.5, `claude-haiku-5-5`, Message Batches) | ≥ 1.13.0 |
| openai (MiMo-V2.6-Pro, `mimo-v2.6-pro`) | ≥ 3.28.0 |
| huggingface-hub, datasets (import des jeux, story 2) | ≥ 2.2.0, ≥ 5.1.0 |
| Winnow-E4B (`EldanRing/Winnow-E4B`, GGUF Q8_0) | publié le 2026-09-24 ; serveur à trancher à la story 7 |
| pytest | ≥ 9.1.1 |

Versions relevées sur PyPI, Hugging Face et GitHub le 2026-10-10. Elles sont déclarées par bornes inférieures dans `slm_quality_bench/requirements.txt`, jamais installées dans `.venv` (banc de vitesse) ni dans `.venv-app`. Les versions réellement installées sont relevées dans `informative.packages` du manifeste.

## Structural Seed

```text
slm_quality_bench/
  __init__.py
  __main__.py           # CLI : build-set, generate, judge, grade, report, pilot, calibrate
  requirements.txt
  campaigns/            # pilot-AAAAMMJJ.yaml, full-AAAAMMJJ.yaml (versionnés)
  sets/                 # set-v1.yaml (sources, effectifs, graines)
  judges.yaml
  common/               # canonical, jsonl, manifest, locks, stop, keepawake, paths, config, schemas
  ollama/               # client.py : /api/chat, /api/show, /api/tags, /api/ps, /api/version
  questions/            # schema.py, set_builder.py, importers/, generators/, writing/
  envs/                 # environnements d'outils simulés (BFCL)
  generation/           # runner.py : préflight, ordonnancement, chauffe, essais, reprise
  grading/              # registry.py, answer.py, un module par usage, vendored/{ifbench,mifeval_fr,bfcl}/
  judge/                # base.py, systemone.py, haiku.py, mimo.py, decider.py
  stats/                # wilson, mcnemar, holm, clustered, bootstrap, groups, spearman
  report/               # export, campaign.py, pilot.py (projection), calibration.py
tests/
benchmarks/quality/     # versionné : sets/<set>/index.jsonl, <campagne>/, calibration/, references/aa-*.json
data/quality_bench/     # hors dépôt : sources/, sets/, campaigns/, calibration/, nltk_data/, machine.lock
```

```mermaid
flowchart LR
  subgraph tour["tour-rtx3050 : RTX 3050 8 Go, 31 Go RAM, Windows (même chaîne sur portable-rtx3060 : RTX 3060 Laptop 6 Go)"]
    CLI["python -m slm_quality_bench (.venv-quality)"]
    O["Ollama 0.40.2"]
    W["serveur /v1/systemone (phase judge seulement)"]
    D[("data/quality_bench")]
  end
  CLI -->|"generate"| O
  CLI -->|"judge local"| W
  CLI -->|"judge cloud"| API[("API Anthropic, MiMo")]
  CLI --> D
  CLI -->|"report"| G[("benchmarks/quality, PR bench/")]
```

`machine.lock` (AD-12) garantit que la génération, le juge local et les téléchargements ne se chevauchent jamais ; seul le juge cloud peut tourner pendant une génération, sur une autre campagne que celle qui génère.

## Capability → Architecture Map

| Capability / Area | Lives in | Governed by |
| --- | --- | --- |
| CAP-1 Jeu difficile et non contaminé | `questions/` | AD-4, AD-5, AD-6, AD-15 |
| CAP-2 Génération sur les deux pistes | `generation/`, `ollama/`, `envs/` | AD-7, AD-9, AD-11, AD-14 |
| CAP-3 Campagne reprenable | `common/`, `generation/` | AD-2, AD-8, AD-12, AD-13 |
| CAP-4 Correction déterministe | `grading/`, `envs/` | AD-3, AD-10, AD-11 |
| CAP-5 Jugement découplé | `judge/` | AD-2, AD-8, AD-12, AD-15, AD-16 |
| CAP-6 Juge calibré | `report/calibration.py` | AD-3, AD-16 |
| CAP-7 Classement statistique | `stats/`, `report/` | AD-6, AD-10, AD-17 |
| CAP-8 Pilote | `report/pilot.py`, campagnes `pilot-*` et `pilot-*-replay` | AD-4, AD-8, AD-14, AD-17 |
| CAP-9 Admission, vitesse et mémoire | `common/memory.py`, `generation/`, campagnes `admission-*` | AD-7, AD-12, AD-14, AD-18 |
| CAP-10 Publication des résultats | `report/` (`export-release`), `slm_quality_bench/models.yaml`, `docs/schemas/` | AD-4, AD-6, AD-17, AD-18 |
| CAP-11 Décider ou rédiger | `decision/`, `stats/`, `report/` | AD-12, AD-13, AD-17, AD-20 |
| CAP-12 Déléguer à un agent local | `agents/`, campagnes `agent-campaigns/<c>/` | AD-2, AD-8, AD-12, AD-13, AD-21 |

## Deferred

- **Serveur du juge local (bloquant pour la story 7) :** `winnow-inference` n'est validé que sur Linux/CUDA et macOS (INSTALL.md) et demande 10 Go de VRAM ou plus en texte 8K. Trois options à mesurer : WSL2 avec CUDA, import de Winnow-E4B dans Ollama comme modèle `decision` (Ollama 0.40.2 sert `/v1/systemone`), ou Perplexity Decider hébergé. AD-16 tient pour les trois.
- **Test global d'une piste qui mêle binaire et rédaction :** interne à `stats/`, story 6. Le contrat `score`/`success` d'AD-10 suffit.
- **Rejeu des questions en `error` :** seulement si le pilote en montre. Il faudra alors un mécanisme qui respecte l'unicité des clés d'AD-12.
- **Désactivation du cache de préfixe d'Ollama par requête :** aucun réglage par requête (ni `cache_prompt` dans `docs/api.md` ni dans `api/types.go`). Ces constats viennent du source de la branche `main` d'Ollama (0.40.3, lu à la story 1 le 2026-10-11), alors que la tour tourne en 0.40.2 : ils restent à confirmer sur 0.40.2 au pilote. Le client lit `prompt_eval_cached_count` (0 s'il manque) dans `tokens.prompt_cached`. Changer `num_ctx` recharge le modèle (`needsReload`, `server/sched.go`, même réserve de version), ce que la chauffe par couple (modèle, `num_ctx`) d'AD-14 absorbe. Reste aussi à mesurer au pilote l'effet du cache sur les durées.
- **Stabilité du juge cloud** (non déterministe, température non réglable) : mesurée par rejeu à la calibration, story 9.
- **Seuils d'accord juge-humain et biais Qwen maximal :** fixés par Anaël à la story 9 (question ouverte de la spec). Le format détaillé de `labels.jsonl`, au-delà de la clé, se décide aussi à la story 9.
- **Revérification de l'API d'Ollama** (`format` avec `think`, issue #18774, comptage des tokens de réflexion, issue #17843) : le 2026-11-01, ou avant de figer le harnais si c'est plus tôt.
- **Déploiement, CI :** hors périmètre. Deux machines (tour-rtx3050, et portable-rtx3060 depuis le 2026-11-04), une seule par campagne, et un lancement manuel ; la CI ne tourne pas sur `master`. L'exploitation se limite à AD-13.
