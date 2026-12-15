# Rapport de la campagne nouveaux-slm-ollama-20261209b

> **Rapport partiel** : lignes manquantes, discordantes ou en attente du juge écartées et comptées (voir « Complétude »).

Jeu `set-v3` (empreinte `8081ad7474a1`), manifeste de génération `ebbfd90e3591`, 1 tirage(s) par question. Seuil α = 0,05 ; bootstrap : 2 000 tirages, graine 20261011.

Unité statistique : (modèle, piste, unité) ; les questions d'une unité sont agrégées par minimum, puis les seeds par moyenne. Une unité sans score (erreur du banc, contexte du banc dépassé ; avec --partial, ligne absente, discordante ou en attente du juge) est écartée et comptée dans « Exclues ». Un contexte du modèle dépassé (le prompt seul ne tient pas dans son contexte maximal déclaré, moins une marge de 256 tokens) vaut un échec (score 0) ; un dépassement dû au plafond de réponse, au palier ou au plafond de la configuration est un contexte du banc dépassé. Un modèle est classé sur un périmètre si sa couverture (unités définies sur unités du périmètre) atteint 90,0 %. Le classement, le meneur, les groupes indiscernables, les comparaisons et la corrélation de Spearman portent sur les modèles classés et sur les unités définies pour chacun d'eux ; le score sur toutes les unités définies de chaque modèle est publié à côté, avec son effectif et sa couverture.

Source `oneruler-fr-cwe` exclue du score et de la couverture de tous les modèles (décision du 2026-10-29) : la tâche ne mesure plus le modèle : prompts sous-estimés d'environ 27 % par est_prompt_tokens, contexte dépassé pour presque tous les modèles (160 context_exceeded sur 248 lignes dès le palier 8 192, troncature silencieuse d'Ollama aux paliers 16 384 et 32 768). Ses lignes restent générées, notées et exportées.

## Complétude

| Contrôle | Valeur |
|---|---|
| Clés attendues | 2 400 |
| Lignes retenues | 1 228 |
| Génération manquante | 1 172 |
| Génération discordante | 0 |
| Correction manquante | 0 |
| Correction discordante | 0 |
| En attente du juge | 0 |
| Configuration | concordante |

## Modèles

| Modèle | Famille | Pistes | Empreinte | Usage bureautique |
|---|---|---|---|---|
| `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | nanbeige | think_on | `e652f7d209fd` | — |
| `gemma4:26b-a4b-it-qat` | gemma | think_off, think_on | `2dd70431afed` | — |

## Piste sans réflexion (think_off)

### Score global

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 736, dont 420 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `gemma4:26b-a4b-it-qat`.

![Piste sans réflexion (think_off) : score global](charts/think_off-global.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `gemma4:26b-a4b-it-qat` | 74,5 % | [70,4 % ; 78,7 %] | [70,4 % ; 78,7 %] | 0,021 | 420 | 74,5 % (420) | 100,0 % | 316 | 0 / 0 | 1,9 % (8/420) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Raisonnement (`reasoning`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 90, dont 36 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `gemma4:26b-a4b-it-qat`.

![Piste sans réflexion (think_off) : raisonnement](charts/think_off-reasoning.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `gemma4:26b-a4b-it-qat` | 50,0 % | [34,5 % ; 65,5 %] | [34,5 % ; 65,5 %] | 0,083 | 36 | 50,0 % (36) | 100,0 % | 54 | 0 / 0 | 19,4 % (7/36) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Suivi de consignes (`instructions`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `gemma4:26b-a4b-it-qat`.

![Piste sans réflexion (think_off) : suivi de consignes](charts/think_off-instructions.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `gemma4:26b-a4b-it-qat` | 71,5 % | [63,3 % ; 78,6 %] | [63,3 % ; 78,6 %] | 0,040 | 130 | 71,5 % (130) | 100,0 % | 0 | 0 / 0 | 0,8 % (1/130) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : part de consignes suivies (`instructions_followed`), meneur `gemma4:26b-a4b-it-qat`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `gemma4:26b-a4b-it-qat` | 76,5 % | 130 | 76,5 % (130) | 100,0 % | 0 |

#### Appels d'outils (`tools`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 0 communes aux modèles classés (classement, meneur et comparaisons). Meneur : —.

![Piste sans réflexion (think_off) : appels d'outils](charts/think_off-tools.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | — | 130 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Extraction structurée (`extraction`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 102 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `gemma4:26b-a4b-it-qat`.

![Piste sans réflexion (think_off) : extraction structurée](charts/think_off-extraction.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `gemma4:26b-a4b-it-qat` | 88,2 % | [80,6 % ; 93,1 %] | [80,6 % ; 93,1 %] | 0,032 | 102 | 88,2 % (102) | 100,0 % | 8 | 0 / 0 | 0,0 % (0/102) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `gemma4:26b-a4b-it-qat`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `gemma4:26b-a4b-it-qat` | 91,7 % | 32 | 91,7 % (32) | 100,0 % | 78 |

#### Questions sur documents (RAG) (`rag`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 86, dont 62 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `gemma4:26b-a4b-it-qat`.

![Piste sans réflexion (think_off) : questions sur documents (RAG)](charts/think_off-rag.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `gemma4:26b-a4b-it-qat` | 61,3 % | [48,8 % ; 72,4 %] | [48,8 % ; 72,4 %] | 0,062 | 62 | 61,3 % (62) | 100,0 % | 24 | 0 / 0 | 0,0 % (0/62) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `gemma4:26b-a4b-it-qat`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `gemma4:26b-a4b-it-qat` | 75,7 % | 50 | 75,7 % (50) | 100,0 % | 36 |

#### Abstention (`abstention`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 90 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `gemma4:26b-a4b-it-qat`.

![Piste sans réflexion (think_off) : abstention](charts/think_off-abstention.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `gemma4:26b-a4b-it-qat` | 82,2 % | [73,1 % ; 88,8 %] | [73,1 % ; 88,8 %] | 0,040 | 90 | 82,2 % (90) | 100,0 % | 20 | 0 / 0 | 0,0 % (0/90) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Rédaction (`writing`)

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 80, dont 0 communes aux modèles classés (classement, meneur et comparaisons). Meneur : —.

![Piste sans réflexion (think_off) : rédaction](charts/think_off-writing.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | — | 80 | 0 / 0 | — (0/0) |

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
| `gemma4:26b-a4b-it-qat` | 74,5 % | — | — |

Dernière version v5.0.2 (relevé du 2026-12-09), modèles mesurés appariés par tag : 0.

- Corrélation : trop peu de modèles notés (au moins 3 attendus).

## Piste avec réflexion (think_on)

### Score global

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 736, dont 728 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : score global](charts/think_on-global.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | 24,6 % | [21,4 % ; 27,7 %] | [21,4 % ; 27,7 %] | 0,016 | 728 | 24,6 % (728) | 100,0 % | 8 | 0 / 7 | 62,0 % (476/768) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 736 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Raisonnement (`reasoning`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 90, dont 89 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : raisonnement](charts/think_on-reasoning.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | 7,9 % | [3,9 % ; 15,4 %] | [3,9 % ; 15,4 %] | 0,029 | 89 | 7,9 % (89) | 100,0 % | 1 | 0 / 0 | 71,3 % (92/129) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 90 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Suivi de consignes (`instructions`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : suivi de consignes](charts/think_on-instructions.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | 1,5 % | [0,4 % ; 5,4 %] | [0,4 % ; 5,4 %] | 0,011 | 130 | 1,5 % (130) | 100,0 % | 0 | 0 / 0 | 94,6 % (123/130) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 130 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : part de consignes suivies (`instructions_followed`), meneur `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | 1,5 % | 130 | 1,5 % (130) | 100,0 % | 0 |
| `gemma4:26b-a4b-it-qat` | — | 0 | — (0) | 0,0 % (hors classement) | 130 |

#### Appels d'outils (`tools`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 123 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : appels d'outils](charts/think_on-tools.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | 61,0 % | [52,1 % ; 69,1 %] | [52,1 % ; 69,1 %] | 0,044 | 123 | 61,0 % (123) | 100,0 % | 7 | 0 / 7 | 22,8 % (28/123) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 130 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Extraction structurée (`extraction`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : extraction structurée](charts/think_on-extraction.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | 30,0 % | [22,2 % ; 39,1 %] | [22,2 % ; 39,1 %] | 0,044 | 110 | 30,0 % (110) | 100,0 % | 0 | 0 / 0 | 64,5 % (71/110) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 110 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | 2,1 % | 77 | 2,1 % (77) | 100,0 % | 33 |
| `gemma4:26b-a4b-it-qat` | — | 0 | — (0) | 0,0 % (hors classement) | 110 |

#### Questions sur documents (RAG) (`rag`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 86, dont 86 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : questions sur documents (RAG)](charts/think_on-rag.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | 22,1 % | [14,6 % ; 31,9 %] | [14,6 % ; 31,9 %] | 0,045 | 86 | 22,1 % (86) | 100,0 % | 0 | 0 / 0 | 52,3 % (45/86) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 86 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | 12,9 % | 68 | 12,9 % (68) | 100,0 % | 18 |
| `gemma4:26b-a4b-it-qat` | — | 0 | — (0) | 0,0 % (hors classement) | 86 |

#### Abstention (`abstention`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : abstention](charts/think_on-abstention.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | 34,5 % | [26,3 % ; 43,8 %] | [26,3 % ; 43,8 %] | 0,045 | 110 | 34,5 % (110) | 100,0 % | 0 | 0 / 0 | 38,2 % (42/110) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 110 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Rédaction (`writing`)

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 80, dont 80 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : rédaction](charts/think_on-writing.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | 5,9 % | [0,9 % ; 11,0 %] | [0,9 % ; 11,0 %] | 0,026 | 80 | 5,9 % (80) | 100,0 % | 0 | 0 / 0 | 93,8 % (75/80) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 80 | 0 / 0 | — (0/0) |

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
| `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | 24,6 % | — | — |
| `gemma4:26b-a4b-it-qat` | — | — | 4,0 |

Dernière version v5.0.2 (relevé du 2026-12-09), modèles mesurés appariés par tag : 0.

- Corrélation : trop peu de modèles notés (au moins 3 attendus).

## Références

Indice AA v4.3.2 (référence) du 2026-10-17 : `references/aa-2026-10-17.json` (sha256 `14860c29f48f80cb9321905db49e52f812af791891665390732bf9c28a18770b`).

Indice AA v5.0.2 (dernière version) du 2026-12-09 : `references/aa-2026-12-09.json` (sha256 `3b16c691f9d879f6acb31e8b423ccf210622661b3f33dffe187381d2233c0a61`).

Avertissement : le relevé AA le plus récent (2026-12-09) est antérieur à la fin de la campagne (2026-12-10) : refaire un relevé AA daté avant ce rapport.
