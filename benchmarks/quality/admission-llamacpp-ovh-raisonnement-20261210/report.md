# Rapport de la campagne admission-llamacpp-ovh-raisonnement-20261210

> **Rapport partiel** : lignes manquantes, discordantes ou en attente du juge écartées et comptées (voir « Complétude »).

Jeu `set-v3` (empreinte `8081ad7474a1`), manifeste de génération `e6ed10680e10`, 1 tirage(s) par question. Seuil α = 0,05 ; bootstrap : 2 000 tirages, graine 20261011.

Unité statistique : (modèle, piste, unité) ; les questions d'une unité sont agrégées par minimum, puis les seeds par moyenne. Une unité sans score (erreur du banc, contexte du banc dépassé ; avec --partial, ligne absente, discordante ou en attente du juge) est écartée et comptée dans « Exclues ». Un contexte du modèle dépassé (le prompt seul ne tient pas dans son contexte maximal déclaré, moins une marge de 256 tokens) vaut un échec (score 0) ; un dépassement dû au plafond de réponse, au palier ou au plafond de la configuration est un contexte du banc dépassé. Un modèle est classé sur un périmètre si sa couverture (unités définies sur unités du périmètre) atteint 90,0 %. Le classement, le meneur, les groupes indiscernables, les comparaisons et la corrélation de Spearman portent sur les modèles classés et sur les unités définies pour chacun d'eux ; le score sur toutes les unités définies de chaque modèle est publié à côté, avec son effectif et sa couverture.

Source `oneruler-fr-cwe` exclue du score et de la couverture de tous les modèles (décision du 2026-10-29) : la tâche ne mesure plus le modèle : prompts sous-estimés d'environ 27 % par est_prompt_tokens, contexte dépassé pour presque tous les modèles (160 context_exceeded sur 248 lignes dès le palier 8 192, troncature silencieuse d'Ollama aux paliers 16 384 et 32 768). Ses lignes restent générées, notées et exportées.

## Complétude

| Contrôle | Valeur |
|---|---|
| Clés attendues | 2 400 |
| Lignes retenues | 1 795 |
| Génération manquante | 605 |
| Génération discordante | 0 |
| Correction manquante | 0 |
| Correction discordante | 0 |
| En attente du juge | 0 |
| Configuration | concordante |

## Modèles

| Modèle | Famille | Pistes | Empreinte | Usage bureautique |
|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ | olala | think_on | `ed353d2632c4` | — |
| `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | olala | think_on | `ed353d2632c4` | — |
| `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ | olala | think_on | `ed353d2632c4` | — |

> ‡ Résultat mesuré sous llama.cpp (`ovh-b10`) et non sous Ollama : à ne comparer aux scores Ollama qu'avec cet écart en tête ; écart de calibration mesuré sur `gemma4:e4b-it-qat` (même modèle, deux moteurs ; relevé du 2026-12-09, source `docs/deferred-work.md`) : +0,6 pts au score global, IC à 95 % [−0,5 pts ; +1,8 pts] (llama.cpp moins Ollama). Aucun score n'est corrigé par cet écart.

## Piste avec réflexion (think_on)

### Score global

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 736, dont 736 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡.

Avertissement : hors classement, couverture sous le seuil : `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ (26,5 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : score global](charts/think_on-global.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ | 56,7 % | [53,2 % ; 60,2 %] | [52,7 % ; 60,7 %] | 0,018 | 736 | 56,7 % (736) | 100,0 % | 0 | 0 / 0 | 21,0 % (163/776) |
| 2 | 1 | `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 52,4 % | [48,8 % ; 55,9 %] | [48,3 % ; 56,4 %] | 0,018 | 736 | 52,4 % (736) | 100,0 % | 0 | 0 / 0 | 29,3 % (227/776) |
| — | — | `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ | — | — | — | — | 0 | 46,7 % (195) | 26,5 % (hors classement) | 541 | 0 / 0 | 47,7 % (93/195) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | IC bootstrap | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 736 | +4,3 pts | 0,015 | [+1,5 pts ; +7,2 pts] | [+1,5 pts ; +7,2 pts] | 0,68 | 0,003 | 0,003 | oui |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ devant `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ (+4,3 pts, p BH 0,003)

#### Raisonnement (`reasoning`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 90, dont 90 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡.

Avertissement : hors classement, couverture sous le seuil : `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : raisonnement](charts/think_on-reasoning.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 25,6 % | [17,7 % ; 35,4 %] | [16,7 % ; 37,0 %] | 0,046 | 90 | 25,6 % (90) | 100,0 % | 0 | 0 / 0 | 41,5 % (54/130) |
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ | 23,3 % | [15,8 % ; 33,1 %] | [14,9 % ; 34,6 %] | 0,045 | 90 | 23,3 % (90) | 100,0 % | 0 | 0 / 0 | 44,6 % (58/130) |
| — | — | `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 90 | 0 / 0 | — (0/0) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ | 90 | +2,2 pts | 0,022 | [−2,1 pts ; +6,6 pts] | 3 | 1 | 0,88 | 0,625 | 0,625 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Suivi de consignes (`instructions`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡.

Avertissement : hors classement, couverture sous le seuil : `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : suivi de consignes](charts/think_on-instructions.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ | 60,0 % | [51,4 % ; 68,0 %] | [50,2 % ; 69,1 %] | 0,043 | 130 | 60,0 % (130) | 100,0 % | 0 | 0 / 0 | 21,5 % (28/130) |
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 53,1 % | [44,5 % ; 61,4 %] | [43,3 % ; 62,6 %] | 0,044 | 130 | 53,1 % (130) | 100,0 % | 0 | 0 / 0 | 35,4 % (46/130) |
| — | — | `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 130 | 0 / 0 | — (0/0) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 130 | +6,9 pts | 0,044 | [−1,7 pts ; +15,5 pts] | 21 | 12 | 0,49 | 0,163 | 0,163 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : part de consignes suivies (`instructions_followed`), meneur `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ | 66,9 % | 130 | 66,9 % (130) | 100,0 % | 0 |
| `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 55,8 % | 130 | 55,8 % (130) | 100,0 % | 0 |
| `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ | — | 0 | — (0) | 0,0 % (hors classement) | 130 |

Différence au meneur, IC bootstrap apparié à 95 % :

| Modèle | Unités | Différence | IC bootstrap |
|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 130 | +11,1 pts | [+2,5 pts ; +20,1 pts] |

#### Appels d'outils (`tools`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡.

Avertissement : hors classement, couverture sous le seuil : `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : appels d'outils](charts/think_on-tools.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ | 50,8 % | [42,3 % ; 59,2 %] | [41,1 % ; 60,4 %] | 0,044 | 130 | 50,8 % (130) | 100,0 % | 0 | 0 / 0 | 17,7 % (23/130) |
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 45,4 % | [37,1 % ; 54,0 %] | [36,0 % ; 55,2 %] | 0,044 | 130 | 45,4 % (130) | 100,0 % | 0 | 0 / 0 | 28,5 % (37/130) |
| — | — | `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 130 | 0 / 0 | — (0/0) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 130 | +5,4 pts | 0,033 | [−1,1 pts ; +11,9 pts] | 13 | 6 | 0,71 | 0,167 | 0,167 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Extraction structurée (`extraction`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡.

Avertissement : hors classement, couverture sous le seuil : `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ (50,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : extraction structurée](charts/think_on-extraction.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ | 58,2 % | [48,8 % ; 67,0 %] | [47,5 % ; 68,1 %] | 0,047 | 110 | 58,2 % (110) | 100,0 % | 0 | 0 / 0 | 20,9 % (23/110) |
| 2 | 1 | `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 48,2 % | [39,1 % ; 57,4 %] | [37,8 % ; 58,7 %] | 0,048 | 110 | 48,2 % (110) | 100,0 % | 0 | 0 / 0 | 40,9 % (45/110) |
| — | — | `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ | — | — | — | — | 0 | 21,8 % (55) | 50,0 % (hors classement) | 55 | 0 / 0 | 76,4 % (42/55) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 110 | +10,0 pts | 0,036 | [+2,9 pts ; +17,1 pts] | 14 | 3 | 0,71 | 0,013 | 0,013 | oui |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ devant `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ (+10,0 pts, p BH 0,013)

Métrique continue : F1 (`f1`), meneur `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ | — | 0 | 14,5 % (47) | 73,4 % (hors classement) | 63 |
| `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 9,2 % | 59 | 9,2 % (59) | 92,2 % | 51 |
| `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ | — | 0 | 1,5 % (43) | 67,2 % (hors classement) | 67 |

#### Questions sur documents (RAG) (`rag`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 86, dont 86 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡.

Avertissement : hors classement, couverture sous le seuil : `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ (58,1 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : questions sur documents (RAG)](charts/think_on-rag.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ | 43,0 % | [33,1 % ; 53,6 %] | [31,8 % ; 55,0 %] | 0,053 | 86 | 43,0 % (86) | 100,0 % | 0 | 0 / 0 | 10,5 % (9/86) |
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 40,7 % | [30,9 % ; 51,3 %] | [29,7 % ; 52,8 %] | 0,053 | 86 | 40,7 % (86) | 100,0 % | 0 | 0 / 0 | 16,3 % (14/86) |
| — | — | `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ | — | — | — | — | 0 | 14,0 % (50) | 58,1 % (hors classement) | 36 | 0 / 0 | 72,0 % (36/50) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 86 | +2,3 pts | 0,043 | [−6,2 pts ; +10,8 pts] | 8 | 6 | 0,67 | 0,791 | 0,791 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ | 52,5 % | 54 | 51,5 % (55) | 91,7 % | 31 |
| `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 51,1 % | 54 | 46,8 % (59) | 98,3 % | 27 |
| `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ | — | 0 | 22,1 % (50) | 83,3 % (hors classement) | 36 |

Différence au meneur, IC bootstrap apparié à 95 % :

| Modèle | Unités | Différence | IC bootstrap |
|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 54 | +1,4 pts | [−3,9 pts ; +7,3 pts] |

#### Abstention (`abstention`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡.

Avertissement : hors classement, couverture sous le seuil : `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ (81,8 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : abstention](charts/think_on-abstention.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 80,9 % | [72,6 % ; 87,2 %] | [71,2 % ; 87,9 %] | 0,037 | 110 | 80,9 % (110) | 100,0 % | 0 | 0 / 0 | 13,6 % (15/110) |
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ | 78,2 % | [69,6 % ; 84,9 %] | [68,2 % ; 85,7 %] | 0,039 | 110 | 78,2 % (110) | 100,0 % | 0 | 0 / 0 | 12,7 % (14/110) |
| — | — | `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ | — | — | — | — | 0 | 80,0 % (90) | 81,8 % (hors classement) | 20 | 0 / 0 | 16,7 % (15/90) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ | 110 | +2,7 pts | 0,037 | [−4,6 pts ; +10,1 pts] | 10 | 7 | 0,53 | 0,629 | 0,629 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Rédaction (`writing`)

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 80, dont 80 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡.

Avertissement : hors classement, couverture sous le seuil : `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : rédaction](charts/think_on-writing.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ | 81,6 % | [75,0 % ; 88,3 %] | [74,1 % ; 89,2 %] | 0,034 | 80 | 81,6 % (80) | 100,0 % | 0 | 0 / 0 | 10,0 % (8/80) |
| 2 | 1 | `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 71,7 % | [63,4 % ; 80,0 %] | [62,2 % ; 81,2 %] | 0,042 | 80 | 71,7 % (80) | 100,0 % | 0 | 0 / 0 | 20,0 % (16/80) |
| — | — | `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 80 | 0 / 0 | — (0/0) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | IC bootstrap | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 80 | +9,9 pts | 0,043 | [+1,6 pts ; +18,3 pts] | [+1,9 pts ; +18,2 pts] | 0,39 | 0,020 | 0,020 | oui |

Matrice exploratoire « qui bat qui » (BH) :

- `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ devant `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ (+9,9 pts, p BH 0,020)

### Conclusion transversale (k̂_Bonferroni)

Nombre d'usages, sur 7, où le meneur global `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ bat chaque modèle au seuil α/m = 0,0071 :

| Modèle | Usages gagnés |
|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 0 / 7 |

### Validation externe (Spearman contre l'indice AA)

Indice AA en raisonnement, modèles mesurés appariés par tag : 0.

- ρ = —, p unilatérale = —, IC bootstrap à 95 % [— ; —]
- Conclusion : sans conclusion (moins de 8 modèles mesurés).

| Modèle | Score global | AA référence v4.3.2 | AA dernière version v5.0.2 |
|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m` ‡ | 56,7 % | — | — |
| `llamacpp/olala-v1.0-mini-7a1b-medium:q5_k_m` ‡ | 52,4 % | — | — |
| `llamacpp/olala-v1.0-mini-7a1b-high:q5_k_m` ‡ | — | — | — |

Dernière version v5.0.2 (relevé du 2026-12-09), modèles mesurés appariés par tag : 0.

- Corrélation : trop peu de modèles notés (au moins 3 attendus).

## Références

Indice AA v4.3.2 (référence) du 2026-10-17 : `references/aa-2026-10-17.json` (sha256 `14860c29f48f80cb9321905db49e52f812af791891665390732bf9c28a18770b`).

Indice AA v5.0.2 (dernière version) du 2026-12-09 : `references/aa-2026-12-09.json` (sha256 `3b16c691f9d879f6acb31e8b423ccf210622661b3f33dffe187381d2233c0a61`).

Avertissement : le relevé AA le plus récent (2026-12-09) est antérieur à la fin de la campagne (2026-12-13) : refaire un relevé AA daté avant ce rapport.
