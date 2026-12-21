# Lancer une campagne de décision

Commande `decide` de la piste décision (story 3a, AD-20, `docs/spec/contrat-decision.md` § 3 et 4) : moteur `systemone` servi par Ollama, par `llama-server` (llama.cpp) ou par l'API Decisions de Google (Gemini). Les lignes `qb.decision/1` vont dans `decision-campaigns/<c>/decisions.jsonl` sous `$QUALITY_BENCH_DATA` (défaut : `data\quality_bench\`), avec `manifest.json`, `memory.jsonl` et `log-decide.log`.

## Avant le lancement

- Modèle écarté avant mesure : le déclarer sous `not_measured: [{id, reason}]` dans le YAML (hors de `models`) ; `score-decisions` le recopie au résumé et le rapport l'affiche « non mesuré : <raison> ».
- Jeu construit : `build-decision-set --set decision-fr-v1` (`decision-sets\decision-fr-v1\items.jsonl` sous les données).
- YAML de campagne versionné : `slm_quality_bench/campaigns/decision-<date>.yaml`, `kind: decision` (forme dans la docstring de `slm_quality_bench/decision/campaign.py`).
- Modèles Ollama installés (`ollama pull`), Ollama démarré si la campagne en compte un, même pour un lancement `--model` d'un autre modèle : sa version et le `digest` de chaque modèle entrent au manifeste.
- Modèles llama.cpp : GGUF et `llama-server.exe` présents, `weights_sha256` relevé (contrôlé avant chaque lancement ; écart : code 2). Un GGUF sans métadonnée `decision.type` répond 501 à la chauffe : code 2, aucune ligne.
- Modèle Gemini : clé dans la variable nommée par `api_key_env` (jamais dans le YAML), `max_cost_usd` obligatoire. Seuls les items `cloud_ok: true` partent ; le compte de l'exclusion est dans `manifest.json` (`blocking.cloud_filter`).
- Aucune génération en cours : `decide` prend `machine.lock` dès qu'un modèle local est choisi (un modèle Gemini seul ne le prend pas).

## Lancement (processus détaché)

Dans un terminal PowerShell à part, ou détaché par un agent (`Start-Process`, journal sous `data\`), jamais au premier plan du shell de Claude Code :

```powershell
cd <dépôt slm-quality-bench>
$env:GEMINI_API_KEY = "<clé>"   # seulement si la campagne a un modèle Gemini
Start-Process -WindowStyle Hidden .venv\Scripts\python -ArgumentList "-m","slm_quality_bench","decide","--campaign","decision-<date>" -RedirectStandardError data\quality_bench\decide-<date>.err
```

`--model <id>` limite le lancement à un modèle de la campagne.

## Déroulement

1. Rejeu Gemini de début (`<id>-replay-start`) : `replay.count` items `base` `cloud_ok` (50 par défaut), tirés avec la graine, en mode `all`.
2. Modèle après modèle, appareil après appareil (`devices: [gpu, cpu]`) : une ligne `all` par item, et une ligne `single:<q>` par question des items `base` du `test`.
   - Ollama `gpu` : l'Ollama de la machine ; modèle déchargé en fin de passe.
   - Ollama `cpu` : un `ollama serve` lancé par le banc sur un port libre, masqué de la carte (`CUDA_VISIBLE_DEVICES=-1`, `OLLAMA_VULKAN=false`, `GGML_VK_VISIBLE_DEVICES=-1`), journal `ollama-cpu-<n>.log`, arrêté en fin de passe.
   - llama.cpp : `llama-server` lancé par le banc (`-ngl 0 --device none` pour `cpu`), journal `llamacpp-<n>.log`, arrêté en fin de passe, même sur erreur.
   - Une requête de chauffe, non comptée, ouvre chaque passe locale ; la mémoire de la machine est échantillonnée (`memory.jsonl`).
3. Rejeu Gemini de fin (`<id>-replay-end`), seulement quand toutes les autres lignes de la campagne sont écrites.

## Suivi, arrêt, reprise

- `status --campaign decision-<date> [--json | --watch 60]` : lignes faites sur lignes prévues, par modèle (lecture seule).
- Arrêt propre : fichier `STOP` dans `decision-campaigns\<c>\` ou Ctrl+C, lu entre deux lignes (code 0).
- Reprise : la même commande ; les clés présentes sont sautées, le manifeste est comparé avant toute ligne (YAML, jeu ou code changé : code 1, nouvel identifiant de campagne).
- Un modèle s'arrête (code 1 en fin de commande, les autres modèles continuent) sur : serveur injoignable, refus 401/402/403/404, plus de 1 % de lignes `error`, plafond `max_cost_usd` atteint avant un envoi (coût cumulé au journal), `max_attempts` envois Gemini en 429 ou 5xx. Aucune ligne `error` n'est écrite pour les items non tentés.

## Modèles `slm_probs` (probabilités d'options, story 3b)

Un petit modèle génératif répond comme un modèle de décision : un seul jeton, et on lit la probabilité de chaque option (`logprobs` d'Ollama, `n_probs` de llama.cpp) au lieu d'échantillonner du texte.

- YAML : `engine: slm_probs`, `backend: ollama | llamacpp`, `tag` = clé du registre `slm_quality_bench/models.yaml` (tag Ollama, ou `llamacpp/<nom>:<quantification>`, obligatoire aussi pour llama.cpp). Un modèle hors registre est refusé (code 2) ; le `digest` d'Ollama est lu au lancement et comparé à la reprise (manifeste). Jamais `gemini`.
- Prompt versionné : `slm_quality_bench/decision/prompts/slm_fr.txt` (options `A) libellé`…, « Réponds par la seule lettre de l'option. ») ; son empreinte `slm_prompt_hash` entre au `blocking` du manifeste. Le mode `all` fait un appel par question avec le même préfixe (état et consigne commune), pour que le cache de préfixe joue ; la durée de la ligne est la somme des appels.
- Ligne `qb.decision/1` : même forme qu'en 3a, avec `engine: slm_probs` et `label_mass` (masse brute sur les lettres valides, avant répartition de la masse manquante).
- Passe processeur : la même que pour `systemone` (`-ngl 0 --device none`, ou `ollama serve` masqué de la carte).

### Sonde avant la campagne

Le support de `logprobs` dépend du modèle et de la version d'Ollama (0.40.21 sur la tour). À lancer sur la tour, pour chaque modèle, avant la campagne :

```powershell
.venv\Scripts\python -m slm_quality_bench decide --campaign decision-<date> --probe --model <id>
```

La sonde prend `machine.lock`, charge le modèle sur son premier appareil, envoie deux fois un item inventé fixe (le second appel est chronométré) et écrit sur la sortie standard : `logprobs` rendus ou non, `label_mass`, probabilités, durée. Elle n'écrit rien dans la campagne : le journal et le fichier pid d'un serveur qu'elle lance vont sous `decision-probes/<c>/` du dossier de données. Code 0 : rendus ; 2 : non rendus (le message nomme `logprobs`) ou configuration invalide ; 1 : serveur injoignable.

Sous Ollama, la requête est `POST /api/chat` sans flux, `think: false`, `logprobs: true`, `top_logprobs: 20`, `options.num_predict: 1`. Forme de la réponse relevée le 2026-12-16 dans la documentation officielle (https://docs.ollama.com/api/chat, schéma `ChatResponse`) : tableau `logprobs` au niveau de la réponse, un élément par jeton produit, `{token, logprob, bytes, top_logprobs: [{token, logprob, bytes}]}` ; `top_logprobs` borné de 0 à 20 par le client Go. Non documentés : `logprobs` en flux, la version minimale d'Ollama et l'effet de `think: false` : la sonde tranche.

Lecture : seule la lettre majuscule d'une option compte (« a » minuscule est un mot français). Un modèle qui répond par un mot sans lettre d'option donne une ligne `ok` à parts égales et `label_mass` à 0 : c'est le seul signal, à filtrer à l'analyse. Une requête `logprobs` refusée par le service (4xx ou 501) à la chauffe arrête le modèle en code 2.

Reprise : le prompt (`decision/prompts/`) et le code de `decision/` entrent dans `harness_hash` ; une campagne de décision commencée avant la story 3b ne se reprend donc plus avec ce code (manifeste différent, AD-12) : la relancer sous un autre nom.

### Repli llama.cpp si Ollama ne rend pas `logprobs`

Un modèle dont la sonde dit « NON rendus » sous Ollama passe sous llama.cpp : même fichier de poids, autre moteur (`backend: llamacpp` avec `gguf`, `weights_sha256`, `binary`, `build`, et un `tag` `llamacpp/<nom>:<quantification>` au registre). Le repli change le moteur, pas les poids : le `backend` de la ligne le dit, et le rapport marque ce résultat d'un **‡** (AD-19, `calibration_gap.yaml` pour l'écart mesuré). Refaire la sonde sous llama.cpp avant de lancer.

Sous llama.cpp, la requête passe par `/apply-template` (gabarit du modèle, réflexion désactivée) puis `/completion` (`n_predict: 1`, `n_probs: 20`). Forme relue dans `tools/server/README.md` du fork (`7c8d1e7d9`, build b13097) et dans `server-task.cpp` : `completion_probabilities[0].top_logprobs[{token, logprob}]`. Elle n'a pas été éprouvée sur un vrai serveur : la sonde le fait.
