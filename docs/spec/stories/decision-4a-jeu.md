# Story 4a — Jeu `decision-fr` : schéma, tirage, variantes

Piste décision, décisions 9 à 12 (`docs/spec/fiche-piste-decision.md`). Contrats : `docs/spec/contrat-decision.md`, § 2 (AD-20). C'est la première story du run : 3a, 4b et 4c lisent ce qu'elle définit.

## Ce qui ne bouge pas

- `qb.question/1`, `USAGES`, `build-set`, set-v1 à set-v3 et leurs index : rien ne change. Un test fige l'empreinte de set-v3.
- Les questions privées ne vivent que sous `$QUALITY_BENCH_DATA/private/` (`SOURCES.md`). Aucune question privée dans `tests/` : les tests utilisent des items inventés.

## Ce qui change

1. `decision/items.py` : schéma JSON `qb.decision_item/1` (contrat § 2 ; ici et non dans `common/schemas.py`, exception d'AD-20), contrôle des `group` privés opaques (`<source>/<numéro>`), `validate_item()`, `item_hash()` et `target_hash()` (AD-4), lecture du YAML privé `decision-fr.yaml` (forme ci-dessous), et refus en code 2 qui nomme l'item et le champ.
2. `decision/split.py` : tirage calibration/test **par groupe**, stratifié par `decision_type`, avec la graine du YAML de jeu (40/60, à ± 1 groupe près par strate).
3. `decision/variants.py` : `no_accents`, `en_labels` et `injection` (contrat § 2), sur les items `test` seulement. Phrases d'injection versionnées dans `decision/injections.yaml`, inventées et génériques. La mauvaise option est tirée avec la graine.
4. `decision/set_builder.py` et la commande `build-decision-set --set decision-fr-v1` :
   - le YAML de jeu (`slm_quality_bench/sets/decision-fr-v1.yaml`) liste les sources : `{source, count, per_type?, file?}` ;
   - écritures sous `data/quality_bench/decision-sets/<set>/` : `items.jsonl` (base et variantes) et `build.log`, avec le sha256 des fichiers privés seulement ;
   - écriture sous `benchmarks/quality/decision-sets/<set>/` : `index.jsonl` (champs publiés du contrat) et `manifest.json` (graine, empreinte du jeu, comptes par source, type, partie et variante, fichiers d'entrée **publics** avec leur sha256).
5. Registre des sources de décision (`decision/sources.py`) : slug, licence, privé, `cloud_ok` par défaut, producteur et `contamination` (contrat § 2). 4b y ajoute ses importeurs ; 4a n'enregistre que `decision-fr` (privé, maison).
6. Docs : `SOURCES.md` (section décision, format du YAML privé), REVIEW §1 (`build-decision-set` peut écrire sous `benchmarks/quality/`), `__main__` et aide.

Forme d'une entrée du YAML privé : `id`, `group`, `decision_type`, `generated` (booléen : vrai pour les questions rédigées par un modèle, ce qui donne `cloud_ok`), `state`, puis `questions`, sous la forme du contrat sans `split` ni `variant`.

## Critères d'acceptation

- Étant donné un YAML de jeu et des items valides, quand on lance `build-decision-set` deux fois, alors `items.jsonl`, `index.jsonl` et `manifest.json` sont identiques octet pour octet.
- Étant donné deux items du même `group`, quand on tire les parties, alors ils tombent dans la même partie.
- Étant donné un item `test` avec `label_en` partout, quand on construit les variantes, alors il en sort trois, avec `origin` = l'id d'origine, le même `group` et le même `split`. Sans `label_en`, `en_labels` est sautée et comptée dans le manifeste.
- Étant donné un item `calib`, alors aucune variante n'est produite.
- Étant donné une question `choice` à 21 options, ou un `score` à 11 niveaux, alors refus en code 2 avec l'id.
- Étant donné un item privé non généré, alors `cloud_ok: false` ; un item public a toujours `cloud_ok: true`.
- `index.jsonl` ne contient que les clés publiées du contrat (test qui compare l'ensemble exact des clés), et aucune valeur d'un item privé n'y reprend un fragment de son `state`, de ses consignes ou de ses libellés (test sur items inventés aux textes reconnaissables).
- Étant donné un item privé dont le `group` n'est pas de la forme `<source>/<numéro>`, alors refus en code 2.
- L'empreinte de set-v3 et `build-set` restent inchangés (test de non-régression).

## Fichiers touchés

`slm_quality_bench/decision/{__init__,items,split,variants,set_builder,sources}.py`, `decision/injections.yaml`, `sets/decision-fr-v1.yaml`, `__main__.py`, `questions/SOURCES.md`, `REVIEW.md`, `tests/test_decision_items.py`, `tests/test_decision_set.py`.

## Tests à réaligner

Aucun test existant n'est touché, sauf celui de l'aide de `__main__` s'il liste les commandes.
