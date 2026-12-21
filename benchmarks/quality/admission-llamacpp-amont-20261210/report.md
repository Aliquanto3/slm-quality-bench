# Rapport de la campagne admission-llamacpp-amont-20261210

Jeu `set-v3` (empreinte `8081ad7474a1`), manifeste de génération `b4e48a19f203`, 1 tirage(s) par question. Seuil α = 0,05 ; bootstrap : 2 000 tirages, graine 20261011.

Unité statistique : (modèle, piste, unité) ; les questions d'une unité sont agrégées par minimum, puis les seeds par moyenne. Une unité sans score (erreur du banc, contexte du banc dépassé ; avec --partial, ligne absente, discordante ou en attente du juge) est écartée et comptée dans « Exclues ». Un contexte du modèle dépassé (le prompt seul ne tient pas dans son contexte maximal déclaré, moins une marge de 256 tokens) vaut un échec (score 0) ; un dépassement dû au plafond de réponse, au palier ou au plafond de la configuration est un contexte du banc dépassé. Un modèle est classé sur un périmètre si sa couverture (unités définies sur unités du périmètre) atteint 90,0 %. Le classement, le meneur, les groupes indiscernables, les comparaisons et la corrélation de Spearman portent sur les modèles classés et sur les unités définies pour chacun d'eux ; le score sur toutes les unités définies de chaque modèle est publié à côté, avec son effectif et sa couverture.

Source `oneruler-fr-cwe` exclue du score et de la couverture de tous les modèles (décision du 2026-10-29) : la tâche ne mesure plus le modèle : prompts sous-estimés d'environ 27 % par est_prompt_tokens, contexte dépassé pour presque tous les modèles (160 context_exceeded sur 248 lignes dès le palier 8 192, troncature silencieuse d'Ollama aux paliers 16 384 et 32 768). Ses lignes restent générées, notées et exportées.

## Complétude

| Contrôle | Valeur |
|---|---|
| Clés attendues | 4 800 |
| Lignes retenues | 4 800 |
| Génération manquante | 0 |
| Génération discordante | 0 |
| Correction manquante | 0 |
| Correction discordante | 0 |
| En attente du juge | 0 |
| Configuration | concordante |

## Modèles

| Modèle | Famille | Pistes | Empreinte | Usage bureautique |
|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | bonsai2 | think_off, think_on | `c2893fa6f951` | oui |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | bonsai2 | think_off, think_on | `64a5183b4492` | oui |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | bonsai2 | think_off, think_on | `1f884aa56aac` | oui |

> ‡ Résultat mesuré sous llama.cpp (`mainline-b13097`) et non sous Ollama : à ne comparer aux scores Ollama qu'avec cet écart en tête ; écart de calibration mesuré sur `gemma4:e4b-it-qat` (même modèle, deux moteurs ; relevé du 2026-12-09, source `docs/deferred-work.md`) : +0,6 pts au score global, IC à 95 % [−0,5 pts ; +1,8 pts] (llama.cpp moins Ollama). Aucun score n'est corrigé par cet écart.

## Piste sans réflexion (think_off)

### Score global

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 736, dont 736 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-9b:q2_0` ‡.

![Piste sans réflexion (think_off) : score global](charts/think_off-global.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 64,8 % | [61,4 % ; 68,1 %] | [60,6 % ; 68,9 %] | 0,017 | 736 | 64,8 % (736) | 100,0 % | 0 | 0 / 0 | 6,7 % (52/776) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 62,5 % | [59,0 % ; 65,9 %] | [58,3 % ; 66,7 %] | 0,017 | 736 | 62,5 % (736) | 100,0 % | 0 | 0 / 0 | 6,1 % (47/776) |
| 2 | 3 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 43,2 % | [39,8 % ; 46,7 %] | [39,0 % ; 47,4 %] | 0,018 | 736 | 43,2 % (736) | 100,0 % | 0 | 0 / 0 | 8,1 % (63/776) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | IC bootstrap | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 736 | +21,5 pts | 0,018 | [+18,0 pts ; +25,1 pts] | [+18,1 pts ; +25,1 pts] | 0,47 | < 0,001 | < 0,001 | oui |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 736 | +2,3 pts | 0,014 | [−0,5 pts ; +5,1 pts] | [−0,5 pts ; +5,0 pts] | 0,66 | 0,114 | 0,114 | non |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+19,3 pts, p BH < 0,001)
- `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+21,5 pts, p BH < 0,001)

#### Raisonnement (`reasoning`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 90, dont 90 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-4b:q2_0` ‡.

![Piste sans réflexion (think_off) : raisonnement](charts/think_off-reasoning.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 30,0 % | [21,5 % ; 40,1 %] | [19,9 % ; 42,5 %] | 0,048 | 90 | 30,0 % (90) | 100,0 % | 0 | 0 / 0 | 27,7 % (36/130) |
| 2 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 22,2 % | [14,9 % ; 31,8 %] | [13,6 % ; 34,2 %] | 0,044 | 90 | 22,2 % (90) | 100,0 % | 0 | 0 / 0 | 33,8 % (44/130) |
| 3 | 1 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 10,0 % | [5,4 % ; 17,9 %] | [4,7 % ; 20,1 %] | 0,032 | 90 | 10,0 % (90) | 100,0 % | 0 | 0 / 0 | 42,3 % (55/130) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 90 | +20,0 pts | 0,045 | [+11,2 pts ; +28,8 pts] | 19 | 1 | 0,43 | < 0,001 | < 0,001 | oui |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 90 | +7,8 pts | 0,032 | [+1,4 pts ; +14,1 pts] | 8 | 1 | 0,76 | 0,039 | 0,039 | oui |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+20,0 pts, p BH < 0,001)
- `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+12,2 pts, p BH 0,029)
- `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ (+7,8 pts, p BH 0,039)

#### Suivi de consignes (`instructions`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-9b:q2_0` ‡.

![Piste sans réflexion (think_off) : suivi de consignes](charts/think_off-instructions.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 52,3 % | [43,8 % ; 60,7 %] | [41,9 % ; 62,5 %] | 0,044 | 130 | 52,3 % (130) | 100,0 % | 0 | 0 / 0 | 3,8 % (5/130) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 50,8 % | [42,3 % ; 59,2 %] | [40,5 % ; 61,0 %] | 0,044 | 130 | 50,8 % (130) | 100,0 % | 0 | 0 / 0 | 5,4 % (7/130) |
| 2 | 1 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 32,3 % | [24,9 % ; 40,8 %] | [23,4 % ; 42,7 %] | 0,041 | 130 | 32,3 % (130) | 100,0 % | 0 | 0 / 0 | 2,3 % (3/130) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 130 | +20,0 pts | 0,045 | [+11,1 pts ; +28,9 pts] | 33 | 7 | 0,43 | < 0,001 | < 0,001 | oui |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 130 | +1,5 pts | 0,039 | [−6,1 pts ; +9,2 pts] | 14 | 12 | 0,60 | 0,845 | 0,845 | non |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+18,5 pts, p BH < 0,001)
- `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+20,0 pts, p BH < 0,001)

Métrique continue : part de consignes suivies (`instructions_followed`), meneur `llamacpp/ternary-bonsai-2-9b:q2_0` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 46,9 % | 130 | 46,9 % (130) | 100,0 % | 0 |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 64,1 % | 130 | 64,1 % (130) | 100,0 % | 0 |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 64,4 % | 130 | 64,4 % (130) | 100,0 % | 0 |

Différence au meneur, IC bootstrap apparié à 95 % :

| Modèle | Unités | Différence | IC bootstrap |
|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 130 | +17,4 pts | [+10,9 pts ; +24,2 pts] |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 130 | +0,3 pts | [−6,1 pts ; +6,7 pts] |

#### Appels d'outils (`tools`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-9b:q2_0` ‡.

![Piste sans réflexion (think_off) : appels d'outils](charts/think_off-tools.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 72,3 % | [64,1 % ; 79,3 %] | [62,1 % ; 80,6 %] | 0,039 | 130 | 72,3 % (130) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/130) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 64,6 % | [56,1 % ; 72,3 %] | [54,2 % ; 73,8 %] | 0,042 | 130 | 64,6 % (130) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/130) |
| 2 | 2 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 50,8 % | [42,3 % ; 59,2 %] | [40,5 % ; 61,0 %] | 0,044 | 130 | 50,8 % (130) | 100,0 % | 0 | 0 / 0 | 0,8 % (1/130) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 130 | +21,5 pts | 0,041 | [+13,6 pts ; +29,5 pts] | 31 | 3 | 0,53 | < 0,001 | < 0,001 | oui |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 130 | +7,7 pts | 0,037 | [+0,4 pts ; +15,0 pts] | 17 | 7 | 0,58 | 0,064 | 0,064 | non |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+13,8 pts, p BH < 0,001)
- `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+21,5 pts, p BH < 0,001)

#### Extraction structurée (`extraction`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-9b:q2_0` ‡.

![Piste sans réflexion (think_off) : extraction structurée](charts/think_off-extraction.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 60,0 % | [50,7 % ; 68,7 %] | [48,6 % ; 70,4 %] | 0,047 | 110 | 60,0 % (110) | 100,0 % | 0 | 0 / 0 | 0,9 % (1/110) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 51,8 % | [42,6 % ; 60,9 %] | [40,6 % ; 62,8 %] | 0,048 | 110 | 51,8 % (110) | 100,0 % | 0 | 0 / 0 | 1,8 % (2/110) |
| 2 | 3 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 12,7 % | [7,7 % ; 20,2 %] | [6,9 % ; 22,2 %] | 0,032 | 110 | 12,7 % (110) | 100,0 % | 0 | 0 / 0 | 2,7 % (3/110) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 110 | +47,3 pts | 0,056 | [+36,4 pts ; +58,2 pts] | 57 | 5 | 0,03 | < 0,001 | < 0,001 | oui |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 110 | +8,2 pts | 0,048 | [−1,3 pts ; +17,7 pts] | 19 | 10 | 0,48 | 0,136 | 0,136 | non |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+39,1 pts, p BH < 0,001)
- `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+47,3 pts, p BH < 0,001)

Métrique continue : F1 (`f1`), meneur `llamacpp/ternary-bonsai-2-2b:q2_0` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 1,3 % | 96 | 1,3 % (96) | 95,0 % | 14 |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | — | 0 | 33,3 % (54) | 53,5 % (hors classement) | 56 |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | — | 0 | 41,8 % (48) | 47,5 % (hors classement) | 62 |

#### Questions sur documents (RAG) (`rag`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 86, dont 86 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-9b:q2_0` ‡.

![Piste sans réflexion (think_off) : questions sur documents (RAG)](charts/think_off-rag.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 75,6 % | [65,5 % ; 83,4 %] | [63,1 % ; 84,8 %] | 0,046 | 86 | 75,6 % (86) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/86) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 73,3 % | [63,1 % ; 81,5 %] | [60,6 % ; 83,0 %] | 0,048 | 86 | 73,3 % (86) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/86) |
| 2 | 1 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 51,2 % | [40,8 % ; 61,4 %] | [38,6 % ; 63,6 %] | 0,054 | 86 | 51,2 % (86) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/86) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 86 | +24,4 pts | 0,049 | [+14,8 pts ; +34,1 pts] | 22 | 1 | 0,53 | < 0,001 | < 0,001 | oui |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 86 | +2,3 pts | 0,043 | [−6,2 pts ; +10,8 pts] | 8 | 6 | 0,57 | 0,791 | 0,791 | non |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+22,1 pts, p BH < 0,001)
- `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+24,4 pts, p BH < 0,001)

Métrique continue : F1 (`f1`), meneur `llamacpp/ternary-bonsai-2-9b:q2_0` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 53,5 % | 50 | 53,5 % (50) | 100,0 % | 36 |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 77,2 % | 50 | 77,2 % (50) | 100,0 % | 36 |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 80,2 % | 50 | 80,2 % (50) | 100,0 % | 36 |

Différence au meneur, IC bootstrap apparié à 95 % :

| Modèle | Unités | Différence | IC bootstrap |
|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 50 | +26,7 pts | [+17,7 pts ; +35,7 pts] |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 50 | +3,0 pts | [−5,3 pts ; +10,9 pts] |

#### Abstention (`abstention`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-4b:q2_0` ‡.

![Piste sans réflexion (think_off) : abstention](charts/think_off-abstention.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 86,4 % | [78,7 % ; 91,6 %] | [76,7 % ; 92,4 %] | 0,033 | 110 | 86,4 % (110) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/110) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 83,6 % | [75,6 % ; 89,4 %] | [73,6 % ; 90,4 %] | 0,035 | 110 | 83,6 % (110) | 100,0 % | 0 | 0 / 0 | 1,8 % (2/110) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 80,9 % | [72,6 % ; 87,2 %] | [70,5 % ; 88,3 %] | 0,037 | 110 | 80,9 % (110) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/110) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 110 | +5,5 pts | 0,040 | [−2,4 pts ; +13,4 pts] | 13 | 7 | 0,35 | 0,263 | 0,526 | non |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 110 | +2,7 pts | 0,024 | [−2,0 pts ; +7,4 pts] | 5 | 2 | 0,76 | 0,453 | 0,526 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Rédaction (`writing`)

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 80, dont 80 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-9b:q2_0` ‡.

![Piste sans réflexion (think_off) : rédaction](charts/think_off-writing.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 89,5 % | [86,3 % ; 92,6 %] | [85,6 % ; 93,3 %] | 0,016 | 80 | 89,5 % (80) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/80) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 84,7 % | [80,3 % ; 89,2 %] | [79,3 % ; 90,2 %] | 0,023 | 80 | 84,7 % (80) | 100,0 % | 0 | 0 / 0 | 2,5 % (2/80) |
| 2 | 3 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 67,5 % | [62,2 % ; 72,9 %] | [61,0 % ; 74,0 %] | 0,027 | 80 | 67,5 % (80) | 100,0 % | 0 | 0 / 0 | 1,2 % (1/80) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | IC bootstrap | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 80 | +21,9 pts | 0,028 | [+16,5 pts ; +27,4 pts] | [+16,8 pts ; +27,3 pts] | 0,26 | < 0,001 | < 0,001 | oui |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 80 | +4,8 pts | 0,026 | [−0,3 pts ; +9,8 pts] | [+0,1 pts ; +10,1 pts] | 0,16 | 0,064 | 0,064 | non |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+17,2 pts, p BH < 0,001)
- `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+21,9 pts, p BH < 0,001)

### Conclusion transversale (k̂_Bonferroni)

Nombre d'usages, sur 7, où le meneur global `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ bat chaque modèle au seuil α/m = 0,0071 :

| Modèle | Usages gagnés |
|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 5 / 7 |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 0 / 7 |

### Validation externe (Spearman contre l'indice AA)

Indice AA sans raisonnement, modèles mesurés appariés par tag : 0.

- ρ = —, p unilatérale = —, IC bootstrap à 95 % [— ; —]
- Conclusion : sans conclusion (moins de 8 modèles mesurés).

| Modèle | Score global | AA référence v4.3.2 | AA dernière version v5.0.2 |
|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 43,2 % | — | — |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 62,5 % | — | — |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 64,8 % | — | — |

Dernière version v5.0.2 (relevé du 2026-12-09), modèles mesurés appariés par tag : 0.

- Corrélation : trop peu de modèles notés (au moins 3 attendus).

## Piste avec réflexion (think_on)

### Score global

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 736, dont 736 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-4b:q2_0` ‡.

![Piste avec réflexion (think_on) : score global](charts/think_on-global.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 61,2 % | [57,7 % ; 64,7 %] | [56,9 % ; 65,5 %] | 0,018 | 736 | 61,2 % (736) | 100,0 % | 0 | 0 / 0 | 28,6 % (222/776) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 59,6 % | [56,0 % ; 63,1 %] | [55,3 % ; 63,9 %] | 0,018 | 736 | 59,6 % (736) | 100,0 % | 0 | 0 / 0 | 31,8 % (247/776) |
| 2 | 3 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 49,6 % | [46,0 % ; 53,1 %] | [45,3 % ; 53,9 %] | 0,018 | 736 | 49,6 % (736) | 100,0 % | 0 | 0 / 0 | 26,0 % (202/776) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | IC bootstrap | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 736 | +11,6 pts | 0,019 | [+7,9 pts ; +15,4 pts] | [+8,0 pts ; +15,5 pts] | 0,43 | < 0,001 | < 0,001 | oui |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 736 | +1,6 pts | 0,015 | [−1,2 pts ; +4,5 pts] | [−1,2 pts ; +4,4 pts] | 0,67 | 0,267 | 0,267 | non |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+11,6 pts, p BH < 0,001)
- `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+10,0 pts, p BH < 0,001)

#### Raisonnement (`reasoning`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 90, dont 90 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-4b:q2_0` ‡.

![Piste avec réflexion (think_on) : raisonnement](charts/think_on-reasoning.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 27,8 % | [19,6 % ; 37,8 %] | [18,1 % ; 40,1 %] | 0,047 | 90 | 27,8 % (90) | 100,0 % | 0 | 0 / 0 | 46,9 % (61/130) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 26,7 % | [18,6 % ; 36,6 %] | [17,2 % ; 39,0 %] | 0,047 | 90 | 26,7 % (90) | 100,0 % | 0 | 0 / 0 | 48,5 % (63/130) |
| 2 | 1 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 13,3 % | [7,8 % ; 21,9 %] | [6,9 % ; 24,1 %] | 0,036 | 90 | 13,3 % (90) | 100,0 % | 0 | 0 / 0 | 62,3 % (81/130) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 90 | +14,4 pts | 0,040 | [+6,6 pts ; +22,3 pts] | 14 | 1 | 0,56 | < 0,001 | 0,002 | oui |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 90 | +1,1 pts | 0,025 | [−3,8 pts ; +6,0 pts] | 3 | 2 | 0,86 | 1,000 | 1,000 | non |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+14,4 pts, p BH 0,003)
- `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+13,3 pts, p BH 0,003)

#### Suivi de consignes (`instructions`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-2b:q2_0` ‡.

![Piste avec réflexion (think_on) : suivi de consignes](charts/think_on-instructions.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 58,5 % | [49,9 % ; 66,6 %] | [48,0 % ; 68,2 %] | 0,043 | 130 | 58,5 % (130) | 100,0 % | 0 | 0 / 0 | 30,0 % (39/130) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 50,0 % | [41,5 % ; 58,5 %] | [39,7 % ; 60,3 %] | 0,044 | 130 | 50,0 % (130) | 100,0 % | 0 | 0 / 0 | 45,4 % (59/130) |
| 2 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 46,9 % | [38,6 % ; 55,5 %] | [36,8 % ; 57,3 %] | 0,044 | 130 | 46,9 % (130) | 100,0 % | 0 | 0 / 0 | 50,8 % (66/130) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 130 | +8,5 pts | 0,042 | [+0,2 pts ; +16,7 pts] | 21 | 10 | 0,53 | 0,071 | 0,071 | non |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 130 | +11,5 pts | 0,042 | [+3,4 pts ; +19,7 pts] | 23 | 8 | 0,54 | 0,011 | 0,021 | oui |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ (+11,5 pts, p BH 0,032)

Métrique continue : part de consignes suivies (`instructions_followed`), meneur `llamacpp/ternary-bonsai-2-2b:q2_0` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 60,8 % | 130 | 60,8 % (130) | 100,0 % | 0 |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 50,4 % | 130 | 50,4 % (130) | 100,0 % | 0 |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 47,4 % | 130 | 47,4 % (130) | 100,0 % | 0 |

Différence au meneur, IC bootstrap apparié à 95 % :

| Modèle | Unités | Différence | IC bootstrap |
|---|---|---|---|
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 130 | +10,4 pts | [+2,3 pts ; +18,5 pts] |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 130 | +13,4 pts | [+4,9 pts ; +21,7 pts] |

#### Appels d'outils (`tools`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-9b:q2_0` ‡.

![Piste avec réflexion (think_on) : appels d'outils](charts/think_on-tools.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 80,0 % | [72,3 % ; 86,0 %] | [70,4 % ; 87,0 %] | 0,035 | 130 | 80,0 % (130) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/130) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 79,2 % | [71,5 % ; 85,3 %] | [69,6 % ; 86,4 %] | 0,036 | 130 | 79,2 % (130) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/130) |
| 2 | 3 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 58,5 % | [49,9 % ; 66,6 %] | [48,0 % ; 68,2 %] | 0,043 | 130 | 58,5 % (130) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/130) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 130 | +21,5 pts | 0,043 | [+13,0 pts ; +30,1 pts] | 33 | 5 | 0,40 | < 0,001 | < 0,001 | oui |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 130 | +0,8 pts | 0,030 | [−5,1 pts ; +6,6 pts] | 8 | 7 | 0,64 | 1,000 | 1,000 | non |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+20,8 pts, p BH < 0,001)
- `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+21,5 pts, p BH < 0,001)

#### Extraction structurée (`extraction`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-4b:q2_0` ‡.

![Piste avec réflexion (think_on) : extraction structurée](charts/think_on-extraction.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 63,6 % | [54,3 % ; 72,0 %] | [52,2 % ; 73,7 %] | 0,046 | 110 | 63,6 % (110) | 100,0 % | 0 | 0 / 0 | 30,0 % (33/110) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 59,1 % | [49,7 % ; 67,8 %] | [47,7 % ; 69,6 %] | 0,047 | 110 | 59,1 % (110) | 100,0 % | 0 | 0 / 0 | 36,4 % (40/110) |
| 2 | 3 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 10,9 % | [6,4 % ; 18,1 %] | [5,6 % ; 20,0 %] | 0,030 | 110 | 10,9 % (110) | 100,0 % | 0 | 0 / 0 | 28,2 % (31/110) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 110 | +52,7 pts | 0,051 | [+42,7 pts ; +62,7 pts] | 60 | 2 | 0,14 | < 0,001 | < 0,001 | oui |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 110 | +4,5 pts | 0,037 | [−2,8 pts ; +11,8 pts] | 11 | 6 | 0,68 | 0,332 | 0,332 | non |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+52,7 pts, p BH < 0,001)
- `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+48,2 pts, p BH < 0,001)

Métrique continue : F1 (`f1`), meneur `llamacpp/ternary-bonsai-2-2b:q2_0` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 0,0 % | 98 | 0,0 % (98) | 97,0 % | 12 |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | — | 0 | 15,3 % (45) | 44,6 % (hors classement) | 65 |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | — | 0 | 11,7 % (50) | 49,5 % (hors classement) | 60 |

#### Questions sur documents (RAG) (`rag`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 86, dont 86 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-4b:q2_0` ‡.

![Piste avec réflexion (think_on) : questions sur documents (RAG)](charts/think_on-rag.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 60,5 % | [49,9 % ; 70,1 %] | [47,6 % ; 72,0 %] | 0,053 | 86 | 60,5 % (86) | 100,0 % | 0 | 0 / 0 | 33,7 % (29/86) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 51,2 % | [40,8 % ; 61,4 %] | [38,6 % ; 63,6 %] | 0,054 | 86 | 51,2 % (86) | 100,0 % | 0 | 0 / 0 | 44,2 % (38/86) |
| 2 | 1 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 45,3 % | [35,3 % ; 55,8 %] | [33,2 % ; 58,1 %] | 0,054 | 86 | 45,3 % (86) | 100,0 % | 0 | 0 / 0 | 37,2 % (32/86) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 86 | +15,1 pts | 0,056 | [+4,2 pts ; +26,1 pts] | 19 | 6 | 0,45 | 0,015 | 0,029 | oui |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 86 | +9,3 pts | 0,054 | [−1,2 pts ; +19,8 pts] | 15 | 7 | 0,49 | 0,134 | 0,134 | non |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ devant `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ (+15,1 pts, p BH 0,044)

Métrique continue : F1 (`f1`), meneur `llamacpp/ternary-bonsai-2-2b:q2_0` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 31,3 % | 56 | 31,3 % (56) | 91,8 % | 30 |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | — | 0 | 41,5 % (53) | 86,9 % (hors classement) | 33 |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | — | 0 | 25,6 % (54) | 88,5 % (hors classement) | 32 |

#### Abstention (`abstention`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-2b:q2_0` ‡.

![Piste avec réflexion (think_on) : abstention](charts/think_on-abstention.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 88,2 % | [80,8 % ; 93,0 %] | [78,9 % ; 93,7 %] | 0,031 | 110 | 88,2 % (110) | 100,0 % | 0 | 0 / 0 | 3,6 % (4/110) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 86,4 % | [78,7 % ; 91,6 %] | [76,7 % ; 92,4 %] | 0,033 | 110 | 86,4 % (110) | 100,0 % | 0 | 0 / 0 | 6,4 % (7/110) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 79,1 % | [70,6 % ; 85,6 %] | [68,5 % ; 86,8 %] | 0,039 | 110 | 79,1 % (110) | 100,0 % | 0 | 0 / 0 | 10,0 % (11/110) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 110 | +9,1 pts | 0,038 | [+1,7 pts ; +16,5 pts] | 14 | 4 | 0,44 | 0,031 | 0,062 | non |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 110 | +1,8 pts | 0,031 | [−4,3 pts ; +8,0 pts] | 7 | 5 | 0,51 | 0,774 | 0,774 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Rédaction (`writing`)

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 80, dont 80 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/ternary-bonsai-2-2b:q2_0` ‡.

![Piste avec réflexion (think_on) : rédaction](charts/think_on-writing.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 66,1 % | [58,1 % ; 74,0 %] | [56,4 % ; 75,8 %] | 0,041 | 80 | 66,1 % (80) | 100,0 % | 0 | 0 / 0 | 18,8 % (15/80) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 60,5 % | [50,3 % ; 70,6 %] | [48,1 % ; 72,8 %] | 0,052 | 80 | 60,5 % (80) | 100,0 % | 0 | 0 / 0 | 36,2 % (29/80) |
| 1 | 1 | `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 56,9 % | [46,3 % ; 67,4 %] | [44,0 % ; 69,7 %] | 0,054 | 80 | 56,9 % (80) | 100,0 % | 0 | 0 / 0 | 41,2 % (33/80) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | IC bootstrap | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 80 | +5,6 pts | 0,061 | [−6,4 pts ; +17,6 pts] | [−6,8 pts ; +17,2 pts] | 0,14 | 0,358 | 0,358 | non |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 80 | +9,2 pts | 0,060 | [−2,5 pts ; +20,9 pts] | [−2,5 pts ; +20,3 pts] | 0,22 | 0,122 | 0,244 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

### Conclusion transversale (k̂_Bonferroni)

Nombre d'usages, sur 7, où le meneur global `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ bat chaque modèle au seuil α/m = 0,0071 :

| Modèle | Usages gagnés |
|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 3 / 7 |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 0 / 7 |

### Validation externe (Spearman contre l'indice AA)

Indice AA en raisonnement, modèles mesurés appariés par tag : 0.

- ρ = —, p unilatérale = —, IC bootstrap à 95 % [— ; —]
- Conclusion : sans conclusion (moins de 8 modèles mesurés).

| Modèle | Score global | AA référence v4.3.2 | AA dernière version v5.0.2 |
|---|---|---|---|
| `llamacpp/ternary-bonsai-2-2b:q2_0` ‡ | 49,6 % | — | — |
| `llamacpp/ternary-bonsai-2-4b:q2_0` ‡ | 61,2 % | — | — |
| `llamacpp/ternary-bonsai-2-9b:q2_0` ‡ | 59,6 % | — | — |

Dernière version v5.0.2 (relevé du 2026-12-09), modèles mesurés appariés par tag : 0.

- Corrélation : trop peu de modèles notés (au moins 3 attendus).

## Références

Indice AA v4.3.2 (référence) du 2026-10-17 : `references/aa-2026-10-17.json` (sha256 `14860c29f48f80cb9321905db49e52f812af791891665390732bf9c28a18770b`).

Indice AA v5.0.2 (dernière version) du 2026-12-09 : `references/aa-2026-12-09.json` (sha256 `3b16c691f9d879f6acb31e8b423ccf210622661b3f33dffe187381d2233c0a61`).

Avertissement : le relevé AA le plus récent (2026-12-09) est antérieur à la fin de la campagne (2026-12-11) : refaire un relevé AA daté avant ce rapport.
