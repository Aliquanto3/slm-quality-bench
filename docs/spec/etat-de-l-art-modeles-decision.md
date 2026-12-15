# État de l'art — modèles de décision « System One » (relevé du 2026-12-15)

Annexe de [`fiche-piste-decision.md`](fiche-piste-decision.md). Le domaine a trois mois : Jev est sorti le 2026-09-15. Tout ce qui suit a été lu le 2026-12-15, rien n'a été lancé sur la tour.

Légende des sources :
- **[P]** : source primaire (documentation officielle, schéma OpenAPI, dépôt, fiche du modèle, résumé arXiv) ;
- **[S]** : billet ou article secondaire ;
- **[NV]** : non vérifié.

## 1. Le contrat `/v1/systemone`

Source [P] : le schéma OpenAPI 0.2.0 de TypeSafe (`api.typesafe.ai/openapi.json`) et sa documentation (`docs.typesafe.ai/api/system-one.md`).

### Requête

- Champs obligatoires : `model`, `state` (texte, objet ou tableau) et `questions`.
- `questions` est un **objet indexé par un nom** choisi par l'appelant. Ce n'est pas une liste.
- Types de question :
  - `noul` (oui ou non) : champs `instructions` et `criteria {true, false}`, tous deux optionnels ;
  - `choice` (une option parmi plusieurs) : `criteria` obligatoire, de 1 à 255 options ;
  - `score` (niveau ordonné) : `criteria` obligatoire, un tableau de 1 à 10 niveaux ;
  - `box` (localisation dans une image) : Jev 1.14 seulement.
- Il n'y a ni `messages`, ni streaming, ni option « je ne sais pas ».

### Réponse

- Champs : `model`, `answers` (indexé par nom) et `usage {input_tokens, output_tokens}`.
- Contenu de chaque réponse :
  - `noul` : seulement `noul`, la probabilité de « vrai » ;
  - `choice` : `choice`, `confidence` et `probabilities` ;
  - `score` : `score` (l'espérance), `confidence`, `legend` et `probabilities`.

### Limites et offre

- Contexte : 64k tokens par requête et 32k par question.
- Jev 1.14.0 (2026-10-14) coûte 0,042 $ par million de tokens d'entrée ; la sortie est gratuite.
- La latence annoncée, de 70 à 500 ms, vient d'articles secondaires [S].

### Écarts avec le juge actuel

Le juge actuel (`slm_quality_bench/judge/systemone.py`) suppose un autre contrat. Il diverge sur six points :

1. il envoie `messages` au lieu de `state` (une absence de `state` provoque une erreur 422) ;
2. il envoie `questions` sous forme de liste, avec un champ `id` ;
3. il met le libellé dans `question` au lieu d'`instructions` ;
4. il lit `answers` comme une liste ;
5. il lit `usage` avec `prompt_tokens` et `completion_tokens` ;
6. il n'envoie pas `criteria`.

Seule la forme d'une réponse `noul` (`{"type": "noul", "noul": p}`) est juste. Le faux serveur des tests reproduit la même hypothèse, si bien que les tests passent quand même.

Écarts corrigés par la story 1 (2026-12-15) : le juge parle le contrat réel et le faux serveur des tests le valide.

## 2. Servir un modèle en local

### Ollama [P]

Sources : `ollama.com/blog/decision-models` et `docs.ollama.com/api/systemone.md`.

- Ollama sert `/v1/systemone` depuis la version 0.35.0.
- Il prend en charge les types `choice`, `noul` et `score`. Le champ `instructions` y est obligatoire.
- La bibliothèque compte 14 modèles de décision (filtre « Decision ») : d3, tev1, nimble, laya, kev, d1, clef, pplx-decider… **Winnow n'en fait pas partie.**
- L'import d'un modèle de décision personnel n'est pas documenté [NV].

### llama.cpp [P]

Sources : `README` du serveur à la balise b13097 et PR #29818.

- `llama-server` prend en charge `/v1/systemone` nativement depuis la PR #29818 (fusionnée le 2026-10-02), donc dans la b13097 de la tour. Il se dit « TypeSafe-compatible ».
- Le serveur exige un GGUF qui porte la métadonnée `{arch}.decision.type` ; sinon il renvoie une erreur 501.
- Architectures prises en charge : openjev, laya, lev, kev, clef, pplx-decider, vllm-d3, lfm2-d1, h2o-lightning, granite-switch… **Winnow n'en fait pas partie.**
- `output_tokens` vaut toujours 0.
- `ggml-org` publie des GGUF prêts à l'emploi : Clef, Clef-Flash, Kev-4B, Laya, OpenJev, vllm-d3-mini et vllm-d3-flash, Bespoke-Nimble-9B-v3. LiquidAI publie aussi les siens (d1-2B, d1-3B, d1-omni-600M).

### Serveurs propres à un modèle [P]

| Serveur | Licence | Windows sans WSL | Contrat TypeSafe |
|---|---|---|---|
| decider-ai (decider-2b…) | Apache-2.0 | probable en CPU [NV] ; `flash-linear-attention` obligatoire ; ne sert pas de GGUF | oui |
| OneJev (`qev`) | Apache-2.0 | non indiqué ; `qev serve --gguf` passe par llama.cpp | oui |
| winnow-inference | MIT | **non** (« Windows… not validated ») ; branche de llama.cpp, CUDA | oui, avec un objet `winnow` en plus |
| SemIf (ex-OpenJev) | MIT | non indiqué | non (JSONL propre) |
| Simple Jev (Featherless) | Apache-2.0 | non indiqué | partiel (`/v1/classifier`) |
| GLiNER2 (fastino) | Apache-2.0 | probable (CPU) [NV] | non (API Python `classify_text`) |
| vLLM Semantic Router (d3) | Apache-2.0 | non (vLLM, Linux) | même forme de requête |

## 3. Modèles candidats pour la tour

Contraintes de la tour : 8 Go de VRAM, Windows, usage bureautique.

### Ce que veulent dire les colonnes

- **« fr »** : le français figure sur la fiche du modèle. Aucun de ces modèles ne publie de score en français, sauf ArseneLupin.
- **Licence** : lue sur la fiche du modèle, non auditée.

### Les modèles

| Modèle | Taille | Licence | fr | Moyen de le servir |
|---|---|---|---|---|
| `convaiinnovations/laya-multilingual` | 322 M (mmBERT) | Apache-2.0 | oui | paquet `laya` (processeur) ; GGUF `ggml-org/Laya-GGUF` (version multilingue ou non : [NV]) |
| `LiquidAI/d1-omni-600M` | 587 M (encodeur) | LFM Open License v1.0 | oui | GGUF officiel, llama.cpp |
| `vllm-sr/d3-edge` | 594 M | Apache-2.0 | non indiqué | transformers ; GGUF vllm-d3 [NV pour cette taille] |
| `vllm-sr/vela3.1-pico-150m` | 153 M | Apache-2.0 | oui | transformers, ONNX |
| `fastino/GLiNER2.5-multi-Decide` | 287 M | Apache-2.0 | multilingue | `gliner2` (processeur), sans `/v1/systemone` |
| `LiquidAI/d1-2B` | 1,92 B | LFM Open License v1.0 | oui | GGUF officiel, llama.cpp ≥ b11960 |
| `vllm-sr/d3-nano` | 2,2 B | Apache-2.0 | non indiqué | transformers, Ollama (d3) |
| `LiquidAI/d1-3B` | 3,1 B | LFM Open License v1.0 | oui | GGUF officiel |
| `jaredpalmer/kev-4b` | 4 B | Apache-2.0 (GGUF) | ? | `ggml-org/Kev-4B-GGUF`, llama.cpp |
| `h2oai/h2o-lightning-4b` | 4,7 B | Apache-2.0 | ? | GGUF officiel |
| `perplexity-ai/pplx-decider-flash` | 4,5 B | Apache-2.0 | ? | GGUF officiel (v1.2), llama.cpp |
| `IBOU-SEARCH/ArseneLupin-v1.1` | 4,66 B | Apache-2.0 | **oui, mesuré** | GGUF Q8 de 4,5 Go, avec son propre serveur (tête de lecture entraînée) |
| `Cloudflare/clef-flash` | 9,4 B | Apache-2.0 | ? | GGUF `ggml-org` ; en Q4, à la limite des 8 Go |

### Écartés

- **`EldanRing/Winnow-E4B`**, le juge local retenu à la story 7. Pic de 8,56 Gio en Q8 à 8K, et 10 Go de VRAM conseillés. Son serveur n'est pas validé sous Windows. Ni Ollama ni llama.cpp en amont ne le reconnaissent. Les langues ne sont pas documentées.
- **elephant-1** : moteur maison sous CUDA et Linux, masque d'attention modifié.
- **decider-2b** : `flash-linear-attention` est obligatoire et son serveur ne sert pas de GGUF.
- **Les modèles de plus de ~10 B**, par exemple mammoth-1, openjev (CC-BY-NC), d3-turbo et OpenJev-2.

### Licence LFM v1.0 (d1)

L'usage commercial y est limité pour une entité dont le chiffre d'affaires annuel atteint 10 M$ ou plus. Les usages de recherche et non commerciaux sont libres.

### Le seul résultat publié en français

La fiche d'ArseneLupin [P] mesure une tâche « French search intent », avec des étiquettes humaines (1 016 cas, choix parmi 10) :

| Modèle | Justesse |
|---|---|
| ArseneLupin | 50,7 % |
| Jev 1.13 | 43,9 % |
| openjev 26B | 43,8 % |
| laya 421M (anglais) | 15,5 % |

Le français reste donc difficile, même pour Jev. Sur MASSIVE (quatre langues), les mêmes modèles font environ 80 %.

## 4. Bancs publics

Aucun ne contient de tâche en français.

- **Jev Decision Index** [P] (Space `multimodalart/jev-decision-index`), sans lien avec TypeSafe.
  - Contenu : 37 jeux publics anglais en 5 domaines, environ 110 000 requêtes.
  - Correction du hasard : `(s − r)/(1 − r)`.
  - Depuis la v0.4, le score affiché ne compte que des parties privées (60 % mêmes compétences, 40 % nouveaux domaines).
  - Les lignes vues à l'entraînement comptent comme fausses.
- **Artificial Analysis Decision Index 2.1** [P].
  - Note de chaque question : `50·(1 + c − (p − c)²)`, moyennée sur tous les seuils. Elle combine la justesse et l'erreur quadratique (Brier).
  - Il mesure aussi la stabilité face aux reformulations (« Symmetry »).
  - Jev 1.14 y obtient 66.
- **S1MB** [P] (`hotchpotch/S1MB`) : 137 jeux anglais, 27 japonais et 26 d'images.
  - `choice` : masse de probabilité placée sur la bonne option ;
  - `noul` : Brier, puis justesse équilibrée pour l'agrégat ;
  - `score` : erreur absolue moyenne.
- **JevBench** [P] (arXiv 2611.31533) : cohérence face à des transformations de l'entrée, sans étiquettes.
  - Un modèle uniforme qui ignore l'entrée y bat tous les modèles testés : la cohérence seule ne suffit pas.
  - La règle « une probabilité entre 0,2 et 0,8 compte fausse », citée sur une fiche, n'a pas été retrouvée. Elle vient probablement de la bande de renvoi d'un billet de Databricks [S].
- **`fastino/fast-decisions`** [P] : 17 domaines opérationnels en anglais. Seul l'ensemble de développement est public.
- **Contamination** [P] : `tasksource/tasksource-jev-typed-decisions` (environ 1 M de lignes d'entraînement) reprend des centaines de jeux publics. Sa fiche n'exclut pas de recouvrement. Le Jev Decision Index a confirmé des fuites (MMLU-Pro, BANKING77, FinEntity).

## 5. Faiblesses documentées

Les identifiants arXiv ont été vérifiés. Pour la plupart des articles, seul le résumé a été lu.

- **Deußer et al.** (2609.37647, 37 jeux).
  - Jev bat Qwen3.8-27B sur 27 jeux sur 37 et Gemma-4-E4B sur les 37. Ses probabilités sont bien calibrées.
  - Les trois modèles échouent sur les langues peu dotées, les étiquettes fines et les grilles de notation.
  - En oui/non, le seuil doit être réglé tâche par tâche : sur UNFAIR-ToS, le micro-F1 passe de 0,50 à 0,75.
  - Sur les tâches séquentielles, Qwen garde l'avantage (ALFWorld 54,5 % contre 35 %).
- **Roitman, « Hitchhiker's Guide »** (2610.33775).
  - Propose des cascades System 1 → System 2 guidées par la confiance.
  - Relève trois défauts : options non pertinentes qui changent le choix, biais des échelles ordinales, dérive quand la distribution des entrées change.
- **DICE** (2610.14404) : l'attaque vise les adaptateurs autour du modèle (extraction de l'état, rédaction de la question, lecture de la sortie). Chacun suffit à faire basculer la décision.
- **« Too Fast to Doubt? »** (2611.27679).
  - Contexte : injection de conclusions trompeuses dans des tâches de navigation.
  - Résultats : 91 % de justesse sans attaque, 81,2 % de réussite pour l'attaque, et une erreur de calibration (ECE) qui passe de 2,6 % à 36 %.
  - Avec un peu de raisonnement, 95,8 % des cas résistent, mais la latence passe de 0,29 à 1,94 s.
- **Autres travaux.**
  - 2610.03935 : ces modèles sont bons quand la preuve est dans l'entrée, faibles sur le savoir spécialisé.
  - 2610.29217 : quand plusieurs réponses sont justes, l'ensemble exact n'est retrouvé que dans 39 à 65 % des cas.
  - 2610.31422 (vietnamien) : enlever les accents coûte de 9,5 à 15,5 points, et des libellés d'options en anglais aident.

## 6. Quand préférer un modèle de décision

- **Cas favorables** : la preuve est dans l'entrée, la sortie est fermée, le volume est élevé ou la latence courte.
  - Exemples : routage, tri, modération, juge oui/non, extraction de champs.
  - La fiche de d1 [P] cite 6 ms par question sur H100.
  - Arize [S] rapporte, pour un juge binaire, la même justesse qu'un grand modèle, une latence médiane de 133 ms contre 1,7 à 7,3 s, et des probabilités qui repèrent ses propres erreurs (AUC de 0,95 à 0,99).
- **Cas défavorables** : raisonnement en plusieurs étapes, savoir spécialisé, contenu hostile ou injecté (le raisonnement d'un modèle génératif y résiste mieux), langue peu couverte.
- **Cascades** (2610.20634 [P]) : Jev égale un grand modèle pour 187 fois moins cher sur la vérification d'affirmations, avec des erreurs différentes. Mais un témoin qui renvoie au hasard la même part des cas fait aussi bien : il faut toujours comparer à ce témoin.
- **Audit de 28 articles** (2609.32160 [P]) : aucun avantage de justesse démontré face à la lecture des probabilités des options dans un modèle génératif. Le gain porte sur la latence et le coût.

## 7. Bonnes pratiques de mesure retenues

- **Métriques** : justesse corrigée du hasard, justesse équilibrée pour `noul`, Brier, courbe couverture/justesse et stabilité face aux reformulations.
- **Seuils** : les régler sur un échantillon réservé, jamais sur le test, puis comparer au témoin qui renvoie au hasard.
- **Comparaison avec les SLM** : lire la probabilité de chaque option, par exemple avec `n_probs` de llama.cpp, plutôt que d'échantillonner du texte.
- **Contamination** : utiliser des questions françaises privées ou générées, absentes de Tasksource et de fast-decisions.
- **Tests propres au français** : retirer les accents, comparer des libellés d'options en français et en anglais, injecter du contenu hostile.

## Sources principales

- TypeSafe : `docs.typesafe.ai` (system-one, confidence, errors, models), `api.typesafe.ai/openapi.json`
- Ollama : `ollama.com/blog/decision-models`, `docs.ollama.com/api/systemone.md`, `ollama.com/search?c=decision`
- llama.cpp : `github.com/ggml-org/llama.cpp/pull/29818`, `tools/server/README.md` (b13097)
- Fiches sur le Hub : `LiquidAI/d1-2B(-GGUF)`, `convaiinnovations/laya-multilingual`, `IBOU-SEARCH/ArseneLupin-v1.1`, `EldanRing/Winnow-E4B`, `baselabs/elephant-1`, `Mapika/decider-2b`, `fastino/GLiNER2.5-multi-Decide`, `ggml-org/Clef-Flash-GGUF`, `ggml-org/Kev-4B-GGUF`
- Bancs : Space `multimodalart/jev-decision-index` (`data/methodology.json`), `artificialanalysis.ai/methodology/decision-index`, `github.com/hotchpotch/S1MB`, `fastino/fast-decisions`
- arXiv : 2609.37647, 2610.33775, 2610.14404, 2611.27679, 2610.03935, 2610.29217, 2610.31422, 2610.20634, 2609.32160, 2611.31533
- Secondaires : `arize.com/blog/jev-llm-judge-consistency/`, `mlflow.org/blog/jev-llm-judge-part-2/`
