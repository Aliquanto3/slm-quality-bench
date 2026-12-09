# Lancer la campagne complète

Campagne `full-20261018` : 23 modèles sur `set-v3` (800 questions, `think_on` sur toutes), K = 1, plafonds de 4 096 tokens (RAG 2 048), budget 216 h (projection : 108,0 h, voir ci-dessous). Elle suit le pilote (`docs/LANCER-LE-PILOTE.md`, dont les prérequis valent ici : Ollama 0.40.5, modèles installés, GPU libre, venv). Les deux modèles candidats (LFM 2.5 24B-A2B, Nemotron 3.5 Lightning) sont écartés (décision d'Anaël du 2026-10-18, voir « Avant la campagne : admission des deux candidats » et `docs/spec/modeles.md`) ; LFM 2.5 24B-A2B sera réexaminé après la campagne.

## Environnement

Dans un terminal PowerShell à part, pas dans le shell de Claude Code :

```powershell
cd <dépôt slm-quality-bench>
# Données : data\quality_bench\ du dépôt par défaut (sets\set-v3\, nltk_data\, et copies figées
# de Frugal AI Workbench sous frugal-ai-workbench\). Pour un autre dossier seulement :
# $env:QUALITY_BENCH_DATA = "<dossier-de-données>"
$env:QUALITY_BENCH_MACHINE = "tour-rtx3050"   # libellé public, avant admission et campagne
```

`QUALITY_BENCH_MACHINE` est obligatoire pour `admission-20261018` et `full-20261018` : sans lui, le manifeste porte le nom d'hôte, que `export-release` refuse de publier (AD-6). Le libellé entre dans `blocking` : le poser avant le premier `generate`, puis ne plus le changer.

Libellé oublié sur une campagne déjà lancée : `.venv\Scripts\python -m slm_quality_bench relabel-machine --campaign <c> --label tour-rtx3050 [--dry-run]` (sans génération ni jugement en cours) réécrit manifestes et empreintes de la campagne, avec sauvegardes `*.avant-relabel` (ancien libellé en clair : à laisser sous `data/`, ignoré par git) ; ensuite `report`, `export-release` (les rapports `pilot` et `calibrate` ne sont pas réécrits). Opération manuelle, à lancer seule (ni `grade` ni `report` en même temps, ils ne prennent pas de verrou). Reprise de `generate` ou `judge` après coup : seulement si le code du harnais (`common/`, `ollama/`, `generation/`, `envs/`) n'a pas changé depuis le lancement, avec `$env:QUALITY_BENCH_MACHINE` défini au nouveau libellé ; la version qui ajoute la commande modifie `common/`, une campagne lancée avant ne se reprend donc plus.

Le jeu `set-v3` doit être construit dans `$env:QUALITY_BENCH_DATA` avec sa clé `caps` (reconstruit le 2026-10-18 à la revue ; paliers `num_ctx` dimensionnés pour les plafonds de 4 096). Sinon, sur un arbre propre, avec les sources de `set-v2` déjà présentes (`fetch`, fichiers privés sous `private\`, voir `slm_quality_bench/questions/SOURCES.md`) :

```powershell
.venv\Scripts\python -m slm_quality_bench build-set --set set-v3
```

`build-set` refuse un jeu existant : supprimer d'abord `sets\set-v3\` sous les données et `benchmarks\quality\sets\set-v3\` dans le dépôt, puis vérifier que `git status` ne montre aucun changement sous ce dernier (mêmes entrées et même graine : index identique ; seul `manifest.json` change s'il est construit à un autre commit, à ne pas commiter).

Les 23 modèles (et les candidats, dont `granite4:350m` et `qwen3.5:0.8b`, réintégrés comme références le 2026-10-18) doivent être installés (`ollama pull`) **avant** : aucun téléchargement pendant la campagne. Dans les commandes ci-dessous, `python` est `.venv\Scripts\python`.

## Avant la campagne : admission des candidats (arrêtée)

`admission-20261018` (70 questions `think_off` et 70 `think_on` de `set-v3` par modèle, prévue pour les deux candidats `lfm2.5:24b-a2b-q4_K_M` et `nemotron-3.5-lightning:30b-a3b-q4_K_M`, 280 lignes, ~3 h) devait mesurer le débit, la mémoire de la machine (`memory.jsonl` : RAM et VRAM de référence et de pointe, section « Mémoire de la machine » du rapport `pilot`) et le contexte validé, et donner un aperçu de qualité. **Ne pas la relancer** : elle a été lancée puis arrêtée (voir ci-dessous) et ses lignes sont gardées telles quelles.

`admission-20261018` est **arrêtée après `lfm2.5:24b-a2b-q4_K_M`** par décision d'Anaël du 2026-10-18 (~6 h au lieu des 3 h prévues), après 88 lignes (70 `think_off` et 18 `think_on`) ; la qualité des candidats est jugée sur Artificial Analysis. **Les deux candidats sont écartés de `full-20261018`** (décision du 2026-10-18, détail dans `docs/spec/modeles.md`). La campagne réduite `admission-20261018-nemotron` est gardée par curiosité seulement et **ne bloque pas** `full-20261018` : 15 questions par piste (`think_off`, `think_on`), dont 2 au palier 16 384 et 3 au palier 32 768, pour mesurer le débit, la pointe de RAM et de VRAM et le contexte validé de Nemotron (30 lignes, ~1 h 30). Télécharger d'abord le modèle (`ollama pull`, ~25 Go). Terminal à part, jamais depuis un agent :

```powershell
$env:QUALITY_BENCH_MACHINE = "tour-rtx3050"
.venv\Scripts\python -m slm_quality_bench precheck --campaign admission-20261018-nemotron
.venv\Scripts\python -m slm_quality_bench generate --campaign admission-20261018-nemotron
```

## Contrôler puis générer

```powershell
.venv\Scripts\python -m slm_quality_bench precheck --campaign full-20261018
.venv\Scripts\python -m slm_quality_bench generate --campaign full-20261018
```

`precheck` est en lecture seule et liste tous les refus d'un coup (modèles installés, valeurs `think` et pistes possibles selon `/api/show`, contexte déclaré, GPU, version d'Ollama). Corriger le YAML ou la machine avant `generate`.

Sous llama.cpp (AD-19, story 3.4), `precheck` lance brièvement chaque modèle (`machine.lock` détenu) et affiche capacités, `context_length`, couches sur le GPU (lues dans `llamacpp-<n>.log` : exige `-lv 4` dans `generation.llamacpp.extra_args`, sinon « non lisibles »), débit mesuré par un appel court de 64 tokens et durée projetée au plafond `num_predict`. Cette durée est une estimation indicative (contexte de préflight, sans préremplissage) qui peut sous-estimer la durée réelle : « STOP » au-delà de 20 h n'y est qu'un avertissement. La règle des 20 h s'applique, comme sous Ollama, par `STOP` au vu de `status` sur les premières lignes réelles. Le rejeu est comparé sur le moteur et `backend_version`. `status` affiche `backend`, `backend_version` et le serveur actif (`--json` : clés `backend`, `backend_version`, `server`). Les journaux `llamacpp-<n>.log` sont numérotés à la suite de ceux qui existent déjà.

## Suivre l'avancement

Dans un second terminal (le générateur n'est pas touché) :

```powershell
.venv\Scripts\python -m slm_quality_bench status --campaign full-20261018 --watch 60 --notify
```

Tableau par modèle (lignes, %, temps réel et prévu), fin estimée par usage de question (le coût d'une ligne dépend du modèle et de l'usage ; fourchette « entre … et … » dès 3 paires modèle-piste mesurées terminées, restant estimé par modèle) et écart avec la fin initiale, alertes (`stalled` après 30 min sans ligne, générateur arrêté, « le moteur ne répond plus », ancien libellé « Ollama ne répond plus » reconnu). `--notify` envoie des toasts Windows sur les seuls changements (modèle ou campagne terminé, blocage, dérive de la fin estimée par paliers de 10 %, générateur arrêté, nouvel avertissement « le moteur ne répond plus »), sans jamais de contenu de question ni de réponse. `--json` écrit l'objet `qb.status/1` (champs documentés dans `slm_quality_bench/monitor/status.py`) pour un outil externe. `status` est en lecture seule : aucun fichier écrit, `generation.lock` jamais pris. Avec `--watch`, `Ctrl+C` sort proprement.

## Arrêt après `granite4.2:8b` et règle de mémoire (décision d'Anaël du 2026-10-27)

Anaël arrête la génération de `full-20261018` (`Ctrl+C`) dès que `granite4.2:8b` est fini : la campagne reste partielle (le rapport gère `--partial`). NE PAS modifier `full-20261018.yaml` : la liste des modèles entre dans `generation_hash`, la changer casserait la reprise et l'empreinte. Les modèles non générés : `gemma4-ud:12b-iq3_xxs` et `bonsai:27b-q1_0` passent dans `admission-20261026` (entrées identiques) ; `ministral-3:8b` (dense, 5,6 Gio avec la vision, déborde dès 4 096) et `ministral3-ud:14b-iq2_m` (dense 40 couches, même cache que granite 8B, à la limite à 8 192, net à 16 384, 14B actifs) sont abandonnés.

Règle de mémoire retenue : un modèle dont les paramètres actifs + cache débordent du GPU (tour-rtx3050 : RTX 3050, 8 Go, ~6 Gio utilisables ; sur portable-rtx3060, à remesurer, voir `docs/mesures/vram-6go-20261030`) dès le palier 8 192 (80 % des lignes de `set-v3`) n'est pas testé ; un débordement seulement à 32 768 (4 à 8 % des lignes) est accepté (déjà le cas mesuré de `phi4-mini`, `ministral-3:3b` et d'un `qwen3.5`) ; les experts inactifs d'un MoE sur le CPU sont acceptés (`qwen3.6:35b-a3b`). Cas mesuré qui fonde la règle, `granite4.2:8b` dans cette campagne : 40/41 couches sur le GPU à 8 192, 33/41 à 16 384, 24/41 à 32 768 ; 22 tok/s contre 35 pour `qwen3.5:9b` ; 31,4 h réelles au lieu d'environ 10 projetées ; puissance GPU moyenne 54 W contre 88 à 109 W ailleurs. K2 Horizon 7B en a été retiré pour la même raison. La projection de durée de `status` ne voit pas ce débordement (voir `docs/deferred-work.md`).

Règle durcie (décision d'Anaël du 2026-10-29, complète celle du 2026-10-27) : « ce n'est pas parce qu'un modèle tient techniquement en VRAM que j'accepte 30 heures de tests pour un seul modèle » ; les denses qui prennent toute la VRAM sont KO, il faut garder une marge pour des tests réalistes (usage bureautique). Deux critères. (1) Marge mémoire : au moins 1 Gio libre sur les ~6 Gio utilisables de la RTX 3050 (poids + cache KV + tampons ≤ ~5 Gio) aux paliers 8 192 ET 16 384 (~94 % des lignes de `set-v3`) ; un débordement au seul palier 32 768 reste toléré ; les experts inactifs d'un MoE sur le CPU aussi. (2) Durée : au plus 20 h projetées par modèle (deux pistes) ; un modèle dont les premières lignes projettent au-delà est arrêté par `STOP`. Modèles déjà testés hors règle : `granite4.2:8b` (31,4 h, débordement dès 8 192) et `qwen3.5:9b` (18,9 h mais 32/34 couches sur le GPU à 16 384) gardent leurs scores, marqués « hors usage » (trop lent ou sans marge pour un usage bureautique) et exclus du « que choisir » du rapport final.

Arrêt d'`admission-20261026` (décision d'Anaël du 2026-10-29) : arrêtée par `STOP` le 2026-10-29 à 06:35 pendant `bonsai:27b-q1_0` (157 lignes ; 65/65 couches sur le GPU, 3,4 Gio, mais 28,8 tok/s et 25 à 38 h projetées : lenteur de calcul d'un dense 27B, plafond de 20 h dépassé). Bonsai 27B est exclu du rapport (lignes partielles). K2 3.7B (7,45 h), Bolt-E4B (4,1 h) et Gemma 4 12B (environ 19 h, 49/49 couches sur le GPU à tous les paliers) sont complets. Les juges cloud d'admission tournent sur une copie des trois modèles complets, hors dépôt ; les jugements sont rapatriés ensuite. Le YAML d'`admission-20261026` n'est pas modifié (campagne générée : `generation_hash`).

Arrêt de `nouveaux-slm-ollama-20261209` (décision d'Anaël du 2026-12-09) : arrêtée par `STOP` le 2026-12-09 à 14:35 pendant G9v3 `think_on`, après 1 041 lignes (ok 837, truncated 193, context_exceeded 11) : `think_off` 800 lignes (728 ok, 61 truncated, 11 context_exceeded), `think_on` 241 lignes sur 800 (109 ok, 132 truncated : boucles de réflexion ; ~6 h restantes pour un score très bas presque certain). G9v3 y reste (`think_off` complète, `think_on` partielle, rapport en `--partial`) et son YAML n'est pas modifié. Les deux modèles non commencés (Nanbeige4.1-3B en `think_on` seule, Gemma 4 26B A4B QAT) passent dans `nouveaux-slm-ollama-20261209b`, mêmes réglages, entrées identiques ; elle se lance quand `machine.lock` est libre (après `calib-llamacpp-20261209`).

## Pause et reprise

Un fichier `STOP` dans `campaigns\full-20261018\` ou `Ctrl+C` laisse la question en cours se terminer, puis sort proprement. **Relancer la même commande `generate`** reprend sans doublon ni trou. Meilleur moment pour pauser : juste après « modèle déchargé » au journal (rien à recharger ni à perdre).

## Interdits pendant la campagne

La reprise est refusée (`blocking` du manifeste de campagne, `common/manifest.py`) si l'un de ces éléments change :

- le code du harnais : `slm_quality_bench/common/`, `ollama/`, `generation/` et `envs/` (`HARNESS_DIRS`). Un changement ailleurs (correcteurs, rapport, juge) ne bloque pas la reprise, mais pas de `git pull`, de fusion ni de changement de branche pendant la campagne par prudence ;
- la section `generation` résolue du YAML de campagne (plafonds, modèles, pistes, paliers) ; les commentaires et la section `grading` ne bloquent pas ;
- le jeu `set-v3` (son empreinte) ;
- le digest d'un modèle (retéléchargement ou reconstruction) et la version d'Ollama ;
- le libellé de la machine (`$env:QUALITY_BENCH_MACHINE`, sinon le nom d'hôte).

## Après la génération

```powershell
.venv\Scripts\python -m slm_quality_bench grade --campaign full-20261018
$env:ANTHROPIC_API_KEY = "..."   # clé dans l'environnement seulement
.venv\Scripts\python -m slm_quality_bench judge --campaign full-20261018 --judge haiku --max-cost-usd <plafond>
.venv\Scripts\python -m slm_quality_bench grade --campaign full-20261018
.venv\Scripts\python -m slm_quality_bench report --campaign full-20261018
```

**Relevé AA daté avant le rapport (story 1.2, décision d'Anaël du 2026-12-09).** Avant `report` de chaque nouvelle campagne et avant chaque release, refaire par le navigateur un relevé de l'indice Artificial Analysis dans `benchmarks/quality/references/aa-AAAA-MM-JJ.json` (`qb.aa_reference/2` : champ `version`, par exemple `"5.0.2"`), validé par Anaël ; on n'édite jamais un relevé existant. Le rapport lit tous les relevés : la colonne de référence (seule utilisée pour la corrélation de Spearman) vient du relevé le plus récent de la version fixée par `reference_version` dans `slm_quality_bench/aa.yaml` (aujourd'hui `4.3.2`) ; la colonne « dernière version » vient du relevé le plus récent s'il est d'une autre version, avec sa propre corrélation si au moins 3 modèles y sont appariés (sinon « trop peu de modèles notés »). Les deux versions ne se mélangent jamais : un modèle absent du relevé récent a une case vide. `report` avertit si le relevé le plus récent est antérieur à la fin de la campagne, et si un tag du relevé est absent de `models.yaml` ; corriger le relevé (nouveau fichier daté) avant de publier. Changer `reference_version` n'est possible que sur décision d'Anaël, quand la dernière version couvre la majorité des modèles du banc. `--aa-date` désigne un relevé de la version de référence (refusé s'il est d'une autre version). Le résumé `summary.json` passe en `qb.report/2` (les résumés `/1` déjà publiés restent valides).

Le juge (rédaction) ne juge qu'une campagne dont la génération est finie (refus tant que son `generation.lock` est tenu) ; un juge local ne tourne jamais pendant une génération (`machine.lock`), un juge cloud peut juger une campagne finie pendant la génération d'une autre ; refaire `grade` après lui, puis `report` (écrit `benchmarks/quality/full-20261018/`, à ne pas éditer à la main).

## Après la campagne : LFM2.5-24B-A2B, K2 Horizon, LFM3 (Ternary Bonsai 2 hors périmètre, Flint arrêté, Swift 1.5 hors périmètre)

**File finale (décision d'Anaël du 2026-10-29) : `lfm3-20261029` était la seule campagne restante ; `wsp-20261104` (lot 0 de slm-weight-editing, 2026-11-04) puis `wsp-s1-20261105` (séance s1, 2026-11-05) s'y ajoutent, voir leurs sections plus bas.** Les sections plus bas sur `bonsai2-20261023`, `flint-20261029` et `replay-20261029` sont historiques :
- `bonsai2-20261023` : HORS PÉRIMÈTRE. Ollama 0.40.13 ne lit aucun des trois Ternary Bonsai 2 : `/api/show` répond 500 « read GGUF metadata ... : unsupported tensor "token_embd.weight" size overflows » (2B, 4B) et « "output.weight" size overflows » (9B) (precheck du 2026-10-29). Cause : tenseurs dans les formats ternaires propres à PrismML (PQ2_0, type ggml 142 ; PTQ1_0, type 143), et non le Q2_0 standard lu depuis 0.40.6 ; ticket ollama/ollama#18521 (fermé le 2026-10-12) : support suspendu à de nouveaux noyaux llama.cpp puis à une montée de version d'Ollama. La note du 2026-10-23 (« Ollama lit le Q2_0 des Bonsai 2 à partir de 0.40.6 ») était fausse : tirée des notes de version, jamais vérifiée par un chargement. YAML gardé, commentaire en tête ; à réexaminer quand Ollama lira PQ2_0 et PTQ1_0.
- `replay-20261029` : ANNULÉ et supprimé (jamais lancé) ; il n'avait d'objet que comme base de comparaison de Bonsai 2.
- `flint-20261029` : ARRÊTÉ par `STOP` le 2026-10-29 à 07:26 après 25 lignes, exclu du rapport (réfléchit même avec `think: false` : médiane de 753 jetons de réflexion, 2,6 fois le temps de K2 sur les mêmes questions ; ~19 h projetées pour la seule piste think_off, plus de 35 h au total, plafond de 20 h).
- Le `qwen3.5:9b` de `full-20261018` n'a plus de Bonsai 2 9B à qui se comparer.


À la fin de `full-20261018`, relancer la recherche d'une notation indépendante (Artificial Analysis) de `lfm2.5:24b-a2b-q4_K_M` (aucun score au 2026-10-18, sorti le 2026-10-13), puis arbitrer avec Anaël son ajout au banc (voir `docs/deferred-work.md`).

### Décision d'Anaël du 2026-10-26 : `bonsai2-20261023` scindée en deux

Constat : Ollama ne lit le format Q2_0 (les trois Ternary Bonsai 2) qu'à partir de la 0.40.6 (notes de version : « v0.40.6 (16 oct.) : adds q2_0 tensor and file types »), alors que les campagnes sont épinglées sur 0.40.5 comme `full-20261018`. K2 Horizon (architecture `k2-horizon`) est lu depuis la 0.40.4 (issue ollama/ollama#18698 fermée le 2026-10-14 : 3.7B Q4_K_M confirmé ; llama.cpp PR #29535, build b11454) ; le 7B, de même architecture dense, n'a pas de test public : à confirmer par `precheck`. Ce qui suit REMPLACE la composition à quatre modèles de la campagne `bonsai2-20261023` (décisions des 2026-10-23 et 2026-10-24, gardées plus bas pour l'historique). Ordre convenu :

1. fin de `full-20261018` ;
2. juges `opus`, `haiku` puis `opus-replay` sur `full-20261018` : un juge cloud (`opus`, `haiku`, `opus-replay`) peut tourner pendant la génération d'une AUTRE campagne (il ne prend pas `machine.lock`), un juge local non ; aucun juge ne démarre tant que la génération de la campagne jugée tient son `generation.lock` ;
3. `admission-20261026` en Ollama 0.40.5 (arrêtée par `STOP` le 2026-10-29) ;
4. mise à jour d'Ollama vers la dernière version, 0.40.13, par Anaël (décision du 2026-10-29 ; Q2_0 lu depuis 0.40.6, Flint depuis 0.40.9, LFM3 sous Windows depuis 0.40.13) (pas avant la fin d'`admission-20261026`) ;
5. ~~`flint-20261029`~~ arrêtée le 2026-10-29 (exclue du rapport) ;
6. ~~`bonsai2-20261023`~~ hors périmètre le 2026-10-29 (Ollama ne lit pas le format) ;
7. ~~`replay-20261029`~~ annulée le 2026-10-29 ;
8. `lfm3-20261029` en 0.40.13 ; son juge cloud passe après sa génération ;
9. `wsp-20261104` en 0.40.14 (ajoutée le 2026-11-04, lot 0 de slm-weight-editing ; Ollama mis à jour automatiquement en 0.40.14 avant son premier `generate`, campagne alignée le même jour).
10. `wsp-s1-20261105` en 0.40.14 (ajoutée le 2026-11-05, séance s1 exploratoire de slm-weight-editing ; un seul modèle, comparé à l'original et au MIT de `wsp-20261104`).

Dernière campagne scindée en deux (décision d'Anaël du 2026-10-29) : Anaël veut juger les Bonsai 2 par le juge cloud pendant que les Qwen rejoués tournent, et un juge refuse une campagne dont la génération est en cours (PR #31), d'où deux campagnes. `bonsai2-20261023` ne garde que les trois Bonsai 2 (2B, 4B, 9B ; 31 à 50 h au total ; le 9B est surveillé et arrêté par `STOP` si ses premières lignes projettent au-delà de 20 h). `replay-20261029` rejoue `qwen3.5:2b` puis `qwen3.5:4b` (entrées identiques à `full-20261018`, mêmes réglages que `bonsai2-20261023`, Ollama 0.40.13, 19,7 h : 8,3 + 11,4 h, durées réelles de `full-20261018`) pour vérifier les bases des Bonsai 2 2B et 4B et la stabilité des Qwen par rapport à `full-20261018`. `qwen3.5:9b` n'est PAS rejoué (règle du 2026-10-29 : 18,9 h et pas de marge à 16 384) : le Bonsai 2 9B se compare au `qwen3.5:9b` de `full-20261018` (Ollama 0.40.5), comparaison indicative marquée † (Ollama 0.40.13 contre 0.40.5). Dans le tableau ci-dessous, la base du 9B porte donc †, et les bases 2B et 4B, rejouées en 0.40.13 dans `replay-20261029`, n'en portent pas.

### K2 Horizon 3.7B, Bolt-E4B, Gemma 12B et Bonsai 27B : campagne `admission-20261026`

Nouvelle campagne (`slm_quality_bench/campaigns/admission-20261026.yaml`), Ollama 0.40.5 et exactement les réglages de `full-20261018` (set-v3, `request`, plafonds, `num_ctx_tiers`, juge `opus`, `gpu_check`) : comparable ligne à ligne. Quatre modèles, par débit présumé décroissant (deux pistes de 800 lignes chacun, sauf K2 3.7B et Bolt-E4B en `think_off` seule depuis le precheck du 2026-10-27, soit 4 800 lignes). Décisions d'Anaël du 2026-10-27 : K2 Horizon 7B retiré, Gemma 12B et Bonsai 27B repris de `full-20261018` (voir « Arrêt de `full-20261018` après `granite4.2:8b` » plus bas) :

- `hf.co/IFM/K2-Horizon-3.7B-GGUF:Q4_K_M` (fichier K2-Horizon-4B-Q4_K_M.gguf, 3,16 Go ; dense 3,7B ; Apache 2.0 ; contexte 524 288 ; raisonnement ; indice Artificial Analysis v4.3.2 : 16, variante reasoning ; sorti le 2026-09-03 par l'Institute of Foundation Models (MBZUAI)) ; langue déclarée sur la fiche : anglais seulement ; très verbeux (180 M tokens sur l'indice AA contre une médiane de 74 M) : l'éditeur recommande >= 32 768 tokens de sortie, nos plafonds de 4 096 le sous-évalueront probablement, à noter dans l'analyse ;
- `hf.co/unsloth/NVIDIA-Nemotron-3.5-Bolt-E4B-GGUF:UD-Q4_K_XL` (4,76 Go, repris de l'ancienne composition de `bonsai2-20261023` : décision du 2026-10-24, famille `nemotron`, référence `gemma4:e4b-it-qat`, chiffres du fournisseur seulement) ;
- `gemma4-ud:12b-iq3_xxs` (entrée identique à celle de `full-20261018`, déjà installé) : estimation de mémoire (pas une mesure) 4,3 Gio (texte seul : aucun tenseur de vision dans le fichier GGUF), cache surtout en fenêtre glissante (40 couches sur 48, fenêtre 1 024), tout sur le GPU à 4 096 au pilote, à la limite seulement à 32 768 ;
- `bonsai:27b-q1_0` (entrée identique à celle de `full-20261018`, déjà installé) : estimation de mémoire (pas une mesure) 3,5 Gio, hybride qwen35 (16 couches d'attention), à la limite seulement à 32 768.

K2 Horizon 7B (`hf.co/IFM/K2-Horizon-7B-GGUF:Q4_K_M`, 5,59 Go) est RETIRÉ (décision du 2026-10-27, motif dans la règle de mémoire ci-dessous) ; son entrée reste dans `models.yaml`.

K2 : `family: k2horizon` (famille à part, non qwen), **piste `think_off` seule** (precheck du 2026-10-27 : `/api/show` ne déclare pas la capacité « thinking » pour le GGUF Hugging Face (piste think_on refusée) ; seul le tag de l'éditeur `ifm/k2-horizon:3.7b` la déclarerait, mais il est en Q8_0 (5,39 Go) et déborderait du GPU dès 8 192 (règle de mémoire) ; restriction par une PR avant le premier `generate`, accord d'Anaël du 2026-10-26 ; `think_off: null` : aucun paramètre `think` envoyé). Projection de durée, grossière, À MESURER par `status` sur les premières lignes : Bolt 2 à 3 h en `think_off` seule (`gemma4:e4b-it-qat` `think_off` : 1,9 h), K2 3.7B 2 à 6 h en `think_off` seule (`qwen3.5:4b` `think_off` : 2,0 h ; plus si K2 raisonne quand même dans sa réponse), Gemma 12B 10 à 22 h et Bonsai 27B 12 à 27 h. Source des deux derniers : durées prévues par `status --campaign full-20261018 --json` (9,9 h et 12,4 h, base mesurée au pilote) multipliées par 1 à 2,2, le rapport réel / prévu de `qwen3.5:9b` (18,9 h réelles pour 8,6 h prévues ; `gemma4:e4b-it-qat` : 1,2) ; `status` ne voit pas le débordement mémoire (`granite4.2:8b` : 9,7 h prévues, 31,4 h réelles). Total : 26 à 58 h pour les quatre, 4 800 lignes. Téléchargements : K2 3.7B et Bolt (~7,9 Go : 3,16 + 4,76) seulement après la campagne complète ; Gemma 12B et Bonsai 27B sont déjà installés. Dans un terminal à part, jamais par un agent :

```powershell
$env:QUALITY_BENCH_MACHINE = "tour-rtx3050"
.venv\Scripts\python -m slm_quality_bench precheck --campaign admission-20261026
.venv\Scripts\python -m slm_quality_bench generate --campaign admission-20261026
```

Conduite décidée d'avance (accord d'Anaël du 2026-10-26, même règle que pour `bonsai2-20261023`) : si `ollama pull` ou `precheck` refuse un modèle ou une piste sous 0.40.5, le retirer ou restreindre ses `tracks` par une PR AVANT le premier `generate`, avec YAML, tests (`tests/test_campaign_files.py`, `tests/test_release.py`) et docs dans la MÊME PR.

- **Bolt-E4B sans piste `think_on`** (precheck du 2026-10-27 : `/api/show` ne déclare pas la capacité « thinking » pour le GGUF Unsloth (piste think_on refusée) ; le tag officiel `nemotron-3.5-bolt:e4b` la déclare, mais il pèse 7,9 Go (modèle Q4_K_M 6,18 Go, projecteur vision 0,99 Go, modèle de brouillon DFlash 0,74 Go pour le décodage spéculatif) : il déborderait du GPU dès 8 192 (règle de mémoire) et le décodage spéculatif fausserait la comparaison des débits ; même conduite que K2, accord d'Anaël du 2026-10-26) : même contrôle que K2 ci-dessous, face à `gemma4:e4b-it-qat` `think_off`.
- **K2 3.7B sans piste `think_on`** : vérifier sur ses premières lignes que la réponse ne contient pas tout un raisonnement (longueur médiane de `tokens.completion` et part de lignes `truncated` face à `qwen3.5:4b` `think_off`) ; sinon, l'arrêter par `STOP` et en décider avec Anaël.
- **Contrôle de Bolt-E4B et de K2 3.7B après leurs premières lignes** : `precheck` (`/api/show`) ne prouve pas que le modèle de conversation honore le paramètre `think` d'Ollama 0.40.5. Dès que `generation.jsonl` compte quelques lignes `think_off` et `think_on` de chacun, comparer (lecture seule, comptes seulement, jamais le texte des réponses) par piste la médiane de `tokens.thinking_est` (nombre de fragments de flux `thinking`, estimation) et de `tokens.completion` (jetons générés). Attendu : `think_off` à `thinking_est` nul ou quasi nul et à `completion` court, `think_on` à `thinking_est` élevé. Si `think_off` raisonne autant que `think_on`, ou si `think_on` ne raisonne pas, créer le fichier `STOP` dans `campaigns\admission-20261026\` et arbitrer avec Anaël : les deux pistes seraient identiques. Précédent : `lfm2.5:8b-a1b-q4_K_M` raisonne en `think_off` (voir `docs/deferred-work.md`).
- Jugement ensuite : le YAML fixe `grading.judge: opus` comme `full-20261018` (même juge exigé pour la comparabilité, décision d'Anaël) ; section non bloquante. **Coût** : couvert par les crédits Opus d'Anaël, renouvelés chaque mois (précision du 2026-10-26) ; vérifier le solde du mois avant de lancer `judge` (repère mesuré : ~2,85 $ pour 1 000 critères ; plafond par `--max-cost-usd`).

### Ternary Bonsai 2 : campagne `bonsai2-20261023` (composition du 2026-10-26) : HORS PÉRIMÈTRE depuis le 2026-10-29, section historique

**Mise à jour du 2026-10-29 : la campagne ne compte plus que les trois Bonsai 2 (2B, 4B, 9B) ; les références `qwen3.5:2b` et `4b` sont rejouées dans `replay-20261029` (section suivante), `qwen3.5:9b` n'est pas rejoué ; les passages ci-dessous sur « six modèles », « 9 600 lignes » et « 69 à 89 h » décrivent la composition du 2026-10-26.**

Décision d'Anaël du 2026-10-23 (sans notation indépendante : aucune page AA, chiffres du fournisseur PrismML seulement) : ajouter trois tailles de Ternary Bonsai 2 (2B, 4B, 9B ; le 27B a été retiré le jour même, voir plus bas), format Q2_0 (le seul que PrismML dit lisible par llama.cpp amont), famille `bonsai2` à part (ni `qwen`, ni `bonsai` du Bonsai 1 bit), par une campagne distincte (`slm_quality_bench/campaigns/bonsai2-20261023.yaml`) : 2B (`hf.co/prism-ml/Ternary-Bonsai-2-2B-gguf:Q2_0`, référence `qwen3.5:2b`), 4B (`...-4B-gguf:Q2_0`, déjà installé, référence `qwen3.5:4b`), 9B (`...-9B-gguf:Q2_0`, référence `qwen3.5:9b`).

**Remplacé le 2026-10-26** : Bolt-E4B (ajout du 2026-10-24, quatre modèles, 38 à 60 h, 6 400 lignes, sous 0.40.5) est passé dans `admission-20261026`. La campagne, qui garde son identifiant, compte maintenant six modèles : les trois Bonsai 2 PLUS leurs trois références rejouées `qwen3.5:2b`, `qwen3.5:4b`, `qwen3.5:9b` (entrées identiques à celles de `full-20261018`), sous `ollama_version: "0.40.6"` (première version qui lit Q2_0 ; seul réglage qui diffère de `full-20261018` ; à confirmer par `precheck`). La comparaison Bonsai 2 contre sa base se fait DANS cette campagne (même moteur) ; contre les autres modèles de `full-20261018` (0.40.5) elle n'est qu'indicative. Ne pas mettre Ollama à jour avant la fin d'`admission-20261026`. Téléchargement : 2B et 9B seulement (~3,1 Go ; le 4B et les `qwen3.5` sont déjà là), après `admission-20261026`. Ordre dans le YAML : chaque Bonsai 2 suivi de sa base (2B, 4B, 9B). Dans un terminal à part, jamais par un agent, après la mise à jour d'Ollama vers 0.40.6 :

```powershell
$env:QUALITY_BENCH_MACHINE = "tour-rtx3050"
.venv\Scripts\python -m slm_quality_bench precheck --campaign bonsai2-20261023
.venv\Scripts\python -m slm_quality_bench generate --campaign bonsai2-20261023
```

`precheck` vérifie qu'Ollama 0.40.13 charge le Q2_0 et lit les valeurs `think` publiées (à confirmer : restreindre les pistes du YAML sinon). Conduite décidée d'avance : si `ollama pull` ou `precheck` refuse une taille, la retirer du YAML par une PR AVANT le premier `generate` (accord donné d'avance par Anaël le 2026-10-23) ; les autres tailles restent. Un retrait met à jour dans la MÊME PR le YAML, les tests et les docs. Jugement ensuite (`grading.judge: opus` comme `full-20261018`, section non bloquante) : comme pour `admission-20261026`, probablement hors des crédits Opus (après le 31/10), coût réel à annoncer à Anaël avant de lancer `judge` (~2,85 $ pour 1 000 critères, plafond par `--max-cost-usd`).

Projection de durée (6 modèles, 9 600 lignes) : **69 à 89 h**, grossière, à mesurer par `status`. Références rejouées : 38,6 h (8,3 + 11,4 + 18,9 ; 38,5 h dans la version du 2026-10-26, avant l'arrondi du 2B à 8,3 h), durées réelles de `full-20261018` (somme de `wall_s`, 800 lignes par piste) ; Bonsai 2 : 31 à 50 h pour les trois, soit 0,8 à 1,3 fois la durée réelle de sa base. La compression ternaire peut changer le débit (fichier plus léger, mais noyaux Q2_0 récents) et la verbosité : les Qwen 3.5 bouclent en `think_on` (43 à 72 % de lignes tronquées aux plafonds de 4 096), ce qui borne la hausse. Le budget de 216 h de `pilot.yaml` ne s'applique pas à cette campagne.

| Taille | Base rejouée, durée réelle | Bonsai 2 estimé |
|---|---|---|
| 2B | `qwen3.5:2b` : 8,3 h (think_off 1,3 h, think_on 6,9 h, arrondis) | 7 à 11 h |
| 4B | `qwen3.5:4b` : 11,4 h (think_off 2,0 h, think_on 9,4 h) | 9 à 15 h |
| 9B | `qwen3.5:9b` † : 18,9 h (think_off 3,5 h, think_on 15,4 h), non rejoué (32/34 couches sur le GPU à 16 384 : moins de 1 Gio de marge, règle non tenue) | 15 à 25 h |
| Total | 38,6 h | 31 à 50 h |

**27B retiré le 2026-10-23 (décision d'Anaël)** : durée projetée non mesurée (30 à 130 h, décharge sur le CPU) et aucun modèle d'origine au banc (Qwen3.8 27B). Il pourra être réexaminé avec une carte graphique à plus de VRAM ou après une mesure de débit (voir `docs/deferred-work.md`).

Flint (`hf.co/unsloth/flint-GGUF`, MoE de 39,8B dont ~2,5B actifs, aucune notation indépendante au 2026-10-22) : voir « Flint : campagne `flint-20261029` » ci-dessous (la campagne d'admission courte prévue est remplacée).

**Remplacé le 2026-10-29 pour Flint (campagne `flint-20261029`, dépôt public ; voir ci-dessous) ; l'accès en attente ne concernait que Swift 1.5, qui reste hors périmètre.** Texte du 2026-10-27, historique : accès non obtenu à temps pour les tests ; le dépôt GGUF de Swift 1.5 est en accès validé à la main par UkisAI ; la demande d'Anaël, faite plusieurs jours avant, était toujours en attente au lancement d'`admission-20261026` (dernière campagne en Ollama 0.40.5). Profil vérifié le même jour, pour un éventuel réexamen : architecture qwen35 lue par la 0.40.5, mémoire comparable à `qwen3.5:9b` (aucun débordement du GPU à 8 192). Swift 1.5 Ornith 9B (`hf.co/ukisai/Swift-1.5-Ornith-9B-GGUF:Q4_K_M`, 5,8 Go, UkisAI ; réglage d'Ornith-1.5-9B qui raccourcit le raisonnement) : campagne d'admission courte par curiosité (demande d'Anaël du 2026-10-23), sur le modèle d'`admission-20261018-nemotron`, après les campagnes ci-dessus (détail dans `docs/deferred-work.md`).

### Flint : campagne `flint-20261029` (décision du 2026-10-29) : ARRÊTÉE le 2026-10-29, section historique

Flint : campagne `flint-20261029` (décision d'Anaël du 2026-10-29, remplace « admission courte » et « hors périmètre » ; l'accès en attente ne concernait que Swift 1.5, qui reste hors périmètre) : `hf.co/unsloth/flint-GGUF:UD-Q3_K_XL` (18,5 Go, téléchargé le 2026-10-29, dépôt public Apache 2.0), famille `flint`, mêmes réglages que `bonsai2-20261023` (Ollama 0.40.13), pistes `think_off` et `think_on` À CONFIRMER par `precheck` (sinon `think_off` seule par une PR avant le premier `generate`, comme K2 et Bolt), 13 à 20 h projetées (référence `qwen3.6:35b-a3b` : 15,7 h), STOP si les premières lignes projettent au-delà de 20 h. Ordre final : `flint-20261029` puis `bonsai2-20261023` puis `replay-20261029`, chacune jugée au juge cloud pendant la génération de la suivante. 18,5 Go de poids surtout en RAM (31 Go) : peu d'applications ouvertes. Dans un terminal à part, jamais par un agent, après la mise à jour d'Ollama vers 0.40.13 :

```powershell
$env:QUALITY_BENCH_MACHINE = "tour-rtx3050"
.venv\Scripts\python -m slm_quality_bench precheck --campaign flint-20261029
.venv\Scripts\python -m slm_quality_bench generate --campaign flint-20261029
```

Puis `bonsai2-20261023` et `replay-20261029` avec les commandes de leurs sections (même schéma : `precheck` puis `generate`). Téléchargements requis : Flint (fait le 2026-10-29) ; Bonsai 2 2B et 9B (le 4B, `qwen3.5:2b` et `4b` sont déjà installés ; 2B et 9B seulement s'ils ne sont pas déjà là).

### LFM3 : campagne `lfm3-20261029` (décision du 2026-10-29)

`slm_quality_bench/campaigns/lfm3-20261029.yaml` : copie exacte des réglages de `flint-20261029` (set-v3, Ollama 0.40.13 : LFM3 est pris en charge sous Windows depuis cette version, plafonds, paliers, contrôle du GPU, juge `opus`) hors identifiant et modèles. Deux modèles de Liquid AI, famille `lfm` (celle de LFM 2.5), dans cet ordre :
- `lfm3:1.7b-q4_K_M` : 1,73 milliard de paramètres, tri-hybride (12 couches d'attention sur 24, 4 têtes KV x 128, soit ~24 Kio de cache f16 par jeton), contexte 262 144, 1,1 Go ; capacités de `/api/show` (2026-10-29) : completion, tools, thinking ; pistes `think_off` et `think_on` (`false`/`true`), `num_ctx_max: 32768`.
- `lfm3-omni:2b-q4_K_M` : omnimodal (texte, image, audio, parole), même cœur de 1,73 milliard, contexte 128 000, 2,0 Go ; capacités completion, vision, audio, speech, tools, SANS thinking : piste `think_off` seule, `think_off: null`, `think_on: null` (convention de K2 et Bolt), `num_ctx_max: 32768`. Seul le texte est évalué.

Règle du 2026-10-29 : mémoire très en dessous du seuil (<= ~1,5 Gio à 16 384). Durée projetée d'après `full-20261018` (`lfm2.5-thinking:1.2b` think_on 1,7 h, `LiquidAI/lfm2.5-2.6b` think_on 3,6 h, `lfm2.5:8b-a1b` think_off 2,1 h) : LFM3 1.7B 3 à 6 h pour les deux pistes, Omni 1 à 3 h (une piste), total 4 à 9 h. `precheck` à confirmer (valeurs think et capacités). Dans un terminal à part, jamais par un agent :

```powershell
$env:QUALITY_BENCH_MACHINE = "tour-rtx3050"
.venv\Scripts\python -m slm_quality_bench precheck --campaign lfm3-20261029
.venv\Scripts\python -m slm_quality_bench generate --campaign lfm3-20261029
.venv\Scripts\python -m slm_quality_bench status --campaign lfm3-20261029 --watch 60 --notify
```

Téléchargements requis : `ollama pull lfm3:1.7b-q4_K_M` et `ollama pull lfm3-omni:2b-q4_K_M`. Si `precheck` refuse un modèle, le retirer ou corriger sa piste par une PR avant `generate`. Puis juge (`opus`), `grade`, `report`.

### WSP : campagne `wsp-20261104` (lot 0 de slm-weight-editing)

`slm_quality_bench/campaigns/wsp-20261104.yaml` : réglages de `lfm3-20261029` (set-v3, plafonds, paliers, contrôle du GPU, juge `opus`) hors identifiant, modèles et version d'Ollama : 0.40.14 au lieu de 0.40.13 (mise à jour automatique d'Ollama relevée par `precheck` le 2026-11-04, avant tout `generate` ; les deux modèles restent mesurés sous la même version). Report de l'édition publiée du MIT sur Qwen3.5-0.8B (tenseurs de RikiyaT), famille `qwen`, pistes `think_off` et `think_on` (`false`/`true`), `num_ctx_max: 32768` :
- `qwen3.5:0.8b` : l'original, remesuré sous 0.40.14 ; la comparaison ne s'appuie pas sur `full-20261018` (0.40.5).
- `qwen3.5-wsp:0.8b` : le modèle édité, construit par slm-weight-editing et créé localement par `ollama create` ; son digest et ses capacités sont à confirmer par `precheck`.

Prérequis, dans le dépôt slm-weight-editing (`qwen3.5:0.8b` déjà tiré dans Ollama ; commandes de son README) :

```powershell
hf download RikiyaT/Qwen3.5-0.8B-weight-space-programming --local-dir models/hf/qwen3.5-wsp
hf download Qwen/Qwen3.5-0.8B --revision 2fc06364715b967f1860aea9cf38778875588b17 --local-dir models/hf/qwen3.5-base
uv run slm-weight-editing report-gguf --checkpoint models/hf/qwen3.5-wsp --base-checkpoint models/hf/qwen3.5-base
ollama create qwen3.5-wsp:0.8b -f models/qwen3.5-wsp-0.8b/Modelfile
```

Puis, dans ce dépôt, par Anaël dans un terminal à part, jamais par un agent :

```powershell
$env:QUALITY_BENCH_MACHINE = "tour-rtx3050"
.venv\Scripts\python -m slm_quality_bench precheck --campaign wsp-20261104
.venv\Scripts\python -m slm_quality_bench generate --campaign wsp-20261104
.venv\Scripts\python -m slm_quality_bench status --campaign wsp-20261104 --watch 60 --notify
```

Projection de durée : 7 à 10 h. Référence : `qwen3.5:0.8b` dans `full-20261018`, 5,1 h (think_off 0,9 h, think_on 4,2 h ; somme de `wall_s` sur 800 lignes par piste, relevée dans `data/quality_bench/campaigns/full-20261018/generation.jsonl`, hors dépôt) ; l'original remesuré ~5 h, le modèle édité 2 à 5 h (moins de boucles tronquées en think_on si l'édition tient). Plafond de 20 h par modèle : `STOP` si les premières lignes d'un modèle projettent au-delà.

Téléchargements requis : `ollama pull qwen3.5:0.8b` (si absent), les deux `hf download` ci-dessus, puis `report-gguf` et `ollama create` pour `qwen3.5-wsp:0.8b`. Si `precheck` refuse un modèle (par exemple `think_on` refusé faute de capacité « thinking » sur le modèle créé) ou relève d'autres valeurs think ou capacités, corriger la campagne et le registre par une PR avant `generate`. Puis juge (`opus`), `grade`, `report`.

### WSP s1 : campagne `wsp-s1-20261105` (séance s1 exploratoire de slm-weight-editing)

`slm_quality_bench/campaigns/wsp-s1-20261105.yaml` : mêmes réglages que `wsp-20261104` (set-v3, plafonds, paliers, contrôle du GPU, juge `opus`, Ollama 0.40.14) hors identifiant et modèles. Un seul modèle, famille `qwen`, pistes `think_off` et `think_on` (`false`/`true`), `num_ctx_max: 32768` :
- `qwen3.5-s1:0.8b` : séance s1 exploratoire de slm-weight-editing (édition de la ligne `</think>` de `token_embd` sur Qwen3.5-0.8B), créé localement par `ollama create` ; digest du GGUF `b37c3dc5…`, digest et capacités à confirmer par `precheck`.

Il se compare à l'original (`qwen3.5:0.8b`) et au report de l'édition du MIT (`qwen3.5-wsp:0.8b`) mesurés dans `wsp-20261104`, sous la même version d'Ollama : ces deux modèles ne sont pas remesurés. Si Ollama a changé de version depuis `wsp-20261104`, ne pas lancer : la comparaison ne tiendrait plus.

Prérequis, dans le dépôt slm-weight-editing (commandes de son README) : produire le GGUF de la séance s1, puis `ollama create qwen3.5-s1:0.8b -f <Modelfile de la séance s1>`.

Puis, dans ce dépôt, par Anaël dans un terminal à part, jamais par un agent :

```powershell
$env:QUALITY_BENCH_MACHINE = "tour-rtx3050"
.venv\Scripts\python -m slm_quality_bench precheck --campaign wsp-s1-20261105
.venv\Scripts\python -m slm_quality_bench generate --campaign wsp-s1-20261105
.venv\Scripts\python -m slm_quality_bench status --campaign wsp-s1-20261105 --watch 60 --notify
```

Projection de durée : ~5 h, 2 à 5 h si l'édition réduit les boucles tronquées en think_on (référence : `qwen3.5:0.8b` dans `full-20261018`, 5,1 h). Plafond de 20 h : `STOP` si les premières lignes projettent au-delà.

Si `precheck` refuse le modèle ou relève d'autres valeurs think, capacités ou digest, corriger la campagne et le registre par une PR avant `generate`. Puis juge (`opus`), `grade`, `report`.

### MiniCPM5 15B-A2.5B : campagne `minicpm5-20261205` (préparée le 2026-12-05)

`slm_quality_bench/campaigns/minicpm5-20261205.yaml` : mêmes réglages que `wsp-s1-20261105` (set-v3, plafonds, paliers, contrôle du GPU, juge `opus`) hors identifiant, modèle et version d'Ollama (0.40.21). Un seul modèle, famille `minicpm`, pistes `think_off` et `think_on` (`false`/`true`), `num_ctx_max: 32768` :
- `hf.co/openbmb/MiniCPM5-15B-A2.5B-GGUF:Q4_K_M` (9,1 Go, déjà téléchargé) : MoE de 15 Md de paramètres, ~2,5 Md actifs, contexte 524 288, Apache 2.0, français non déclaré. `ollama show` du 2026-12-05 : capacités completion, tools, thinking.

Par Anaël, sur la tour, dans un terminal à part, jamais par un agent :

```powershell
$env:QUALITY_BENCH_MACHINE = "tour-rtx3050"
.venv\Scripts\python -m slm_quality_bench precheck --campaign minicpm5-20261205
.venv\Scripts\python -m slm_quality_bench generate --campaign minicpm5-20261205
.venv\Scripts\python -m slm_quality_bench status --campaign minicpm5-20261205 --watch 60 --notify
```

Points à vérifier :
- **Chargement réel** : premier modèle `minicpm5_moe` du banc ; `ollama show` ne prouve pas qu'Ollama 0.40.21 le charge sous CUDA (cf. l'erreur sur les Bonsai 2). Si le chargement échoue, ne pas lancer : le modèle passe en attente dans `docs/deferred-work.md`.
- **Mémoire** (règle du 2026-10-29) : experts inactifs sur le CPU tolérés ; au moins 1 Gio libre sur le GPU aux paliers 8 192 et 16 384, à lire au `precheck` puis dans `memory.jsonl`. Cache KV estimé à ~0,44 Gio à 16 384.
- **Durée** : estimation de 12 à 20 h pour les deux pistes, jusqu'à ~23 h si presque toutes les lignes `think_on` atteignent le plafond de 4 096 (références mesurées sur la tour : `qwen3.6:35b-a3b` 15,7 h, `minicpm5:2b-q4_k_m` 4,4 h). `STOP` si les premières lignes projettent au-delà de 20 h.
- **Contrôle des pistes** après les premières lignes, comme pour K2 et Bolt (lecture seule, comptes seulement, jamais le texte des réponses) : par piste, médianes de `tokens.thinking_est`, `tokens.answer_est` et `tokens.completion` dans `generation.jsonl`. Attendu : `think_off` à `thinking_est` nul ou quasi nul et `answer_est` non nul, `think_on` à `thinking_est` élevé et `answer_est` non nul. Le Modelfile du GGUF arrête la génération sur `<think>` : en `think_on` le bloc est préouvert dans le prompt, mais en `think_off` un modèle qui rouvrirait `<think>` après le bloc vide serait coupé net, avec `done_reason` `stop` et donc le statut `ok` (réponse vide ou tronquée, sans signal de troncature). Créer le fichier `STOP` dans `campaigns\minicpm5-20261205\` et arbitrer avec Anaël si des réponses de l'une ou l'autre piste sont vides (`answer_est` nul sur plusieurs lignes), si `think_off` raisonne autant que `think_on`, ou si `think_on` ne raisonne pas.

Si `precheck` refuse le modèle ou relève d'autres valeurs think ou capacités, corriger la campagne et le registre par une PR avant `generate`. Puis juge (`opus`), `grade`, `report`.

#### Relevé de la génération (2026-12-05, lancée vers 15 h, finie à 23 h 47)

Relevé en lecture seule (`status`, comptes de `generation.jsonl` et `memory.jsonl`, jamais le texte des réponses) :
- **Chargement** : Ollama 0.40.21 charge `minicpm5_moe` sans erreur ; 1 600 lignes écrites, aucune clé sautée.
- **Durée** : 8 h 47 au total, sous le plafond de 20 h (estimation de préparation : 12 à 20 h) : `think_off` 2,0 h, `think_on` 6,7 h, ~56 tok/s en moyenne. Sur les mêmes questions, environ la moitié du temps de `qwen3.6:35b-a3b` et 1,6 à 1,7 fois celui de `minicpm5:2b-q4_k_m` en `think_on`.
- **Statuts** : `think_off` 754 `ok`, 34 `truncated` (surtout `bbeh-mini`), 11 `context_exceeded`, 1 `error` (statut 500 d'Ollama sur un appel d'outil au JSON incomplet, `bfcl-irrelevance`) ; `think_on` 662 `ok`, 126 `truncated`, 12 `context_exceeded`. Les `context_exceeded` sont sur `oneruler-fr-cwe` aux paliers 16 384 et 32 768 (11 par piste, comme `minicpm5:2b-q4_k_m` dans `full-20261018` : tokenizer de la famille), plus 1 `bfcl-multi` en `think_on`.
- **Contrôle des pistes : pas de STOP.** Médianes `think_off` : `thinking_est` 0, `answer_est` 88, `completion` 92 ; `think_on` : `thinking_est` 768,5, `answer_est` 22, `completion` 862,5. Toutes les lignes `ok` à `answer_est` nul sont des appels d'outil (sortie en liste : questions d'outils, et `bfcl-irrelevance` où le modèle appelle un outil au lieu de s'abstenir) : aucune coupure sur `<think>`. Les autres réponses vides sont des réflexions coupées au plafond de 4 096, à un taux voisin des références sur les mêmes questions (`bbeh-mini` en `think_on`, relevé à 62 questions : 73 %, contre 74 % pour `minicpm5:2b-q4_k_m` et 70 % pour `qwen3.6:35b-a3b`).
- **Mémoire** : pointe de VRAM de 6 289 Mio au palier 8 192 (`ollama ps` : 9,6 Go, 33 % CPU / 67 % GPU). Ce total compte les experts qu'Ollama place sur le GPU tant qu'il y a de la place (il remplit toujours le GPU avec un modèle qui n'y tient pas en entier) : ce n'est pas la quantité que mesure la règle du 2026-10-29, qui tolère les experts inactifs d'un MoE sur le CPU. La partie servie à chaque jeton (~2,5 Md de paramètres actifs, ~1,5 Go en Q4_K_M, plus un cache KV de ~0,22 Gio à 8 192 et ~0,44 Gio à 16 384) reste sous les ~5 Gio de la règle, comme `qwen3.6:35b-a3b` (pointe de 6 509 Mio dans `full-20261018`, accepté sans marque). RAM de la machine entière entre 19 et 30 Gio sur 31,1 selon les relevés, à contexte constant : les pointes suivent les autres applications ouvertes, pas le modèle. Verdict d'Anaël du 2026-12-08 : utilisable au bureau, aucune entrée `office_use` au registre (un premier verdict « hors usage » du 2026-12-06, fondé sur la pointe totale, a été retiré avant fusion).
- **Réglage `num_gpu` non retenu** : relancer avec moins de couches sur le GPU aurait demandé un changement du harnais et une nouvelle campagne, ralenti la génération et rendu ce modèle seul mesuré avec un réglage forcé, comme tous les autres modèles mesurés aux réglages par défaut d'Ollama.

Jugement et rapport (2026-12-06) : `grade`, `judge --judge opus --max-cost-usd 12`, `grade`, `report`. Un premier `judge` à 5 $ s'est arrêté sans rien envoyer : le plafond doit couvrir l'estimation prudente du lot, sortie comptée au `max_tokens` de chaque critère (`judge/pricing.py`), ici 8,37 $. Un deuxième a été refusé par l'API (statut 401, clé du `.env` refusée), puis rejoué après remplacement de la clé par Anaël. Dépense réelle : 1,56 $ pour 616 critères (581 vrais, 35 faux). Rapport complet (1 600 lignes sur 1 600) dans `benchmarks/quality/minicpm5-20261205/` : score global 69,2 % en `think_off` (5e sur 24 modèles du banc) et 72,5 % en `think_on` (1er sur 18, à égalité avec `gemma4:e4b-it-qat` à 71,7 %), comparaisons entre campagnes sur le même jeu et le même juge, non appariées.

### Qwen4 35B-A3B, versions Unsloth 2 et 1 bits : campagne `qwen4-ud-20261208` (préparée le 2026-12-08)

`slm_quality_bench/campaigns/qwen4-ud-20261208.yaml` : mêmes réglages que `minicpm5-20261205` (set-v3, plafonds, paliers, contrôle du GPU, juge `opus`, Ollama 0.40.21) hors identifiant et modèles. Deux modèles, famille `qwen`, pistes `think_off` et `think_on` (`false`/`true`, voir « Valeurs `think` » plus bas), `num_ctx_max: 32768`, dans cet ordre :
- `qwen4-ud:35b-a3b-iq2_xxs` (UD-IQ2_XXS, 11,88 Go + table Engram 11,52 Go) ;
- `qwen4-ud:35b-a3b-iq1_s` (UD-IQ1_S, 9,75 Go + 11,52 Go = 21,3 Go ; créé le 2026-12-08).

Ce sont des **modèles distincts** de Qwen4-35B-A3B (décision d'Anaël du 2026-12-08) : versions très dégradées, pas une mesure de Qwen4 lui-même. Le tag officiel `qwen4:35b-a3b` (37 Go) reste hors de portée de la tour.

**Préparation des modèles**, par Anaël, dans un terminal à part. `ollama pull hf.co/unsloth/Qwen4-35B-A3B-GGUF:UD-IQ2_XXS` est refusé (400, GGUF fractionné, ollama/ollama#5245) : fusion puis création, dans `E:\modeles\qwen4` :

```powershell
hf download unsloth/Qwen4-35B-A3B-GGUF --include "UD-IQ2_XXS/*" --local-dir .
llama-gguf-split.exe --merge .\UD-IQ2_XXS\Qwen4-35B-A3B-UD-IQ2_XXS-00001-of-00002.gguf .\qwen4-iq2_xxs.gguf
Set-Content -Encoding ascii .\Modelfile "FROM ./qwen4-iq2_xxs.gguf`nRENDERER qwen4`nPARSER qwen4"
ollama create qwen4-ud:35b-a3b-iq2_xxs -f .\Modelfile
```

Fait le 2026-12-08 pour IQ2_XXS (fusion de 912 tenseurs, couche `sha256:f6be4da2c6bd4089558684025f2420276162930d6e53738136175ec34d7ec229`). Sans les lignes `RENDERER` et `PARSER`, un GGUF importé n'a pas le format de conversation de la bibliothèque Ollama. Pour UD-IQ1_S, dans le même dossier :

```powershell
hf download unsloth/Qwen4-35B-A3B-GGUF --include "UD-IQ1_S/*" --local-dir .
llama-gguf-split.exe --merge .\UD-IQ1_S\Qwen4-35B-A3B-UD-IQ1_S-00001-of-00002.gguf .\qwen4-iq1_s.gguf
Set-Content -Encoding ascii .\Modelfile "FROM ./qwen4-iq1_s.gguf`nRENDERER qwen4`nPARSER qwen4"
ollama create qwen4-ud:35b-a3b-iq1_s -f .\Modelfile
```

Lancement, par Anaël, sur la tour, jamais par un agent :

```powershell
$env:QUALITY_BENCH_MACHINE = "tour-rtx3050"
.venv\Scripts\python -m slm_quality_bench precheck --campaign qwen4-ud-20261208
.venv\Scripts\python -m slm_quality_bench generate --campaign qwen4-ud-20261208
.venv\Scripts\python -m slm_quality_bench status --campaign qwen4-ud-20261208 --watch 60 --notify
```

Mesures sur la tour du 2026-12-08 (IQ2_XXS, `num_ctx` 16 384, prompt de ~4 040 jetons, `think` false) : chargement 11,4 s ; lecture du prompt 250 tok/s au tout premier appel après chargement (1,8 tok/s sur un prompt de 30 jetons), puis 770 à 887 tok/s ; génération 33 à 36 tok/s. `ollama ps` : 23 GB, 74 % CPU / 26 % GPU. Mémoire (9 relevés, applications de bureau ouvertes) : RAM utilisée 17,8 -> 25,5 Gio sur 31,1 (+7,7) ; mémoire validée 29,4 -> 44,2 Gio (limite de départ 38,6 Gio : fichier d'échange agrandi par Windows) ; VRAM 51 -> 6 293 Mio. Repères : `qwen3.6:35b-a3b` montait à 27,5 Go de RAM ; `minicpm5` pointait à 6 289 Mio de VRAM, jugé utilisable au bureau (experts inactifs sur le CPU tolérés, règle du 2026-10-29).

Points à vérifier :
- **Valeurs `think`** : `ollama show` annonce les niveaux false, low, medium, high, xhigh, max (défaut high) ; IQ1_S, créé le 2026-12-08, a le même `ollama show` que IQ2_XXS (tour, Ollama 0.40.21 : architecture qwen4exp, 56.4B, IQ1_S, contexte 1048576, renderer et parser qwen4, mêmes capacités et niveaux). Le premier `precheck` du 2026-12-08 a refusé : « qwen4-ud:35b-a3b-iq2_xxs : valeur think True de la piste think_on absente des valeurs publiées par /api/show (thinking.values = [False]) ». Cause : `published_think_values` ne gardait que les booléens de `thinking.values`, alors que Qwen4 publie `[false, "low", "medium", "high", "xhigh", "max"]` (défaut `high`). Correctif : quand la liste contient un niveau (chaîne), `true` est permis ; les valeurs think de la campagne restent booléennes et `false` n'est permis que s'il est publié. Test du 2026-12-08 sur `/api/chat`, température 0, les deux tags : `think: true` donne exactement la même sortie que `think: "high"` (réflexion de 146 et 128 caractères, 140 et 133 jetons générés), `think: false` aucune réflexion ; Ollama traduit donc `true` par le niveau par défaut. `precheck` à relancer après la fusion de ce correctif.
- **Mémoire** : surveiller la mémoire validée (fichier d'échange) pendant les premières heures, puis `memory.jsonl`.
- **Durée** (ESTIMATION) : `qwen3.6:35b-a3b` à 44,8 tok/s, 15,7 h (3,7 `think_off` + 12,0 `think_on`) ; à 35 tok/s et longueurs égales, environ 20 h par modèle, donc au plafond ; l'éditeur annonce un raisonnement plus concis, à mesurer par `status` sur les premières lignes. `STOP` si la projection dépasse 20 h par modèle. Deux modèles : environ 40 h au total.
- **Contrôle des pistes** après les premières lignes : médianes par piste de `tokens.thinking_est`, `tokens.answer_est` et `tokens.completion` dans `generation.jsonl`. `STOP` et arbitrage avec Anaël si `answer_est` est nul sur plusieurs lignes d'une piste, si `think_off` raisonne autant que `think_on`, ou si `think_on` ne raisonne pas.

Si `precheck` refuse un modèle ou relève d'autres valeurs `think`, capacités ou digest, corriger la campagne et le registre par une PR avant `generate`.

Jugement et rapport : `grade`, `judge --judge opus --max-cost-usd 20`, `grade`, `report`. Le plafond doit couvrir l'estimation prudente du lot (8,37 $ pour un modèle à `minicpm5-20261205`, donc environ 17 $ pour deux) : 20 $ proposés, À VÉRIFIER par l'estimation affichée avant l'envoi.

```powershell
.venv\Scripts\python -m slm_quality_bench grade --campaign qwen4-ud-20261208
.venv\Scripts\python -m slm_quality_bench judge --campaign qwen4-ud-20261208 --judge opus --max-cost-usd 20
.venv\Scripts\python -m slm_quality_bench grade --campaign qwen4-ud-20261208
.venv\Scripts\python -m slm_quality_bench report --campaign qwen4-ud-20261208
```

#### Relevé de la génération (2026-12-08, lancée vers 9 h 20, finie le 2026-12-09 à 3 h 23)

Relevé en lecture seule (`status`, comptes de `generation.jsonl` et `memory.jsonl`, jamais le texte des réponses) :
- **Chargement** : Ollama 0.40.21 charge les deux modèles créés (`qwen4exp`) sans erreur ; 3 200 lignes écrites, aucune clé sautée. L'ordinateur s'est éteint dans la nuit, après la fin de la génération.
- **Durée** : 18 h 03 au total, sous le plafond de 20 h par modèle et sous l'estimation de préparation (environ 20 h par modèle). `qwen4-ud:35b-a3b-iq2_xxs` : 9,4 h (`think_off` 3,1 h, `think_on` 6,3 h), ~38 tok/s ; `qwen4-ud:35b-a3b-iq1_s` : 8,7 h (2,8 h et 5,9 h), ~42 tok/s. Le raisonnement est bien plus court que celui de `qwen3.6:35b-a3b` (12,0 h en `think_on`).
- **Statuts** (IQ2_XXS / IQ1_S) : `think_off` 767 / 759 `ok`, 21 / 30 `truncated` (surtout `bbeh-mini`), 11 / 11 `context_exceeded`, 1 / 0 `error` ; `think_on` 694 / 681 `ok`, 93 / 104 `truncated` (`bbeh-mini`, `ifbench`, `oneruler-fr-cwe`, `mifeval-fr` pour IQ1_S), 13 / 14 `context_exceeded`, 0 / 1 `error`. Les `context_exceeded` sont sur `oneruler-fr-cwe` (8 par piste) et `bfcl-multi` (3 à 6). Les deux `error` sont des arrêts d'Ollama sur répétition (« token repeat limit reached », trois essais), un par modèle, sur une question de consignes (`instructions-fr/0023` en `think_off` pour IQ2_XXS, `ifbench/0109` en `think_on` pour IQ1_S).
- **Contrôle des pistes : pas de STOP.** Médianes `think_off` : `thinking_est` 0, `answer_est` 124 / 109,5, `completion` 148,5 / 135 ; `think_on` : `thinking_est` 148 / 171,5, `answer_est` 88,5 / 39, `completion` 437 / 446. Les lignes `ok` à `answer_est` nul sont presque toutes des appels d'outil (3 à 5 par piste hors `tools`).
- **Mémoire** : pointe de VRAM de 6 335 Mio (IQ2_XXS) et 6 373 Mio (IQ1_S), comme `minicpm5` (6 289 Mio). **RAM de la machine entière presque pleine** : pointes médianes de 30,0 Gio (IQ2_XXS) et 28,6 Gio (IQ1_S) sur 31,1, maximum 30,8 Gio (IQ2_XXS) et 30,7 Gio (IQ1_S) ; 23 relevés sur 54 (IQ2_XXS) et 12 sur 51 (IQ1_S) au-delà de 31 000 Mio. Les modèles pèsent 23,4 et 21,3 Go, table Engram comprise, surtout en RAM. Verdict d'Anaël du 2026-12-09 : les deux versions hors usage bureautique (`office_use` au registre, scores gardés au rapport, exclues des recommandations).
- **Énergie GPU** (non validée) : environ 0,82 kWh (IQ2_XXS) et 0,78 kWh (IQ1_S).

Jugement et rapport (2026-12-09, 5 h 30 à 6 h 02) : `grade`, `judge --judge opus --max-cost-usd 20`, `grade`, `report`, lancés par Anaël. Dépense réelle : 4,00 $ pour 1 370 critères (1 296 vrais, 74 faux, 0 erreur), en 14 lots. Rapport complet (3 200 lignes sur 3 200) dans `benchmarks/quality/qwen4-ud-20261208/`. Statuts après le juge : 2 879 `ok`, 248 `truncated`, 49 `context_exceeded`, 22 `non_compliant` (borne d'appels d'outils atteinte), 2 `error`. Score global (toutes unités définies) : `think_off` 72,0 % (IQ2_XXS) et 71,3 % (IQ1_S), 2e et 4e sur 29 lignes de modèle des rapports publiés, derrière Bolt-E4B (78,9 %) et autour de `qwen3.6:35b-a3b` (71,8 %) ; `think_on` 75,6 % et 72,3 %, 1er et 3e sur 22, autour de `minicpm5` (72,5 %). Les deux versions ne se distinguent qu'en `think_on` sur le score global (IQ2_XXS +3,3 pts, IC 95 % [+0,9 ; +5,6], p = 0,007) ; aucun domaine pris seul ne les distingue, ni le score global en `think_off`. IQ2_XXS est hors classement sur le f1 du périmètre extraction en `think_off` (couverture 82,1 %, sous le seuil de 90 %). Comparaisons entre campagnes sur le même jeu et le même juge, non appariées ; ces scores sont ceux de versions dégradées, pas de Qwen4-35B-A3B (décision d'Anaël du 2026-12-08).

## Lancer sur le portable (portable-rtx3060)

Second poste (décision d'Anaël du 2026-11-04) : campagnes de petits modèles pendant que la tour sert aux séances d'édition. Une campagne entière sur une seule machine ; ses scores ne se comparent qu'à ceux des modèles mesurés sur le portable.

- Libellé : `$env:QUALITY_BENCH_MACHINE = "portable-rtx3060"` avant le premier `generate` (les blocs ci-dessus posent `tour-rtx3050`). `precheck` refuse un libellé public dont le GPU ne correspond pas à celui lu par `nvidia-smi`.
- Ollama à la version `ollama_version` de la campagne (contrôlée par `precheck`) ; modèles installés avant (`ollama pull`).
- Données : copier `data\quality_bench\` (au moins `sets\<jeu>\`, `nltk_data\` et `frugal-ai-workbench\`) depuis la tour, ou les reconstruire (`build-set`, `fetch-nltk`).
- Modèle édité : le recréer sur le portable par `ollama create` avec un Modelfile dont le `FROM` pointe vers le GGUF copié sur ce poste.
- Sur secteur, veille et mises à jour coupées pendant la génération (liste de contrôle d'AD-13).

## Publier les résultats

```powershell
.venv\Scripts\python -m slm_quality_bench export-release --campaign full-20261018 admission-20261018 --version 0.2.0
```

Hors ligne, sans Ollama ni verrou : écrit `benchmarks/quality/releases/0.2.0/slm-quality-results.json` (`qb.results/1`, schéma `docs/schemas/qb.results-1.schema.json`, AD-18), recalculable à l'identique. Il faut refaire `grade` (et le juge) puis, au besoin, ajouter les modèles au registre `slm_quality_bench/models.yaml` : un modèle absent refuse l'export. Une campagne incomplète est publiée avec `status: partial`. La machine doit être déclarée dans `PUBLIC_MACHINES` (`report/release.py`) : un nom d'hôte refuse l'export. La version publiée (`bench_version`) est lue dans `pyproject.toml` : l'y porter à X.Y.Z avant l'export. L'énergie reste `unvalidated` (valeurs nulles) tant que la mesure de puissance de la machine n'est pas validée. Joindre ensuite le fichier à la release GitHub sous `slm-quality-results.json` et `slm-quality-results-vX.Y.Z.json`.

## Revue

Revue de la PR `feat/campagne-complete-set-v3` (2026-10-18, une passe, second avis compris). `set-v3` reconstruit au commit `49bf5a5` (arbre propre) : mêmes 800 identifiants et mêmes pistes, 512 paliers relevés (4 096 : 50 questions, 8 192 : 643, 16 384 : 75, 32 768 : 32), empreinte du jeu `8081ad74…`.

- high | second avis 1 | corrigé | les paliers `num_ctx` étaient fixés à la construction du jeu avec les plafonds par défaut (2 048 hors raisonnement) : avec les plafonds de 4 096, `precheck` et `generate` refusaient la campagne (`num_predict 4096 ≥ num_ctx 4096`, 512 questions sous la marge d'AD-5). Clé `caps` du YAML de jeu (paliers des candidats importés recalculés, contextes OneRuler calibrés), set-v3 reconstruit avec les plafonds de la campagne ; set-v1 et set-v2 inchangés.
- medium | revue | corrigé | `build_plan` ne vérifiait que `num_predict < num_ctx` : il applique désormais la règle d'AD-5 complète (prompt estimé × 1,25 + `num_predict` ≤ `num_ctx`) et refuse d'avance ce qui finirait en `context_exceeded` « banc ».
- medium | revue | corrigé | trois candidats `jsonschemabench` (non tirés) n'ont aucun palier avec un plafond de 4 096 : ils gardent le leur pour que le tirage ne change pas, et le jeu n'est refusé que si l'un d'eux est tiré.
- medium | second avis 2 | corrigé | commande `build-set --set set-v3` et prérequis ajoutés au guide.
- medium | second avis 3 | corrigé | `modeles.md` : 14 modèles aux deux pistes, 6 en piste coupée seule, 1 en piste avec réflexion seule.
- medium | second avis 4 | corrigé | ajout des candidats : fichiers à toucher listés en tête du guide (PR à part).
- medium | second avis 5 | corrigé | interdits précisés d'après le `blocking` du manifeste (`HARNESS_DIRS`, section `generation`, jeu, digests, version d'Ollama, machine).
- low | second avis 6 | corrigé | manifeste de set-v3 reconstruit depuis un arbre propre (`dirty: false`).
- low | second avis 7 | corrigé | 216 h et 21 modèles dans `SOURCES.md` et le guide du pilote (story 8 inchangée).
- low | second avis 8 | corrigé | import `Path` inutilisé retiré.
- low | revue | reporté | la projection de durée du rapport pilote compte les paliers de set-v2 (plafonds par défaut, surtout 4 096) ; set-v3 est surtout à 8 192, donc plus de préremplissage et de cache KV. Les 216 h sont peut-être sous-estimées : surveiller le débit des premiers modèles (`log-generate.log`) ou refaire la projection avec les paliers de set-v3.
- low | revue | signalé | `oneruler-fr-none` (abstention, plafond passé de 2 048 à 4 096) a des contextes plus courts qu'en set-v2 : ses scores ne se comparent pas directement d'un jeu à l'autre. NIAH et CWE (RAG, 2 048) sont identiques.

## Revue de l'admission et de la mesure de mémoire

Revue de la PR `feat/memoire-systeme-admission` (2026-10-18, une passe, second avis compris), rebasée sur `main` (`d54955f`).

- medium | décision | corrigé | campagne d'admission réduite (décision d'Anaël) : effectifs `think_on` du rejeu sur les deux pistes. Tirage vérifié par `group_ids` sur `benchmarks/quality/sets/set-v3/index.jsonl` : 66 groupes, 70 questions (raisonnement : 13 questions pour 9 groupes), soit 70 `think_off` + 70 `think_on` par modèle, 280 lignes, ~3 h pour les deux candidats. La variante longue aurait donné 140 + 140 (132 groupes). Le test vérifie le compte sur l'index réel.
- medium | second avis 1 | corrigé | un arrêt brutal perdait toute la mesure du modèle en cours, sans signal. Points intermédiaires : un segment `qb.memory/1` au plus tard toutes les 10 min (avant la question suivante), puis à la fin du modèle ; seul le dernier segment est perdu. Le rapport `pilot` nomme les modèles interrogés sans aucune mesure ; la spec ne dit plus « rien n'est perdu ».
- low | second avis 2 | corrigé | un `memory.jsonl` illisible refusait toute la génération : avertissement et génération sans mesure.
- low | second avis 3 | corrigé | `stop()` attend le fil `interval + 1` s et saute la dernière sonde si le fil est encore bloqué dans `nvidia-smi` (au plus ~3 s par modèle au lieu de ~17 s).
- low | second avis 4 | corrigé | l'échantillonneur est affecté au runner avant `start()` : une interruption ne laisse plus de fil orphelin.
- low | second avis 5 | rejeté | l'empreinte du harnais change avec `common/` et `generation/` : voulu (AD-12), aucune campagne en cours ; `full-20261018` et l'admission démarreront sur ce code.
- low | second avis 6 | corrigé | lignes `memory.jsonl` d'un autre manifeste ou d'une autre campagne : écartées avec un avertissement au journal de `pilot`.
- low | revue | reporté | `pilot --campaign admission-20261018` (sans rejeu, candidats absents de l'ancien banc) n'a pas été essayé sur données réelles : à lancer après la génération pour lire la section « Mémoire de la machine » ; en cas d'échec, lire `memory.jsonl` directement.
- low | décision | ajouté | puissance du GPU dans `memory.jsonl` (`gpu_power_source`, `gpu_power_avg_w`, `gpu_power_max_w`, `gpu_power_samples`, `gpu_energy_wh`) : `power.draw` lu dans la même commande que la VRAM ; à défaut (`[N/A]` sur la tour, pilote 610.62), `Avg` des « Power Samples » de `nvidia-smi -q -d POWER`, relu au plus toutes les 10 s ; toute erreur donne des valeurs nulles. Sur la tour, attendre `power_samples_avg` : valeur non validée tant qu'elle reste à 46,3 W sous charge (à vérifier dans le rapport `pilot` après l'admission).

## Revue de la publication qb.results/1

Revue du commit `5e603e4` (branche `feat/publication-qb-results`, 2026-10-18, une passe, second avis compris). Export vérifié en mémoire sur `pilot-20261017` (données réelles, rien écrit) : valide au schéma, octets identiques sur deux appels, `status: partial` (198 lignes en attente du juge).

- medium | second avis 1 | corrigé | sans `$env:QUALITY_BENCH_MACHINE`, le manifeste porte le nom d'hôte (cas de toutes les campagnes existantes), qui finissait dans `machines[]` et `results[].machine` du fichier public (AD-6). Table `PUBLIC_MACHINES` dans `report/release.py` (`tour-rtx3050` : GPU et système) ; une machine absente refuse l'export (code 1). La variable est ajoutée à l'environnement du guide, avant l'admission. `gpu` et `os` ne sont plus nuls.
- low | second avis 2 | rejeté | `set.set_hash` est l'empreinte agrégée du jeu entier, exigée par AD-18 ; elle ne permet de retrouver aucune question.
- low | second avis 3 | corrigé | en-tête de `models.yaml` : null pour l'inconnu, note dans `sources` pour une valeur déduite (paramètres des candidats lus dans le tag) ou incertaine.
- low | second avis 4 | corrigé | provenance exacte : fiches publiques marquées « non rouverte au relevé », catalogue de Frugal AI Workbench daté par son commit `ee472c8`.
- low | second avis 5 | corrigé | `bench_version` lu dans `pyproject.toml` du dépôt (installation éditable non rafraîchie), métadonnées installées en repli.
- low | second avis 6 | corrigé | `OSError` à l'écriture : code 1 et message au journal, fichier temporaire supprimé.
- low | revue | corrigé | description du schéma : jointure `results[]` → `models[]` sur (`model`, `digest`), `quality.usages` limité aux usages du jeu pour la piste.
- low | décision d'Anaël 2026-10-18 | fait | `granite4:350m` (piste coupée seule) et `qwen3.5:0.8b` (deux pistes), écartés comme faibles, réintégrés comme références (baselines) des plus petits modèles, aux rangs 2 et 3 de l'ordre de débit (195 et 154 tok/s, derrière LFM 2.5 1.2B Thinking à 230). `num_ctx_max` 32 768 pour les deux, comme les autres : le contexte déclaré de Granite 350M est exactement 32 768, celui de Qwen 0.8B 262 144 ; les paliers `num_ctx` sont ceux de `set-v3`, inchangés. Projection de durée (rapport pilote recalculé hors dépôt avec les 23 tags, débits de l'ancien banc figé, mêmes mesures du pilote `pilot-20261017`) : 106,1 h avant, 108,7 h après (+0,68 h pour Granite 350M, +1,92 h pour Qwen 0.8B), contre 216 h. Même réserve que la projection du pilote : paliers de set-v2, donc peut-être sous-estimée. `generation_hash` de la campagne modifié (aucune campagne lancée).
- low | revue | signalé | `common/registry.py` et `common/paths.py` changent l'empreinte du harnais : aucune campagne en cours, l'admission et `full-20261018` démarreront sur ce code.

## Revue de l'ajout des références

Revue du commit `36e384c` (branche `bench/ajout-baselines-minuscules`, 2026-10-18, une passe, second avis compris). Pistes, ordre de débit, comptes (23 modèles, 16 en `think_on`), projection et absence de `data/` vérifiés.

- low | second avis 1 | corrigé | signal de succès de la story 10 (`docs/spec/stories.yaml`) : 23 modèles en `think_off`, 16 en `think_on`.
- low | second avis 2 | corrigé | commentaire d'`admission-20261018.yaml` (« aux 23 modèles ») ; commentaire seul, section `generation` inchangée.
- low | second avis 3 | rejeté | `ollama show` de la tour confirme `qwen3.5:0.8b` thinking (false, true) et `granite4:350m` sans thinking.
- low | revue | corrigé | `SOURCES.md` (projection « par modèle des 21 ») : 23.
- low | revue | signalé | les 20 et 21 restants de `docs/spec/` (SPEC, statistiques, stories 8, mémo) sont des textes historiques de spec ou de pilote (4 modèles, 21 de pilot.yaml à l'époque) : non touchés.

## Revue de la campagne d'admission réduite de Nemotron

Revue des commits `4f40a80` et `06abab7` (branche `bench/admission-nemotron-reduite`, 2026-10-18, une passe, second avis compris). Effectifs 1 / 9 / 2 / 3 vérifiés sur le `set-v3` construit (graines 0 à 59 rejouées : 50 est la première à donner au moins 2 questions à 16 384 et 3 à 32 768).

- medium | second avis 1 | corrigé | ce document prescrivait encore `precheck` et `generate` d'`admission-20261018` (280 lignes) : réécrit au passé, avec « ne pas la relancer » (88 lignes : 70 `think_off`, 18 `think_on`).
- medium | second avis 2 | corrigé | « contexte 32 768 tenu » : la ligne RAG en `context_exceeded` à 32 768 a un prompt de 31 095 jetons + plafond 2 048 > 32 768 (statut « banc », non imputable au modèle) ; `modeles.md` le dit.
- medium | second avis 3 | corrigé | scores AA (Nemotron 13, LFM2 24B 6, qwen3.6 18, LFM2.5 sans page) : sources et date du relevé citées dans `modeles.md`, sans nouveau fichier `references/`.
- medium | second avis 4 | rejeté | le test des paliers saute en CI faute de `set-v3` : même situation que le test existant de l'admission, accepté ; consigné dans la docstring.
- low | second avis 5 | corrigé | docstring « au moins 2 » alignée sur l'égalité exacte.
- low | second avis 6 | corrigé | « 17 lignes think_on » : 18.
- low | second avis 7 | corrigé | unités de `memory.jsonl` écrites en MiB (18 400 à 26 827 sur 31 861 ; VRAM 6 251).
- low | second avis 8 | corrigé | choix de la graine 50 consigné dans le YAML.

## Revue de la campagne bonsai2-20261023 (composition du 2026-10-24, avant la scission du 2026-10-26)

Revue du commit `faf052e` (branche `bench/campagne-bonsai2`, 2026-10-23, une passe, second avis compris), base à jour d'`origin/main`. Section `generation` identique à `full-20261018` hors modèles (test). Durées relues dans `generation.jsonl` de `full-20261018` (agrégats seulement).

- medium | décision d'Anaël 2026-10-23 | corrigé | famille `bonsai2` à part (ni `qwen`, ni `bonsai`) dans le YAML, `models.yaml`, les tests et les docs. Aucune liste fermée de familles : chaîne non vide dans `config.py`, `registry.py` et les schémas (`models_resolved`, `qb.results/1`) ; `report/calibration.py` et `calibration_measures.py` ne testent que `family == "qwen"`, donc ces modèles comptent non-Qwen dans `qwen_bias` (AD-16). Cohérence registre et campagne vérifiée par `test_shipped_registry_families_match_the_campaign_configuration`.
- decision | Anaël 2026-10-23 | fait | 27B retiré de la campagne (durée projetée non mesurée, 30 à 130 h ; pas de modèle d'origine au banc) : 3 tailles (2B, 4B, 9B), 30 à 50 h ; YAML, `models.yaml`, tests et docs alignés.
- medium | second avis 1 | corrigé | 27B projeté depuis un autre modèle : « non mesuré », 30 à 130 h (~2,4 millions de jetons à 5 à 20 tok/s selon la décharge sur le CPU) ; total 60 à 180 h. Mesure tôt : `size_vram` de la chauffe (`warmups.jsonl`) et débit des premières lignes (`status`), pause et arbitrage au-delà de ~40 h ; reporté dans `docs/deferred-work.md`.
- medium | second avis 2 | corrigé | Q2_0 « lisible par llama.cpp amont » et suffixe « historique » donnés comme affirmations de PrismML (docs.prismml.com/download/models), non vérifiées sous Ollama 0.40.5 ; conduite décidée d'avance : taille refusée au `pull` ou au `precheck` retirée par une PR avant le premier `generate`, accord donné d'avance par Anaël le 2026-10-23.
- medium | second avis 3 | rejeté | les valeurs déduites suivent la convention de l'en-tête de `models.yaml` (valeur déduite avec note « à vérifier par ollama show » dans `sources`, comme les candidats d'admission) ; `moe` ne peut pas être null (booléen exigé par `registry.py`), `capabilities` doit être une liste non vide ; `params_*` et `context_length` acceptent null mais les bases publiées les donnent. Confirmation par `ollama show` reportée dans `docs/deferred-work.md`.
- medium | second avis 4 | corrigé | test tautologique remplacé : la sélection de la campagne appliquée à l'index public (`selected_ids`) ne restreint rien (800 par piste). `build_plan` exige paliers et tailles de prompt, absents de l'index public : il ne tourne que sur le jeu construit, test sauté en CI comme celui de `full-20261018` (passé en local). Le test des valeurs `think` est documenté comme figeant la configuration, pas le comportement réel.
- low | second avis 5 | corrigé | réglé par la famille `bonsai2` (voir plus haut).
- low | second avis 6 | corrigé | `docs/deferred-work.md` : entrée sortie de « Candidats écartés (2026-10-18) » vers une section datée du 2026-10-23.
- low | second avis 7 | corrigé | 4B : 271 lignes `think_on` en 2,8 h, ~10 h au total extrapolées ; fourchette 9 à 14 h.
- low | second avis 8 | corrigé | coût du jugement : `grading.judge: haiku` comme `full-20261018`, section non bloquante, juge fixé à la calibration ; les deux coûts donnés comme ordres de grandeur.
- decision | Anaël 2026-10-24 | fait | NVIDIA Nemotron-3.5-Bolt-E4B ajouté à la campagne non lancée (identifiant gardé exprès) : 4 modèles, 6 400 lignes, 38 à 60 h ; famille `nemotron` (Bonsai 2 : `bonsai2`) ; commit `f71a098`.

### Revue de l'ajout de Bolt-E4B

Revue du commit `f71a098` (branche `bench/bonsai2-ajout-bolt-e4b`, 2026-10-24, une passe, second avis compris).

- low | second avis 1 | corrigé | projection « 30 à 50 h pour 2B, 4B et 9B » sans Bolt : ligne Bolt (8 à 10 h, base `gemma4:e4b-it-qat` 6,2 h réelles) et total 38 à 60 h ajoutés au tableau.
- low | second avis 2 | corrigé | « quatre tailles » (`modeles.md`) et « les trois tailles » (en-tête du YAML) : 3 tailles Bonsai 2 (27B retiré), Bolt-E4B en plus.
- low | second avis 3 | corrigé | décision du 2026-10-24 consignée ci-dessus ; `docs/deferred-work.md` : famille `bonsai2` pour les Bonsai 2, `nemotron` pour Bolt-E4B.
- medium | second avis 4 | corrigé | `precheck` ne prouve pas que `think: false` est honoré par Bolt : contrôle ajouté au guide et au YAML (médiane de `tokens.thinking_est`, fragments de flux, et de `tokens.completion` par piste, lignes de Bolt) ; `STOP` dans `campaigns\bonsai2-20261023\` et arbitrage d'Anaël si `think_off` raisonne autant que `think_on` ou si `think_on` ne raisonne pas. Champs relus dans `generation/conversation.py` (`Outcome.add_call`) ; précédent `lfm2.5:8b-a1b` (raisonne en `think_off`). Contrôle non exécutable ici (aucun Ollama).
- low | second avis 5 | corrigé | `moe`, paramètres et « dense » donnés comme déduits de la fiche Unsloth, « à vérifier par ollama show » (`models.yaml`, YAML, `modeles.md`) ; `moe: false` gardé (booléen exigé).
- low | second avis 6 | signalé | `family: nemotron` range Bolt avec les Nemotron dans les tableaux du rapport (`report/markdown.py`), pas avec Gemma : choix assumé (éditeur), base Gemma 4 notée.
- low | second avis 7 | corrigé | le test de famille recopie le YAML : repéré comme test de configuration dans son commentaire.
- low | second avis 8 | corrigé | référence QAT contre UD-Q4_K_XL : l'écart confond quantification et réentraînement, écrit dans `modeles.md`.
- low | second avis 9 | corrigé | ordre par débit (56 contre 58 tok/s) non robuste, sans effet sur les résultats : écrit dans le YAML.
- low | second avis 10 | corrigé | retrait de piste après `precheck` : tests mis à jour dans la même PR, écrit dans la conduite du guide.

## Revue de la scission de bonsai2-20261023 et d'admission-20261026

Revue du commit `cf56b6f` (branche `bench/campagne-admission-20261026`, 2026-10-26, une passe, second avis compris), base `origin/main` `70e70cb` à jour. Durées de référence : relevé de `generation.jsonl` de `full-20261018` (somme de `wall_s`, 800 lignes par piste, agrégats seulement).

- medium | second avis 1 | corrigé | ancien tableau « 38 à 60 h pour les quatre modèles » (Bolt compris, 9B « pas commencé ») resté sous la composition du 2026-10-26 : remplacé par le tableau des six modèles (bases rejouées et Bonsai 2 estimés).
- medium | second avis 2 | corrigé | `qwen3.5:9b` « sans durée mesurée » et 4B « ~10 h » : durées réelles 8,2 h (8,3 h après recalcul du 2026-10-29), 11,4 h et 18,9 h (38,5 h) ; Bonsai 2 31 à 50 h (0,8 à 1,3 fois sa base), total 69 à 89 h au lieu de 63 à 93 h (guide, YAML, `deferred-work.md`).
- medium | second avis 3 | corrigé | juge `opus` gardé (comparabilité, décision d'Anaël) ; jugement d'`admission-20261026` et de `bonsai2-20261023` probablement après le 31/10, hors crédits : coût réel à annoncer à Anaël avant `judge` (~2,85 $ pour 1 000 critères), écrit dans le guide et les deux YAML.
- low | second avis 4 | corrigé | `deferred-work.md` : « Bolt-E4B s'y ajoute le 2026-10-24 » complété par son déplacement du 2026-10-26.
- low | second avis 5 | corrigé | K2 3.7B : base `qwen3.5:4b` à 11,4 h, fourchette 11 à 18 h ; K2 7B 19 à 30 h (`qwen3.5:9b` 18,9 h) ; bornes hautes : toutes les lignes `think_on` au plafond de 4 096 ; total 38 à 58 h au lieu de 33 à 56 h.
- low | second avis 6 | rejeté | pas de test `build_plan` pour `admission-20261026` : il ne tourne que sur le jeu construit (sauté en CI) ; réglages identiques à `full-20261018` vérifiés par test.
- low | revue | corrigé | en-tête de `bonsai2-20261023.yaml` : « mêmes réglages … (version d'Ollama …) » contredisait 0.40.6.
- low | revue | corrigé | K2 3.7B : capacités `[chat, tools, thinking]` comme le catalogue figé de Frugal AI Workbench (ex-wavelocalai) (source ajoutée) ; 7B absent du catalogue, `tools` non retenu faute de source ; à vérifier par `ollama show`.
- low | revue | corrigé | `modeles.md` : Bolt « ajouté à la même campagne » devenu ambigu après déplacement.

## Revue de la campagne wsp-20261104

### Passe 1 (2026-11-04, SHA revu d0a114b)

Base `origin/main` `1198ec2` à jour. Durée de référence : relevé de `generation.jsonl` de `full-20261018` (somme de `wall_s`, 800 lignes par piste, agrégats seulement).

- Nit | low | second avis 1 | corrigé | « `lfm3-20261029` est la seule campagne restante » (file finale et ordre convenu) : `wsp-20261104` ajoutée (point 9).
- Nit | low | second avis 2 | corrigé | `deferred-work.md` et `modeles.md` : même désalignement ; entrée datée du 2026-11-04 ajoutée, l'entrée du 2026-10-29 gardée telle quelle.
- Nit | low | second avis 3 | corrigé | `ollama create` sans `-f` : `-f <Modelfile>` avec renvoi au README de slm-weight-editing, qui ne documente pas encore la commande (aucun modèle édité publié) ; aucun chemin inventé.
- Nit | low | second avis 4 | rejeté | valeurs reprises de l'original : marquées « reprises par hypothèse … à confirmer par precheck » dans `sources`, comme le prévoit l'en-tête de `models.yaml` ; le test de capacités les vérifiera dès le manifeste de la campagne commité.
- Nit | low | second avis 5 | corrigé | projection de durée et règle `STOP` à 20 h ajoutées (YAML, guide, `modeles.md`, `deferred-work.md`) : 7 à 10 h, référence 5,1 h pour `qwen3.5:0.8b` (think_off 0,9 h, think_on 4,2 h).
- Nit | low | second avis 6 | rejeté | test lié à `lfm3-20261029` : même convention que le test LFM3 lié à Flint ; la demande de la story est « mêmes réglages que lfm3 ».
- Nit | low | second avis 7 | noté | `precheck` refusera `think_on` si le modèle créé ne déclare pas « thinking » : consigne ajoutée au guide (corriger la campagne par une PR avant `generate`).
- Complexité : 0 constat (fichiers de configuration et documentation).
- Report : digest et capacités de `qwen3.5-wsp:0.8b` à confirmer par `precheck --campaign wsp-20261104` sur la tour (Ollama, hors agent).

### Passe 2 (2026-11-04, SHA revu b789eff)

Base `origin/main` `1198ec2` à jour. Le README de slm-weight-editing documente désormais `report-gguf` et `ollama create` (PR #3 fusionnée) : le constat 3 de la passe 1 (« aucun chemin inventé ») ne tient plus.

- Nit | medium déclaré | second avis 1 | rejeté | capacités `[chat, tools, thinking, vision]` et contexte reprises de l'original : marquées « reprises par hypothèse … à confirmer par precheck » dans `sources`, cohérent avec l'en-tête du registre ; le GGUF édité est l'officiel octet à octet hors `blk.15/19.ffn_down.weight` (tenseurs de vision gardés) et le Modelfile reprend renderer, parser et paramètres. Le test de capacités ne lit que les manifestes commités : il vérifiera la valeur au commit du manifeste de la campagne.
- Nit | low | second avis 2 | corrigé | `-f <Modelfile>` remplacé par `-f models/qwen3.5-wsp-0.8b/Modelfile` (guide et en-tête du YAML), affirmation sur le README retirée.
- Nit | low | second avis 3 | corrigé | prérequis de slm-weight-editing (`hf download` des deux checkpoints, `report-gguf`, `ollama create`) ajoutés au guide, commande `status --watch` et ligne « Téléchargements requis » alignées sur les autres campagnes.
- Nit | low | second avis 4 | corrigé | `editor` publié : « Alibaba (poids), MIT CSAIL / RikiyaT (édition), slm-weight-editing (report GGUF) ».
- Nit | low | second avis 5 | corrigé | 5,1 h vérifié (think_off 0,88 h, think_on 4,20 h, 800 lignes par piste, somme de `wall_s`) ; source citée : `data/quality_bench/campaigns/full-20261018/generation.jsonl`, hors dépôt.
- Complexité : 0 constat.
- Report inchangé : digest et capacités de `qwen3.5-wsp:0.8b` à confirmer par `precheck --campaign wsp-20261104` sur la tour.

## Revue du second poste portable-rtx3060

### Passe 1 (2026-11-04, SHA revu 8d5bd1e)

Base `origin/main` `eabc506` fusionnée dans la branche (elle partait de `3753199`, en retard de la PR #44 ; force-push refusé, d'où une fusion plutôt qu'un rebase). Contrôle ajouté dans `precheck.py`, hors `common/`, pour ne pas changer `harness_hash` des campagnes en cours.

- Important | medium | second avis 2 | corrigé | `$QUALITY_BENCH_MACHINE` jamais recoupé avec la carte : une campagne lancée sur le portable avec `tour-rtx3050` aurait publié le GPU de la tour. `precheck` compare désormais `nvidia-smi --query-gpu=name` au `gpu` de `PUBLIC_MACHINES` pour un libellé public (refus si écart ou GPU invérifiable ; libellé hors table : contrôle sauté). Trois tests avec `nvidia-smi` simulé.
- Nit | medium déclaré | second avis 1 | rejeté (doc) | export mêlant deux machines : le schéma `qb.results/1` les prévoit (`machines[]`, `machine` par ligne) ; refuser contredirait le format publié. Règle documentée (SPEC, commentaire de `PUBLIC_MACHINES`) : chaque ligne porte sa machine, la comparaison se fait au sein d'une machine.
- Nit | low | second avis 3 | corrigé | commentaire « ne se comparent pas finement » aligné sur la SPEC.
- Nit | low | second avis 4 | corrigé | ARCHITECTURE-SPINE (« Une seule machine », sous-graphe mermaid) et CAP-9 (« machine de référence ») réalignés.
- Nit | low | second avis 5 | corrigé | règle mémoire « ~6 Gio utilisables » rapportée à la tour (guide, `deferred-work.md`) ; section « Lancer sur le portable » ajoutée.
- Nit | low | second avis 6 | rejeté | test d'égalité d'ensemble de `PUBLIC_MACHINES` gardé : déclarer une machine publique doit rester un geste délibéré, visible dans les tests.
- Complexité : 0 constat.
- Report : vérifier sur le portable que `nvidia-smi --query-gpu=name` rend exactement `NVIDIA GeForce RTX 3060 Laptop GPU` (`precheck` le refusera sinon : corriger alors `PUBLIC_MACHINES`).

### Passe 2 (2026-11-04, SHA revu c72a677)

Périmètre : correctif de la passe 1 (`_machine_label_check` de `precheck.py`, ses tests). Branche à jour de `origin/main` (`eabc506`). `common/`, `ollama/`, `generation/` et `envs/` identiques à `main` : `harness_hash` inchangé, wsp-20261104 non touchée. `generate` n'appelle pas ce contrôle.

- Nit | low | revue | reporté | `nvidia-smi` absent sur une machine publique : le message repris de `gpu._nvidia_smi` conseille `gpu_check: {enabled: false}`, qui ne lève pas ce contrôle (indépendant de `gpu_check`, voulu pour une machine publique). Message trompeur, refus juste.
- Nit | low | revue | accepté | machine à plusieurs GPU NVIDIA : le contrôle passe si l'un d'eux est le GPU déclaré (appartenance, pas égalité) ; aucun des deux postes n'est dans ce cas.
- Vérifié : CRLF et espaces (lignes nettoyées par `_nvidia_smi`), libellé entouré d'espaces, sortie vide (refus « aucun GPU »), tour avec `tour-rtx3050` et `NVIDIA GeForce RTX 3050` (accepté).
- Complexité : 0 constat.
- Report de la passe 1 levé : `nvidia-smi --query-gpu=name` rend exactement `NVIDIA GeForce RTX 3060 Laptop GPU` sur le portable et `NVIDIA GeForce RTX 3050` sur la tour (relevé d'Anaël).

## Revue de la campagne minicpm5-20261205

### Passe 1 (2026-12-05, SHA revu e7e13c5)

Périmètre : `e7e13c5` sur `main` à jour (`f448a29`), sans CI de branche (CI absente). Relus contre `common/config.py`, `common/registry.py`, `precheck.py` et `report/release.py` : le tag est au registre (famille `minicpm`, égale à celle de la campagne), schéma de campagne valide, `ollama_version` contrôlée par `precheck` et `generate`, tags `hf.co/…` déjà passés par `admission-20261026`. Aucun fichier `data/` ni `benchmarks/quality/` dans le commit. Cache KV recalculé : 28 couches x 2 têtes KV x 128 x 2 (K, V) x 2 o = 28 672 o par jeton, ~0,22 Gio à 8 192.

- Important | medium | revue (second avis 4 prolongé) | corrigé | le contrôle des pistes ne couvrait pas le cas que le jeton d'arrêt `<think>` rend probable : en `think_on` le bloc est préouvert dans le prompt et l'arrêt ne se déclenche pas sur `</think>`, mais en `think_off` un modèle qui rouvrirait `<think>` serait coupé avec `done_reason` `stop`, donc statut `ok` sans signal de troncature (`generation/conversation.py`), et le contrôle ne regardait que les réponses `think_on` vides et un `think_off` qui raisonne. Guide et YAML : médianes par piste de `tokens.answer_est` en plus de `thinking_est` et `completion` (comptes seulement), `STOP` dans `campaigns\minicpm5-20261205\` si `answer_est` est nul sur plusieurs lignes d'une piste, si `think_off` raisonne autant que `think_on` ou si `think_on` ne raisonne pas (condition du contrôle K2 et Bolt, absente ici). Contrôle non exécutable ici (aucun Ollama).
- Nit | low | second avis 1 | accepté | projection de 12 à 20 h, ~23 h au pire : c'est une estimation bornée par la règle `STOP` au-delà de 20 h sur les premières lignes, déjà écrite ; ordre de grandeur cohérent (~1,7 à 2,5 M jetons générés, d'après `minicpm5:2b` et `qwen3.6:35b-a3b`, à 35 à 45 tok/s).
- Nit | low | second avis 2 | rejeté | source `ref: "ollama show …"` : convention existante du registre (déjà exigée par `tests/test_release.py` pour les candidats relevés sur la tour), complétée ici par les fiches Hugging Face du modèle et du GGUF.
- Nit | low | second avis 3 | rejeté | l'en-tête de `models.yaml` dit bien que `test_release` compare `capabilities` au relevé `ollama show` des manifestes publiés ; avant la campagne, c'est `precheck` (`/api/show`) qui contrôle le tag.
- Nit | low | second avis 4 | corrigé | voir le constat Important ci-dessus : le risque se situe en `think_off`, pas en `think_on`.
- Nit | low | revue | corrigé | `docs/spec/modeles.md` : « 31,8 Gio de RAM » remplacé par 31 861 Mio (~31,1 Gio), valeur de `memory.jsonl`.
- Complexité : 0 constat (configuration et documentation seulement).
- Report : au premier chargement réel, vérifier que `ollama ps` montre le modèle sous CUDA et relever les couches sur le GPU (aucun Ollama ici).
