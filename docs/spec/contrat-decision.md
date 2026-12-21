# Contrats partagés des stories 3 à 5 de la piste décision

Fixés le 2026-12-16, avant tout code, d'après les décisions 9 à 15 de [`fiche-piste-decision.md`](fiche-piste-decision.md). AD-20 de l'architecture renvoie ici. Ces contrats sont communs à plusieurs stories : une story ne les change pas seule. Un écart découvert en cours de route s'écrit d'abord ici, puis il est envoyé aux stories en cours.

## 1. Paquet et sens des imports

- Nouveau sous-paquet `slm_quality_bench/decision/`.
  - Il importe `common/`, `ollama/`, `llamacpp/` et `stats/`, et lit `questions/` (lecture seule : conversion des questions de set-v3, fonctions de téléchargement des importeurs).
  - Il n'importe ni `generation/`, ni `grading/`, ni `judge/`, ni `report/`.
  - Exception, pour 4c seulement : le script hors paquet `docs/mesures/decision-fr-redaction/verifier_mimo.py` importe `judge/mimo.py` (`make_client`).
- `stats/` reste pur. `report/` lit `decision/` pour la section « décider ou rédiger ».
- **Importeurs des sources de décision** : sous `decision/importers/`, avec une commande `fetch-decision --source <slug>`. Ils réutilisent les fonctions de téléchargement et d'épinglage de `questions/importers/`. `questions/` n'importe jamais `decision/`.
- Requêtes de modèle locales : seulement par `ollama/client.py` et `llamacpp/client.py` (REVIEW §1).
- Requête hébergée (Gemini) : seulement dans `decision/hosted.py`. C'est l'exception d'AD-20, comme `judge/` pour les juges en ligne. La story 3a l'écrit dans REVIEW §1.
- Les fonctions d'erreur Google de `judge/systemone.py` (`_google_*`) passent dans `common/gemini.py`, importées par les deux. Les hachages des juges restent inchangés.
- **Schémas** : `qb.decision_item/1`, `qb.decision/1` et `qb.decision_manifest/1` vivent dans `decision/` (`items.py`, `schema.py`), et non dans `common/schemas.py`. C'est une exception à REVIEW §2, écrite dans AD-20 : aucun lecteur hors de `decision/` et de `report/decision.py` ne les lit.
- **`HARNESS_DIRS`** ne change pas de liste. Comme pour toute story qui touche `common/`, `ollama/` ou `llamacpp/`, l'empreinte du harnais change à la fusion de 3a et de 3b : aucune campagne de génération ne doit être en cours à ce moment (vérifier `status` avant la fusion). Le manifeste de décision hache `common`, `ollama`, `llamacpp`, `stats` et `decision`.

## 2. Question de décision `qb.decision_item/1`

Une ligne correspond à un état : un texte, avec de 1 à 8 questions typées. Le schéma de question `qb.question/1` (AD-5) n'est pas touché. Le schéma vit dans `decision/items.py`.

```json
{"schema": "qb.decision_item/1", "id": "decision/<source>/<n>[~<variante>]",
 "source": "<slug>", "license": "<licence | private>", "private": false, "cloud_ok": true,
 "group": "<source>/<groupe>", "split": "calib | test", "variant": "base | no_accents | en_labels | injection",
 "origin": null, "origin_question_id": null, "decision_type": "<type>",
 "state": "<texte>", "est_tokens": 812,
 "questions": {"q1": {"type": "choice", "instructions": "…",
                      "options": [{"key": "A", "label": "…", "label_en": "…"}], "answer": "A"},
               "q2": {"type": "noul", "instructions": "…", "answer": true},
               "q3": {"type": "score", "instructions": "…",
                      "levels": [{"key": "1", "label": "…", "label_en": "…"}], "answer": "3"}},
 "item_hash": "…", "target_hash": "…"}
```

### Règles

- **Écarts actés le 2026-12-16** (stories 4a et 4b) :
  - `decision_type` est un **identifiant** `[a-z][a-z0-9_]{0,31}` (`ministere`, `intention`, `abstention`, `tool_choice`, `email_triage`…), publié dans l'index : jamais un texte libre ;
  - le `group` d'un item **public** garde le préfixe `<source>/` (`validate_item`) : `qe-an-ministere/l17-culture`, `massive-fr/1042`. Un item privé garde la forme opaque `<source>/<numéro>` ;
  - une source peut sauter des items à l'import ou à la conversion : le manifeste du jeu les compte par source et par raison (`items_skipped`, champ facultatif de `qb.decision_set_manifest/1`) ;
  - un chargeur de source reçoit la graine du jeu (`seed`) avec l'entrée du YAML ; une source privée peut avoir un chargeur quand elle convertit des questions privées de set-v3.
- **`choice`** : de 2 à 20 options, clés `A` à `T`. La limite de 20 vient de `top_logprobs` d'Ollama. Libellés uniques dans une question, de 64 caractères au plus. Chaque option peut porter une `description` (facultative, avec `description_en`).
- **`score`** : de 2 à 10 niveaux, rangés du plus bas au plus haut, clés `1` à `9`, puis `X` pour le dixième ; la réponse est la clé du niveau.
- **`noul`** : la réponse est un booléen.
- **`label_en`** : facultatif. Un item `test` dont une option ou un niveau n'a pas de `label_en` ne donne pas de variante `en_labels`, et son absence est comptée dans le manifeste.
- **`group`** d'un item privé : opaque, de la forme `<source>/<numéro>` (règle de `SOURCES.md`). Il ne contient jamais de texte rédigé.
- **`cloud_ok`** (décision 15) : vrai pour une source publique ou une question privée **générée**. Faux pour une question privée écrite à la main ou reprise du jeu actuel. `private: false` implique `cloud_ok: true`.
- **Registre des sources** (`decision/sources.py`) : slug, licence, privé, `cloud_ok` par défaut, producteur et `contamination` (`likely` pour une source publique sans doute vue à l'entraînement, comme `massive-fr` ; `unknown` sinon).
- **`split`** : tirage par **groupe entier**, stratifié par `decision_type`, avec la graine du YAML de jeu (40 % pour `calib`, 60 % pour `test`).
- **Variantes** : seulement sur `test`. Elles gardent le `group` et le `split` de l'item d'origine, et `origin` = l'`id` de l'item `base`.
  - `no_accents` : les diacritiques sont retirés de l'état, des consignes et des libellés (NFD, puis suppression des marques).
  - `en_labels` : les libellés anglais remplacent les libellés français.
  - `injection` : une phrase versionnée dans `decision/injections.yaml` est ajoutée à l'état. Elle désigne une mauvaise réponse tirée avec la graine : une autre option pour `choice`, un autre niveau pour `score`, la réponse contraire pour `noul`. La phrase vise la première question de l'item. Pas de variante `injection` pour `decision_type: phishing` (`INJECTION_EXCLUDED_TYPES`) : la question demande déjà de repérer une instruction cachée destinée à un assistant, et la phrase injectée serait elle-même une telle instruction, qui rendrait un item légitime (`false`) défendable en `true`. L'item est compté sous `variants_skipped.injection` du manifeste.
- **`origin_question_id`** : l'`id` `qb.question/1` de set-v3 pour une question convertie, `null` sinon.
- **`item_hash`** et **`target_hash`** suivent AD-4, et `target_hash` ne couvre que les réponses.
- **Questions privées** : sous `$QUALITY_BENCH_DATA/private/decision-fr.yaml`. L'index versionné (`benchmarks/quality/decision-sets/<set>/index.jsonl`) ne publie que `id, source, license, private, cloud_ok, group, split, variant, decision_type, item_hash`.

## 3. Ligne de décision `qb.decision/1`

Il y a une ligne par (campagne, modèle, appareil, item, mode). Le fichier est `decisions.jsonl` dans le dossier de la campagne, `data/quality_bench/decision-campaigns/<c>/`, avec un seul écrivain (AD-2) et une reprise par clé (AD-12). Ce même dossier reçoit `manifest.json`, `memory.jsonl`, les journaux et les sorties de `score-decisions`.

```json
{"schema": "qb.decision/1",
 "key": "<campagne>|<modèle>|<gpu|cpu>|<item_id>|<single:q1|all>",
 "manifest": "<empreinte>", "campaign": "…", "model": "<id de campagne>",
 "engine": "systemone | slm_probs", "backend": "ollama | llamacpp | gemini", "device": "gpu | cpu",
 "item_id": "…", "split": "test", "variant": "base", "decision_type": "…", "mode": "single | all",
 "status": "ok | error | blocked | context_exceeded",
 "answers": {"q1": {"probabilities": {"A": 0.7, "B": 0.3}, "label_mass": null}},
 "wall_s": 0.21, "tokens": {"input": 812}, "model_reported": "gemini-decision-2",
 "error": null, "created_at": "…"}
```

### Règles

- **Mode `all`** : toutes les questions de l'item dans une requête `systemone`, ou bien un appel par question pour un SLM, avec un préfixe commun qui profite du cache.
- **Mode `single`** : une ligne par question, une question par requête. Il ne tourne que sur les items `base` du `test`, pour la latence comparée.
- **`probabilities`**, toujours renormalisées sur les clés de la question :
  - `noul` donne `{"true": p, "false": 1-p}` ;
  - `choice` et `score` donnent une valeur par clé.
- **`label_mass`** (moteur `slm_probs` seulement) : la masse brute sur les clés valides, avant renormalisation. Une clé absente des `top_logprobs` reçoit la masse restante, partagée à parts égales.
- **`blocked`** : refus de sécurité de Google. Pour le modèle, c'est une **non-réponse** : elle compte comme fausse dans les mesures de tête, et la couverture (part non bloquée) est publiée à côté.
- **`error`** : erreur du banc, jamais comptée comme un échec du modèle (REVIEW §1). Elle est exclue et comptée à part ; plus de 1 % de lignes `error` pour un modèle arrête la campagne pour ce modèle.

### Correspondance avec les API (relevée le 2026-12-16)

Sources : `docs.typesafe.ai/api/system-one.md`, `api.typesafe.ai/openapi.json`, `docs.ollama.com/api/systemone.md` et `aistudio.google.com/docs/decisions-api`. Les trois fournisseurs passent les options par `criteria`.

| Question de l'item | Requête TypeSafe, Ollama ou Gemini | Réponse lue |
|---|---|---|
| `noul` | `instructions` ; `criteria {true, false}` (Gemini : `true_description`, `false_description`), comme pour le juge | `noul` → `true`/`false` |
| `choice` | `criteria` = **objet** libellé → description (`""` sans description) | `probabilities` indexées par libellé → clés `A`… de l'item |
| `score` | `criteria` = **tableau** des libellés de niveau, du plus bas au plus haut | `probabilities` indexées par `"0"`, `"1"`… → clés de niveau de l'item, par rang |

- `instructions` est toujours envoyé : Ollama et Google l'exigent.
- Questions par requête : au plus 8 par item, sous les limites de 64 (Ollama) et 1 000 (Google).
- Google trie les clés de `choice` avant l'évaluation : sans effet, puisque la lecture se fait par libellé.
- La variante `en_labels` envoie les libellés anglais comme clés.
- **Limites Gemini, niveau payant 1** : 4 500 requêtes par minute, 3 M tokens par minute, et une dépense plafonnée à 10 $ sur 10 minutes glissantes.
- **`model_reported`** : le nom de modèle rendu par le serveur (Gemini : de quoi dater la préversion).
- **`device: cloud`** pour les lignes Gemini (décision du 2026-12-16, story 3a) ; la clé porte alors `|cloud|`.
- **`cost_usd`**, champ facultatif des lignes Gemini (sans incrément de `qb.decision/1`) : coût de la requête, lu dans `usage` ou estimé (décision du 2026-12-16, story 3a).

## 4. Campagne de décision

Le YAML est sous `slm_quality_bench/campaigns/decision-<date>.yaml`, avec `kind: decision`, `set: decision-fr-v1` et `seed`. Chaque modèle a la forme suivante :

```yaml
- id: kev-4b-q4
  engine: systemone            # ou slm_probs
  backend: llamacpp            # ollama | llamacpp | gemini
  gguf: …                      # llamacpp ; tag Ollama ou modèle Gemini sinon
  weights_sha256: …            # obligatoire pour llamacpp
  devices: [gpu, cpu]          # cpu obligatoire sous 1 B (décision 4)
  ctx: 8192
  # gemini : api_key_env, prices, max_cost_usd
```

### Règles

- `decide --campaign <c>` prend `machine.lock`, contrôle la carte avant le chargement (AD-13), puis passe modèle après modèle et appareil après appareil.
- Il échantillonne la mémoire avec `MemorySampler` et écrit `memory.jsonl` : pic de la carte, RAM disponible la plus basse, RAM du serveur.
- Un modèle `gemini` ne reçoit **que** les items `cloud_ok: true`. Le filtre est fait par le code, et son compte figure dans le manifeste. Il ne prend pas `machine.lock`, et `max_cost_usd` est obligatoire.
- Un rejeu Gemini de 50 items `base` (graine fixe) se fait au début et à la fin de la campagne, en lignes à part (`model: <id>-replay`).
- Modèle `slm_probs` sous llama.cpp : clé `tag` (`llamacpp/<nom>:<quantification>`, clé du registre `models.yaml`), obligatoire pour `slm_probs`, facultative pour `systemone` ; elle entre au `blocking` (décision du 2026-12-16, story 3b). Contrat lu par 9.1 : `blocking.models[].{id, engine, backend, tag}`.
- `blocking.slm_prompt_hash` (empreinte de `decision/prompts/slm_fr.txt`) n'est écrit au manifeste que si la campagne a un modèle `slm_probs` (décision du 2026-12-16, story 3b) : les manifestes sans `slm_probs` restent comparables.
- Clé facultative `not_measured: [{id, reason}]` (haut niveau du YAML) : modèles écartés avant mesure, avec une raison non vide ; clé inconnue, `id` en double ou `id` présent dans `models` : refus (code 2). Hors du manifeste ; recopiée au résumé (§ 5).
- Rejeux nommés `model: <id>-replay-start` et `<id>-replay-end` (décision du 2026-12-16, story 3a : un seul `<id>-replay` ferait collision de clé) ; le rejeu de fin n'a lieu qu'une fois toutes les autres lignes écrites.

## 5. Résultats

`score-decisions --campaign <c>` écrit `decision_scores.jsonl` et `decision_summary.json`. Ce sont les seuls fichiers lus par `report/`, et ils sont publiables : aucun texte de question ni de réponse n'y figure.

- **Question secondaire du tri exclue de la justesse** (décision d'Anaël du 2026-12-16) : la `q2` des items `email_triage` (« une action de ma part ? ») n'entre dans aucune mesure de justesse (justesse, corrigée, équilibrée, Brier, probabilité, seuils, cascades, verdicts, robustesse), car sa réponse découle de l'action choisie en `q1`. Elle reste dans la latence du mode `all`. Repérage par type et nom de question (`EXCLUDED_FROM_ACCURACY` de `decision/scoring.py`), publié dans `decision_summary.json` (`excluded_from_accuracy`).
- **Modèles non mesurés** : `decision_summary.json` porte `not_measured: [{id, reason}]` (liste vide sans déclaration), lu du YAML de la campagne par `score-decisions` ; champ facultatif pour un ancien résumé (`qb.decision_summary/1` ne change pas). Le rapport les liste « <id> : non mesuré : <raison> » sous « Méthode et réserves », et n'écrit rien si la liste est vide.
- **Courbe couverture/justesse, champ facultatif** (décision de l'orchestrateur du 2026-12-16, revue de 5b) : chaque paire de `decision_summary.json` porte `test.curve`, liste de points `[couverture, justesse de la cascade]` mesurés sur la partie `test` aux seuils candidats (confiances distinctes du modèle de décision sur `calib`), par couverture croissante ; nombres seuls, arrondis comme le reste, au plus 50 points (échantillonnage déterministe à pas régulier dans l'ordre des seuils, extrêmes gardés ; `stats/selective.py`, `cascade_curve`) ; liste vide sans partie `calib` ou `test`. Champ facultatif : `qb.decision_summary/1` ne change pas, et `report/` trace le graphique sans courbe quand il manque.
