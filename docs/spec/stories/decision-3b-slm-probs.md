# Story 3b — Probabilités d'options des SLM (`engine: slm_probs`)

Piste décision, décision 14. Contrats : `docs/spec/contrat-decision.md`, § 3 et 4. Elle vient après la story 3a : mêmes fichiers clients, et elle se branche dans `decide`.

## Pourquoi

Un audit de 28 articles (arXiv 2609.32160) ne trouve aucun avantage de justesse aux modèles de décision face à la **lecture des probabilités des options** d'un modèle génératif. Le SLM doit donc répondre en un seul passage, comme un modèle de décision, et non pas en rédigeant.

## Ce qui ne bouge pas

- `generate`, `ChatResult`, `qb.generation/1`, le comportement des clients pour la génération : la nouvelle méthode s'ajoute à côté.
- Lignes `qb.decision/1` au même format que celles de 3a : seuls `engine: slm_probs` et `label_mass` les distinguent.

## Ce qui change

1. **`ollama/client.py`**, méthode `option_logprobs(model, messages, top_logprobs)` :
   - `/api/chat` sans streaming, avec `think: false`, `logprobs: true`, `top_logprobs: 20`, `num_predict: 1`, `temperature: 0` et le contexte du modèle (`num_ctx` du palier de 8 192) ;
   - elle rend la liste `top_logprobs` du **premier** token produit.
   - Un modèle qui ne rend pas `logprobs` lève `BackendCapabilityError`, avec un message clair : c'est une erreur du banc, pas un échec du modèle.
2. **`llamacpp/client.py`**, même méthode par `/completion` avec `n_probs: 20`, `n_predict: 1` et le prompt formaté par `/apply-template`. À relever dans le README du serveur b13097 et à citer.
3. **`decision/slm_probs.py`** :
   - **Prompt versionné** (`decision/prompts/slm_fr.txt`, entrant dans le manifeste) : l'état, la consigne, puis les options sous la forme `A) libellé`, `B) libellé`…, et pour finir « Réponds par la seule lettre de l'option. » `noul` passe en deux options : `A) Oui`, `B) Non`.
   - **Lecture des tokens** : normalisation (espaces de tête, casse, `▁`, `Ġ`), puis somme des probabilités par clé. La masse brute va dans `label_mass` ; la masse manquante se répartit sur les clés absentes (contrat § 3).
   - **Mode `all`** : un appel par question avec le même préfixe (état et consigne commune), pour que le cache de préfixe joue. La durée de la ligne est la somme des appels.
   - **Passe processeur** : la même que pour 3a.
4. **Campagne** : modèles `engine: slm_probs` avec leur tag Ollama ou leur `gguf` llama.cpp. Le `digest` du registre (`models.yaml`) est contrôlé ; un modèle hors registre est refusé.
5. **Sonde** `decide --probe --model <id>` :
   - un item inventé fixe, puis un rapport : `logprobs` rendu ou non, `label_mass` et durée ;
   - à lancer sur la tour avant la campagne (story 6), car le support dépend du modèle et de la version d'Ollama (0.40.21 sur la tour).
6. **Docs** : `docs/LANCER-DECISION.md` (sonde, repli llama.cpp si Ollama ne rend pas `logprobs`). Un repli change le moteur, mais pas les poids : le `backend` de la ligne le dit, et le rapport le signale par la marque ‡ de moteur (AD-19).

## Critères d'acceptation

- Étant donné un faux Ollama qui rend `top_logprobs` `[" A": -0.1, " B": -2.4, "Le": -3.0]` pour un `choice` à 3 options, alors les probabilités valent A ≈ 0,90 et B ≈ 0,09, `label_mass` ≈ 0,99 avant répartition, et C reçoit le reste.
- Étant donné un `noul`, alors `probabilities` = `{"true": p(A), "false": p(B)}` renormalisés.
- Étant donné une réponse sans champ `logprobs`, alors arrêt du modèle en code 2 avec un message qui nomme `logprobs`, sans ligne `ok` écrite.
- Étant donné le mode `all` sur un item à 2 questions, alors 2 appels sont faits, avec un préfixe identique octet pour octet jusqu'à la consigne de la question.
- La requête Ollama contient `think: false`, `num_predict: 1` et `top_logprobs: 20` (test sur le corps envoyé).
- Les tests de génération existants (`generate`, clients) restent verts sans réalignement.

## Fichiers touchés

`ollama/client.py`, `llamacpp/client.py`, `common/backend.py` (nouvelle erreur `BackendCapabilityError`, sous-classe de `BackendError`), `decision/{slm_probs,commands}.py`, `decision/prompts/slm_fr.txt`, `tests/ollama_fake.py`, `tests/llamacpp_fake.py`, `tests/test_decision_slm_probs.py`, `docs/LANCER-DECISION.md`.

## Tests à réaligner

Faux serveurs (`logprobs` facultatif), et tests de `common/backend.py` si une erreur s'y ajoute.

## Réalisation

status: review

Branche `feat/decision-3b`. Code : `common/backend.py` (`BackendCapabilityError`, `read_top_logprobs`), `ollama/client.py` et `llamacpp/client.py` (`option_logprobs`), `decision/slm_probs.py`, `decision/prompts/slm_fr.txt`, `decision/{campaign,commands}.py` (moteur, passes, sonde `--probe`), `pyproject.toml` (le prompt entre dans les données du paquet), `docs/LANCER-DECISION.md`. Tests : `tests/test_decision_slm_probs.py` ; faux serveurs `tests/{ollama,llamacpp,systemone}_fake.py` (`logprobs` facultatif, `/apply-template` et `/completion`) ; `tests/test_decision_engine_command.py` réaligné (3a refusait `slm_probs`).

### Forme llama.cpp relevée

`POST /apply-template {messages, chat_template_kwargs}` rend `{prompt}` ; `POST /completion {prompt, n_predict: 1, n_probs: 20, stream: false}` rend `completion_probabilities: [{id, token, logprob, bytes, top_logprobs: [{id, token, logprob, bytes}]}]` (`post_sampling_probs` faux par défaut). Source : `tools/server/README.md` (section « Response format » de `/completion`, exemple intitulé `probs` à tort) et `tools/server/server-task.cpp` (`res["completion_probabilities"]`, hors flux), fork OVHcloud lu en local (`C:\tools\src\llama-ovh`, `7c8d1e7d9`). Non éprouvée sur un vrai serveur.

### Choix hors fiche

- **Registre** : `models.yaml` ne porte pas de `digest` (AD-18). Le contrôle du registre est donc : `tag` clé du registre (sinon `ConfigError`, code 2) ; le `digest` d'Ollama est lu au lancement et comparé à la reprise, comme pour `systemone`.
- **`tag` sous llama.cpp** : clé facultative d'un modèle `llamacpp`, obligatoire pour `slm_probs` (clé de registre `llamacpp/<nom>:<quantification>`) ; elle entre au `blocking` (contrat avec 9.1 : `blocking.models[].{id, engine, backend, tag}`). Les modèles llama.cpp `systemone` existants n'ont pas de `tag` (inchangé).
- **`slm_prompt_hash`** : champ ajouté au `blocking` du manifeste seulement s'il y a un modèle `slm_probs` (les manifestes de 3a restent comparables). Le prompt est aussi couvert par `harness_hash` (`decision/prompts/`).
- **Lettres** : `choice` et `score` prennent les lettres `A`… par rang (pour `score`, du niveau le plus bas au plus haut) ; la description d'une option, si elle existe, suit le libellé après « — » (le moteur `systemone` la reçoit aussi).
- **Valeur de retour** : `option_logprobs` rend `[(jeton, logprob), …]` ; le nombre de tokens d'entrée n'est donc pas relevé (`tokens.input: null` sur les lignes `slm_probs`).
- **Cache** : `cache_prompt: true` sous llama.cpp (le préfixe commun du mode `all` en profite) ; un cache de préfixe peut changer les dernières décimales des probabilités.
- **Sonde** : `decide --campaign <c> --probe --model <id>` (la campagne porte la définition du modèle) ; deux appels, le second chronométré ; premier appareil du modèle ; `machine.lock` pris, rien d'écrit dans la campagne ; code 2 si `logprobs` non rendus.
- **Erreur du banc** : `BackendCapabilityError` à la chauffe ou en cours de passe arrête la commande en code 2 (comme le 501 de 3a), sans ligne `ok` ni `error`.

### Reports

- Aucun essai sur un vrai Ollama 0.40.21 ni un vrai `llama-server` : la forme d'Ollama (`logprobs[0].top_logprobs[{token, logprob}]`) est celle de sa documentation, et la sonde la vérifie sur la tour avant la story 6.
- `/completion` ajoute peut-être un second jeton de début de phrase si le gabarit en porte déjà un : à vérifier à la sonde sous llama.cpp.
- Le rapport (marque ‡ pour un repli llama.cpp d'un modèle `slm_probs`) relève de 9.x/`report/`, non touché ici.

## Revue

### Passe 1 (2026-12-16, SHA revu 5fcb55c, CI verte)

Base à jour (`origin/main` = 8cc68c5, aucun écart). Second avis Haiku repris point par point.

- **Important**, medium, second avis 1 : la sonde `--probe` sous llama.cpp (et Ollama processeur) écrivait journal et fichier pid dans `decision-campaigns/<c>/`, qu'elle créait. Corrigé : `ctx["server_dir"]` → `dc.probe_dir(<c>)` (`decision-probes/<c>/`) ; tests : dossier de campagne absent après les deux sondes.
- **Important**, medium, second avis 2 : forme `logprobs` d'Ollama. Vérifiée le 2026-12-16 sur https://docs.ollama.com/api/chat (`ChatResponse.logprobs[{token, logprob, bytes, top_logprobs[{token, logprob, bytes}]}]`) : le client était déjà conforme. Corrigé : source et date citées dans `ollama/client.py`, le faux et `LANCER-DECISION.md` ; le faux rend `bytes`. Reste à éprouver par la sonde sur la tour (flux, version minimale, `think: false` non documentés).
- **Nit**, low, second avis 3 : refus 4xx/501 de la requête `logprobs` → lignes `error` en série. Corrigé à la chauffe : code 2 pour `slm_probs` (sauf dépassement de contexte, propre à l'item) ; en cours de passe, une ligne `error` reste (refus propre à l'item).
- **Nit**, low, second avis 4 : `logprob` > 0 → `OverflowError` possible. Corrigé : `read_top_logprobs` refuse `logprob > 1e-6` (et `+inf`), `BackendCapabilityError`.
- **Nit**, low, second avis 5 : « a » minuscule compté comme A. Corrigé : casse gardée (écart assumé à la fiche, qui listait la casse dans la normalisation) ; test réaligné (`▁A`), test ajouté.
- **Nit**, low, second avis 6 : aucune lettre → parts égales, ligne `ok`, `label_mass` 0. Rejeté (voulu) ; documenté (docstring de `slm_probs.py`, `LANCER-DECISION.md`).
- **Nit**, low, second avis 7 : `options.seed` absent. Corrigé : `seed: 0` fixe (sans effet sur des logprobs lus avant échantillonnage, invariant du module tenu).
- **Nit**, low, second avis 8 : exemple chiffré de la fiche (`label_mass` 0,9956 contre « ≈ 0,99 »). Rejeté : cohérent à l'arrondi, valeur exacte en dur dans les tests.
- **Nit**, low, second avis 9 : `harness_hash` change, une campagne de décision commencée avant 3b ne se reprend plus. Rejeté (voulu, AD-12) ; documenté dans `LANCER-DECISION.md`.
- Décisions de l'orchestrateur reportées au contrat § 4 : `tag` des modèles llama.cpp `slm_probs`, `slm_prompt_hash` au `blocking` seulement avec un modèle `slm_probs`.
- Complexité : 0 constat (aucune structure qui grossit parcourue à chaque événement).
