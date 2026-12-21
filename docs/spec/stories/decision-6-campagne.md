# Story 6 — Campagne `decision-fr` sur la tour (bench, mixte)

Piste décision, décisions 13 à 15. Elle vient après les stories 3a, 3b, 4a, 4b et 4c (relecture d'Anaël faite) et 5a. Le code de la story 5b peut avancer en même temps, sur des données simulées. Elle suit les règles d'AGENTS.md : processus détaché (`Start-Process`, journal sous `data/`), une seule charge à la fois (`machine.lock`) et suivi par `status`.

## Ce qui ne bouge pas

- Aucun téléchargement **pendant** la campagne : tout se télécharge et se contrôle avant.
- Aucune donnée de `data/`, question privée ni extrait de réponse dans le dépôt. Le compte rendu ne contient que des agrégats.
- Les seuils du cadre bureautique : au moins 1 Gio libre sur la carte et 2 Gio de RAM disponible au pic, sur la machine entière.

## Étapes

1. **Avant la campagne :**
   - `fetch` des sources publiques (4b) ;
   - téléchargement de Julia-1 GGUF (`ggml-org/Julia-1-GGUF` : licence et langues relues sur la fiche, sha256) avec `telecharger.ps1` (`curl -C -`) ;
   - contrôle des GGUF déjà présents (d1-3B Q4, Kev-4B Q4) et des tags Ollama (`laya:322m-multilingual-bf16`, `d1-omni:600m`, `kev:0.8b-q8_0` et les 5 SLM).
   - Julia-1 refusé par `llama-server` b13097, ou sans français déclaré : il est retiré, avec une ligne au journal du run (décision 13 : « s'il charge »).
2. **Sondes** : `decide --probe` sur chaque modèle. Un SLM sans `logprobs` sous Ollama passe à `backend: llamacpp`, depuis son GGUF (blob d'Ollama ou registre), avec son sha256. Une ligne au journal pour chaque repli.
3. **`build-decision-set --set decision-fr-v1`**, puis contrôle des comptes du manifeste : 800 privées, environ 300 publiques, environ 90 converties, et les variantes.
4. **Campagne `slm_quality_bench/campaigns/decision-<date>.yaml`** :
   - **modèles de décision** : `kev-4b-q4` et `d1-3b-q4` (llamacpp, GPU), puis `kev-08b`, `laya-ml`, `d1-omni` et `julia-1` (GPU et processeur) ;
   - **SLM** (`slm_probs`, GPU) : Nemotron 3.5 Bolt E4B, `gemma4:e4b-it-qat`, `qwen3.5:4b`, `gemma4:e2b-it-qat` et `LiquidAI/lfm2.5-2.6b` ;
   - **Gemini** `gemini-decision-2` : offre payante, `GEMINI_API_KEY`, `max_cost_usd: 1`, items `cloud_ok` seulement, rejeu au début et à la fin.
5. **Lancement détaché** de `decide`, avec un journal dans le dossier de la campagne, `data/quality_bench/decision-campaigns/<c>/`. Un modèle en échec (hors cadre, plus de 1 % d'erreurs, repli impossible) est arrêté ; la commande passe au modèle suivant de la campagne. Suivi par `status --campaign <c> --watch 60 --notify`. Durée estimée : 6 à 9 h, dont environ 4 h pour les SLM et environ 2,5 h pour les passes processeur. Gemini se lance à part, sans `machine.lock`.
   - Les modèles rechargés dans Ollama par une application du poste (Vibe…) font refuser le contrôle de la carte : déchargement par `keep_alive: 0`, puis relance. Le nombre de refus est noté.
6. **`score-decisions --campaign <c> --compare-campaigns full-20261018,admission-20261026`**. Nemotron Bolt E4B a été mesuré dans `admission-20261026`, à vérifier dans son manifeste ; LFM 2.5 2,6 B n'a pas de piste `think_off`, et le rapport le dit.
7. **Compte rendu** `docs/mesures/decision-fr-<date>/README.md`, sur le modèle des essais du 15/12 :
   - réponse courte à la question 2, par type de décision ;
   - tableau des paires (modèle de décision, SLM) : seuil, couverture, justesse combinée, témoin et verdict ;
   - mémoire, latence en GPU et en processeur ;
   - robustesse (variantes) ;
   - plafond Gemini avec sa date ;
   - réserves : `massive-fr` probablement vu à l'entraînement, préversion de Gemini, taille des tranches.
   - Sorties publiables : `decision_summary.json` et le rapport ne vont sous `benchmarks/quality/<c>/` que par `report --campaign <c>` (story 5b). Avant la fusion de 5b, elles restent sous `data/quality_bench/decision-campaigns/<c>/`.

## Critères d'acceptation

- `decisions.jsonl` est complet, avec les lignes prévues dans le manifeste, et les lignes `error` restent sous 1 % pour chaque modèle (au-delà, arrêt et diagnostic).
- Chaque modèle reste dans le cadre bureautique (pics de `memory.jsonl`), ou bien il est marqué hors usage dans le compte rendu.
- Coût Gemini ≤ 1 $ ; aucune requête Gemini sur un item `cloud_ok: false` (compte du manifeste égal à 0 envoi).
- Le compte rendu ne contient aucun texte de question ni de réponse (relecture par `second-avis`).

## Points d'attente humaine

Aucun s'il n'y a pas d'incident. Un modèle hors cadre, un repli impossible, ou un coût qui dépasserait le plafond : arrêt du modèle, notification à Anaël, et la campagne continue sur les autres modèles.
