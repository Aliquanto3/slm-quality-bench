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
