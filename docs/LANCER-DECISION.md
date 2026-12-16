# Lancer une campagne de décision

Commande `decide` de la piste décision (story 3a, AD-20, `docs/spec/contrat-decision.md` § 3 et 4) : moteur `systemone` servi par Ollama, par `llama-server` (llama.cpp) ou par l'API Decisions de Google (Gemini). Les lignes `qb.decision/1` vont dans `decision-campaigns/<c>/decisions.jsonl` sous `$QUALITY_BENCH_DATA` (défaut : `data\quality_bench\`), avec `manifest.json`, `memory.jsonl` et `log-decide.log`.

## Avant le lancement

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
