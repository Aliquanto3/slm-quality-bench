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
