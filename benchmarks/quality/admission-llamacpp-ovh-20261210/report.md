# Rapport de la campagne admission-llamacpp-ovh-20261210

Jeu `set-v3` (empreinte `8081ad7474a1`), manifeste de génération `f9ed0302478c`, 1 tirage(s) par question. Seuil α = 0,05 ; bootstrap : 2 000 tirages, graine 20261011.

Unité statistique : (modèle, piste, unité) ; les questions d'une unité sont agrégées par minimum, puis les seeds par moyenne. Une unité sans score (erreur du banc, contexte du banc dépassé ; avec --partial, ligne absente, discordante ou en attente du juge) est écartée et comptée dans « Exclues ». Un contexte du modèle dépassé (le prompt seul ne tient pas dans son contexte maximal déclaré, moins une marge de 256 tokens) vaut un échec (score 0) ; un dépassement dû au plafond de réponse, au palier ou au plafond de la configuration est un contexte du banc dépassé. Un modèle est classé sur un périmètre si sa couverture (unités définies sur unités du périmètre) atteint 90,0 %. Le classement, le meneur, les groupes indiscernables, les comparaisons et la corrélation de Spearman portent sur les modèles classés et sur les unités définies pour chacun d'eux ; le score sur toutes les unités définies de chaque modèle est publié à côté, avec son effectif et sa couverture.

Source `oneruler-fr-cwe` exclue du score et de la couverture de tous les modèles (décision du 2026-10-29) : la tâche ne mesure plus le modèle : prompts sous-estimés d'environ 27 % par est_prompt_tokens, contexte dépassé pour presque tous les modèles (160 context_exceeded sur 248 lignes dès le palier 8 192, troncature silencieuse d'Ollama aux paliers 16 384 et 32 768). Ses lignes restent générées, notées et exportées.

## Complétude

| Contrôle | Valeur |
|---|---|
| Clés attendues | 800 |
| Lignes retenues | 800 |
| Génération manquante | 0 |
| Génération discordante | 0 |
| Correction manquante | 0 |
| Correction discordante | 0 |
| En attente du juge | 0 |
| Configuration | concordante |

## Modèles

| Modèle | Famille | Pistes | Empreinte | Usage bureautique |
|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡ | olala | think_off | `ed353d2632c4` | — |

> ‡ Résultat mesuré sous llama.cpp (`ovh-b10`) et non sous Ollama : à ne comparer aux scores Ollama qu'avec cet écart en tête ; écart de calibration mesuré sur `gemma4:e4b-it-qat` (même modèle, deux moteurs ; relevé du 2026-12-09, source `docs/deferred-work.md`) : +0,6 pts au score global, IC à 95 % [−0,5 pts ; +1,8 pts] (llama.cpp moins Ollama). Aucun score n'est corrigé par cet écart.

## Piste sans réflexion (think_off)

### Score global

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 736, dont 736 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡.

![Piste sans réflexion (think_off) : score global](charts/think_off-global.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡ | 41,6 % | [38,1 % ; 45,0 %] | [38,1 % ; 45,0 %] | 0,018 | 736 | 41,6 % (736) | 100,0 % | 0 | 0 / 0 | 14,3 % (111/776) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Raisonnement (`reasoning`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 90, dont 90 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡.

![Piste sans réflexion (think_off) : raisonnement](charts/think_off-reasoning.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡ | 14,4 % | [8,6 % ; 23,2 %] | [8,6 % ; 23,2 %] | 0,037 | 90 | 14,4 % (90) | 100,0 % | 0 | 0 / 0 | 30,0 % (39/130) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Suivi de consignes (`instructions`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡.

![Piste sans réflexion (think_off) : suivi de consignes](charts/think_off-instructions.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡ | 36,2 % | [28,4 % ; 44,7 %] | [28,4 % ; 44,7 %] | 0,042 | 130 | 36,2 % (130) | 100,0 % | 0 | 0 / 0 | 29,2 % (38/130) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : part de consignes suivies (`instructions_followed`), meneur `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡ | 49,2 % | 130 | 49,2 % (130) | 100,0 % | 0 |

#### Appels d'outils (`tools`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡.

![Piste sans réflexion (think_off) : appels d'outils](charts/think_off-tools.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡ | 24,6 % | [18,0 % ; 32,7 %] | [18,0 % ; 32,7 %] | 0,038 | 130 | 24,6 % (130) | 100,0 % | 0 | 0 / 0 | 12,3 % (16/130) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Extraction structurée (`extraction`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡.

![Piste sans réflexion (think_off) : extraction structurée](charts/think_off-extraction.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡ | 52,7 % | [43,5 % ; 61,8 %] | [43,5 % ; 61,8 %] | 0,048 | 110 | 52,7 % (110) | 100,0 % | 0 | 0 / 0 | 1,8 % (2/110) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡ | 25,1 % | 52 | 25,1 % (52) | 100,0 % | 58 |

#### Questions sur documents (RAG) (`rag`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 86, dont 86 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡.

![Piste sans réflexion (think_off) : questions sur documents (RAG)](charts/think_off-rag.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡ | 24,4 % | [16,6 % ; 34,5 %] | [16,6 % ; 34,5 %] | 0,046 | 86 | 24,4 % (86) | 100,0 % | 0 | 0 / 0 | 8,1 % (7/86) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡ | 42,8 % | 56 | 42,8 % (56) | 100,0 % | 30 |

#### Abstention (`abstention`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡.

![Piste sans réflexion (think_off) : abstention](charts/think_off-abstention.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡ | 66,4 % | [57,1 % ; 74,5 %] | [57,1 % ; 74,5 %] | 0,045 | 110 | 66,4 % (110) | 100,0 % | 0 | 0 / 0 | 5,5 % (6/110) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Rédaction (`writing`)

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 80, dont 80 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡.

![Piste sans réflexion (think_off) : rédaction](charts/think_off-writing.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡ | 77,5 % | [72,6 % ; 82,4 %] | [72,6 % ; 82,4 %] | 0,025 | 80 | 77,5 % (80) | 100,0 % | 0 | 0 / 0 | 3,8 % (3/80) |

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
| `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` ‡ | 41,6 % | — | — |

Dernière version v5.0.2 (relevé du 2026-12-09), modèles mesurés appariés par tag : 0.

- Corrélation : trop peu de modèles notés (au moins 3 attendus).

## Références

Indice AA v4.3.2 (référence) du 2026-10-17 : `references/aa-2026-10-17.json` (sha256 `14860c29f48f80cb9321905db49e52f812af791891665390732bf9c28a18770b`).

Indice AA v5.0.2 (dernière version) du 2026-12-09 : `references/aa-2026-12-09.json` (sha256 `3b16c691f9d879f6acb31e8b423ccf210622661b3f33dffe187381d2233c0a61`).

Avertissement : le relevé AA le plus récent (2026-12-09) est antérieur à la fin de la campagne (2026-12-10) : refaire un relevé AA daté avant ce rapport.
