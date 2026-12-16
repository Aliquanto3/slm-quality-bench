# Story 5a — Mesures, seuils et aiguillage simulé (`score-decisions`)

Piste décision, question 2 de la fiche : quand appeler un modèle de décision local plutôt qu'un SLM ? Contrats : `docs/spec/contrat-decision.md`, § 3 et 5. Elle vient après les stories 3a et 4a, et peut se faire en même temps que 3b (lignes au même format).

## Ce qui ne bouge pas

- `stats/` n'importe rien du paquet (AD-17) : fonctions pures, avec des listes et des tableaux en entrée. `decision/` importe `stats/` (AD-20).
- Les seuils se règlent **seulement** sur `split: calib` et se mesurent **seulement** sur `test` (XDecideBench, arXiv 2611.01370 : un seuil réglé ailleurs dérape en français).
- Aucun texte de question ni de réponse dans les sorties.
- Les fonctions existantes sont réutilisées, sans copie : `paired_bootstrap_ci` (`stats/bootstrap.py`), `holm` (`stats/multiple.py`), `discordant_counts` et `mcnemar_exact` (`stats/mcnemar.py`).

## Ce qui change

1. **`stats/decision.py`**, fonctions pures, calculées **par question** :
   - **justesse** : l'option de plus forte probabilité ; en cas d'ex æquo, chaque option à égalité compte pour 1/(nombre d'ex æquo), si bien qu'un modèle uniforme vaut exactement 1/k ;
   - **justesse corrigée du hasard** `(s − r)/(1 − r)`, avec r = 1/k **de chaque question** (k = son nombre d'options), moyennée ensuite ;
   - **justesse équilibrée** pour `noul` ;
   - **pour `score`** : erreur absolue moyenne sur les rangs, et justesse exacte ;
   - **Brier multiclasse** ;
   - **probabilité donnée à la bonne option**.
2. **`stats/selective.py`** :
   - **courbe couverture/justesse** ; confiance = probabilité de l'option choisie ;
   - **seuil réglé sur `calib`**, pour chaque paire (modèle de décision D, SLM de repli S) et chaque type : on parcourt les seuils candidats (les confiances distinctes de D sur `calib`) et on retient **la plus grande couverture** telle que la justesse combinée de la cascade, sur `calib`, soit au moins celle de S seul, **avec au moins 30 cas acceptés**. Si aucun seuil ne convient, le seuil est 1 (tout est renvoyé) ;
   - **cascade** au seuil retenu, mesurée sur `test` :
     - couverture et justesse combinée (D au-dessus du seuil, S en dessous) ;
     - latence moyenne : celle de D pour tous les cas, plus celle de S pour les cas renvoyés ;
     - mémoire : pics additionnés, les deux modèles restant chargés ;
   - **témoin au hasard**, à la même couverture c : espérance exacte `c·justesse_D + (1 − c)·justesse_S`, calculée sur les mêmes items du `test` ;
   - **borne de l'oracle** : renvoi des seuls cas où D se trompe et S a raison ;
   - **écarts appariés** (cascade − témoin, cascade − S seul) : `paired_bootstrap_ci` rééchantillonné **par `group`**, avec la graine de la campagne. Les p-values de toutes les paires et de tous les types sont corrigées par `holm`.
3. **Verdict par paire et par type** (seuil de 5 % après correction de Holm) :
   - **« la décision suffit seule »** : couverture ≥ 0,95 au seuil retenu, et l'intervalle apparié de (D seul − S seul) a sa borne basse au-dessus de −2 points ;
   - **« aiguillage utile »** : la cascade bat le témoin (écart significatif) et n'est pas significativement moins juste que S seul ;
   - **« le SLM seul »** : dans les autres cas ;
   - **« non concluant »** : moins de 30 cas acceptés sur `test`, ou un type sans item `calib`.
4. **`decision/scoring.py`**, commande `score-decisions --campaign <c> [--compare-campaigns <c1,c2…>]`. Elle lit les items (4a), `decisions.jsonl` et `memory.jsonl`, et écrit dans le dossier de la campagne :
   - `decision_scores.jsonl` : une ligne par (modèle, appareil, type, variante, partie), avec toutes les mesures, n et IC ;
   - `decision_summary.json`, avec :
     - les paires, seuils, verdicts, cascade, témoin, oracle, gains de latence et de mémoire ;
     - la **robustesse** : écart apparié entre `base` et chaque variante, avec McNemar exact ;
     - le **plafond** : Gemini sur les items `cloud_ok` seulement, avec les lignes `blocked` comptées fausses et la couverture publiée à côté ; les locaux sont recalculés sur **le même sous-ensemble** pour la comparaison ; date, `model_reported`, écart entre le rejeu du début et celui de la fin ;
     - **décider ou rédiger** : pour les items convertis (`origin_question_id`), pour chaque SLM, le score de rédaction en piste `think_off` dans la première des campagnes de `--compare-campaigns` qui l'a mesuré sur set-v3, sinon « non mesuré » (cas attendu : LFM 2.5 2,6 B, mesuré en `think_on` seulement) ; comparé à sa décision et à celle des modèles de décision, sur les mêmes questions ;
     - la **latence** : p50 et p95 en mode `single` et `all`, sur GPU et sur processeur.
5. **Tranches publiées à part :** une source dont le registre indique `contamination: likely` n'entre jamais dans un chiffre de tête, et le cœur privé et le public ne sont jamais mêlés dans un même chiffre.
6. **La commande** est déclarée dans `decision/scoring.py` (`SCORE_DECISIONS`), et non dans `decision/commands.py`, que 3b modifie en même temps.

## Critères d'acceptation

- Étant donné des probabilités inventées où D a raison au-dessus de 0,8 et tort en dessous, et S juste à 70 %, alors le seuil réglé sur `calib` vaut au plus 0,8, et sur `test` la cascade bat le témoin avec un écart significatif.
- Étant donné un D aussi bon que S partout, alors la couverture vaut 1 et le verdict est « la décision suffit seule ».
- Étant donné moins de 30 cas acceptés à tous les seuils, alors le seuil vaut 1 et le verdict est « non concluant ».
- Étant donné un modèle uniforme sur des `choice` de 2, 5 et 10 options, alors justesse = 1/k et justesse corrigée = 0 ; un modèle parfait donne 1.
- Étant donné une ligne `error`, alors elle est exclue et comptée à part. Étant donné une ligne `blocked` de Gemini, alors elle compte fausse et la couverture baisse d'autant.
- Étant donné un SLM sans ligne `think_off` dans les campagnes de comparaison, alors « décider ou rédiger » dit « non mesuré » pour lui, sans erreur.
- Aucune fonction de `stats/` n'importe le paquet (test d'import existant étendu).
- Deux lancements de `score-decisions` donnent des sorties identiques octet pour octet.

## Fichiers touchés

`stats/{decision,selective}.py`, `decision/scoring.py`, `__main__.py` (une ligne), `tests/test_stats_selective.py`, `tests/test_stats_decision.py`, `tests/test_decision_scoring.py`.

## Tests à réaligner

Le test du sens des imports de `stats/`.

## Réalisation (revue)

Décisions hors fiche, à relire :

- **Source des scores de rédaction** : `grading.jsonl` des campagnes de `--compare-campaigns` (lecture seule, sans importer `grading/`) : lignes `ok` de piste `think_off`, clé `campagne|tag|piste|question|graine`, moyenne sur les graines ; le SLM est reconnu par son `tag` de manifeste (sinon son identifiant). Premier campagne qui a une ligne pour au moins un item converti du SLM.
- **Lecture du manifeste** : modèles, jeu et graine viennent de `manifest.json` de la campagne, pas du YAML (`load_decision_campaign` refuse encore `slm_probs`, story 3b).
- **Test et p-values** : la p-value d'un écart vient du test apparié groupé de `stats/mcnemar.py` (`paired_difference`, `paired_test`) ; l'IC vient de `paired_bootstrap_ci`. Holm est appliqué séparément à (cascade − témoin) et à (cascade − S seul), sur toutes les paires, tranches et types.
- **Verdict** : un seuil qui n'a pas ≥ 30 cas acceptés à aucun niveau (ou un type sans `calib`) est « non concluant » ; si ≥ 30 cas sont atteignables mais qu'aucun seuil n'égale S seul sur `calib`, c'est « le SLM seul » (et non « non concluant »).
- **Tranches** : `private`, `public`, `contaminated` (source `likely`, ou source publique absente du registre) ; les paires, la robustesse et le plafond ne portent que sur `private` et `public`. Type `*` = tous les types d'une tranche. Paires par appareil (D et S sur le même appareil).
- Latence par unité = latence de la ligne `all` / nombre de questions ; mémoire : somme des pics et des pics moins la base. Lignes `context_exceeded` exclues et comptées comme les `error`.
- Schémas nouveaux `qb.decision_scores/1` et `qb.decision_summary/1` (étiquette seulement, pas de JSON Schema publié).

## Revue

### Passe 1 (2026-12-16, SHA revu 72b207f, CI absente au moment du jugement : run de 7aae257 en cours, celle du correctif à suivre)

Branche fusionnée avec `origin/main` (story 4b, 8cc68c5) avant le jugement : conflit d'une ligne dans `__main__.py`, les deux commandes gardées (`FETCH_DECISION`, `SCORE_DECISIONS`).

- **Important**, medium, second avis 1 — corrigé : « décider ou rédiger » mêlait les items `private` et `public` dans une même justesse (fiche, point 5). Un enregistrement par (SLM, appareil, tranche), champ `slice` ajouté ; test `test_decide_or_write_never_mixes_private_and_public` (privé juste à 1,0, public à 0,0 ; mêlé, on aurait 0,5).
- **Important**, medium, second avis 2 — corrigé : Brier, probabilité de la bonne option et erreur de rang ignoraient les unités `blocked`, ce qui flattait un modèle qui se fait bloquer (contrat § 3). Une unité `blocked` est désormais une réponse fausse et sûre d'elle : Brier 2, probabilité 0, pire écart de rang ; couverture et `n_answered` publiés à côté. Test : Gemini 30 réponses et 10 blocages → Brier 0,50375, probabilité 0,7125.
- **Nit**, low, second avis 3 — rejeté : la division `wall_s / len(qids)` est dans la boucle sur `qids`, donc jamais par 0.
- **Nit**, low, second avis 4 — corrigé : un `manifest.json` qui n'est pas du JSON sortait en code 2 (« Lancement refusé ») ; il sort en code 1 (`ScoringError`). Test `test_unreadable_manifest_is_an_error_exit`.
- **Nit**, low, second avis 5 — rejeté, déjà documenté (« Réalisation ») : le p (test z groupé, puis Holm) sert au verdict « aiguillage utile », l'IC bootstrap au verdict « suffit seule » et à l'affichage ; le bootstrap ne donne pas de p, et un IC non corrigé ne se compare de toute façon pas à un p corrigé par Holm.
- **Important**, medium, CI de branche (hors second avis) — corrigé : `scoring.py` importait `stats.multiple` au chargement ; `statsmodels` y tire `pandas` puis `pyarrow`, si bien que la CLI entière les chargeait (`test_cli_loads_without_network_libraries` rouge). `holm` est importé dans `pairs_summary`.
- Décision d'Anaël du 2026-12-16, transmise par l'orchestrateur (« Garde-la pour la latence, sors-la de la justesse du tri ») — appliquée : la `q2` des items `email_triage` ne crée plus d'unité de justesse (`EXCLUDED_FROM_ACCURACY`), le temps de la ligne `all` est réparti sur les questions mesurées, la latence des lignes est inchangée ; champ `excluded_from_accuracy` du résumé ; contrat § 5. Test `test_triage_secondary_question_is_out_of_accuracy_but_in_latency`.
- Complexité : 0 constat (une seule passe par lot de sorties ; `tune_threshold` en O(n log n)).
