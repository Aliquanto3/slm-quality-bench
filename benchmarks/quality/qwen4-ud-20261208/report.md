# Rapport de la campagne qwen4-ud-20261208

Jeu `set-v3` (empreinte `8081ad7474a1`), manifeste de génération `db525993e23d`, 1 tirage(s) par question. Seuil α = 0,05 ; bootstrap : 2 000 tirages, graine 20261011.

Unité statistique : (modèle, piste, unité) ; les questions d'une unité sont agrégées par minimum, puis les seeds par moyenne. Une unité sans score (erreur du banc, contexte du banc dépassé ; avec --partial, ligne absente, discordante ou en attente du juge) est écartée et comptée dans « Exclues ». Un contexte du modèle dépassé (le prompt seul ne tient pas dans son contexte maximal déclaré, moins une marge de 256 tokens) vaut un échec (score 0) ; un dépassement dû au plafond de réponse, au palier ou au plafond de la configuration est un contexte du banc dépassé. Un modèle est classé sur un périmètre si sa couverture (unités définies sur unités du périmètre) atteint 90,0 %. Le classement, le meneur, les groupes indiscernables, les comparaisons et la corrélation de Spearman portent sur les modèles classés et sur les unités définies pour chacun d'eux ; le score sur toutes les unités définies de chaque modèle est publié à côté, avec son effectif et sa couverture.

Source `oneruler-fr-cwe` exclue du score et de la couverture de tous les modèles (décision du 2026-10-29) : la tâche ne mesure plus le modèle : prompts sous-estimés d'environ 27 % par est_prompt_tokens, contexte dépassé pour presque tous les modèles (160 context_exceeded sur 248 lignes dès le palier 8 192, troncature silencieuse d'Ollama aux paliers 16 384 et 32 768). Ses lignes restent générées, notées et exportées.

## Complétude

| Contrôle | Valeur |
|---|---|
| Clés attendues | 3 200 |
| Lignes retenues | 3 200 |
| Génération manquante | 0 |
| Génération discordante | 0 |
| Correction manquante | 0 |
| Correction discordante | 0 |
| En attente du juge | 0 |
| Configuration | concordante |

## Modèles

| Modèle | Famille | Pistes | Empreinte | Usage bureautique |
|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq2_xxs` | qwen | think_off, think_on | `140f9f83fdd1` | **hors usage** : RAM de la machine presque pleine : pointe médiane de 30,0 Gio sur 31,1, jusqu'à 30,8 Gio (23,4 Go de poids, table Engram comprise, surtout en RAM) (décision du 2026-12-09) |
| `qwen4-ud:35b-a3b-iq1_s` | qwen | think_off, think_on | `3ab96f1b3ec1` | **hors usage** : RAM de la machine presque pleine : pointe médiane de 28,6 Gio sur 31,1, jusqu'à 30,7 Gio (21,3 Go de poids, table Engram comprise, surtout en RAM) (décision du 2026-12-09) |

Modèles hors usage (règle du 2026-10-29 : au moins 1 Gio de VRAM libre aux paliers 8 192 et 16 384, au plus 20 h projetées) : `qwen4-ud:35b-a3b-iq1_s`, `qwen4-ud:35b-a3b-iq2_xxs`. Leurs scores sont publiés et classés comme les autres ; ils sont à exclure des recommandations.

## Piste sans réflexion (think_off)

### Score global

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 736, dont 732 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq2_xxs`.

![Piste sans réflexion (think_off) : score global](charts/think_off-global.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 72,0 % | [68,8 % ; 75,2 %] | [68,3 % ; 75,7 %] | 0,016 | 732 | 72,0 % (732) | 99,9 % | 4 | 0 / 3 | 2,1 % (16/772) |
| 1 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 71,4 % | [68,2 % ; 74,7 %] | [67,8 % ; 75,1 %] | 0,016 | 732 | 71,3 % (733) | 100,0 % | 3 | 0 / 3 | 3,6 % (28/773) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | IC bootstrap | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 732 | +0,6 pts | 0,012 | [−1,9 pts ; +3,0 pts] | [−1,9 pts ; +2,9 pts] | 0,71 | 0,652 | 0,652 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Raisonnement (`reasoning`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 90, dont 90 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq1_s`.

![Piste sans réflexion (think_off) : raisonnement](charts/think_off-reasoning.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 40,0 % | [30,5 % ; 50,3 %] | [29,3 % ; 51,8 %] | 0,052 | 90 | 40,0 % (90) | 100,0 % | 0 | 0 / 0 | 14,6 % (19/130) |
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 38,9 % | [29,5 % ; 49,2 %] | [28,3 % ; 50,7 %] | 0,051 | 90 | 38,9 % (90) | 100,0 % | 0 | 0 / 0 | 9,2 % (12/130) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq2_xxs` | 90 | +1,1 pts | 0,033 | [−5,4 pts ; +7,6 pts] | 5 | 4 | 0,79 | 1,000 | 1,000 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Suivi de consignes (`instructions`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 129 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq2_xxs`.

![Piste sans réflexion (think_off) : suivi de consignes](charts/think_off-instructions.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 55,0 % | [46,4 % ; 63,4 %] | [45,2 % ; 64,5 %] | 0,044 | 129 | 55,0 % (129) | 99,2 % | 1 | 0 / 0 | 2,3 % (3/129) |
| 1 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 53,5 % | [44,9 % ; 61,9 %] | [43,7 % ; 63,0 %] | 0,044 | 129 | 53,1 % (130) | 100,0 % | 0 | 0 / 0 | 6,9 % (9/130) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 129 | +1,6 pts | 0,038 | [−5,9 pts ; +9,0 pts] | 13 | 11 | 0,63 | 0,839 | 0,839 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : part de consignes suivies (`instructions_followed`), meneur `qwen4-ud:35b-a3b-iq2_xxs`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq2_xxs` | 65,4 % | 129 | 65,4 % (129) | 99,2 % | 1 |
| `qwen4-ud:35b-a3b-iq1_s` | 62,5 % | 129 | 62,4 % (130) | 100,0 % | 0 |

Différence au meneur, IC bootstrap apparié à 95 % :

| Modèle | Unités | Différence | IC bootstrap |
|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 129 | +2,9 pts | [−2,3 pts ; +8,1 pts] |

#### Appels d'outils (`tools`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 127 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq1_s`.

![Piste sans réflexion (think_off) : appels d'outils](charts/think_off-tools.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 74,0 % | [65,8 % ; 80,9 %] | [64,5 % ; 81,7 %] | 0,039 | 127 | 74,0 % (127) | 100,0 % | 3 | 0 / 3 | 0,0 % (0/127) |
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 70,1 % | [61,6 % ; 77,4 %] | [60,3 % ; 78,3 %] | 0,041 | 127 | 70,1 % (127) | 100,0 % | 3 | 0 / 3 | 0,8 % (1/127) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq2_xxs` | 127 | +3,9 pts | 0,041 | [−4,1 pts ; +11,9 pts] | 16 | 11 | 0,48 | 0,442 | 0,442 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Extraction structurée (`extraction`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq2_xxs`.

![Piste sans réflexion (think_off) : extraction structurée](charts/think_off-extraction.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 90,0 % | [83,0 % ; 94,3 %] | [81,7 % ; 94,8 %] | 0,029 | 110 | 90,0 % (110) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/110) |
| 1 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 87,3 % | [79,8 % ; 92,3 %] | [78,5 % ; 92,8 %] | 0,032 | 110 | 87,3 % (110) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/110) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 110 | +2,7 pts | 0,024 | [−2,0 pts ; +7,4 pts] | 5 | 2 | 0,69 | 0,453 | 0,453 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `qwen4-ud:35b-a3b-iq2_xxs`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq2_xxs` | 92,3 % | 32 | 89,5 % (33) | 94,3 % | 77 |
| `qwen4-ud:35b-a3b-iq1_s` | 88,9 % | 32 | 83,7 % (34) | 97,1 % | 76 |

Différence au meneur, IC bootstrap apparié à 95 % :

| Modèle | Unités | Différence | IC bootstrap |
|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 32 | +3,4 pts | [−0,2 pts ; +10,0 pts] |

#### Questions sur documents (RAG) (`rag`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 86, dont 86 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq2_xxs`.

![Piste sans réflexion (think_off) : questions sur documents (RAG)](charts/think_off-rag.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 66,3 % | [55,8 % ; 75,4 %] | [54,2 % ; 76,5 %] | 0,051 | 86 | 66,3 % (86) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/86) |
| 1 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 66,3 % | [55,8 % ; 75,4 %] | [54,2 % ; 76,5 %] | 0,051 | 86 | 66,3 % (86) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/86) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 86 | 0,0 pts | 0,037 | [−7,2 pts ; +7,2 pts] | 5 | 5 | 0,74 | 1,000 | 1,000 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `qwen4-ud:35b-a3b-iq2_xxs`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq2_xxs` | 74,5 % | 50 | 74,5 % (50) | 100,0 % | 36 |
| `qwen4-ud:35b-a3b-iq1_s` | 73,6 % | 50 | 73,6 % (50) | 100,0 % | 36 |

Différence au meneur, IC bootstrap apparié à 95 % :

| Modèle | Unités | Différence | IC bootstrap |
|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 50 | +0,9 pts | [−5,1 pts ; +7,3 pts] |

#### Abstention (`abstention`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq2_xxs`.

![Piste sans réflexion (think_off) : abstention](charts/think_off-abstention.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 91,8 % | [85,2 % ; 95,6 %] | [84,0 % ; 96,0 %] | 0,026 | 110 | 91,8 % (110) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/110) |
| 1 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 88,2 % | [80,8 % ; 93,0 %] | [79,6 % ; 93,5 %] | 0,031 | 110 | 88,2 % (110) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/110) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 110 | +3,6 pts | 0,018 | [+0,1 pts ; +7,1 pts] | 4 | 0 | 0,82 | 0,125 | 0,125 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Rédaction (`writing`)

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 80, dont 80 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq2_xxs`.

![Piste sans réflexion (think_off) : rédaction](charts/think_off-writing.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 93,8 % | [91,4 % ; 96,2 %] | [91,1 % ; 96,5 %] | 0,012 | 80 | 93,8 % (80) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/80) |
| 1 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 92,4 % | [89,5 % ; 95,3 %] | [89,1 % ; 95,7 %] | 0,015 | 80 | 92,4 % (80) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/80) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | IC bootstrap | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 80 | +1,4 pts | 0,016 | [−1,7 pts ; +4,5 pts] | [−1,7 pts ; +4,6 pts] | 0,31 | 0,386 | 0,386 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

### Conclusion transversale (k̂_Bonferroni)

Nombre d'usages, sur 7, où le meneur global `qwen4-ud:35b-a3b-iq2_xxs` bat chaque modèle au seuil α/m = 0,0071 :

| Modèle | Usages gagnés |
|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 0 / 7 |

### Validation externe (Spearman contre l'indice AA)

Indice AA sans raisonnement, modèles mesurés appariés par tag : 0.

- ρ = —, p unilatérale = —, IC bootstrap à 95 % [— ; —]
- Conclusion : sans conclusion (moins de 8 modèles mesurés).

## Piste avec réflexion (think_on)

### Score global

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 736, dont 729 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq2_xxs`.

![Piste avec réflexion (think_on) : score global](charts/think_on-global.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 75,5 % | [72,4 % ; 78,6 %] | [72,0 % ; 79,0 %] | 0,016 | 729 | 75,6 % (731) | 100,0 % | 5 | 0 / 5 | 10,0 % (77/771) |
| 2 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 72,3 % | [69,1 % ; 75,5 %] | [68,6 % ; 76,0 %] | 0,016 | 729 | 72,3 % (729) | 99,7 % | 7 | 0 / 6 | 11,4 % (88/769) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | IC bootstrap | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 729 | +3,3 pts | 0,012 | [+0,9 pts ; +5,6 pts] | [+0,9 pts ; +5,7 pts] | 0,72 | 0,007 | 0,007 | oui |

Matrice exploratoire « qui bat qui » (BH) :

- `qwen4-ud:35b-a3b-iq2_xxs` devant `qwen4-ud:35b-a3b-iq1_s` (+3,3 pts, p BH 0,007)

#### Raisonnement (`reasoning`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 90, dont 90 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq2_xxs`.

![Piste avec réflexion (think_on) : raisonnement](charts/think_on-reasoning.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 44,4 % | [34,6 % ; 54,7 %] | [33,3 % ; 56,2 %] | 0,052 | 90 | 44,4 % (90) | 100,0 % | 0 | 0 / 0 | 29,2 % (38/130) |
| 1 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 40,0 % | [30,5 % ; 50,3 %] | [29,3 % ; 51,8 %] | 0,052 | 90 | 40,0 % (90) | 100,0 % | 0 | 0 / 0 | 30,0 % (39/130) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 90 | +4,4 pts | 0,027 | [−0,8 pts ; +9,7 pts] | 5 | 1 | 0,87 | 0,219 | 0,219 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Suivi de consignes (`instructions`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 129 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq2_xxs`.

![Piste avec réflexion (think_on) : suivi de consignes](charts/think_on-instructions.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 57,4 % | [48,7 % ; 65,6 %] | [47,5 % ; 66,7 %] | 0,044 | 129 | 57,7 % (130) | 100,0 % | 0 | 0 / 0 | 28,5 % (37/130) |
| 1 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 49,6 % | [41,1 % ; 58,1 %] | [39,9 % ; 59,3 %] | 0,044 | 129 | 49,6 % (129) | 99,2 % | 1 | 0 / 0 | 33,3 % (43/129) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 129 | +7,8 pts | 0,043 | [−0,7 pts ; +16,2 pts] | 21 | 11 | 0,51 | 0,110 | 0,110 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : part de consignes suivies (`instructions_followed`), meneur `qwen4-ud:35b-a3b-iq2_xxs`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq2_xxs` | 60,5 % | 129 | 60,8 % (130) | 100,0 % | 0 |
| `qwen4-ud:35b-a3b-iq1_s` | 54,5 % | 129 | 54,5 % (129) | 99,2 % | 1 |

Différence au meneur, IC bootstrap apparié à 95 % :

| Modèle | Unités | Différence | IC bootstrap |
|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 129 | +6,0 pts | [−1,6 pts ; +13,8 pts] |

#### Appels d'outils (`tools`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 124 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq2_xxs`.

![Piste avec réflexion (think_on) : appels d'outils](charts/think_on-tools.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 80,6 % | [72,8 % ; 86,6 %] | [71,6 % ; 87,3 %] | 0,035 | 124 | 80,8 % (125) | 100,0 % | 5 | 0 / 5 | 0,0 % (0/125) |
| 1 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 78,2 % | [70,2 % ; 84,6 %] | [68,9 % ; 85,3 %] | 0,037 | 124 | 78,2 % (124) | 99,2 % | 6 | 0 / 6 | 0,0 % (0/124) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 124 | +2,4 pts | 0,027 | [−2,8 pts ; +7,6 pts] | 7 | 4 | 0,73 | 0,549 | 0,549 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Extraction structurée (`extraction`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq2_xxs`.

![Piste avec réflexion (think_on) : extraction structurée](charts/think_on-extraction.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 93,6 % | [87,4 % ; 96,9 %] | [86,3 % ; 97,2 %] | 0,023 | 110 | 93,6 % (110) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/110) |
| 1 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 87,3 % | [79,8 % ; 92,3 %] | [78,5 % ; 92,8 %] | 0,032 | 110 | 87,3 % (110) | 100,0 % | 0 | 0 / 0 | 2,7 % (3/110) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 110 | +6,4 pts | 0,030 | [+0,6 pts ; +12,2 pts] | 9 | 2 | 0,46 | 0,065 | 0,065 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `qwen4-ud:35b-a3b-iq1_s`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq2_xxs` | — | 0 | 92,9 % (32) | 82,1 % (hors classement) | 78 |
| `qwen4-ud:35b-a3b-iq1_s` | 78,0 % | 38 | 78,0 % (38) | 97,4 % | 72 |

#### Questions sur documents (RAG) (`rag`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 86, dont 86 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq1_s`.

![Piste avec réflexion (think_on) : questions sur documents (RAG)](charts/think_on-rag.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 73,3 % | [63,1 % ; 81,5 %] | [61,5 % ; 82,4 %] | 0,048 | 86 | 73,3 % (86) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/86) |
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 70,9 % | [60,6 % ; 79,5 %] | [59,0 % ; 80,5 %] | 0,049 | 86 | 70,9 % (86) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/86) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq2_xxs` | 86 | +2,3 pts | 0,043 | [−6,2 pts ; +10,8 pts] | 8 | 6 | 0,60 | 0,791 | 0,791 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `qwen4-ud:35b-a3b-iq1_s`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq2_xxs` | 80,6 % | 50 | 80,6 % (50) | 100,0 % | 36 |
| `qwen4-ud:35b-a3b-iq1_s` | 82,9 % | 50 | 82,9 % (50) | 100,0 % | 36 |

Différence au meneur, IC bootstrap apparié à 95 % :

| Modèle | Unités | Différence | IC bootstrap |
|---|---|---|---|
| `qwen4-ud:35b-a3b-iq2_xxs` | 50 | +2,2 pts | [−4,2 pts ; +8,6 pts] |

#### Abstention (`abstention`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq2_xxs`.

![Piste avec réflexion (think_on) : abstention](charts/think_on-abstention.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 90,0 % | [83,0 % ; 94,3 %] | [81,7 % ; 94,8 %] | 0,029 | 110 | 90,0 % (110) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/110) |
| 1 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 89,1 % | [81,9 % ; 93,6 %] | [80,6 % ; 94,1 %] | 0,030 | 110 | 89,1 % (110) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/110) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | b | c | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 110 | +0,9 pts | 0,009 | [−0,9 pts ; +2,7 pts] | 1 | 0 | 0,95 | 1,000 | 1,000 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Rédaction (`writing`)

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 80, dont 80 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `qwen4-ud:35b-a3b-iq2_xxs`.

![Piste avec réflexion (think_on) : rédaction](charts/think_on-writing.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `qwen4-ud:35b-a3b-iq2_xxs` (hors usage) | 92,0 % | [88,1 % ; 95,8 %] | [87,5 % ; 96,4 %] | 0,020 | 80 | 92,0 % (80) | 100,0 % | 0 | 0 / 0 | 2,5 % (2/80) |
| 1 | 1 | `qwen4-ud:35b-a3b-iq1_s` (hors usage) | 91,1 % | [86,5 % ; 95,6 %] | [85,9 % ; 96,3 %] | 0,023 | 80 | 91,1 % (80) | 100,0 % | 0 | 0 / 0 | 3,8 % (3/80) |

Comparaisons au meneur (Holm sur les m − 1 comparaisons au meneur, m modèles du périmètre) :

| Modèle | Unités | Différence | ET appariée | IC 95 % | IC bootstrap | Corrélation | p | p (Holm) | Distingué |
|---|---|---|---|---|---|---|---|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 80 | +0,9 pts | 0,025 | [−4,1 pts ; +5,8 pts] | [−4,1 pts ; +5,9 pts] | 0,33 | 0,728 | 0,728 | non |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

### Conclusion transversale (k̂_Bonferroni)

Nombre d'usages, sur 7, où le meneur global `qwen4-ud:35b-a3b-iq2_xxs` bat chaque modèle au seuil α/m = 0,0071 :

| Modèle | Usages gagnés |
|---|---|
| `qwen4-ud:35b-a3b-iq1_s` | 0 / 7 |

### Validation externe (Spearman contre l'indice AA)

Indice AA en raisonnement, modèles mesurés appariés par tag : 0.

- ρ = —, p unilatérale = —, IC bootstrap à 95 % [— ; —]
- Conclusion : sans conclusion (moins de 8 modèles mesurés).

## Références

Indice AA du 2026-10-17 : `references/aa-2026-10-17.json` (sha256 `14860c29f48f80cb9321905db49e52f812af791891665390732bf9c28a18770b`).
