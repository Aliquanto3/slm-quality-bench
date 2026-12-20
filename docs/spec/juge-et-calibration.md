# Juge et calibration

Interface, lignes de jugement et lots : AD-16 du spine d'architecture.

## Critères

Chaque critère de rédaction est formulé en **question fermée** (oui ou non), pour être jugé critère par critère, avec une ligne de `judgment.jsonl` par critère.

**Critères de comptage (décision d'Anaël, 2026-10-17, depuis `set-v2`).** Les juges LLM comptent mal : un critère qui demande de compter (mots, phrases, paragraphes, lignes, éléments de liste) porte un `check` structuré et est vérifié par le code (`grading/counting.py`, règles dans `questions/SOURCES.md`). Il n'est ni soumis au juge, ni étiqueté, ni calibré ; le correcteur `judge_criteria@2` combine les verdicts du code et ceux du juge. 69 critères sur 418 sont dans ce cas ; les critères ambigus restent au juge. Le volume de jugements de la campagne (~11 000 ci-dessous) baisse d'environ 16 % (349 critères jugés sur 418).

Les questions de rédaction ne sont **pas privées** : le juge doit voir la consigne, et une tâche ouverte notée sur critères craint peu la contamination. Aucune question privée ne quitte la machine.

## Configurations comparées

| Configuration | Principe | Coût estimé de la campagne |
|---|---|---|
| Winnow-E4B seul | modèle de décision ouvert (Gemma 4 E4B, Apache-2.0), qui renvoie une probabilité par question fermée, en local | nul |
| Winnow-E4B en cascade | Winnow accepte quand il est confiant, sinon il escalade vers Haiku 5.5 (ou vers Opus 5.5, cascade simulée à côté) | < 2 $ (Haiku) |
| MiMo-V2.6-Pro | juge LLM cloud (0,435 $ / 0,87 $ par M de tokens) | ~10 $ |
| Claude Haiku 5.5 | juge LLM cloud en batch (0,10 $ / 0,50 $ par M de tokens, −50 % en batch, tokenizer +30 %) | ~2 $ |
| Claude Opus 5.5 | juge LLM cloud en batch (4 $ / 20 $ par M de tokens, −50 % en batch, tokenizer +30 %, effort `medium`) ; décision d'Anaël, 2026-10-17 | ~0,01 $ par jugement en lot : ~15 $ pour le pilote, 60 à 150 $ pour la campagne complète |

Cinq configurations : Winnow seul, MiMo, Haiku, Opus seul, et la cascade (simulée avec Haiku **et** avec Opus comme juge de repli, mêmes seuils). Le pilote (~1 270 critères jugeables) coûte une fraction de la campagne complète.

- **Volume :** environ 11 000 jugements, soit (80 × 20 + 40 × 15) réponses × ~5 critères. Le prix ne départage pas les configurations : c'est l'accord avec les étiquettes qui décide.
- **Prix :** relevés le 2026-10-10 sur des agrégateurs, revérifiés le 2026-10-12 (story 7) et consignés avec leur source et leur date dans `slm_quality_bench/judges.yaml` :
  - Haiku 5.5 : 0,10 $ / 0,50 $ par M de tokens jusqu'à 100 000 tokens d'entrée par requête, 0,50 $ / 2,50 $ au-delà, −50 % en lot (page officielle https://platform.claude.com/docs/en/about-claude/pricing, lue le 2026-10-12) ;
  - Opus 5.5 : 4 $ / 20 $ par M de tokens, −50 % en lot (2 $ / 10 $), sans palier de contexte long, tokenizer environ +30 % (page officielle https://platform.claude.com/docs/en/about-claude/pricing, lue le 2026-10-17) ;
  - MiMo-V2.6-Pro : 0,435 $ / 0,87 $, lecture en cache 0,0036 $ (blog LiteLLM « Day 0 Support: Xiaomi MiMo V2.6 » et agrégateurs, lus le 2026-10-12 ; page officielle de Xiaomi non atteinte ; le banc compte toute l'entrée au prix plein, donc par excès) ;
  - Perplexity Decider v1.1 (`pplx-decider-v1.1-27b`) : 0,02 $ par M en entrée, sortie gratuite (OpenRouter, llmreference.com, relevés le 2026-10-07 et non revérifiés : point d'accès encore inconnu).
- **Cascade :** ce n'est pas un juge lancé. Elle se simule hors ligne depuis les jugements de Winnow et de Haiku (`winnow-cascade-haiku@<bas>-<haut>`), ou de Winnow et d'Opus (`winnow-cascade-opus@<bas>-<haut>`), pour régler ses seuils (mêmes marges pour les deux) ; si elle est retenue, elle devient une entrée de `judges.yaml`.
- **Winnow-E4B :**
  - dépôt `EldanRing/Winnow-E4B` (Apache-2.0, publié le 2026-09-24) ;
  - seuls les GGUF Q8_0 (8,01 Go) et BF16 sont publiés, pour un pic de 8,56 Gio en texte 8K : au-delà des 8 Go de la RTX 3050, un déport partiel en CPU est à vérifier ;
  - il est interrogé par le contrat `POST /v1/systemone` (question `noul`, probabilité de vrai, verdict à ≥ 0,5), pas par un serveur précis ;
  - il tourne seulement pendant la phase de jugement, jamais pendant la génération (8 Go de VRAM) ;
  - sa tenue en français n'a pas pu être mesurée à la story 7 (voir « Mesures sur la tour ») : procédure manuelle ci-dessous, puis calibration (story 9).
- **Serveur du juge local :** trois options étaient ouvertes :
  - WSL2 avec CUDA et `winnow-inference`, validé seulement sous Linux/CUDA et macOS, qui demande au moins 10 Go de VRAM en texte 8K ;
  - Winnow-E4B importé dans Ollama 0.40.2 comme modèle `decision`, Ollama servant `/v1/systemone` ;
  - Perplexity Decider hébergé.
- **Décision (Anaël, story 7, 2026-10-12) :** Winnow-E4B importé dans Ollama 0.40.2 comme modèle à capacité `decision`, sous l'étiquette `winnow-e4b`, Ollama servant `/v1/systemone` sur `127.0.0.1:11434` (entrée `winnow` de `judges.yaml`). Le préflight de la génération exclut déjà tout modèle `decision` (AD-9) : Winnow ne sert qu'à la phase de jugement. Decider hébergé reste le repli (entrée `decider`, `endpoint: null` tant que son point d'accès n'est pas relevé : le lancement est refusé).
- **Juge local servi par `llama-server` (piste décision, story F, 2026-12-15) :** `kind: systemone` accepte `server: llamacpp` (défaut `ollama`). Le banc lance lui-même `llama-server` (llama.cpp b13097, qui sert `/v1/systemone` si le GGUF porte la métadonnée `{arch}.decision.type`), juge, puis l'arrête. Clés : `binary` et `gguf` (chemins absolus), `build` (ex. `b13097`), `ngl` (entier ≥ 0 ; `0` = processeur seul, le banc ajoute `--device none`), `ctx` (8192 par défaut), `wait_s` (600 par défaut), `weights_sha256` obligatoire ; `endpoint`, `ollama_url` et `unload_after` interdits (le port est libre à chaque lancement ; `blocking.judge.endpoint` vaut la chaîne fixe `llama-server://127.0.0.1`, sans port, stable d'un lancement à l'autre). `server`, `build`, `ngl` et `ctx` entrent dans `config_hash` ; `binary`, `gguf` et `wait_s` non. Déroulé de `judge` : `machine.lock`, `/api/ps` d'Ollama lu au mieux (un modèle chargé refuse), contrôle du GPU (AD-13), sha256 du GGUF contre `weights_sha256` (écart : code 2, aucun serveur), arrêt d'un `llama-server` resté d'un banc tué, lancement `-m <gguf> -c <ctx> -ngl <ngl> --parallel 1 --host 127.0.0.1 --port <libre>`, attente de `/health`, contrôle de `/props` (`model_path`, premier segment de `build_info` = `build`), `server_version` = `llamacpp-<build_info>`. Le serveur est arrêté à toute sortie (fin, arrêt propre, erreur, Ctrl+C). Sonde `/v1/systemone` juste après le lancement, avant le manifeste (requête fixe écrite dans `judge/systemone.py`, aucune donnée de campagne) : statut 501 (GGUF sans `decision.type`) arrête en code 2, serveur arrêté, ni manifeste ni ligne écrits (un GGUF remplacé n'est donc pas bloqué à la reprise). `binary` ou `gguf` absent : code 2. Journal du serveur : `campaigns/<c>/llamacpp-<n>.log`. Les juges Ollama ne changent pas (même `config_hash`).
- **Mesures sur la tour : non faites.** Pendant la story 7, les permissions de la session ont refusé tout accès au dépôt `EldanRing/Winnow-E4B` (téléchargement, lecture) et toute sonde de `/v1/systemone` sur Ollama ; l'orchestrateur a donc interdit le téléchargement, l'import dans Ollama et l'appel réel. Le juge est écrit et testé contre le **contrat** (faux serveur) ; restent à mesurer : déport en CPU du Q8_0 (8,01 Go sur 8 Go de VRAM), durée par requête, conformité du contrat réel, tenue en français.
- **Procédure manuelle (à faire à la main avant la calibration, hors campagne, `machine.lock` libre ; non exécutée à la story 7) :**
  1. télécharger à la main le GGUF Q8_0 de `EldanRing/Winnow-E4B` à une révision épinglée, comparer son `sha256` à `SHA256SUMS` du dépôt et le reporter dans `weights_sha256` de l'entrée `winnow` ;
  2. l'importer : `Modelfile` réduit à `FROM <chemin du GGUF>`, puis `ollama create winnow-e4b -f Modelfile` ;
  3. `ollama show winnow-e4b` : la capacité `decision` doit figurer ; sinon l'option tombe et le repli Decider s'applique ;
  4. Ollama sans autre modèle chargé (`ollama ps` vide), envoyer une requête d'essai à `POST http://127.0.0.1:11434/v1/systemone` (deux questions `noul`) et comparer la réponse au contrat de `slm_quality_bench/judge/systemone.py` (requête `{model, state, questions}` avec `questions` indexé par id de critère ; réponse `{model, answers, usage}` avec `answers` indexé par les mêmes ids et `usage.input_tokens`/`output_tokens`) ; tout écart se corrige dans `systemone.py` et ses tests ;
  5. mesurer : `ollama ps` (`size`, `size_vram` : part déportée en CPU), `nvidia-smi` (pic de VRAM), durée de 10 requêtes sur des réponses de rédaction du pilote ;
  6. lancer `python -m slm_quality_bench judge --campaign <pilote> --judge winnow`, puis relire `judgment-winnow/` ; la tenue en français se mesure à la calibration (story 9) ;
  7. décharger Winnow (`keep_alive: 0`, fait par `judge` en fin de lancement ; sinon `curl http://127.0.0.1:11434/api/generate -d '{"model": "winnow-e4b", "keep_alive": 0}'`) et vérifier `ollama ps` vide : le GPU doit être libre avant toute génération ;
  8. consigner les mesures ici ; la version servie est lue au lancement de `judge` (`/api/version`, `ollama-<version>`) et figée dans `blocking.judge.server_version` du manifeste du jugement (revue du 2026-10-17 : `server_version` reste à `null` dans `judges.yaml`, ou y fixe une version que le serveur doit servir).
- **Repli si Winnow est inutilisable :** Perplexity Decider v1.1 hébergé (poids Apache-2.0, ~0,02 à 0,04 $/M en entrée). Sa base Qwen3.8-27B impose de mesurer le biais Qwen.
- **Gemini Decision 2** (`gemini-decision-2`, préversion du 2026-12-15, entrée `gemini-decision`, décision d'Anaël du 2026-12-16) : juge hébergé `kind: systemone` avec `api: gemini` (API Decisions de Google, `POST /v1beta/decisions`, en-tête `x-goog-api-key`, champ `input`, critères en `true_description` / `false_description`, tokens lus dans `usage.total_input_tokens` / `total_output_tokens`) ; clé dans `GEMINI_API_KEY` ; 0,10 $ par M en entrée, sortie nulle (relevé le 2026-12-16). Règles des juges non locaux : questions privées refusées, `--max-cost-usd` obligatoire, pas de `machine.lock`.
  - **Offre payante obligatoire** : l'offre gratuite sert à améliorer les produits de Google, avec relecture humaine possible ; elle contaminerait le banc.
  - Préversion, nom de modèle non daté : Google peut le changer, et sa doc demande de recaler les seuils d'une version à l'autre. Français non documenté : à mesurer à la calibration.
  - Un identifiant de critère hors `[A-Za-z0-9_-]{1,64}` part en clé de position (`q0`, `q1`…), remise sur l'identifiant à la lecture. Un statut 400 de sécurité (`safety`, `prohibited_content`, `blocklist`, `image_safety`, `content_blocked`) fait échouer les unités de la requête sans arrêter le jugement : il se lit dans `error.code` (format de la page Decisions) ou, au format d'erreur standard de Google, dans `error.status` ou `error.details[].reason`. Un 400 de clé refusée (`API_KEY_INVALID`, ou message qui parle de clé d'API) arrête le lancement, comme 401, 403 et 404 ; 429 et 5xx sont réessayés. Réponse sans `usage.total_input_tokens` lisible : coût estimé comme avant l'envoi, avec un avertissement au journal.
- **Haiku 5.5** (`claude-haiku-5-5`) :
  - SDK `anthropic`, Message Batches, verdict par sortie structurée ;
  - la température n'est pas réglable : l'API refuse toute valeur non par défaut de `temperature`, `top_p` ou `top_k`, et le modèle réfléchit par défaut ;
  - l'effort et le réglage de réflexion sont consignés dans le manifeste du jugement ;
  - la stabilité du verdict est mesurée par rejeu à la calibration.
- **MiMo-V2.6-Pro** (`mimo-v2.6-pro`) : SDK `openai` sur `https://api.xiaomimimo.com/v1`.
- **Clés d'API :** lues dans `os.environ` (`ANTHROPIC_API_KEY`, `MIMO_API_KEY`, `PERPLEXITY_API_KEY`), que `disable_telemetry()`, appelé en tête de la CLI, complète depuis le `.env` de la racine (ignoré par git) sans écraser l'environnement ; jamais dans un fichier versionné ni dans un journal.
- **Commande (story 7) :** `python -m slm_quality_bench judge --campaign <c> --judge <id> [--max-cost-usd X]`, plafond obligatoire pour un juge cloud. Réglages retenus pour Haiku : `effort: low`, `thinking: {type: adaptive}`, `max_tokens: 8192` (2048 à la story 7, relevé à la revue du 2026-10-17 : la réflexion adaptative compte dans `max_tokens` et pouvait l'épuiser avant le verdict, facturé en `error` ; même valeur pour Opus, en lots de 100) ; pour MiMo : `max_tokens: 2048`, réflexion non envoyée (valeur par défaut du service).
- **Essai réel des juges cloud (story 7, 2026-10-12) :** campagne jetable `trial-judge-20261012` sous `data/quality_bench/campaigns/` (non versionnée), 2 questions publiques de `writing-fr.yaml` (`writing/writing-fr/0001`, réclamation ; `0002`, relance fournisseur), une bonne et une mauvaise réponse synthétique chacune, soit 20 critères par juge, `--max-cost-usd 0.25`.
  - **Haiku 5.5** (un lot de 20 requêtes, terminé en 3 min) : 20 verdicts, 0 erreur ; 19 205 tokens d'entrée, 200 de sortie (aucune réflexion visible à `effort: low`) ; **0,0010 $** (estimation préalable 0,0110 $).
  - **MiMo-V2.6-Pro** (20 appels en 2 min) : 20 verdicts, 0 erreur ; environ 500 tokens d'entrée et 11 à 602 de sortie (réflexion) par critère ; **0,0060 $**.
  - **Accord :** les deux juges rendent les mêmes 20 verdicts, tous conformes à l'attendu : bonnes réponses vraies sur les 10 critères ; mauvaises réponses fausses sur 9 critères sur 10, la seule exception (`0002`, c2, corps de moins de 120 mots) étant vraie à juste titre.
  - Paramètres acceptés tels quels par les API : lot Haiku avec `output_config.format` (json_schema) + `thinking: adaptive` + `effort: low` ; MiMo avec `max_completion_tokens`, sans `thinking` envoyé, verdict JSON lu dans le contenu.
  - Dépense totale de l'essai : 0,0070 $.
- **Écartés :**
  - un juge propriétaire écarté : prix non publié ;
  - un petit juge de la même famille : anglais seul ;
  - Perplexity Decider en local : ~49 Gio, sans GGUF.

## Calibration

- **Référence :** environ 100 étiquettes humaines, produites par Anaël sur des réponses de rédaction du pilote, critère par critère. Une étiquette porte la même clé qu'un jugement.
- **Mesures par configuration :**
  - accord avec les étiquettes ;
  - coût ;
  - pour la cascade, part des jugements escaladés ;
  - écart d'accord entre réponses de candidats Qwen et de non-Qwen (biais Qwen, selon la famille déclarée par modèle) ;
  - pour un juge cloud, stabilité du verdict par rejeu.
- **Commande (story 9) :** `python -m slm_quality_bench calibrate-sample --campaign <c> [--size 100] [--seed S]` tire l'échantillon à étiqueter (`calibration/labels-todo-<c>.{jsonl,md}`, moitié Qwen, un critère par réponse tant que possible) ; avec `--strata [JURY] --name NOM [--false-share F]`, le tirage est stratifié par le consensus d'un jury de juges existants (défaut `opus,mimo,gemini-decision` ; « false » si plus de la moitié du jury dit faux, sinon « true », égalité comprise), quotas `floor(size × F + 0.5)` (F = 0,5 par défaut) et reste, fichiers `labels-todo-<c>-<nom>.{jsonl,md}` (à l'aveugle, même rendu) et manifeste `sample-<c>-<nom>.json` (`qb.calibration_sample/1` : graine, jury, taille de chaque strate avant et après exclusion des clés déjà étiquetées ou tirées, par groupe Qwen / non-Qwen, juges qui ont restreint le réservoir, clés tirées) dont le rapport se servira pour pondérer par strate ; `python -m slm_quality_bench calibrate --campaign <c> [--min-agreement X] [--max-qwen-bias Y] [--cascade-margins …] [--projected-judgments N]` écrit `campaigns/<c>/calibration-report.{md,json}`. Les deux sont en lecture seule, sans réseau ni verrou, et n'écrivent que hors dépôt. Étiquettes `qb.label/1` dans `calibration/labels.jsonl`, multi-campagnes : `labels-todo-<c>.jsonl` rempli y est ajouté à la fin, jamais en remplacement (`label` : `true`, `false`, `"undecidable"` ou `null`, avec `author` et `labeled_at` dès qu'elle est posée). Sans les deux seuils, le rapport dit « seuil non fixé » et ne recommande rien ; avec, il propose une configuration sans jamais l'appliquer. Le rejeu de stabilité d'un juge cloud passe par un identifiant distinct `<id>-replay`, alias YAML de `<id>` dans `judges.yaml` : `haiku-replay`, `opus-replay` et `gemini-decision-replay` (story 11.3, 2026-12-20). Un rejeu est un appel payant : `--max-cost-usd` obligatoire, lancé seulement avec l'accord d'Anaël. Détail des mesures et des codes : `slm_quality_bench/questions/SOURCES.md`, section « Calibration du juge ».
- **Décision :** le juge retenu est consigné avant la campagne, désigné dans la configuration de campagne et figé dans le manifeste du jugement. Le seuil d'accord minimal et le biais Qwen maximal toléré restent à définir par l'utilisateur, au plus tard à la calibration.
- **Calibration du pilote (Anaël, 2026-10-25) :** 100 étiquettes humaines sur `pilot-20261017` (88 vraies, 12 fausses ; moitié Qwen). Seuils fixés : accord minimal 0,95, biais Qwen maximal 0,05. Accord : Opus 100 % [96,3 ; 100], biais 0 pt ; MiMo 97 % [91,5 ; 99,0], +2 pts ; Haiku 90 % [82,6 ; 94,5], +4 pts, au niveau d'un juge qui répondrait toujours vrai et surtout indulgent (7 faux acceptés sur 12). Configurations admissibles : `mimo`, `opus` ; Winnow non lancé, cascades non simulées. Juge retenu : `opus` (`grading.judge`) pour `full-20261018` et les campagnes qui lui sont comparées (admissions, `bonsai2-20261023`), qui gardent le même juge ; rejeu de stabilité `opus-replay` à mesurer. `mimo` reste le repli bon marché admissible.
