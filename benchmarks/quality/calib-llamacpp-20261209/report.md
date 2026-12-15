# Rapport de la campagne calib-llamacpp-20261209

Jeu `set-v3` (empreinte `8081ad7474a1`), manifeste de génération `69787d5e5c99`, 1 tirage(s) par question. Seuil α = 0,05 ; bootstrap : 2 000 tirages, graine 20261011.

Unité statistique : (modèle, piste, unité) ; les questions d'une unité sont agrégées par minimum, puis les seeds par moyenne. Une unité sans score (erreur du banc, contexte du banc dépassé ; avec --partial, ligne absente, discordante ou en attente du juge) est écartée et comptée dans « Exclues ». Un contexte du modèle dépassé (le prompt seul ne tient pas dans son contexte maximal déclaré, moins une marge de 256 tokens) vaut un échec (score 0) ; un dépassement dû au plafond de réponse, au palier ou au plafond de la configuration est un contexte du banc dépassé. Un modèle est classé sur un périmètre si sa couverture (unités définies sur unités du périmètre) atteint 90,0 %. Le classement, le meneur, les groupes indiscernables, les comparaisons et la corrélation de Spearman portent sur les modèles classés et sur les unités définies pour chacun d'eux ; le score sur toutes les unités définies de chaque modèle est publié à côté, avec son effectif et sa couverture.

Source `oneruler-fr-cwe` exclue du score et de la couverture de tous les modèles (décision du 2026-10-29) : la tâche ne mesure plus le modèle : prompts sous-estimés d'environ 27 % par est_prompt_tokens, contexte dépassé pour presque tous les modèles (160 context_exceeded sur 248 lignes dès le palier 8 192, troncature silencieuse d'Ollama aux paliers 16 384 et 32 768). Ses lignes restent générées, notées et exportées.

## Complétude

| Contrôle | Valeur |
|---|---|
| Clés attendues | 1 600 |
| Lignes retenues | 1 600 |
| Génération manquante | 0 |
| Génération discordante | 0 |
| Correction manquante | 0 |
| Correction discordante | 0 |
| En attente du juge | 0 |
| Configuration | concordante |

## Modèles

| Modèle | Famille | Pistes | Empreinte | Usage bureautique |
|---|---|---|---|---|
| `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | gemma | think_off, think_on | `e8b6a059ba86` | — |

> ‡ Résultat mesuré sous llama.cpp (`mainline-b13097`) et non sous Ollama : à ne comparer aux scores Ollama qu'avec cet écart en tête ; écart de calibration mesuré sur `gemma4:e4b-it-qat` (même modèle, deux moteurs ; relevé du 2026-12-09, source `docs/deferred-work.md`) : +0,6 pts au score global, IC à 95 % [−0,5 pts ; +1,8 pts] (llama.cpp moins Ollama). Aucun score n'est corrigé par cet écart.

## Piste sans réflexion (think_off)

### Score global

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 736, dont 736 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste sans réflexion (think_off) : score global](charts/think_off-global.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 69,8 % | [66,5 % ; 73,1 %] | [66,5 % ; 73,1 %] | 0,017 | 736 | 69,8 % (736) | 100,0 % | 0 | 0 / 0 | 3,0 % (23/776) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Raisonnement (`reasoning`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 90, dont 90 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste sans réflexion (think_off) : raisonnement](charts/think_off-reasoning.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 37,8 % | [28,5 % ; 48,1 %] | [28,5 % ; 48,1 %] | 0,051 | 90 | 37,8 % (90) | 100,0 % | 0 | 0 / 0 | 17,7 % (23/130) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Suivi de consignes (`instructions`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste sans réflexion (think_off) : suivi de consignes](charts/think_off-instructions.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 66,2 % | [57,7 % ; 73,7 %] | [57,7 % ; 73,7 %] | 0,042 | 130 | 66,2 % (130) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/130) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : part de consignes suivies (`instructions_followed`), meneur `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 74,4 % | 130 | 74,4 % (130) | 100,0 % | 0 |

#### Appels d'outils (`tools`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste sans réflexion (think_off) : appels d'outils](charts/think_off-tools.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 62,3 % | [53,7 % ; 70,2 %] | [53,7 % ; 70,2 %] | 0,043 | 130 | 62,3 % (130) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/130) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Extraction structurée (`extraction`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste sans réflexion (think_off) : extraction structurée](charts/think_off-extraction.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 78,2 % | [69,6 % ; 84,9 %] | [69,6 % ; 84,9 %] | 0,039 | 110 | 78,2 % (110) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/110) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 75,0 % | 35 | 75,0 % (35) | 100,0 % | 75 |

#### Questions sur documents (RAG) (`rag`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 86, dont 86 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste sans réflexion (think_off) : questions sur documents (RAG)](charts/think_off-rag.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 55,8 % | [45,3 % ; 65,8 %] | [45,3 % ; 65,8 %] | 0,054 | 86 | 55,8 % (86) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/86) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 62,8 % | 50 | 62,8 % (50) | 100,0 % | 36 |

#### Abstention (`abstention`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste sans réflexion (think_off) : abstention](charts/think_off-abstention.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 93,6 % | [87,4 % ; 96,9 %] | [87,4 % ; 96,9 %] | 0,023 | 110 | 93,6 % (110) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/110) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Rédaction (`writing`)

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 80, dont 80 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste sans réflexion (think_off) : rédaction](charts/think_off-writing.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 94,8 % | [92,6 % ; 97,0 %] | [92,6 % ; 97,0 %] | 0,011 | 80 | 94,8 % (80) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/80) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

### Conclusion transversale (k̂_Bonferroni)

Sans objet : moins de deux modèles comparables.

### Validation externe (Spearman contre l'indice AA)

Indice AA sans raisonnement, modèles mesurés appariés par tag : 0.

- ρ = —, p unilatérale = —, IC bootstrap à 95 % [— ; —]
- Conclusion : sans conclusion (moins de 8 modèles mesurés).

| Modèle | Score global | AA référence v4.3.2 | AA dernière version v5.0.2 |
|---|---|---|---|
| `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 69,8 % | — | — |

Dernière version v5.0.2 (relevé du 2026-12-09), modèles mesurés appariés par tag : 0.

- Corrélation : trop peu de modèles notés (au moins 3 attendus).

## Piste avec réflexion (think_on)

### Score global

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 736, dont 736 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste avec réflexion (think_on) : score global](charts/think_on-global.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 71,4 % | [68,1 % ; 74,6 %] | [68,1 % ; 74,6 %] | 0,017 | 736 | 71,4 % (736) | 100,0 % | 0 | 0 / 0 | 4,8 % (37/776) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Raisonnement (`reasoning`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 90, dont 90 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste avec réflexion (think_on) : raisonnement](charts/think_on-reasoning.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 32,2 % | [23,5 % ; 42,4 %] | [23,5 % ; 42,4 %] | 0,049 | 90 | 32,2 % (90) | 100,0 % | 0 | 0 / 0 | 25,4 % (33/130) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Suivi de consignes (`instructions`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste avec réflexion (think_on) : suivi de consignes](charts/think_on-instructions.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 66,9 % | [58,5 % ; 74,4 %] | [58,5 % ; 74,4 %] | 0,041 | 130 | 66,9 % (130) | 100,0 % | 0 | 0 / 0 | 0,8 % (1/130) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : part de consignes suivies (`instructions_followed`), meneur `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 75,0 % | 130 | 75,0 % (130) | 100,0 % | 0 |

#### Appels d'outils (`tools`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste avec réflexion (think_on) : appels d'outils](charts/think_on-tools.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 64,6 % | [56,1 % ; 72,3 %] | [56,1 % ; 72,3 %] | 0,042 | 130 | 64,6 % (130) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/130) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Extraction structurée (`extraction`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste avec réflexion (think_on) : extraction structurée](charts/think_on-extraction.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 85,5 % | [77,7 % ; 90,8 %] | [77,7 % ; 90,8 %] | 0,034 | 110 | 85,5 % (110) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/110) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 68,5 % | 36 | 68,5 % (36) | 100,0 % | 74 |

#### Questions sur documents (RAG) (`rag`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 86, dont 86 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste avec réflexion (think_on) : questions sur documents (RAG)](charts/think_on-rag.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 59,3 % | [48,7 % ; 69,1 %] | [48,7 % ; 69,1 %] | 0,053 | 86 | 59,3 % (86) | 100,0 % | 0 | 0 / 0 | 1,2 % (1/86) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 71,8 % | 51 | 71,8 % (51) | 100,0 % | 35 |

#### Abstention (`abstention`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste avec réflexion (think_on) : abstention](charts/think_on-abstention.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 94,5 % | [88,6 % ; 97,5 %] | [88,6 % ; 97,5 %] | 0,022 | 110 | 94,5 % (110) | 100,0 % | 0 | 0 / 0 | 1,8 % (2/110) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Rédaction (`writing`)

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 80, dont 80 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/gemma4-e4b-it-qat:q4_0` ‡.

![Piste avec réflexion (think_on) : rédaction](charts/think_on-writing.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 95,4 % | [93,5 % ; 97,4 %] | [93,5 % ; 97,4 %] | 0,010 | 80 | 95,4 % (80) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/80) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

### Conclusion transversale (k̂_Bonferroni)

Sans objet : moins de deux modèles comparables.

### Validation externe (Spearman contre l'indice AA)

Indice AA en raisonnement, modèles mesurés appariés par tag : 0.

- ρ = —, p unilatérale = —, IC bootstrap à 95 % [— ; —]
- Conclusion : sans conclusion (moins de 8 modèles mesurés).

| Modèle | Score global | AA référence v4.3.2 | AA dernière version v5.0.2 |
|---|---|---|---|
| `llamacpp/gemma4-e4b-it-qat:q4_0` ‡ | 71,4 % | — | — |

Dernière version v5.0.2 (relevé du 2026-12-09), modèles mesurés appariés par tag : 0.

- Corrélation : trop peu de modèles notés (au moins 3 attendus).

## Références

Indice AA v4.3.2 (référence) du 2026-10-17 : `references/aa-2026-10-17.json` (sha256 `14860c29f48f80cb9321905db49e52f812af791891665390732bf9c28a18770b`).

Indice AA v5.0.2 (dernière version) du 2026-12-09 : `references/aa-2026-12-09.json` (sha256 `3b16c691f9d879f6acb31e8b423ccf210622661b3f33dffe187381d2233c0a61`).
