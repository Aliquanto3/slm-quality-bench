# Journal des modifications

## 0.6.0 - 2026-12-20

Version d'outillage : aucun nouvel export de résultats. Le fichier `qb.results/1` publié reste celui de la 0.5.0 (`benchmarks/quality/releases/0.5.0/slm-quality-results.json`), joint de nouveau à cette release pour garder l'URL stable.

### Contenu

- **Moteur llama.cpp** (stories 3.1 à 3.6, AD-19) : contrat `Backend`, client `llama-server` et faux serveur de test, génération, `precheck` et `status`, marque ‡ des résultats obtenus sous llama.cpp, guide `docs/LANCER-LLAMACPP.md` (dont la compilation du fork OVHcloud). Les empreintes des campagnes Ollama sont inchangées. Cache de prompts en RAM coupé (`--cache-ram 0`, story 5.5).
- **Mémoire** : RAM disponible relevée à la pointe et règle bureautique de 2 Gio (story 2.1).
- **Référence Artificial Analysis** en deux colonnes, version de référence et dernière version, avec relevé daté `aa-2026-12-09.json` (stories 1.1 et 1.2).
- **Campagnes du 2026-12-09 et 2026-12-10**, versionnées sous `benchmarks/quality/` mais non publiées dans les résultats : calibration Ollama / llama.cpp (`calib-llamacpp-20261209`), rapports partiels des nouveaux petits modèles sous Ollama (`nouveaux-slm-ollama-20261209` et `…b`), admissions llama.cpp d'Olala (fork OVHcloud, par niveau de raisonnement) et de Bonsai 2.
- **Piste décision** : juges de décision (API `/v1/systemone`, modèles locaux servis par `llama-server`, Gemini Decision 2), commande `decide` et moteurs `systemone` et `slm_probs`, jeu `decision-fr`, sources publiques et conversion de `set-v3`, importeur DecisionBench core-fr, `score-decisions` (mesures, seuils, aiguillage simulé), rapport « décider ou rédiger » avec les modèles non mesurés déclarés par la campagne.
- Rapport de décision, en détail :
  - `report --campaign <c>` reconnaît une campagne de décision (manifeste sous `decision-campaigns/<c>/`) et écrit `benchmarks/quality/<c>/` : `report.md` (« décider ou rédiger » : en bref par type, paires, plafond Gemini, robustesse, méthode et réserves), copie validée de `decision_summary.json` et un graphique SVG par tranche et par type. Les rapports et exports des campagnes de génération sont inchangés.
  - `decision_summary.json` : champ facultatif `test.curve` par paire (au plus 50 points couverture/justesse sur la partie de test aux seuils candidats), tracé dans le graphique ; le schéma `qb.decision_summary/1` ne change pas.
  - Campagne de décision : clé facultative `not_measured: [{id, reason}]` du YAML (modèles écartés avant mesure) ; `decision_summary.json` la recopie et le rapport de décision les liste « non mesuré : <raison> » sous « Méthode et réserves ».
  - Textes du rapport alignés sur ce que la statistique établit (marge de 2 points, écart non significatif avec le SLM seul, nombre de paires comparées) ; tranche des sources probablement vues à l'entraînement publiée à part ; réserves de famille seulement si la famille est dans la campagne ; lexique.
- **Calibration du juge renforcée** (epic 11) : tirage stratifié de `calibrate-sample` par consensus d'un jury, étiquetage à l'aveugle par plusieurs annotateurs (page d'étiquetage et `calibrate-import`, qui refuse un export d'un autre annotateur ou d'un autre échantillon), rejeu de stabilité de Gemini Decision 2, rapport de `calibrate` enrichi (taux de faux reconnus avec intervalle de Wilson, π de Scott, intervalle de Newcombe du biais, mesures pondérées par le tirage, accord entre humains). Les seuils d'admission (0,95 et 5 pts) sont inchangés.

### Limites

- Piste décision : aucun chiffre de campagne, le rendu final vient après la campagne de la story 6.
- Les campagnes des 9 et 10 décembre ne sont pas dans l'export : les deux campagnes Ollama sont partielles, et leur publication demanderait un nouveau relevé Artificial Analysis validé.
- L'accord entre humains et les mesures sur au moins 30 réponses fausses attendent l'étiquetage des trois lots de 60 critères ; le rapport de calibration actuel repose sur un seul annotateur.
- Juges admissibles inchangés : opus et mimo. Gemini Decision 2 reste hors seuil (biais +6 pts, intervalle de −2,1 à +16,2).

## 0.5.0 - 2026-12-09

### Contenu

- Export `qb.results/1` des cinq campagnes : `benchmarks/quality/releases/0.5.0/slm-quality-results.json`.
- **Campagne `qwen4-ud-20261208`** (Ollama 0.40.21, même jeu `set-v3` et mêmes réglages, juge opus, PR #55) : Qwen4 35B-A3B (Alibaba, MoE de 35 Md de paramètres dont ~3 Md actifs) en versions Unsloth très compressées UD-IQ2_XXS (2 bits) et UD-IQ1_S (1 bit), sans et avec raisonnement. Génération de 18 h 03 sur la tour, complète (3 200 lignes).
- Score global : 72,0 % (2 bits) et 71,3 % (1 bit) sans raisonnement ; 75,6 % et 72,3 % avec. La version 2 bits devance la version 1 bit avec raisonnement (+3,3 pts, p = 0,007).
- **Hors usage bureautique** (décision d'Anaël du 2026-12-09) : la RAM de la machine entière monte jusqu'à 30,8 Gio sur 31,1. Scores gardés, modèles exclus des recommandations.
- Les campagnes `full-20261018`, `admission-20261026`, `lfm3-20261029` et `minicpm5-20261205` sont inchangées : leurs 48 résultats et 28 fiches de modèles sont identiques à ceux de la 0.4.0.

### Limites

- Ce sont des **versions dégradées, mesurées comme des modèles distincts** de Qwen4-35B-A3B, pas une mesure de Qwen4 lui-même. Le tag officiel `qwen4:35b-a3b` (37 Go) reste hors de portée de la tour.
- Beaucoup de réponses tronquées avec raisonnement (93 et 104 sur 800), surtout en raisonnement et en suivi de consignes.
- Comparaison entre campagnes : Ollama 0.40.21 contre 0.40.5 pour `full-20261018`. Les écarts avec les autres modèles sont indicatifs, sans test apparié.
- Pas d'indice Artificial Analysis daté pour ces modèles dans `references/aa-2026-10-17.json`.

## 0.4.0 - 2026-12-08

### Contenu

- Export `qb.results/1` des quatre campagnes : `benchmarks/quality/releases/0.4.0/slm-quality-results.json`.
- **Campagne `minicpm5-20261205`** (Ollama 0.40.21, même jeu `set-v3` et mêmes réglages, juge opus, PR #50) : MiniCPM5 15B-A2.5B (OpenBMB, MoE de 15 Md de paramètres dont ~2,5 Md actifs, Q4_K_M), sans et avec raisonnement. Génération de 8 h 47 sur la tour, complète (1 600 lignes). Score global 69,2 % sans raisonnement et 72,5 % avec.
- Utilisable au bureau : la règle de mémoire du 2026-10-29 tolère les experts d'un MoE sur le CPU, comme pour `qwen3.6:35b-a3b`.
- Les campagnes `full-20261018`, `admission-20261026` et `lfm3-20261029` sont inchangées : leurs 46 résultats et 27 fiches de modèles sont identiques à ceux de la 0.3.1.

### Limites

- Comparaison entre campagnes : MiniCPM5 15B tourne sous une autre version d'Ollama que `full-20261018` (0.40.21 contre 0.40.5). Son écart avec les autres modèles est indicatif, sans test apparié.
- Pas d'indice Artificial Analysis daté pour ce modèle dans `references/aa-2026-10-17.json`.

## 0.3.5 - 2026-11-06

### Contenu

- Graphiques SVG de `report/charts.py` migrés vers la charte générique v2.1, thème clair (style « document ») : point du score en `primaire`, IC en `trait-fort` (au moins 3:1 sur `surface`), grille en `trait`, texte en `texte` et `texte-attenue`, fond `surface`. Une seule série par graphique, donc pas de palette de séries ; le renfort de la couleur est la forme (point plein pour le groupe de tête, creux sinon).
- Polices : Sora 600 pour le titre, Atkinson Hyperlegible pour le texte, avec les piles de repli de la charte, en attribut `font-family` du SVG (aucune police n'est embarquée ni enregistrée).
- Constante `PRIMARY_LIGHT` renommée `INTERVAL`.
- Tests : `tests/test_report_render.py` réaligné, avec un test de la palette (couleurs du SVG = jetons de la charte, contraste du texte à 4,5:1) et un test des piles de polices.
- Exemple de rendu produit depuis `benchmarks/quality/full-20261018/summary.json`, sans nouvelle mesure : `docs/media/charte-v2/exemple-think_off-global.svg`.
- Documentation : valeur de primaire alignée dans `ARCHITECTURE-SPINE.md` et dans la spec de la story 6 (section « Rendu » ; les entrées de revue passées restent inchangées).

### Limites

- Les graphiques versionnés sous `benchmarks/quality/*/charts/`, les `report.md` et les données sont des mesures : non régénérés, ils gardent les couleurs de l'ancienne version.
- Historique non migré : les notes de version antérieures, les revues (`docs/architecture/reviews/`), la passe de revue de la story 6 et les rapports sous `docs/mesures/`.
- `charts.py` n'utilise pas matplotlib (SVG écrit à la main) : `charte-document.mplstyle` n'est pas applicable, la palette est celle du style, en dur.
- Le README n'a ni badge, ni schéma mermaid, ni image : rien à migrer.

## 0.3.4 - 2026-11-03

- Références croisées : le projet d'origine `wavelocalai` s'appelle désormais Frugal AI Workbench (`frugal-ai-workbench`). URL, textes et documentation mis à jour. Les provenances de `models.yaml` et la définition figée de la campagne `full-20261018` gardent « wavelocalai ee472c8 » : ce sont des identifiants de données, et les modifier changerait les enregistrements exportés des releases 0.3.x.
- Dossier de données du pilote : `$QUALITY_BENCH_DATA/frugal-ai-workbench/` remplace `wavelocalai/`. Repli sans copie : si le nouveau dossier est absent et l'ancien présent, l'ancien est utilisé avec un `FutureWarning` (à renommer à la main).
- Les résultats publiés sous `benchmarks/quality/releases/` ne sont pas modifiés (historique).
- Le code de `common/` change : le `harness_hash` d'une campagne lancée avec une version antérieure ne correspond plus. Terminez une campagne en cours (`generate`, `judge`) avec la version qui l'a lancée.

## 0.3.3 - 2026-11-03

- Version publique générique : la charte graphique des graphiques SVG passe au bleu pétrole `#0B6B78` (texte `#141A1F`, texte atténué `#4B5560`, traits `#C9D1D3`, intervalle `#B8D6DB`). Les graphiques versionnés sous `benchmarks/quality/*/charts/` sont régénérés depuis les résumés stockés : seules les couleurs changent.
- Retrait de l'affiliation de l'auteur dans `CITATION.cff` et `NOTICE`, et des mentions de la charte précédente dans la documentation.
- Aucun changement de nom, de variable d'environnement ni de dossier de données.
