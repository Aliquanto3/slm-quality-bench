# Rapport de la campagne minicpm5-20261205

Jeu `set-v3` (empreinte `8081ad7474a1`), manifeste de génération `be6611585519`, 1 tirage(s) par question. Seuil α = 0,05 ; bootstrap : 2 000 tirages, graine 20261011.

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
| `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | minicpm | think_off, think_on | `fb621428938e` | — |

## Piste sans réflexion (think_off)

### Score global

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 736, dont 735 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste sans réflexion (think_off) : score global](charts/think_off-global.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 69,2 % | [65,9 % ; 72,5 %] | [65,9 % ; 72,5 %] | 0,017 | 735 | 69,2 % (735) | 100,0 % | 1 | 0 / 0 | 4,4 % (34/775) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Raisonnement (`reasoning`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 90, dont 90 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste sans réflexion (think_off) : raisonnement](charts/think_off-reasoning.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 43,3 % | [33,6 % ; 53,6 %] | [33,6 % ; 53,6 %] | 0,052 | 90 | 43,3 % (90) | 100,0 % | 0 | 0 / 0 | 25,4 % (33/130) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Suivi de consignes (`instructions`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste sans réflexion (think_off) : suivi de consignes](charts/think_off-instructions.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 58,5 % | [49,9 % ; 66,6 %] | [49,9 % ; 66,6 %] | 0,043 | 130 | 58,5 % (130) | 100,0 % | 0 | 0 / 0 | 0,8 % (1/130) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : part de consignes suivies (`instructions_followed`), meneur `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 68,7 % | 130 | 68,7 % (130) | 100,0 % | 0 |

#### Appels d'outils (`tools`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste sans réflexion (think_off) : appels d'outils](charts/think_off-tools.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 60,8 % | [52,2 % ; 68,7 %] | [52,2 % ; 68,7 %] | 0,043 | 130 | 60,8 % (130) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/130) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Extraction structurée (`extraction`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste sans réflexion (think_off) : extraction structurée](charts/think_off-extraction.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 76,4 % | [67,6 % ; 83,3 %] | [67,6 % ; 83,3 %] | 0,041 | 110 | 76,4 % (110) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/110) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 67,3 % | 35 | 67,3 % (35) | 100,0 % | 75 |

#### Questions sur documents (RAG) (`rag`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 86, dont 86 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste sans réflexion (think_off) : questions sur documents (RAG)](charts/think_off-rag.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 65,1 % | [54,6 % ; 74,3 %] | [54,6 % ; 74,3 %] | 0,051 | 86 | 65,1 % (86) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/86) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 73,3 % | 50 | 73,3 % (50) | 100,0 % | 36 |

#### Abstention (`abstention`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 109 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste sans réflexion (think_off) : abstention](charts/think_off-abstention.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 93,6 % | [87,3 % ; 96,9 %] | [87,3 % ; 96,9 %] | 0,023 | 109 | 93,6 % (109) | 100,0 % | 1 | 0 / 0 | 0,0 % (0/109) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Rédaction (`writing`)

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 80, dont 80 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste sans réflexion (think_off) : rédaction](charts/think_off-writing.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 90,7 % | [87,6 % ; 93,8 %] | [87,6 % ; 93,8 %] | 0,016 | 80 | 90,7 % (80) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/80) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

### Conclusion transversale (k̂_Bonferroni)

Sans objet : moins de deux modèles comparables.

### Validation externe (Spearman contre l'indice AA)

Indice AA sans raisonnement, modèles mesurés appariés par tag : 0.

- ρ = —, p unilatérale = —, IC bootstrap à 95 % [— ; —]
- Conclusion : sans conclusion (moins de 8 modèles mesurés).

## Piste avec réflexion (think_on)

### Score global

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 736, dont 735 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste avec réflexion (think_on) : score global](charts/think_on-global.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 72,5 % | [69,3 % ; 75,7 %] | [69,3 % ; 75,7 %] | 0,016 | 735 | 72,5 % (735) | 100,0 % | 1 | 0 / 1 | 14,6 % (113/775) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Raisonnement (`reasoning`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 90, dont 90 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste avec réflexion (think_on) : raisonnement](charts/think_on-reasoning.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 37,8 % | [28,5 % ; 48,1 %] | [28,5 % ; 48,1 %] | 0,051 | 90 | 37,8 % (90) | 100,0 % | 0 | 0 / 0 | 39,2 % (51/130) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Suivi de consignes (`instructions`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste avec réflexion (think_on) : suivi de consignes](charts/think_on-instructions.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 66,9 % | [58,5 % ; 74,4 %] | [58,5 % ; 74,4 %] | 0,041 | 130 | 66,9 % (130) | 100,0 % | 0 | 0 / 0 | 20,0 % (26/130) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : part de consignes suivies (`instructions_followed`), meneur `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 69,2 % | 130 | 69,2 % (130) | 100,0 % | 0 |

#### Appels d'outils (`tools`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 129 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste avec réflexion (think_on) : appels d'outils](charts/think_on-tools.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 82,2 % | [74,7 % ; 87,8 %] | [74,7 % ; 87,8 %] | 0,034 | 129 | 82,2 % (129) | 100,0 % | 1 | 0 / 1 | 1,6 % (2/129) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Extraction structurée (`extraction`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste avec réflexion (think_on) : extraction structurée](charts/think_on-extraction.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 84,5 % | [76,6 % ; 90,1 %] | [76,6 % ; 90,1 %] | 0,034 | 110 | 84,5 % (110) | 100,0 % | 0 | 0 / 0 | 9,1 % (10/110) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 59,9 % | 33 | 59,9 % (33) | 100,0 % | 77 |

#### Questions sur documents (RAG) (`rag`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 86, dont 86 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste avec réflexion (think_on) : questions sur documents (RAG)](charts/think_on-rag.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 68,6 % | [58,2 % ; 77,4 %] | [58,2 % ; 77,4 %] | 0,050 | 86 | 68,6 % (86) | 100,0 % | 0 | 0 / 0 | 2,3 % (2/86) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 75,6 % | 51 | 75,6 % (51) | 100,0 % | 35 |

#### Abstention (`abstention`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste avec réflexion (think_on) : abstention](charts/think_on-abstention.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 84,5 % | [76,6 % ; 90,1 %] | [76,6 % ; 90,1 %] | 0,034 | 110 | 84,5 % (110) | 100,0 % | 0 | 0 / 0 | 3,6 % (4/110) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Rédaction (`writing`)

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 80, dont 80 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M`.

![Piste avec réflexion (think_on) : rédaction](charts/think_on-writing.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` | 76,1 % | [67,1 % ; 85,2 %] | [67,1 % ; 85,2 %] | 0,046 | 80 | 76,1 % (80) | 100,0 % | 0 | 0 / 0 | 22,5 % (18/80) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

### Conclusion transversale (k̂_Bonferroni)

Sans objet : moins de deux modèles comparables.

### Validation externe (Spearman contre l'indice AA)

Indice AA en raisonnement, modèles mesurés appariés par tag : 0.

- ρ = —, p unilatérale = —, IC bootstrap à 95 % [— ; —]
- Conclusion : sans conclusion (moins de 8 modèles mesurés).

## Références

Indice AA du 2026-10-17 : `references/aa-2026-10-17.json` (sha256 `14860c29f48f80cb9321905db49e52f812af791891665390732bf9c28a18770b`).
