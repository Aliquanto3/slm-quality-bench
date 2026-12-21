# Fiche de cadrage — piste « décision » (modèles System One)

Statut : validée par Anaël le 2026-12-15 (décisions en fin de fiche). Détails et sources : [`etat-de-l-art-modeles-decision.md`](etat-de-l-art-modeles-decision.md).

## Pourquoi

Les modèles de décision (« System One », dans la lignée de Jev de TypeSafe AI, fermé) ne rédigent pas. Ils lisent un état et des questions typées :
- `noul` : oui ou non ;
- `choice` : une option parmi plusieurs ;
- `score` : un niveau sur une échelle ordonnée.

Ils rendent une probabilité par option. La fiche pose deux questions :

1. Lesquels tiennent en français, sur la tour, dans le cadre bureautique : pas de débordement de la carte graphique, au moins 1 Gio libre ?
2. Pour quelle décision un modèle de décision local suffit-il, et quand faut-il passer au SLM ?

**Pourquoi ce banc.** Aucun banc public n'a de tâche en français. Le seul chiffre publié en français est l'intention de recherche d'ArseneLupin : environ 50 % pour le meilleur modèle, 44 % pour Jev. Les jeux publics de classement ont aussi probablement servi à l'entraînement de ces modèles. Des questions françaises privées sont donc l'apport propre du banc.

## Ce que le relevé change pour le banc actuel

Ces trois points concernent le code existant, indépendamment de la piste :

- **Le juge `systemone` (AD-16) ne parle pas le vrai contrat.** Le contrat réel passe le contenu dans `state` et attend des `questions` indexées par nom, avec `instructions` et `criteria` ; les réponses arrivent dans des `answers` indexés par nom, et `usage` contient `input_tokens`. Le juge envoie `messages` et des listes. Le faux serveur des tests reproduit cette erreur, si bien que les tests passent. Le juge échouerait contre n'importe quel vrai serveur.
- **Winnow-E4B, le juge local retenu à la story 7, ne convient pas à la tour.**
  - Il monte à 8,56 Gio au pic, pour 10 Go de VRAM conseillés.
  - Son serveur n'est pas validé sous Windows.
  - Ni Ollama ni llama.cpp en amont ne le reconnaissent.
  - Ses langues ne sont pas documentées.
- **Le moteur est déjà sur la tour.** `llama-server` sert `/v1/systemone` nativement depuis la PR #29818, donc dans la b13097 installée. Ollama le sert depuis la 0.35, avec 14 modèles de décision dans sa bibliothèque. Aucun nouveau moteur n'est à écrire : il suffit d'un client conforme au contrat.

## Candidats à essayer d'abord

Tous les candidats servent le contrat par llama.cpp ou Ollama, sauf mention contraire. Le français est celui que déclare la fiche du modèle, sauf pour ArseneLupin, qui publie une mesure.

| Modèle | Taille | Licence | Français | Rôle |
|---|---|---|---|---|
| `convaiinnovations/laya-multilingual` | 322 M | Apache-2.0 | déclaré | processeur seul ; sait s'abstenir et rendre un ensemble conforme |
| `LiquidAI/d1-omni-600M` | 587 M | LFM v1.0 | déclaré | processeur seul |
| `LiquidAI/d1-2B` | 1,9 B | LFM v1.0 | déclaré | GGUF officiel, le meilleur des d1 ouverts selon Liquid |
| `IBOU-SEARCH/ArseneLupin-v1.1` | 4,7 B | Apache-2.0 | **mesuré** | GGUF Q8 de 4,5 Go ; son propre serveur |
| `perplexity-ai/pplx-decider-flash` ou `h2oai/h2o-lightning-4b` | 4,5 B | Apache-2.0 | ? | point de comparaison à 4 B |

En réserve :
- `vllm-sr/d3-nano` ou `d3-edge`, et `Kev-4B` ;
- `Cloudflare/clef-flash` en Q4, à la limite des 8 Go ;
- GLiNER2.5-multi-Decide, qui n'a pas de serveur `/v1/systemone`.

## Périmètre proposé

### Questions (`usage = decision`)

- **Le juge** : les 100 étiquettes humaines du pilote, au format `noul`. La calibration (`calibrate`) existe déjà et sait les noter.
- **Les questions fermées du jeu actuel**, converties en `choice` : choix multiples de raisonnement, abstention, choix du premier outil.
- **De nouvelles décisions bureautiques en français**, privées ou générées depuis une graine : tri de courriels, routage, urgence, injection de prompt.

### Comparaison avec les SLM

Les SLM répondent aux mêmes questions. On lit la probabilité de chaque option (`n_probs` de llama.cpp) au lieu d'échantillonner du texte. C'est la condition d'une comparaison juste.

### Mesures

- Justesse corrigée du hasard.
- Justesse équilibrée pour `noul` : les étiquettes du juge sont vraies à 88 %, donc répondre toujours « vrai » donnerait 88 %.
- Score de Brier.
- Stabilité face aux reformulations.
- Latence p50 et p95, mémoire de pointe, et une mesure sur processeur seul.

### Tests propres au français

- Retirer les accents : sur le vietnamien, c'est −10 à −15 points.
- Comparer des libellés d'options en français et en anglais.
- Glisser un contenu hostile dans l'état : la justesse s'y effondre selon la littérature.

### Règle d'aiguillage

Elle est simulée hors ligne, comme la cascade des juges : le modèle de décision répond seul au-dessus d'un seuil, sinon le SLM prend la main.
- Le seuil est réglé sur un échantillon réservé.
- La règle est comparée à un témoin qui renvoie au hasard la même part des cas.
- Rendu par type de décision : part traitée seule, justesse, gain de temps et de mémoire.

## Hors périmètre

- Jev lui-même : il n'existe que par API.
- L'entraînement et l'affinage.
- Les images.
- Les modèles de plus de ~10 B.
- Winnow, sauf si une carte de plus de 10 Go arrive.

## Découpage indicatif

1. **Corriger le contrat du juge `systemone`** : la requête, la réponse, le faux serveur des tests, et la doc AD-16. Cette story est utile même sans la piste.
2. **Essai sur la tour**, en processus détaché sous `machine.lock` :
   - 3 à 5 candidats, servis par `llama-server` ou Ollama ;
   - pour les modèles de moins de 1 B, une mesure sur processeur seul en plus (décision 4) : laya-multilingual, d1-omni-600M, et si possible d3-edge et vela3.1-pico-150m ;
   - mesures : chargement, mémoire, latence et conformité au contrat ;
   - les 100 étiquettes passées par `calibrate`, pour donner une première note en français ;
   - cet essai remplace aussi la mesure de Winnow qui attend dans `deferred-work.md`.
3. **Moteur de génération `systemone`** : une ligne de génération qui porte les probabilités (amendement d'AD-7), plus la lecture de `n_probs` côté SLM.
4. **Jeu `decision-fr`** : conversion des questions fermées, nouvelles questions privées, options ajoutées au schéma `qb.question/1`.
5. **Correction, statistiques et rapport** : les mesures ci-dessus, la simulation de l'aiguillage et une section « décider ou rédiger » dans la page des collègues.

## Résultats des stories 1 et 2 (2026-12-15)

- **Story 1, contrat du juge :** fusionnée (PR #81). Le juge `systemone` parle le contrat réel, et son faux serveur de tests refuse désormais l'ancienne forme.
- **Story 2, essai sur la tour :** détail dans [`docs/mesures/decision-20261215/`](../mesures/decision-20261215/README.md).
  - Trois modèles essayés, tous servis par la bibliothèque d'Ollama : laya multilingue (322 M), d1-omni (600 M) et kev (0,8 B).
  - **Ils tiennent dans le cadre bureautique.** 0,7 à 2,6 Gio sur la carte, p50 de 17 à 97 ms. Sur processeur seul, p50 sous 0,7 s et RAM sous 2,8 Gio. Le contrat est tenu sur toutes les requêtes.
  - **Comme juges en français, ils échouent.** Accord de 62 à 79 % sur les 100 étiquettes du pilote, sous les 88 % d'un juge qui dirait toujours « vrai », pour un seuil de 95 %. AUC de 0,41 à 0,61, à peine mieux que le hasard (intervalles qui contiennent 0,5). Aucun des trois n'est admissible.
  - **Non essayés :** d1-2B et pplx-decider-flash (refusés par Ollama sous Windows, faute de MLX), d1-3B et kev 4 B (téléchargements interrompus ; d1-2B, d1-3B et Kev-4B essayés ensuite par llama-server, ci-dessous), ArseneLupin (absent d'Ollama).
- **Essai des 2 à 5 B (story F, `llama-server` b13097) :** détail dans [`docs/mesures/decision-2-5b-20261215/`](../mesures/decision-2-5b-20261215/README.md).
  - d1-2B, d1-3B et Kev-4B, en Q4_K_M et en Q8_0. Sur GPU : 1,2 à 5,1 Gio sur la carte et p50 de 40 à 262 ms à 4 questions. Le contrat est tenu.
  - **Toujours aucun juge admissible.** Accord de 85 à 89 % (d1-3B, Kev-4B), et 92 % au plus même avec un seuil choisi après coup. Le biais Qwen de d1-3B dépasse aussi la limite (−6 et −8 pts). L'AUC monte à 0,76 à 0,84 : il y a un vrai signal, mais au seuil de 0,5 ces modèles disent presque toujours « vrai ». Q8 n'apporte rien par rapport à Q4.
  - **d1-2B non noté** : son architecture exige toute l'entrée dans un seul lot, que `llama-server` limite par défaut à 512 tokens. Écarté par Anaël le 2026-12-15 (option C) ; `-b/-ub` ne sont pas ajoutés à la story F.
- **Gemini Decision 2 (story G, 2026-12-16) :** détail dans [`docs/mesures/gemini-decision-20261216/`](../mesures/gemini-decision-20261216/README.md). Accord de 97 % (comme `mimo`), AUC 0,981, coût projeté 0,24 $ pour la campagne ; non admissible au sens strict, biais Qwen de +6 pts pour un maximum de 5 (3 désaccords, tous sur des réponses non Qwen).
- **Suite décidée par Anaël le 2026-12-15** (décisions 5 et 6 ci-dessous) : juges cloud pour la campagne, stories 3 à 5 gardées pour la question de l'aiguillage.

## Résultats des stories 3 à 5

Les stories 3a, 3b, 4a, 4b, 5a et 5b sont écrites et testées sur des lignes inventées. **Les chiffres ci-dessous viendront de la campagne de la story 6** (`score-decisions`, puis `report --campaign <c>`, qui écrit `benchmarks/quality/<c>/report.md`). Aucune valeur n'est donnée avant elle.

Ce que fait `report` sur une campagne de décision :

- il lit seulement `decision_summary.json` et `decision_scores.jsonl` (aucun texte de question ni de réponse) ;
- il écrit `report.md`, une copie validée du résumé et un graphique par tranche et par type ;
- la question secondaire du tri de courriels (« Le message demande-t-il une action de ma part ? ») est exclue des mesures de justesse, parce que sa réponse découle de l'action choisie ; elle reste dans la latence (décision d'Anaël du 2026-12-16).

À remplir après la campagne :

| Question | Résultat |
|---|---|
| Un modèle de décision local suffit-il seul ? Pour quel type, de quelle taille ? | _à remplir_ |
| L'aiguillage fait-il gagner du temps sans perte ? Combien, pour quel type ? | _à remplir_ |
| Pour quels types le SLM seul reste-t-il préférable ? | _à remplir_ |
| Plafond en ligne (Gemini Decision 2) : écart avec le meilleur local, sur les items `cloud_ok` | _à remplir_ |
| Décider ou rédiger : décision contre rédaction, par SLM (LFM 2,6 B : non mesuré en `think_off`) | _à remplir_ |
| Robustesse : sans accents, libellés anglais, injection | _à remplir_ |
| Limites : tranche `massive-fr` (probablement vue à l'entraînement), licence LFM (usage personnel), français non déclaré pour Kev-4B | _à remplir_ |

La page des collègues et l'artifact public ne sont pas touchés : leur mise à jour attend l'accord d'Anaël.

## Décisions d'Anaël (2026-12-15)

1. **Ordre :** option A. Les stories 1 (contrat du juge) et 2 (essai sur la tour) passent d'abord, et la suite se décide sur leurs résultats.
2. **Juge de campagne :** option A. Le juge local est remis en jeu à l'essai de la story 2 et passe la même calibration que les juges cloud.
3. **Famille d1 (licence LFM v1.0) :** évaluée comme les autres. Le rapport la signale comme destinée plutôt à un **usage personnel** (usage commercial limité au-delà de 10 M$ de chiffre d'affaires annuel).
4. **Mesure sur processeur seul :** retenue. Elle est obligatoire pour les modèles de **moins de 1 B paramètres**, avec latence p50 et p95 et RAM de pointe, carte graphique masquée. Pour les plus gros, elle reste facultative.
5. **Juge de campagne (après l'essai des 2 à 5 B) :** `opus`, avec `mimo` en repli : ce sont les seuls juges qui passent la calibration (100 % et 97 % d'accord). Aucun modèle de décision local n'est retenu comme juge.
6. **Stories 3 à 5 :** gardées, recentrées sur la question 2 de la fiche (quand appeler un modèle de décision local plutôt qu'un SLM), et non plus sur le juge. Leur découpage se fait dans une session à part.
7. **Gemini Decision 2 (2026-12-16) :** essayé comme juge (story G, juge `gemini-decision`, offre payante seulement : l'offre gratuite sert à améliorer les produits de Google) et ajouté aux stories 3 à 5 comme référence de pointe en ligne face aux modèles de décision locaux et aux SLM, en tenant compte de son nom de modèle non daté (préversion).
8. **Gemini Decision 2 après calibration (2026-12-16) :** option A. La règle stricte est gardée (biais Qwen de +6 pts pour un maximum de 5) : `opus` reste le juge de campagne, avec `mimo` en repli, et Gemini Decision 2 sert seulement de référence de pointe dans les stories 3 à 5.

9. **Sources de `decision-fr` (2026-12-16) :** option B.
   - Un cœur privé, la seule mesure non contaminée.
   - Une tranche publique, publiée à part : questions écrites des députés (Licence Ouverte 2.0), MASSIVE fr-FR (CC-BY-4.0, marqué « probablement vu à l'entraînement ») et DecisionBench core-fr, si la licence de ses données est confirmée.
10. **Rédaction des questions privées :** option B.
    - Opus rédige ; `mimo` vérifie chaque réponse ; les désaccords vont à Anaël.
    - Anaël relit un échantillon de 10 %.
    - Quatre types : tri de courriels, routage vers un service, urgence (de 1 à 4), hameçonnage ou injection.
11. **Questions fermées françaises du jeu actuel :** reprises (option A), pour comparer la réponse rédigée déjà notée et la décision sur la même question. Les sources anglaises restent dehors.
12. **Taille :** M.
    - 800 questions privées, soit 200 par type.
    - Environ 300 questions publiques et environ 90 reprises en plus.
    - 40 % pour régler les seuils, 60 % pour le test.
13. **Modèles de décision locaux :** option A. Kev-4B Q4, d1-3B Q4, kev 0,8 B, laya-ml et d1-omni (processeur seul en plus sous 1 B), et Julia-1 s'il se charge (téléchargé avant la campagne).
14. **SLM comparés (réflexion coupée) :** option A. Nemotron 3.5 Bolt E4B, gemma4 e4b, qwen3.5 4b, gemma4 e2b et LFM 2.5 2,6 B.
15. **Gemini Decision 2 et questions privées :** option B.
    - Gemini reçoit la tranche publique et les questions privées **générées** : contenu inventé, renouvelable par la graine, marqué `cloud_ok`.
    - Les questions écrites à la main ou reprises du jeu actuel ne partent jamais chez lui.

## Découpage révisé des stories 3 à 5 (2026-12-16)

Contrats partagés : [`contrat-decision.md`](contrat-decision.md) (AD-20). Le découpage indicatif plus haut est remplacé par ces fiches :

| Story | Fiche | Contenu |
|---|---|---|
| 4a | [`stories/decision-4a-jeu.md`](stories/decision-4a-jeu.md) | schéma `qb.decision_item/1`, tirage calibration/test, variantes, `build-decision-set` |
| 3a | [`stories/decision-3a-moteur.md`](stories/decision-3a-moteur.md) | commande `decide`, moteur `systemone` (Ollama, llama-server, Gemini), mémoire et latence |
| 4b | [`stories/decision-4b-sources.md`](stories/decision-4b-sources.md) | importeurs publics, conversion des questions fermées françaises de set-v3 |
| 4c | [`stories/decision-4c-questions-privees.md`](stories/decision-4c-questions-privees.md) | 800 questions privées rédigées, vérifiées, relues par Anaël (humaine en partie) |
| 3b | [`stories/decision-3b-slm-probs.md`](stories/decision-3b-slm-probs.md) | probabilités d'options des SLM (Ollama `logprobs`, llama.cpp `n_probs`) |
| 5a | [`stories/decision-5a-scores-aiguillage.md`](stories/decision-5a-scores-aiguillage.md) | mesures, seuils, couverture/justesse, renvoi au hasard, aiguillage simulé |
| 6 | [`stories/decision-6-campagne.md`](stories/decision-6-campagne.md) | campagne sur la tour (processus détaché) |
| 5b | [`stories/decision-5b-rapport.md`](stories/decision-5b-rapport.md) | section « décider ou rédiger » du rapport et de la page des collègues |

## Décisions posées (historique)

1. **Ordre.**
   - **A (recommandé)** : stories 1 et 2 d'abord. Elles sont courtes, réparent un défaut réel et disent en quelques heures si la piste tient en français, sans toucher au schéma.
   - **B** : la piste entière d'emblée.
2. **Juge de campagne.** Winnow sort du cadre bureautique.
   - **A (recommandé)** : remettre en jeu le juge local à l'essai de la story 2. Les candidats ci-dessus passent la même calibration que les juges cloud (seuil d'accord de 0,95, biais Qwen de 0,05 au plus).
   - **B** : garder les juges cloud seuls.
3. **Licence LFM v1.0 (famille d1).** Elle limite l'usage commercial au-delà de 10 M$ de chiffre d'affaires annuel. Un essai de recherche est libre, mais une recommandation aux collègues pour un usage en entreprise pourrait ne pas l'être. Faut-il garder la famille d1 dans les candidats publiés ?
4. **Mesure sur processeur seul.** Faut-il l'imposer, pour le cas bureautique où la carte graphique reste libre, ou la laisser en option ?

## Revue

Story 1 (juge `systemone` aligné sur le contrat réel de `POST /v1/systemone`).

### Passe 1 (2026-12-15, SHA revu 1f2f949, CI verte)

- Important · medium · second avis (2) · corrigé · un id de critère en double faisait lever `ValueError` par `body()` en cours de lancement, après des lignes déjà écrites (le schéma des questions n'impose pas l'unicité) ; refus désormais à la lecture des entrées (`judge/units.py`, `JudgeInputError`, code 1, aucune ligne), test de commande ajouté.
- Nit · low · second avis (1) · corrigé · message de 402 (crédit épuisé) et de 501 propre à chaque statut d'arrêt.
- Nit · low · second avis (3) · corrigé · `estimate()` compte aussi les deux `criteria` de chaque question (plafond de coût du decider hébergé moins optimiste) ; test réaligné.
- Nit · low · second avis (4) · corrigé en partie · 408 traité comme 429 (essai à refaire) ; 409 reste un échec d'unité, sans cas connu dans le contrat.
- Nit · low · second avis (6) · corrigé · le faux serveur refuse plus de 64 questions (422) ; test de commande à 70 critères (paquets de 64 et 6).
- Pre-existing · low · second avis (5) · reporté · `base.py` rejoue un `UnitError` (400, 413, 422) jusqu'à `max_attempts`, donc facturé à chaque essai sur un juge cloud ; antérieur à la story, à trancher avec l'activation du decider.
- Nit · low · second avis (7) · rejeté · la limite de 64 appliquée au decider hébergé est prudente et sans effet sur les verdicts ; à relever quand son point d'accès sera connu (`endpoint: null`).
- Nit · low · second avis (8) · rejeté · une réponse sans `type` reste lisible tant que `noul` est une probabilité valide ; un `type` présent et différent est bien refusé.

### Passe 2 (2026-12-15, SHA revu 8aa37df, CI verte)

- Nit · low · reviewer · rejeté · le refus d'un id de critère en double dans `load_inputs` touche aussi les juges cloud : voulu, deux unités de même clé `<ligne>|<critère>` y entraient déjà en collision (reprise et rapport par clé). Aucun cas réel : 0 doublon sur les 240 questions de rédaction des jeux locaux, et `house.py` impose `c<rang>`. Seule la commande `judge` appelle ce chargeur.
- Aucun constat Important ; 136 tests du juge verts.
