# Story 4b — Sources publiques et conversion des questions fermées de set-v3

Piste décision, décisions 9 et 11. Contrats : `docs/spec/contrat-decision.md`, § 2. Elle vient après la story 4a (registre des sources et `build-decision-set`).

## Ce qui ne bouge pas

- `fetch`, ses importeurs et `questions/` : rien n'est modifié. Les importeurs de décision vivent sous `decision/importers/`, avec leur commande `fetch-decision --source <slug>`. Ils réutilisent les fonctions de téléchargement et d'épinglage de `questions/importers/` (`decision` → `questions` est permis, l'inverse non, AD-20).
- set-v3, ses fichiers privés et son index : lecture seule.
- Tests sans réseau, avec des échantillons inventés de quelques lignes.

## Ce qui change

1. **Questions écrites des députés** (source `qe-an-ministere`, Licence Ouverte 2.0, publique) :
   - importeur depuis l'open data de l'Assemblée nationale, avec archive et révision épinglées (URL, date, sha256) ;
   - `choice` « À quel ministère cette question écrite est-elle adressée ? » : 10 options, la bonne et 9 autres tirées avec la graine ;
   - libellés des ministères normalisés par une table versionnée (FR et EN) ;
   - le texte nomme souvent le destinataire (« attire l'attention de M. le ministre de l'intérieur… ») : cette mention est retirée par une règle versionnée, et un item où un libellé de ministère reste dans l'état est sauté et compté ;
   - `decision_type: ministere`, `group` = la législature et le ministère d'origine, pour qu'une même affaire ne soit pas dans les deux parties.
2. **MASSIVE fr-FR** (source `massive-fr`, CC-BY-4.0, publique, `contamination: likely` dans le registre) :
   - lignes prises dans la partie `test` **de MASSIVE**, révision Hugging Face épinglée. Le banc les répartit ensuite en `calib` et `test` comme toute source (4a), avec `group` = l'identifiant d'énoncé de MASSIVE ;
   - `choice` sur le **scénario** (18 options, sous les 20 permises), avec libellés FR et EN versionnés ;
   - `decision_type: intention`.
3. **DecisionBench core-fr** (source `decisionbench-fr`) :
   - commit du dépôt épinglé ;
   - **vérifier d'abord** que la licence MIT couvre les données de `src/bench/core/`. Sinon, la source va dans `REFUSED` de `SOURCES.md` avec le motif, et la story continue sans elle ;
   - questions converties telles quelles (`noul`, `choice`, `score`), celles à plus de 20 options sautées et comptées ;
   - `decision_type: bench`.
4. **Conversion des questions françaises de set-v3** (`decision/convert_set.py`, `origin_question_id` renseigné) :
   - `oneruler-fr-niah` et `oneruler-fr-none` → `noul` « La réponse à la question figure-t-elle dans le texte ? » (`decision_type: abstention`, MIT, publique) ;
   - `abstention-fr` → `noul` « Le texte fourni permet-il de répondre ? » (privée, `cloud_ok: false`). Si toutes les réponses tombent du même côté, le signaler dans le journal ;
   - `tools-fr` → `choice` « Quel outil appeler en premier ? » parmi les outils déclarés, au plus 20 (privée, `cloud_ok: false`) ;
   - items de plus de 6 000 tokens estimés sautés et comptés : les modèles de décision tournent à 8 192 de contexte.
5. `sets/decision-fr-v1.yaml` : environ 100 questions écrites, 100 MASSIVE, DecisionBench (selon la licence) et toutes les conversions admissibles.
6. Docs : `SOURCES.md` (une ligne par source, licence, révision, commande `fetch`).

## Critères d'acceptation

- Étant donné un échantillon inventé au format de chaque source, quand on importe, alors les items sont valides (`validate_item`), avec la licence, `private` et `cloud_ok` attendus.
- Étant donné une question écrite, alors la bonne option figure parmi les 10, et la position de la bonne réponse suit la graine (pas toujours `A` : test sur 100 items).
- Étant donné une question écrite qui commence par « attire l'attention de Mme la ministre de la culture », alors l'état ne contient plus « culture » comme destinataire, ou bien l'item est sauté et compté.
- Étant donné une question de `tools-fr` simulée, alors `origin_question_id` vaut son id set-v3 et `cloud_ok` est faux.
- Étant donné un item converti de plus de 6 000 tokens, alors il est sauté et compté dans le manifeste.
- `fetch-decision` épingle la révision et le sha256 de chaque source ; un second lancement ne retélécharge rien.
- Aucun texte public importé dans le dépôt : seuls les index et manifestes sous `benchmarks/quality/decision-sets/` (règle de 4a).

## Fichiers touchés

`decision/importers/{__init__,qe_an,massive_fr,decisionbench_fr,commands}.py`, `decision/{convert_set,sources}.py`, `__main__.py` (une ligne, `fetch-decision`), `decision/labels/*.yaml` (tables FR/EN), `sets/decision-fr-v1.yaml`, `questions/SOURCES.md`, `tests/test_decision_sources.py`, `tests/test_decision_convert.py`.

## Tests à réaligner

Aucun : `fetch` et `questions/importers/` ne changent pas. Test du sens des imports : `questions/` n'importe pas `decision/`.
