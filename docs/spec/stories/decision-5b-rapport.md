# Story 5b — Rapport « décider ou rédiger »

Piste décision. Elle vient après la story 5a (`decision_summary.json`). Le code peut avancer pendant la campagne (story 6), sur un résumé simulé. Le rendu final vient après la campagne.

## Ce qui ne bouge pas

- Les rapports, exports et `qb.results/1` existants : rien ne change pour les campagnes de génération (test de non-régression sur un rapport figé).
- `benchmarks/quality/` n'est écrit que par les commandes (REVIEW §1) : ici `report`, étendu.
- Aucun texte de question ni de réponse publié. Les chiffres viennent seulement de `decision_summary.json` et de `decision_scores.jsonl`.

## Ce qui change

1. **`report/decision.py`** :
   - `report --campaign <c>` reconnaît une campagne `kind: decision` ;
   - il écrit `benchmarks/quality/<c>/` : `report.md`, `decision_summary.json` (copie validée) et un graphique SVG par type de décision (courbe couverture/justesse du meilleur modèle de décision, son témoin au hasard et la justesse du SLM seul), avec les fonctions de `report/charts.py`.
2. **Contenu de `report.md`, en français clair, pour un lecteur non spécialiste :**
   - **En bref** : pour chaque type de décision bureautique, la réponse à la question 2 :
     - « un modèle de décision local de X Mo suffit » ;
     - « l'aiguillage fait gagner Y % du temps sans perte » ;
     - « le SLM seul reste préférable ».
   - **Tableau des paires** : seuil, part traitée seule, justesse combinée, témoin, latence et mémoire.
   - **Plafond en ligne** : Gemini Decision 2, avec la date de la mesure, la mention « préversion, nom non daté » et l'écart entre ses deux rejeux. Il est mesuré sur les items `cloud_ok` seulement, ce qui doit être dit.
   - **Décider ou rédiger** : même question, réponse rédigée (score de `full-20261018`) contre décision.
   - **Robustesse** : sans accents, libellés anglais, injection.
   - **Méthode et réserves** : seuils réglés sur la partie de calibration, témoin au hasard, tranche `massive-fr` probablement vue à l'entraînement, licence LFM (d1) « usage personnel » (décision 3), français non déclaré pour Kev-4B.
3. **Page des collègues** (gabarit hors dépôt `data/quality_bench/rapport-collegues/`) : une section « Décider ou rédiger », rendue depuis `decision_summary.json`, dans la charte de la page validée le 26/10. **La publication de l'artifact public revient à Anaël** : l'agent prépare le fichier et attend son accord avant toute mise à jour de la page partagée.
4. **Docs** : `docs/spec/fiche-piste-decision.md` (section « Résultats des stories 3 à 5 »), CHANGELOG et note de version, si une version est publiée (projet `ai-portfolio` : proposer une version mineure à Anaël).

## Critères d'acceptation

- Étant donné un `decision_summary.json` simulé à 2 types et 2 paires, quand on lance `report`, alors `report.md` contient un verdict par type, le tableau des paires et la date de la mesure Gemini, et il est identique octet pour octet d'un lancement à l'autre.
- Étant donné un résumé sans Gemini, alors la section du plafond dit « non mesuré », sans erreur.
- `report.md` ne contient aucune chaîne venant d'un `state` ou d'un libellé d'item (test sur des items simulés aux libellés reconnaissables).
- Le rapport d'une campagne de génération existante reste identique (test de non-régression).

## Fichiers touchés

`report/{decision,commands}.py`, `report/charts.py` (une fonction de courbe si elle manque), `tests/test_report_decision.py`, `docs/spec/fiche-piste-decision.md`, `CHANGELOG.md`.

## Points d'attente humaine

Publication de la page des collègues et version publiée.

## Réalisation (revue)

Points 1, 2 et 4 faits ; le point 3 (page des collègues, artifact public) n'est pas touché : il attend l'accord d'Anaël.

Décisions hors fiche, à relire :

- **Pas d'import de `decision/`** : `report/decision.py` redit les chemins et les étiquettes de schéma (un test les compare à `decision/`), car `decision/` atteint `ollama/` et `llamacpp/`, interdits à `report/` (test de graphe existant).
- **Détection** : un manifeste sous `decision-campaigns/<c>/` (et non le YAML), puis `decision_summary.json` et `decision_scores.jsonl` obligatoires (code 1 sinon, rien n'est écrit). `--partial`, `--aa-date` et `--common-min-coverage` sont sans effet sur ce chemin.
- **Verdict par type** : une phrase par (tranche, type, y compris « tous types »), tirée de la meilleure paire ; meilleur verdict, puis, pour « la décision suffit seule », le modèle le plus léger en mémoire.
- **Taille « X Mio »** : pic moins base mesurés (carte sur GPU, RAM sur processeur), en Mio et non en Mo ; omise si non mesurée.
- **Graphique** : le résumé ne porte que le point retenu, pas la courbe complète (aucun champ ajouté à `qb.decision_summary/1`). Le SVG trace donc la droite du témoin au hasard, le SLM seul, le point de la cascade et la borne de l'oracle. Une vraie courbe demanderait un champ facultatif en 5a. *Fait en revue (passe 1) : champ facultatif `test.curve`, voir `## Revue`.*
- Section « Chaque modèle seul » ajoutée (lue dans `decision_scores.jsonl`, partie de test, tous types).
- Non-régression : le `report.md` d'une campagne de génération a la même empreinte avant et après (valeur écrite en dur dans le test).

## Revue

### Passe 1 (2026-12-16, SHA revu 01ea5dd, CI verte)

Base à jour (`origin/main` = 9c5f30b, aucun écart). Décision de l'orchestrateur faite : champ facultatif `test.curve` par paire (`stats/selective.py` `cascade_curve`, écrit par `decision/scoring.py`, tracé par `report/charts.py` `coverage_chart` ; contrat § 5). Principe appliqué aux textes : le rapport ne dit pas plus que ce que la statistique établit.

- Important · high · second avis 2 · corrigé · « l'aiguillage fait gagner Y % du temps sans perte » : le verdict « aiguillage utile » établit seulement « témoin battu, pas significativement pire que S (Holm) ». Phrase : « fait gagner en moyenne Y % du temps ; significativement mieux que le témoin au hasard, sans écart de justesse significatif avec le SLM seul au seuil de 5 % après correction de Holm (écart, IC à 95 %) », ou « justesse supérieure, de façon significative » si `p_holm` < 0,05 et écart > 0.
- Important · medium · second avis 3 · corrigé · « améliore la justesse » (aiguillage sans gain de temps) non établi : remplacé par la même comparaison au témoin et au SLM seul.
- Important · medium · second avis 4 · corrigé · « sans perte face à S » pour « la décision suffit seule » : la règle est une borne basse de D − S au-dessus de −2 points ; phrase « sa justesse reste à 2 points au plus sous celle de S (écart, IC à 95 %) ».
- Important · medium · second avis 1, requalifié · corrigé · Faux tel qu'énoncé : `pairs`, robustesse, plafond et décider-ou-rédiger de 5a ne portent que `private` et `public`, donc ni « En bref » ni les graphiques n'incluent la tranche contaminée. Défaut réel voisin : la méthode affirmait la tranche « publiée à part » alors qu'elle n'était publiée nulle part. Ajout de la section « À part : sources probablement vues à l'entraînement » (lue dans `decision_scores.jsonl`), méthode réécrite ; sonde `massive-fr` dans le test.
- Nit · medium · second avis 5 · corrigé · « En bref » dit « meilleure de N paires comparées » (ou « seule paire comparée ») et rappelle que les tests de chaque paire sont corrigés du nombre total de paires (Holm sur toutes les paires, `pairs_summary`).
- Nit · low · second avis 6 · corrigé · réserves d1 (LFM) et Kev-4B imprimées seulement si un identifiant `d1-`/`d1:` ou `kev-4b` figure dans la campagne (`family_reserves`).
- Nit · low · second avis 7 · corrigé · section « Lexique » (aiguillage, témoin, oracle, IC à 95 %, Holm, Brier, McNemar).
- Nit · low · second avis 8 · corrigé · le test de non-dérive compare aussi `CONTAMINATED`, les clés de tranches et de variantes (`variants.VARIANT_NAMES`).
- Nit · low · second avis 9 · rejeté · `clean()` de `score-decisions` écrit `null` pour `nan`, et `fr_percent(None)` rend « — » : aucun « nan % » possible.
- Complexité : 0 constat ; `cascade_curve` en O(n log n) par paire (sommes cumulées, recherche dichotomique), 50 points au plus.
- Tests : `test_stats_selective.py` (courbe à valeurs en dur, échantillonnage, bornes), `test_decision_scoring.py` (courbe de la paire), `test_report_decision.py` (phrases ROUTING et ALONE en dur, sonde `massive-fr`, réserves, graphique avec et sans courbe identique à l'ancien) ; non-régression du rapport de génération inchangée.
