# Rapport de la campagne nouveaux-slm-ollama-20261209

> **Rapport partiel** : lignes manquantes, discordantes ou en attente du juge écartées et comptées (voir « Complétude »).

Jeu `set-v3` (empreinte `8081ad7474a1`), manifeste de génération `800911a2bd78`, 1 tirage(s) par question. Seuil α = 0,05 ; bootstrap : 2 000 tirages, graine 20261011.

Unité statistique : (modèle, piste, unité) ; les questions d'une unité sont agrégées par minimum, puis les seeds par moyenne. Une unité sans score (erreur du banc, contexte du banc dépassé ; avec --partial, ligne absente, discordante ou en attente du juge) est écartée et comptée dans « Exclues ». Un contexte du modèle dépassé (le prompt seul ne tient pas dans son contexte maximal déclaré, moins une marge de 256 tokens) vaut un échec (score 0) ; un dépassement dû au plafond de réponse, au palier ou au plafond de la configuration est un contexte du banc dépassé. Un modèle est classé sur un périmètre si sa couverture (unités définies sur unités du périmètre) atteint 90,0 %. Le classement, le meneur, les groupes indiscernables, les comparaisons et la corrélation de Spearman portent sur les modèles classés et sur les unités définies pour chacun d'eux ; le score sur toutes les unités définies de chaque modèle est publié à côté, avec son effectif et sa couverture.

Source `oneruler-fr-cwe` exclue du score et de la couverture de tous les modèles (décision du 2026-10-29) : la tâche ne mesure plus le modèle : prompts sous-estimés d'environ 27 % par est_prompt_tokens, contexte dépassé pour presque tous les modèles (160 context_exceeded sur 248 lignes dès le palier 8 192, troncature silencieuse d'Ollama aux paliers 16 384 et 32 768). Ses lignes restent générées, notées et exportées.

## Complétude

| Contrôle | Valeur |
|---|---|
| Clés attendues | 4 000 |
| Lignes retenues | 1 041 |
| Génération manquante | 2 959 |
| Génération discordante | 0 |
| Correction manquante | 0 |
| Correction discordante | 0 |
| En attente du juge | 0 |
| Configuration | concordante |

## Modèles

| Modèle | Famille | Pistes | Empreinte | Usage bureautique |
|---|---|---|---|---|
| `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | g9v3 | think_off, think_on | `0c3386c94d9f` | — |
| `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | nanbeige | think_on | `e652f7d209fd` | — |
| `gemma4:26b-a4b-it-qat` | gemma | think_off, think_on | `2dd70431afed` | — |

## Piste sans réflexion (think_off)

### Score global

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 736, dont 736 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste sans réflexion (think_off) : score global](charts/think_off-global.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 47,8 % | [44,3 % ; 51,3 %] | [44,3 % ; 51,3 %] | 0,018 | 736 | 47,8 % (736) | 100,0 % | 0 | 0 / 0 | 7,6 % (59/776) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 736 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Raisonnement (`reasoning`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 90, dont 90 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste sans réflexion (think_off) : raisonnement](charts/think_off-reasoning.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 14,4 % | [8,6 % ; 23,2 %] | [8,6 % ; 23,2 %] | 0,037 | 90 | 14,4 % (90) | 100,0 % | 0 | 0 / 0 | 19,2 % (25/130) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 90 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Suivi de consignes (`instructions`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste sans réflexion (think_off) : suivi de consignes](charts/think_off-instructions.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 33,8 % | [26,3 % ; 42,3 %] | [26,3 % ; 42,3 %] | 0,042 | 130 | 33,8 % (130) | 100,0 % | 0 | 0 / 0 | 19,2 % (25/130) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 130 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : part de consignes suivies (`instructions_followed`), meneur `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 46,2 % | 130 | 46,2 % (130) | 100,0 % | 0 |
| `gemma4:26b-a4b-it-qat` | — | 0 | — (0) | 0,0 % (hors classement) | 130 |

#### Appels d'outils (`tools`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 130 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste sans réflexion (think_off) : appels d'outils](charts/think_off-tools.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 40,8 % | [32,7 % ; 49,4 %] | [32,7 % ; 49,4 %] | 0,043 | 130 | 40,8 % (130) | 100,0 % | 0 | 0 / 0 | 0,8 % (1/130) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 130 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Extraction structurée (`extraction`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste sans réflexion (think_off) : extraction structurée](charts/think_off-extraction.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 40,9 % | [32,2 % ; 50,3 %] | [32,2 % ; 50,3 %] | 0,047 | 110 | 40,9 % (110) | 100,0 % | 0 | 0 / 0 | 3,6 % (4/110) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 110 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 19,0 % | 66 | 19,0 % (66) | 100,0 % | 44 |
| `gemma4:26b-a4b-it-qat` | — | 0 | — (0) | 0,0 % (hors classement) | 110 |

#### Questions sur documents (RAG) (`rag`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 86, dont 86 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste sans réflexion (think_off) : questions sur documents (RAG)](charts/think_off-rag.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 45,3 % | [35,3 % ; 55,8 %] | [35,3 % ; 55,8 %] | 0,054 | 86 | 45,3 % (86) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/86) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 86 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 57,0 % | 50 | 57,0 % (50) | 100,0 % | 36 |
| `gemma4:26b-a4b-it-qat` | — | 0 | — (0) | 0,0 % (hors classement) | 86 |

#### Abstention (`abstention`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 110 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste sans réflexion (think_off) : abstention](charts/think_off-abstention.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 89,1 % | [81,9 % ; 93,6 %] | [81,9 % ; 93,6 %] | 0,030 | 110 | 89,1 % (110) | 100,0 % | 0 | 0 / 0 | 0,0 % (0/110) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 110 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Rédaction (`writing`)

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 80, dont 80 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste sans réflexion (think_off) : rédaction](charts/think_off-writing.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 75,0 % | [69,3 % ; 80,7 %] | [69,3 % ; 80,7 %] | 0,029 | 80 | 75,0 % (80) | 100,0 % | 0 | 0 / 0 | 5,0 % (4/80) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 80 | 0 / 0 | — (0/0) |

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
| `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 47,8 % | — | — |
| `gemma4:26b-a4b-it-qat` | — | — | — |

Dernière version v5.0.2 (relevé du 2026-12-09), modèles mesurés appariés par tag : 0.

- Corrélation : trop peu de modèles notés (au moins 3 attendus).

## Piste avec réflexion (think_on)

### Score global

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 736, dont 241 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` (0,0 %), `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : score global](charts/think_on-global.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 38,2 % | [32,0 % ; 44,3 %] | [32,0 % ; 44,3 %] | 0,031 | 241 | 38,2 % (241) | 100,0 % | 495 | 0 / 0 | 54,8 % (132/241) |
| — | — | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 736 | 0 / 0 | — (0/0) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 736 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Raisonnement (`reasoning`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 90, dont 0 communes aux modèles classés (classement, meneur et comparaisons). Meneur : —.

![Piste avec réflexion (think_on) : raisonnement](charts/think_on-reasoning.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| — | — | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | — | — | — | — | 0 | — (0) | — | 90 | 0 / 0 | — (0/0) |
| — | — | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | — | — | — | — | 0 | — (0) | — | 90 | 0 / 0 | — (0/0) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | — | 90 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Suivi de consignes (`instructions`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 0 communes aux modèles classés (classement, meneur et comparaisons). Meneur : —.

![Piste avec réflexion (think_on) : suivi de consignes](charts/think_on-instructions.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| — | — | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | — | — | — | — | 0 | — (0) | — | 130 | 0 / 0 | — (0/0) |
| — | — | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | — | — | — | — | 0 | — (0) | — | 130 | 0 / 0 | — (0/0) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | — | 130 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : part de consignes suivies (`instructions_followed`), meneur —.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | — | 0 | — (0) | — | 130 |
| `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | — | 0 | — (0) | — | 130 |
| `gemma4:26b-a4b-it-qat` | — | 0 | — (0) | — | 130 |

#### Appels d'outils (`tools`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 130, dont 0 communes aux modèles classés (classement, meneur et comparaisons). Meneur : —.

![Piste avec réflexion (think_on) : appels d'outils](charts/think_on-tools.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| — | — | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | — | — | — | — | 0 | — (0) | — | 130 | 0 / 0 | — (0/0) |
| — | — | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | — | — | — | — | 0 | — (0) | — | 130 | 0 / 0 | — (0/0) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | — | 130 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Extraction structurée (`extraction`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 101 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` (0,0 %), `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : extraction structurée](charts/think_on-extraction.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 14,9 % | [9,2 % ; 23,1 %] | [9,2 % ; 23,1 %] | 0,035 | 101 | 14,9 % (101) | 100,0 % | 9 | 0 / 0 | 78,2 % (79/101) |
| — | — | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 110 | 0 / 0 | — (0/0) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 110 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 0,0 % | 86 | 0,0 % (86) | 100,0 % | 24 |
| `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | — | 0 | — (0) | 0,0 % (hors classement) | 110 |
| `gemma4:26b-a4b-it-qat` | — | 0 | — (0) | 0,0 % (hors classement) | 110 |

#### Questions sur documents (RAG) (`rag`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 86, dont 50 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` (0,0 %), `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : questions sur documents (RAG)](charts/think_on-rag.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 2,0 % | [0,4 % ; 10,5 %] | [0,4 % ; 10,5 %] | 0,020 | 50 | 2,0 % (50) | 100,0 % | 36 | 0 / 0 | 90,0 % (45/50) |
| — | — | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 86 | 0 / 0 | — (0/0) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 86 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

Métrique continue : F1 (`f1`), meneur `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

| Modèle | Moyenne (unités communes) | Unités communes | Moyenne (toutes) | Couverture | Exclues |
|---|---|---|---|---|---|
| `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 6,2 % | 50 | 6,2 % (50) | 100,0 % | 36 |
| `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | — | 0 | — (0) | 0,0 % (hors classement) | 86 |
| `gemma4:26b-a4b-it-qat` | — | 0 | — (0) | 0,0 % (hors classement) | 86 |

#### Abstention (`abstention`)

Méthode : McNemar exact apparié, intervalle de Wilson. Unités : 110, dont 90 communes aux modèles classés (classement, meneur et comparaisons). Meneur : `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M`.

Avertissement : hors classement, couverture sous le seuil : `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` (0,0 %), `gemma4:26b-a4b-it-qat` (0,0 %). Leur score sur leurs seules unités définies est publié sans rang, groupe ni comparaison.

![Piste avec réflexion (think_on) : abstention](charts/think_on-abstention.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 84,4 % | [75,6 % ; 90,5 %] | [75,6 % ; 90,5 %] | 0,038 | 90 | 84,4 % (90) | 100,0 % | 20 | 0 / 0 | 8,9 % (8/90) |
| — | — | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 110 | 0 / 0 | — (0/0) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | 0,0 % (hors classement) | 110 | 0 / 0 | — (0/0) |

Matrice exploratoire « qui bat qui » (BH) :

Aucune paire distinguée après correction de Benjamini-Hochberg.

#### Rédaction (`writing`)

Méthode : test z sur la différence appariée (erreur-type groupée), intervalle moyenne ± z·ET, IC bootstrap apparié de la différence. Unités : 80, dont 0 communes aux modèles classés (classement, meneur et comparaisons). Meneur : —.

![Piste avec réflexion (think_on) : rédaction](charts/think_on-writing.svg)

| Groupe | Rang | Modèle | Score (unités communes) | IC 95 % | IC simultané | ET groupée | Unités communes | Score (toutes unités définies) | Couverture | Exclues | Contexte dépassé : modèle / banc | Troncature |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| — | — | `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | — | — | — | — | 0 | — (0) | — | 80 | 0 / 0 | — (0/0) |
| — | — | `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | — | — | — | — | 0 | — (0) | — | 80 | 0 / 0 | — (0/0) |
| — | — | `gemma4:26b-a4b-it-qat` | — | — | — | — | 0 | — (0) | — | 80 | 0 / 0 | — (0/0) |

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
| `hf.co/bartowski/ai9stars_G9v3-3B-GGUF:Q4_K_M` | 38,2 % | — | — |
| `hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M` | — | — | — |
| `gemma4:26b-a4b-it-qat` | — | — | 4,0 |

Dernière version v5.0.2 (relevé du 2026-12-09), modèles mesurés appariés par tag : 0.

- Corrélation : trop peu de modèles notés (au moins 3 attendus).

## Références

Indice AA v4.3.2 (référence) du 2026-10-17 : `references/aa-2026-10-17.json` (sha256 `14860c29f48f80cb9321905db49e52f812af791891665390732bf9c28a18770b`).

Indice AA v5.0.2 (dernière version) du 2026-12-09 : `references/aa-2026-12-09.json` (sha256 `3b16c691f9d879f6acb31e8b423ccf210622661b3f33dffe187381d2233c0a61`).
