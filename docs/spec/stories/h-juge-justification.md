# Story H — Juge à justification `opus-rationale` (demande d'EvalDojo)

Demande d'EvalDojo du 2026-12-20 (`docs/deferred-work.md`, « Demande d'EvalDojo : contenu des
verdicts ») : sa visionneuse de verdict affiche, pour chaque verdict importé du pilote, le prompt
envoyé au juge, la justification du juge et la version de modèle servie. Le banc ne conserve
aujourd'hui ni le prompt, ni de justification (les juges LLM répondent `{"verdict": booléen}`), ni
la version renvoyée par l'API. **Décision d'Anaël du 2026-12-20 :** un juge distinct, lancé sur le
seul pilote par l'API Anthropic ; `opus` reste le juge des campagnes. Seuils inchangés (0,95 et
5 pts).

## Ce qui ne bouge pas

- `opus`, `opus-replay`, `haiku`, `haiku-replay`, `mimo` : gabarit (`LLM_SYSTEM`, `LLM_USER`),
  `VERDICT_SCHEMA`, `config_hash` et `prompt_template_hash` identiques. Valeurs à figer en dur
  dans un test : `prompt_template_hash("anthropic_batch")` =
  `a54d1b89ead09710cd9ef599c610c29c43c59cb629bf1cd99dc86548138788f6` et `config_hash` d'`opus` =
  `5c32f34b516aa8ad320ab03725aea22cfaa4102ec3c15b071cd82e988b1fcf0d` (relevés sur
  `judgment-opus/manifest.json` du pilote).
- Les juges existants écrivent toujours `qb.judgment/1` ; leurs dossiers ne sont jamais réécrits.
- Juge cloud : questions privées refusées avant tout envoi (`check_private`, AD-15),
  `--max-cost-usd` respecté, lots Message Batches et reprise (AD-12, AD-16) inchangés.
- Aucun texte de question ni de réponse dans un message d'erreur ou un journal.

## Choix techniques (consignés, non soumis à arbitrage)

1. **Verdict d'abord, justification ensuite.** Sortie structurée
   `{"verdict": booléen, "rationale": chaîne}`, dans cet ordre : le verdict n'est pas conditionné
   par la justification écrite, ce qui reste au plus près d'`opus` (même modèle, mêmes réglages,
   même consigne hors la phrase sur le format). La justification explique le verdict a
   posteriori ; ce n'est pas un raisonnement préalable.
2. **Forme : `qb.judgment/2`, pas un fichier à part.** Une ligne par unité garde l'écriture
   atomique (un seul `append`, pas de fichier compagnon à resynchroniser à la reprise après un
   arrêt brutal, pas de doublon de clé). `qb.judgment/2` = tous les champs de `/1`, plus trois
   champs **requis**, nuls permis : `rationale`, `prompt`, `model_version`. Champs requis ajoutés,
   donc incrément (REVIEW.md § 1). Un dossier de jugement ne contient qu'une version : `/2` pour
   un juge à justification, `/1` sinon.
3. **Clé `rationale: true` dans `judges.yaml`** (kind `anthropic_batch` seulement, `false` par
   défaut). Elle entre dans `settings` (donc `config_hash`) **seulement quand elle vaut `true`**,
   et change `prompt_template_hash` ; absente ou `false`, hachages inchangés (règle d'AD-19).

## Ce qui change

1. `judge/prompt.py` : `RATIONALE_SCHEMA` (`verdict` puis `rationale`, `additionalProperties:
   false`), `LLM_RATIONALE_SYSTEM` (même texte que `LLM_SYSTEM`, sauf le format : objet JSON
   `{"verdict": …, "rationale": "…"}`, justification en français, deux à quatre phrases, qui cite
   ce qui, dans la réponse, satisfait ou non le critère), `LLM_RATIONALE_USER` (même gabarit,
   dernière phrase adaptée) ; `prompt_template_hash(kind, api, rationale=False)` : empreinte
   distincte quand `rationale` est vrai, inchangée sinon.
2. `common/config.py` : clé `rationale` (booléen, défaut `false`) admise pour `anthropic_batch`
   seulement (refusée ailleurs, `ConfigError` qui nomme le champ) ; `settings["rationale"] = True`
   seulement si vraie ; propriété `JudgeConfig.rationale`.
3. `judge/base.py` : `parse_verdict_rationale(text) -> (bool, str)` (`UnitError` si `rationale`
   n'est pas une chaîne non vide, sans citer le texte) ; `Verdict` gagne `rationale`, `prompt`,
   `model_version` (défaut `None`) ; `Session` gagne `schema_version` (1 ou 2) : `write` écrit
   `qb.judgment/2` avec les trois champs si 2. **`prompt` est forcé à `null` quand
   `unit.private`**, quoi que porte le `Verdict` (défense en profondeur : un juge cloud ne reçoit
   déjà aucune question privée).
4. `judge/haiku.py` : avec `rationale`, gabarit et schéma ci-dessus ; lecture de `verdict`,
   `rationale` et `message.model` (version servie, chaîne ou `null`) ; `prompt` =
   `{"system": …, "user": …}` exactement tels qu'envoyés. Ligne `error` : `rationale` nul,
   `prompt` gardé (public), `model_version` lu si le message existe. Estimation : inchangée (la
   sortie est déjà comptée au plafond `max_tokens`).
5. `judge/commands.py` : manifeste avec le nouveau `prompt_template_hash` ; session en version 2
   pour un juge à justification ; reprise refusée si `judgment.jsonl` contient l'autre version.
6. `common/schemas.py` : `JUDGMENT_V2` (fermé ; `prompt` = objet fermé `{system, user}` de chaînes,
   ou `null` ; `rationale` et `model_version` chaînes ou `null` ; `rationale` nul si `error` non
   nul) enregistré sous `qb.judgment/2`.
7. Lecteurs : `grading/commands.py`, `report/calibration.py`, `relabel.py` (et tout autre lecteur
   de `judgment.jsonl` trouvé par `git grep`) acceptent `/1` et `/2`, mêmes contrôles.
8. `judges.yaml` : `opus-rationale: {<<: *opus, rationale: true, batch_size: 25}` avec un
   commentaire (décision du 2026-12-20, pilote seulement, jamais juge de campagne). `batch_size`
   25 : l'estimation compte chaque sortie au plafond (25 × 8 192 tokens ≈ 2,05 $ au tarif de lot),
   ce qui tient sous un plafond d'environ 7,5 $ sans relance.
9. Docs : `slm_quality_bench/questions/SOURCES.md` (jugement : `qb.judgment/2`, champs, règle des
   questions publiques), `docs/spec/juge-et-calibration.md`, en-tête de `judges.yaml`.

## Critères d'acceptation

- Étant donné `judges.yaml`, quand on résout `opus`, alors `config_hash` et
  `prompt_template_hash("anthropic_batch")` valent les empreintes figées ci-dessus ; `opus-rationale`
  a le même modèle, `max_tokens`, `effort`, `thinking`, `max_attempts` qu'`opus`, et un
  `prompt_template_hash` différent.
- Étant donné `opus-rationale` et un faux client Message Batches, quand on juge 3 unités
  publiques dont la réponse est `{"verdict": true, "rationale": "…"}` avec `model` renvoyé, alors
  `judgment.jsonl` contient 3 lignes `qb.judgment/2` valides avec `rationale`, `prompt.system` =
  le système envoyé, `prompt.user` = le message envoyé, `model_version` = le modèle renvoyé ; la
  requête porte `RATIONALE_SCHEMA`.
- Étant donné une unité privée passée directement à `Session.write` en version 2, alors `prompt`
  est `null` sur la ligne.
- Étant donné une réponse sans `rationale` (ou vide), alors l'unité est en échec propre à
  l'unité (`UnitError`), ligne `error` au dernier essai avec `rationale` nul.
- Étant donné `opus` (sans `rationale`), alors les lignes restent `qb.judgment/1`, la requête porte
  `VERDICT_SCHEMA` et `LLM_SYSTEM` comme avant.
- Étant donné un dossier `judgment-opus-rationale/` en `/2`, quand on lance `calibrate` ou
  `grade`, alors il est lu comme un dossier `/1`.
- `ruff`, `black`, `isort` et les tests ciblés passent ; la suite complète passe en CI.

## Revue

### Passe 1 (2026-12-20, SHA revu cd2203f, CI absente : branche non poussée, suite complète par la CI après push)

Base `origin/main` 9877fd5, à jour (aucun rebase). Vérifié sur le code : lecture de la réponse (blocs `thinking` ignorés, texte seul parsé, `message.model` lu aussi sur un échec propre à l'unité), ordre `verdict` puis `rationale` dans le schéma envoyé (dict transmis tel quel au SDK, sans tri de clés), reprise d'un lot en attente (`_collect` relit le lot et écrit les trois champs), plafond (dépense du lancement + estimation du lot ≤ `--max-cost-usd`), lecteurs `grade`, `calibrate`, `relabel` (`pilot_commands._validated` et `_rewritten_lines` acceptent déjà un tuple).

- Nit · low · second avis 1 · rejeté : `JUDGMENT_V2` admet un succès à `rationale` nul. Conforme à la spec (« nul si `error` non nul », pas l'inverse), et nécessaire depuis le correctif du constat 3 : une unité privée réussie porte `rationale` nul. Le juge n'écrit jamais de succès sans justification (`parse_verdict_rationale`).
- Nit · low · second avis 2 · rejeté : la ligne d'échec écrite depuis l'historique (`haiku.py`, boucle de `run`) n'a pas `model_version` : `batches.jsonl` ne garde pas le message, et ce chemin ne sert qu'après un arrêt entre `collected` et l'écriture des lignes. Nul est permis par le schéma.
- Nit · low · second avis 3 · corrigé : `Session.write` force aussi `rationale` à `null` pour une unité privée (la justification cite la réponse) ; test paramétré public / privé ; `SOURCES.md` réaligné.
- Nit · low · second avis 4 · corrigé en partie : l'empreinte du manifeste est comparée à `RATIONALE_PROMPT_HASH` écrit en dur, plus à `prompt_template_hash(...)`. Le remplacement de `commands.make_anthropic_client` et de `SLEEP` suit `tests/test_judge_cloud.py` et n'imite que la frontière externe (client HTTP d'Anthropic, horloge) : conforme à REVIEW.md § 5.
- Nit · low · second avis 5 · rejeté : entrée `opus-rationale` complète sans `<<`, imposée par le refus des clés redéfinies ; l'égalité des réglages avec `opus` est vérifiée par un test sur le vrai `judges.yaml`.
- Nit · low · revue · corrigé : reprise après arrêt pendant l'attente d'un lot non testée pour le juge à justification ; test ajouté (lot relu sans resoumission, lignes `/2` complètes).
- Nit · low · revue · corrigé : plafond avec `batch_size` 25 non testé ; test sur 27 critères : 2,00 $ refuse le premier lot sans envoi (estimé ≈ 2,06 $), 2,30 $ passe les deux lots (25 puis 2).
- Nit · low · revue · noté : 875 unités en lots de 25 = 35 lots attendus l'un après l'autre (contre 9 pour `opus`), donc un lancement plus long ; plafond à prévoir : dépense attendue (environ 2,80 $ pour `opus` sur le pilote, un peu plus avec la justification) + 2,1 $ pour un lot, soit `--max-cost-usd 7.5` environ.
- Report : sur l'API réelle (premier lot du pilote), vérifier que `message.model` est bien rendu dans les résultats de lot et que la sortie structurée respecte l'ordre `verdict` puis `rationale`.
- Complexité : 0 constat (une lecture de `judgment.jsonl` au lancement ; historique des lots relu une fois par lot, 35 lots).
