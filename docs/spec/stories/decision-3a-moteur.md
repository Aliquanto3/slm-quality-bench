# Story 3a — Commande `decide` et moteur `systemone`

Piste décision, décisions 13 et 15. Contrats : `docs/spec/contrat-decision.md`, § 1, 3 et 4 (AD-20). Elle vient après la story 4a, dont elle lit `qb.decision_item/1`.

## Ce qui ne bouge pas

- Le juge `systemone`, avec ses deux dialectes : mêmes requêtes, et `config_hash` et `prompt_template_hash` figés (tests existants).
- `HARNESS_DIRS`, `generate`, `qb.generation/1`, `qb.manifest/1`.
- REVIEW §1 : seuls `ollama/client.py` et `llamacpp/client.py` interrogent un modèle local.
- Tests sans serveur réel : `tests/ollama_fake.py`, `tests/llamacpp_fake.py`, processus injectés, `httpx2.MockTransport` pour Gemini.

## Ce qui change

1. **Clients locaux.**
   - Une méthode `systemone(body)` dans `ollama/client.py` et dans `llamacpp/client.py` : POST `/v1/systemone`, réponse brute, erreurs `Backend*` (AD-9 et AD-19).
   - Forme de `choice` et de `score` : celle du tableau « Correspondance avec les API » du contrat (§ 3), relevée le 2026-12-16. Les faux serveurs valident cette forme, `instructions` obligatoire et 64 questions au plus pour Ollama.
2. **`common/gemini.py`.** Les fonctions `_google_*` de `judge/systemone.py` y déménagent. Le juge les importe ; ses tests restent verts sans réalignement de valeurs.
3. **`decision/systemone.py`** :
   - traduit un item (contrat § 2) en requête TypeSafe (`state` et `questions` indexées par nom) ou Gemini (`input`), selon la correspondance du contrat (§ 3) ;
   - lit `answers` et les met dans `probabilities` (contrat § 3) : `noul` donne `true`/`false`, `choice` et `score` sont rapportés aux clés de l'item.
4. **`decision/hosted.py`.** Client Gemini (en-tête `x-goog-api-key`, `trust_env`), coût calculé par `usage` puis plafonné par `max_cost_usd`, `400 safety` → `status: blocked`, 429 et 5xx → nouvel essai.
5. **`decision/campaign.py`.**
   - Lecture du YAML `kind: decision` (contrat § 4).
   - Manifeste `qb.decision_manifest/1` : jeu, modèles (sha256, version du serveur), dossiers hachés, filtre `cloud_ok`.
   - Plan des clés (`all` sur tous les items ; `single` sur les items `base` du `test`).
6. **`decision/commands.py`, commande `decide --campaign <c> [--model <id>]`.**
   - Elle prend `machine.lock` (sauf pour un modèle Gemini seul) et fait le contrôle GPU (AD-13).
   - `llama-server` est lancé par le lanceur de la story F (`llamacpp/judge_server.py`), avec `--device none` si `device: cpu`. Ollama est masqué de la carte pour la passe processeur, comme dans l'essai du 15/12 (`CUDA_VISIBLE_DEVICES=-1`, `OLLAMA_VULKAN=false`, `GGML_VK_VISIBLE_DEVICES=-1`) : le banc lance son propre `ollama serve` sur un port libre.
   - `MemorySampler` écrit dans `memory.jsonl`.
   - Chauffe d'une requête non comptée par modèle et par appareil.
   - Écriture de `decisions.jsonl` reprenable (AD-12), arrêt `STOP` et SIGINT entre deux items, `finally` qui arrête tout serveur lancé.
7. **Rejeu Gemini** de 50 items au début et à la fin (contrat § 4).
8. **`status`.** Il reconnaît une campagne `decision` : lignes faites sur lignes prévues. Lecture seule.
9. **Docs** : `docs/LANCER-DECISION.md` (lancement détaché, comme `LANCER-LA-CAMPAGNE.md`), `AGENTS.md` (une ligne), `__main__`, et REVIEW §1, qui reçoit l'exception d'AD-20 : requête hébergée de décision seulement depuis `decision/hosted.py`, items `cloud_ok` seulement.
10. **Fusion** : vérifier par `status` qu'aucune campagne de génération n'est en cours. L'empreinte du harnais change (contrat § 1).

## Critères d'acceptation

- Étant donné un modèle Ollama simulé et 3 items, quand on lance `decide`, alors chaque item donne une ligne `all`, les items `base` du test donnent aussi des lignes `single`, les probabilités somment à 1 et `memory.jsonl` existe.
- Étant donné un modèle `llamacpp` avec `devices: [gpu, cpu]`, alors deux lancements ont lieu, le second avec `-ngl 0 --device none`, et le serveur est arrêté après chaque passe, même sur erreur.
- Étant donné un modèle Gemini et un item `cloud_ok: false`, alors aucune requête ne part pour cet item, et le manifeste compte l'exclusion.
- Étant donné une réponse Gemini `400 safety`, alors la ligne est `blocked` et la campagne continue.
- Étant donné un coût cumulé qui atteindrait `max_cost_usd` à la requête suivante (estimation par `chars_per_token`), alors le modèle Gemini s'arrête avant de l'envoyer, en code 1, et le coût est écrit au journal.
- Étant donné deux réponses 429 puis une 200, alors trois requêtes partent, avec l'attente configurée entre elles. Après `max_attempts` échecs en 429 ou 5xx, le modèle s'arrête en code 1, sans ligne `error` pour les items non tentés.
- Étant donné un `choice` à options `A` et `B` de libellés « Facture » et « Relance », alors la requête porte `criteria: {"Facture": "", "Relance": ""}`, et la réponse `{"Relance": 0.8, "Facture": 0.2}` donne `B: 0.8`. Étant donné un `score` à 4 niveaux, alors `criteria` est un tableau de 4 libellés, et la réponse `{"0": …, "3": …}` revient sur les clés `1` à `4`.
- Étant donné une campagne interrompue, quand on relance, alors aucune clé n'est en double et le manifeste est comparé avant toute ligne.
- Étant donné un serveur qui répond 501, alors arrêt en code 2 avec un message qui nomme `decision.type`, sans écrire de ligne.
- Les `config_hash` et `prompt_template_hash` des juges sont inchangés.

## Fichiers touchés

`ollama/client.py`, `llamacpp/client.py`, `common/gemini.py`, `judge/systemone.py` (import seul), `decision/{schema,systemone,hosted,campaign,commands}.py`, `REVIEW.md`, `monitor/` (reconnaissance de la campagne), `__main__.py`, `docs/LANCER-DECISION.md`, `AGENTS.md`, tests `tests/test_decision_engine*.py`.

## Tests à réaligner

`tests/test_judge_systemone.py` (import des fonctions Google), tests de `monitor/`, et les faux serveurs `tests/ollama_fake.py` et `tests/llamacpp_fake.py` (route `/v1/systemone` en `choice` et `score`).

## Réalisation

status: review

Branche `feat/decision-3a`. Code : `common/gemini.py`, `ollama/client.py` (`systemone`), `llamacpp/client.py` (`SystemOneClient`, `env` de la fabrique de processus), `decision/{schema,systemone,hosted,campaign,commands}.py`, `monitor/decision_status.py`, `monitor/commands.py`, `__main__.py`. Tests : `tests/test_decision_engine.py`, `tests/test_decision_engine_command.py`, `tests/systemone_fake.py` (route `/v1/systemone` partagée par `ollama_fake.py` et `llamacpp_fake.py`) ; `tests/test_package.py` réaligné (`httpx2` permis dans `decision/hosted.py`, `jsonschema` dans `decision/schema.py`, exceptions d'AD-20).

### Écarts au contrat, à trancher

1. **Appareil d'un modèle Gemini** : le contrat ne prévoit que `gpu | cpu`. Les lignes Gemini portent `device: cloud` (constante `CLOUD_DEVICE` de `decision/campaign.py`).
2. **Rejeu** : deux passes ne peuvent pas partager `model: <id>-replay` sans collision de clé. Le code écrit `<id>-replay-start` et `<id>-replay-end`. Le rejeu de fin n'a lieu que si toutes les autres lignes de la campagne sont écrites. Les deux rejeux ne tournent que si leur modèle Gemini est choisi.
3. **`cost_usd`**, champ facultatif de `qb.decision/1`, sur les lignes Gemini : `max_cost_usd` plafonne le coût cumulé du modèle et de ses rejeux, reprises comprises.

### Choix hors fiche

- Le libellé des deux issues `noul` vaut `Oui.` / `Non.` (`NOUL_CRITERIA`) : les phrases du juge parlent d'une « réponse » évaluée.
- Clés YAML d'un modèle `llamacpp` : `binary`, `build`, `ngl` (99), `ctx` (8192), `wait_s` (600). Clés d'un modèle Gemini : `chars_per_token` (3), `max_attempts` (3), `retry_wait_s` (10), `timeout_s` (120), `endpoint`. Les réglages d'exploitation restent hors du `blocking`.
- Une réponse illisible ou un refus 400/413/422 donnent une ligne `error`. Un serveur local injoignable arrête le modèle sans ligne, sans attente ni relance (AD-13 simplifié). La chauffe sert aussi de sonde 501.
- La campagne qui compte un modèle Ollama exige Ollama joignable au premier lancement (sa version et son `digest` entrent au manifeste) ; ensuite, `--model <gemini>` les relit au manifeste, sans Ollama ni `machine.lock` (revue, passe 1).
- Le contrôle GPU (AD-13) a lieu une fois, au lancement. Il n'est pas refait avant chaque passe `gpu`.

### Reports

- La RAM du serveur n'est pas mesurée dans `memory.jsonl` (`qb.decision_memory/1` : pic de la carte et RAM disponible minimale seulement). Il faudra une sonde par processus.
- La règle « `cpu` obligatoire sous 1 B » (décision 4) n'est pas contrôlée : le YAML ne porte pas la taille du modèle.
- `ctx` n'est pas envoyé à Ollama : le contrat `/v1/systemone` n'a pas d'`options.num_ctx`.

## Revue

### Passe 1 (2026-12-16, SHA revu 689856d, CI verte)

Base à jour (`origin/main` e6bab43 ancêtre, pas de rebase). Second avis (Haiku) repris point par point.

- **Important** · medium · second avis 1 · corrigé : binaire `llama-server` ou `ollama` absent → `FileNotFoundError` traversait `decide()` (traceback, campagne arrêtée sans code). Les fabriques de processus passent par `_launch_guard` : `OSError` au lancement → `DecideConfigError` (code 2, message qui nomme le binaire), `finally` des serveurs respecté, aucune ligne ; erreur du banc, pas échec du modèle.
- **Nit** · low · second avis 2 · corrigé : plafond testé en `>=` (« atteindrait » de la fiche) ; test du plafond exactement atteint.
- **Nit** · low · second avis 3 · rejeté : la dépense ne change pas entre deux essais (un envoi 408/429/5xx ne rend pas d'`usage`), le contrôle fait avant le premier envoi vaut pour les suivants ; motif écrit dans la docstring de `hosted.py`.
- **Nit** · low · second avis 4 · corrigé : `--model <gemini>` relit `digest` et `server_version` des modèles Ollama au manifeste existant, sans Ollama ni `machine.lock` ; premier lancement sans manifeste : Ollama reste exigé (code 1). Deux tests.
- **Nit** · low · second avis 5 · corrigé : `child_env()` retire de l'environnement de `ollama serve` les variables `api_key_env` de la campagne et les noms en `_API_KEY`, `_TOKEN`, `_SECRET`.
- **Nit** · low · second avis 6 · corrigé : tests du binaire absent (llama.cpp, passe processeur d'Ollama) et du plafond exactement atteint.
- **Nit** · low · revue (complexité) · corrigé : `check_errors` reparcourait toutes les lignes de la passe à chaque ligne écrite (O(n²) par passe) ; compte tenu à jour dans `run_lines`.
- Décisions de l'orchestrateur reportées au contrat (§ 3 et § 4) : `device: cloud`, `cost_usd` facultatif, rejeux `<id>-replay-start` / `<id>-replay-end`.
- Report (service réel) : vérifier sur un vrai `ollama serve` processeur et un vrai `llama-server` que le message d'un binaire absent sort bien en code 2 sous Windows (`Popen` lève `FileNotFoundError`, simulé ici).
