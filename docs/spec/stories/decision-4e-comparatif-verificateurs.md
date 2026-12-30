# Story 4e — Comparatif des vérificateurs des questions privées (remplaçant de MiMo)

Décision d'Anaël du 2026-12-19, confirmée le 2026-12-26 : MiMo (`mimo-v2.6-pro`) reste le
vérificateur des questions privées de décision jusqu'à la fin de la story 8.3. Ensuite, on choisit
son remplaçant par une mesure, pas d'après un classement général : l'indice d'Artificial Analysis
ne prédit pas la qualité de relecture de questions en français.

**Préalable bloquant :** la relecture 8.3 rendue par Anaël (exports JSON dans `retours/` du dépôt
privé `slm-quality-bench-prive`) et appliquée au fichier privé de la tour, puis la branche
`feat/decision-4c` fusionnée. Elle porte
`docs/mesures/decision-fr-redaction/verifier_mimo.py`.

## Ce qui ne bouge pas

- `verifier_mimo.py` sans option garde exactement son comportement : `JUDGE_ID = "mimo"`, même
  consigne, même sortie.
- Données privées : jamais dans le dépôt public, ni question ni extrait de réponse dans un journal
  ou un message d'erreur. Les résultats détaillés vont dans `data/`, les agrégats seuls dans
  `docs/mesures/`.
- Fournisseurs : jamais un fournisseur qui s'entraîne sur les données envoyées. Sur OpenRouter,
  seuls les fournisseurs sans entraînement, et si possible sans conservation, sont acceptés
  (réglage de routage dans la requête). Google : par l'API avec une clé payante seulement, et
  seulement pour les questions générées (`cloud_ok`, décision 15 du contrat). Les questions
  écrites à la main restent hors de Google.
- Aucun modèle Claude parmi les candidats. MiMo sert de point de comparaison.

## Jeu de référence

1. Les désaccords entre MiMo et la rédaction qu'Anaël a arbitrés pendant la relecture 8.3, plus
   son échantillon tiré au hasard.
2. Environ cent questions piégées : des questions justes, abîmées exprès d'une seule façon (clé
   de réponse fausse, consigne ambiguë, faute de fait, option en double), avec l'erreur attendue
   notée. Elles sont tirées des questions générées pour rester éligibles à tous les fournisseurs.

## Candidats

Cinq ou six, relevés au moment du cadrage avec prix et conditions de données datés : par
exemple deux modèles par OpenRouter, un chez Mistral, un Gemini par clé payante, et MiMo. Chaque
candidat s'ajoute par une entrée `kind: openai_chat` dans `slm_quality_bench/judges.yaml`, sans
code nouveau.

## Choix techniques (consignés)

1. Option `--judge <id>` dans `verifier_mimo.py`, valeur par défaut `mimo` : le script lit
   l'entrée dans `judges.yaml` au lieu de la constante.
2. Script de mesure `docs/mesures/decision-fr-redaction/comparer_verificateurs.py`, en lecture
   seule sur les sorties. Pour chaque candidat : erreurs repérées, fausses alertes, illisibles ou
   refus, coût et durée. Les paires de vérificateurs sont testées de deux façons : une alerte si
   l'un des deux conteste, ou seulement si les deux contestent.
3. Règle de choix : le moins de fausses alertes, à erreurs repérées au moins égales à celles de
   MiMo. En cas d'égalité, le moins cher.

## Critères d'acceptation

- Étant donné `verifier_mimo.py` sans `--judge`, quand on le lance sur les fixtures, alors la
  sortie est identique à celle d'avant la story.
- Étant donné `--judge <id>` absent de `judges.yaml`, quand on lance le script, alors il
  s'arrête avant tout envoi, avec un message clair.
- Étant donné les sorties simulées de trois candidats sur un jeu de référence factice, quand on
  lance `comparer_verificateurs.py`, alors le tableau donne, par candidat et par paire, les
  erreurs repérées, les fausses alertes et les illisibles, et applique la règle de choix.
- Étant donné une question écrite à la main et un candidat Google, quand le script prépare
  l'envoi, alors la question est refusée avant tout appel.
- Tests sans réseau (faux client).

## Mesure (après fusion, avec l'accord d'Anaël pour la dépense)

Coût total visé : moins de 3 $ pour tous les candidats. Lancement détaché, journal sous `data/`.
Le tableau d'agrégats et la recommandation vont à Anaël. Le choix du remplaçant est sa décision.

## Aiguillage

Besoin moyen, à risque (données privées envoyées à des fournisseurs extérieurs) : la spec est
relue avant le code, puis `dev-story` → `second-avis` → `reviewer`.

## Revue

### Passe 1 (2026-12-30, SHA revu 975297da26ff40c642160a99d0c1171c4be562ad, CI absente)

Branche à jour de `origin/main` (0 commit de retard). La CI ne tourne que sur les PR vers `main` et
la branche n'en a pas. Suite complète commencée sur le poste, interrompue à 20 % par le délai
de l'outil (aucun échec jusque-là) : la CI de la PR doit la jouer avant fusion.

- **Important** · high · reviewer · corrigé : une question écrite à la main partait chez Google par
  OpenRouter (le garde-fou ne lisait que l'hôte). Un modèle `google/…` par OpenRouter est désormais
  refusé avant tout appel ; pour un autre modèle, les hébergeurs `google-ai-studio` et
  `google-vertex` sont exclus du routage (`provider.ignore`) des questions non `cloud_ok`.
- **Important** · medium · reviewer · corrigé : sans `--out-dir`, un autre juge écrasait
  `desaccords.md`, `echantillon.md` et `stats.json` de `mimo`, dont deux annotés à la main par Anaël.
  Sorties par défaut sous `review/decision-fr/<id>/` ; `mimo` ne change pas.
- **Nit** · low · second avis · corrigé : point d'accès sans schéma, donc sans hôte lisible, qui
  désactivait les garde-fous : refusé (code 2).
- **Nit** · low · second avis · corrigé : le nom de fichier vient de l'identifiant validé (`--judge`).
- **Nit** · low · second avis · corrigé : fichier non UTF-8 dans `comparer_verificateurs.py` : code 2.
- **Nit** · low · second avis · corrigé : `judges_path` testé avec un vrai YAML lu par `load_judges`.
- **Nit** · low · reviewer · reporté : `duration_s` compte aussi les attentes entre deux essais
  (`retry_wait_s`) ; une ligne sans `duration_s` (anciennes réponses de `mimo`) compte pour 0 s.
  Rejouer `mimo` sur le jeu de référence avant de comparer les durées.
- **Pre-existing** · low · reviewer · non corrigé : après une ligne coupée, la reprise écrit à la suite
  de cette ligne ; la première réponse reprise est perdue, et `comparer_verificateurs.py` refuse le
  fichier (« JSON invalide »).

Reporté, à vérifier avant la mesure (service réel) : un appel à OpenRouter avec une question générée,
pour confirmer que `data_collection` et `ignore` sont acceptés ; choisir ou non `zdr: true` (sans
conservation, « si possible » dans la spec), non envoyé aujourd'hui.

Proposé pour REVIEW.md : « Un garde-fou sur le destinataire d'une donnée privée couvre aussi les
intermédiaires (OpenRouter) : hôte, modèle et hébergeur final. »

### Passe 2 (2026-12-30, SHA revu b0830a6fa23544a6a4a4b0fed00ffa528f725b33, CI absente)

Relecture du seul correctif de la passe 1 ; branche à jour de `origin/main` (0 commit de retard), sans
PR, donc sans CI. Aucun constat nouveau. Les deux correctifs Important tiennent : la liste publique des
hébergeurs d'OpenRouter ne compte que `google-ai-studio` et `google-vertex` pour Google, et les
sorties de `mimo` restent intactes avec un autre juge. 41 tests passés sur les deux fichiers de la
story. La suite complète reste à jouer par la CI de la PR avant fusion.
