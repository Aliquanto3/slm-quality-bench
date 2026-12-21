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

## Revue

### Passe 1 (2026-12-16, SHA revu 1d9451f, CI verte)

Base à jour (`origin/main` = fdea5d1, pas de rebase). Tests ciblés : `test_decision_items`, `test_decision_set`, `test_set_builder`, `test_paths` (132 réussis) ; ruff, black et isort propres.

- Important · medium · reviewer (second avis n°6) · corrigé · `decision_type` était un texte libre de 1 à 64 caractères, publié dans `index.jsonl` et dans le manifeste : un type rédigé dans le YAML privé fuyait dans le dépôt public (reproduit avec un type en clair, accepté puis publié tel quel). Le type doit maintenant être un identifiant `[a-z][a-z0-9_]{0,31}` (tous les types de 4b et de 4c sont conformes) ; le refus sort en code 2 sans citer la valeur (test `test_free_text_decision_type_exit_code_2`) ; `SOURCES.md` réaligné.
- Nit · low · second avis n°1 · corrigé · `decision-fr-v1.yaml` : `count: 200` → 800, avec `per_type` à 200 pour chacun de `email_triage`, `routing`, `urgency` et `phishing` (guide 4c ; la réserve de 10 % n'est pas tirée). Vérifié sur 880 items inventés : 200 par type, 320 `calib` et 480 `test`, en 1,4 s. Le test du YAML livré fige le compte et `per_type`.
- Nit · low · reviewer (complexité) · corrigé · la détection des identifiants en double (`load_private_entries`, `assemble`) faisait `ids.count` dans une boucle, soit O(n²) ; elle passe par `Counter`, en O(n). Complexité : 1 constat.
- Nit · low · second avis n°2 · laissé · la non-régression de set-v3 compare le manifeste versionné à une empreinte écrite en dur, sans relancer `build-set` : celui-ci exige les jeux téléchargés, absents des tests. `test_set_builder.py`, inchangé et vert, couvre `build-set`.
- Nit · low · second avis n°3 · laissé · la fixture `private_set` remplace `read_config` pour éviter d'écrire un YAML de jeu dans le paquet ; la lecture du vrai YAML est testée à part (`test_shipped_set_config_is_valid`).
- Nit · low · second avis n°4 · laissé · `en_labels` garde la description française quand `description_en` manque. Ce comportement est documenté dans la docstring de `variants.py` ; à revoir en 3b si la langue mêlée gêne.
- Nit · low · second avis n°5 · laissé · la docstring d'`est_tokens` annonce le saut des items de plus de 6 000 tokens : il revient à la campagne (3b), pas au jeu.
- Nit · low · reviewer · laissé · le `group` d'un item public n'est pas tenu au préfixe `<source>/` du contrat (les tests de 4a utilisent `grp-3`) : à imposer en 4b si deux sources publiques risquent de partager un nom de groupe.
- Rejeté · second avis n°7 · `item_hash` publié hache l'état : c'est ce qu'impose le contrat (AD-4) ; une empreinte ne révèle pas le texte.
