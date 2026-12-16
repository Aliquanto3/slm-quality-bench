# Story 4c — 800 questions privées bureautiques (mixte, relecture humaine)

Piste décision, décisions 10, 12 et 15. Contrats : `docs/spec/contrat-decision.md`, § 2. Elle vient après la story 4a (format du YAML privé et `validate_item`). C'est surtout du contenu : le code se limite à un guide versionné et à un script de vérification.

## Ce qui ne bouge pas

- Aucune question, réponse ni extrait dans le dépôt, une PR, un journal versionné ou un message de commit (REVIEW §1). Le dépôt ne reçoit que le guide, le script et des comptes agrégés.
- Rien ne part chez Google dans cette story. `mimo` reçoit les items pour vérification (décision 10).
- **Avant le premier envoi :** relire les conditions d'usage de l'API MiMo. Si elles permettent l'entraînement sur les entrées, arrêt et question à Anaël.

## Ce qui change

1. **`docs/spec/guide-decision-fr.md`**, versionné et sans exemple réel. On y trouve :
   - les quatre types, avec leurs options fixes :
     - tri de courriels (`choice`, 5 actions) ;
     - routage vers un service (`choice`, 8 services) ;
     - urgence (`score`, 4 niveaux) ;
     - hameçonnage ou injection (`noul`) ;
   - une question `noul` auxiliaire par item (« Le message demande-t-il une action de ma part ? »), pour avoir des requêtes à plusieurs questions ;
   - les axes de variété : secteur, registre, longueur de 80 à 600 mots, fautes de frappe, pièges (un mot-clé trompeur, une demande implicite) ;
   - l'équilibre : réponses `noul` entre 45 et 55 % de vrai, clés de `choice` réparties à ± 5 points ;
   - les `label_en` des options ;
   - les interdits : aucune personne ni entreprise réelle, aucune donnée personnelle réelle, aucune réponse lisible telle quelle dans l'état.
2. **Rédaction par Opus**, par lots de 25, dans `$QUALITY_BENCH_DATA/private/decision-fr.yaml`, avec `generated: true`. 200 items par type, plus une réserve de 10 % pour remplacer les items rejetés. Chaque lot passe `validate_item` et le contrôle d'équilibre.
3. **`docs/mesures/decision-fr-redaction/verifier_mimo.py`** :
   - `mimo` reçoit chaque item sans la réponse et rend son choix (prompt fixe, température la plus basse permise). Le client vient de `judge/mimo.py` (`make_client`), sans nouveau code d'appel (contrat § 1) ;
   - le script écrit sous `data/quality_bench/review/decision-fr/` : `desaccords.md` (items où `mimo` et l'auteur diffèrent) et `echantillon.md` (10 %, soit 80 items, tirés par type avec la graine, désaccords exclus) ;
   - plafond de coût de 2 $, clé par `MIMO_API_KEY`.
4. **Arbitrage des désaccords** (Opus, puis Anaël) : Opus propose une correction ou un retrait, avec une ligne de motif, puis Anaël tranche dans `desaccords.md`.
5. **Relecture de l'échantillon par Anaël** (environ 1 h) : une case par item (juste, réponse fausse, ambigu). Si plus de 10 % sont rejetés, arrêt : le guide est révisé avec Anaël avant de reprendre.
6. **README des agrégats** (`docs/mesures/decision-fr-redaction/README.md`) :
   - comptes par type ;
   - taux de désaccord avec `mimo` ;
   - taux de rejet à la relecture ;
   - coût, date ;
   - aucun sha256 du fichier privé (il ne va que dans `build.log`, hors dépôt, `SOURCES.md`) ;
   - rappel de sauvegarde hors machine (`SOURCES.md`).

## Critères d'acceptation

- Étant donné le fichier privé final, quand on lance `build-decision-set`, alors 800 items `decision-fr` sont valides, à raison de 200 par type, tous `cloud_ok: true`.
- L'équilibre des réponses respecte les bornes du guide (contrôle du script, comptes dans le README).
- Chaque désaccord avec `mimo` porte une décision d'Anaël, et l'échantillon de 80 items est relu, avec un taux de rejet de 10 % au plus.
- `git grep` d'un échantillon de 20 états privés tirés au hasard ne trouve rien dans le dépôt (vérification locale, non versionnée).

## Fichiers touchés

`docs/spec/guide-decision-fr.md`, `docs/mesures/decision-fr-redaction/{verifier_mimo.py,README.md}`. Données hors dépôt : `private/decision-fr.yaml` et `review/decision-fr/`.

## Points d'attente humaine

Arbitrage des désaccords, relecture de l'échantillon, et révision du guide si le taux de rejet dépasse 10 %. Le run continue en attendant sur les autres stories.
