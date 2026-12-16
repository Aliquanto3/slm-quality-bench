# Run autonome : piste décision, stories 3 à 6 (« décider ou rédiger »)

Fiche : `docs/spec/fiche-piste-decision.md` (décisions 9 à 15 du 2026-12-16, « Découpage révisé »). Contrats partagés : `docs/spec/contrat-decision.md` (AD-20). Fiches des stories : `docs/spec/stories/decision-*.md`. Run précédent (stories 1 et 2, F et G) : `archive/run-autonome-2026-12-15-decision-1-2.md`.

## Correspondance des numéros

Numéros du suivi (`sprint-status.yaml`) ; fiches, branches et PR gardent leurs noms.

| Story | Fiche | Clé |
|---|---|---|
| 7.1 | `decision-3a-moteur.md` | `7-1-moteur` |
| 7.2 | `decision-3b-slm-probs.md` | `7-2-slm-probs` |
| 8.1 | `decision-4a-jeu.md` | `8-1-jeu` |
| 8.2 | `decision-4b-sources.md` | `8-2-sources` |
| 8.3 | `decision-4c-questions-privees.md` | `8-3-questions-privees` |
| 8.4 | (story 4d, importeur DecisionBench, sans fiche à part) | `8-4-decisionbench` |
| 9.1 | `decision-5a-scores-aiguillage.md` | `9-1-scores-aiguillage` |
| 9.2 | `decision-5b-rapport.md` | `9-2-rapport` |
| 10.1 | `decision-6-campagne.md` | `10-1-campagne` |

## Périmètre

| Périmètre | Epics | Note |
|---|---|---|
| Dans le run | Epics 7 à 10 | stories 8.1, 7.1, 8.2, 8.3, 8.4, 7.2, 9.1, 10.1 et 9.2 de la piste décision |
| Hors run | Epics 1 à 6 | epics du banc et run précédent (stories 1, 2, F et G de la piste décision), déjà fusionnés |

Au plus 3 stories en développement à la fois.

## Règles du run

- **Chaîne par story** : `dev-story` (Sonnet) → `second-avis` (Haiku) → `reviewer` (Opus, rebasé, avec l'état de la CI).
  - 3a passe par `dev-story` avec `model: opus` : moteur multi-couches à trois API (formes relevées dans le contrat, § 3).
  - 4c : la rédaction des questions est faite par Opus (décision 10), et non par un sous-agent Sonnet.
  - Branches `feat/decision-<story>` ; `bench/decision-campagne` (6) ; `docs/…`. Fusion par merge commit, jamais de squash ni de push sur `main`.
- **Worktrees** : un par story (`git worktree prune` avant chaque lancement ; suppression en fin de run seulement). Tests ciblés et ruff en local ; la CI de branche sert de suite complète.
- **Contrats** : un écart à `contrat-decision.md` s'écrit d'abord dans ce fichier par l'orchestrateur, puis il est envoyé aux stories en cours.
- **Fusion de 3a et de 3b** : `status` vérifié avant, aucune campagne de génération en cours (l'empreinte du harnais change, contrat § 1).
- **Données** :
  - aucune donnée de `data/`, question privée ni extrait de réponse dans un commit, une PR, un journal versionné ou ce fichier ;
  - rien chez Google hors des items `cloud_ok` (décision 15) ;
  - conditions de MiMo relues avant le premier envoi (4c).
- **Story 6** : processus détaché (`Start-Process`, journal sous `data/`), `machine.lock`, `status` vérifié avant (aucune autre campagne). Aucun téléchargement pendant la campagne : tout se télécharge à l'étape 1 de la story 6.
- **Fichier d'état** hors des PR de story : branche `chore/etat-run`, PR à part. Après `gh pr merge`, vérifier `MERGED`, puis `git log -1` sur `main`. `gh run watch <id> --interval 60`.
- **Heure du journal** prise par `date`. `uv run python` ou `.venv\Scripts\python`, jamais `python` nu.
- **Arrêt et notification d'Anaël** :
  - désaccords de 4c et relecture de l'échantillon (environ 1 h) ;
  - taux de rejet de l'échantillon au-dessus de 10 % ;
  - conditions de MiMo qui permettraient l'entraînement ;
  - licence des données de DecisionBench non couverte : la source est écartée et Anaël est prévenu, sans arrêt ;
  - modèle hors du cadre bureautique ;
  - coût Gemini au-dessus de 1 $ ;
  - publication de la page des collègues et version publiée.
  - Le run continue en attendant sur ce qui ne dépend pas de la réponse.
- **Coût estimé** :
  - rédaction des 800 questions par Opus : 10 à 15 $ ;
  - vérification par `mimo` : moins de 2 $ ;
  - Gemini : moins de 0,50 $ ;
  - chaîne des 7 stories de code : environ 10 à 12 $, au tarif mesuré par story.

## Sprint 1 — Décider ou rédiger

| Vague | Stories en parallèle | Après |
|---|---|---|
| V0 | 8.1 ★ | — |
| V1 | 7.1 ★ · 8.2 · 8.3 (mixte) | 7.1 ← 8.1 ; 8.2 ← 8.1 ; 8.3 ← 8.1 |
| V2 | 7.2 · 9.1 · 8.4 | 7.2 ← 7.1 ; 9.1 ← 7.1, 8.1 ; 8.4 ← 8.2 (importeur DecisionBench core-fr, ajoutée le 2026-12-16) |
| V3 | 10.1 (mixte) · 9.2 | 10.1 ← 7.2, 8.2, 8.3, 8.4, 9.1 ; 9.2 ← 9.1 |

Les fichiers partagés se répartissent ainsi :
- `ollama/client.py` et `llamacpp/client.py` : 3a puis 3b ;
- `decision/commands.py` : 3a puis 3b, sans 5a ;
- `decision/sources.py` : 4a puis 4b ;
- `__main__.py` : 4a, puis 3a et 4b (même vague), puis 5a, une ligne chacun, à rebaser ;
- `REVIEW.md` : 4a puis 3a.

## Journal

- 2026-12-16 16:39 · run · décision · décisions 9 à 15 d'Anaël (toutes les recommandations) ; contrats, AD-20 et fiches 3a à 6 écrits par la session de cadrage ; état du run précédent archivé · —
- 2026-12-16 16:47 · run · second-avis · specs relues (Haiku) : 1 high, 12 medium et 2 low, tous corrigés dans le contrat, AD-20 et les fiches ; formes choice/score de TypeSafe, Ollama et Google relevées · —
- 2026-12-16 17:12 · run · fusion · PR #88 (fiches, contrat, fichier du run) fusionnée après CI verte ; état du run sur la branche chore/etat-run-decision (l'ancienne chore/etat-run est fusionnée par #83) · fdea5d1
- 2026-12-16 17:12 · 8.1 · dev · lancé (Sonnet, worktree d-4a) · —
- 2026-12-16 17:13 · 8.3 · décision · conditions de MiMo relues (politique de confidentialité de la plateforme MiMo, mise à jour du 2026-06-25, privacy.mi.com/XiaomiMiMoPlatformos) : le contenu envoyé à l'API n'est pas utilisé pour l'entraînement ; pas d'arrêt · —
- 2026-12-16 17:13 · 8.3 · dev · lancé : guide de rédaction (Opus), avant la rédaction des questions, qui attend 4a · —
- 2026-12-16 17:15 · 8.3 · blocked · guide rédigé, mais un hook refuse l'écriture dans le worktree sous .claude/worktrees ; question posée à la session parente · —
- 2026-12-16 17:18 · 8.1 · dev · fini ; tests ciblés et contrôles verts · 1d9451f
- 2026-12-16 17:18 · 8.1 · second-avis · lancé (Haiku) · 1d9451f
- 2026-12-16 17:19 · run · décision · Anaël : « Oui, crée les worktrees à côté du dépôt » ; worktrees des stories en dossiers frères ..\slm-qb-d<story> (hook inchangé), à supprimer en fin de run (git worktree remove puis prune) · —
- 2026-12-16 17:19 · 8.3 · dev · guide de rédaction versionné (docs/spec/guide-decision-fr.md) ; la rédaction des questions attend la fusion de 4a · 4c8ab1a
- 2026-12-16 17:20 · 8.1 · second-avis · 0 high, 0 medium, 7 low (count 200 au lieu de 800, decision_type en texte libre publié, test set-v3 sur constante…) · 1d9451f
- 2026-12-16 17:20 · 8.1 · review · lancée (Opus, passe 1), PR #90 · 1d9451f
- 2026-12-16 17:44 · 8.1 · review · passe 1 : 1 medium corrigé (decision_type en texte libre publié → identifiant [a-z][a-z0-9_]{0,31}), count 800 avec per_type 200 ; prête · 62bc81d
- 2026-12-16 17:44 · 8.1 · CI · verte · 62bc81d
- 2026-12-16 17:44 · 8.1 · fusion · PR #90 MERGED · e6bab43
- 2026-12-16 17:44 · run · décision · écart au contrat § 2 : decision_type doit être un identifiant [a-z][a-z0-9_]{0,31} (refus en code 2) ; à envoyer aux stories 4b et 4c ; le group d'un item public doit garder le préfixe <source>/ (à imposer en 4b) · —
- 2026-12-16 17:45 · 7.1 · dev · lancé (Opus, ..\slm-qb-d3a) · —
- 2026-12-16 17:45 · 8.2 · dev · lancé (Sonnet, ..\slm-qb-d4b) · —
- 2026-12-16 17:45 · 8.3 · dev · rédaction lancée (Opus), un type à la fois, 200 items + 20 de réserve par type, sous data/ · —
- 2026-12-16 18:03 · 7.1 · dev · fini ; 750 tests ciblés verts, empreintes des juges inchangées · 689856d
- 2026-12-16 18:03 · run · décision · écarts au contrat de 3a acceptés : device: cloud pour Gemini ; rejeux <id>-replay-start et <id>-replay-end ; champ facultatif cost_usd sur les lignes Gemini ; à reporter dans contrat-decision.md § 3-4 par 3a · —
- 2026-12-16 18:03 · 7.1 · second-avis · lancé (Haiku) · 689856d
- 2026-12-16 18:04 · 8.2 · dev · fini ; 487 tests ciblés verts ; DecisionBench écartée (licence des données non couverte par MIT), Anaël prévenu · d7f7cb0
- 2026-12-16 18:04 · 8.2 · second-avis · lancé (Haiku) · d7f7cb0
- 2026-12-16 18:05 · 8.2 · décision · DecisionBench réexaminée sur le dépôt TristanShz/decision-bench (relevé au cadrage, absent de la fiche) : LICENSE MIT du dépôt entier, cas écrits par l'auteur dans src/bench/core/*.ts (13 fichiers, ~1 000 questions fr), aucune réserve sur les données dans le README ; commit 6e3d94c ; licence jugée couvrante → importeur en story 4d, après la fusion de 4b (mêmes fichiers sources.py et decision-fr-v1.yaml) · —
- 2026-12-16 18:07 · 8.2 · second-avis · 0 high, 2 medium (fuites du destinataire : libellé seul, Mmes/MM./ministres au pluriel), 5 low · d7f7cb0
- 2026-12-16 18:07 · 8.2 · review · lancée (Opus, passe 1), PR #92 · d7f7cb0
- 2026-12-16 18:07 · 7.1 · second-avis · 0 high, 1 medium (binaire absent → FileNotFoundError hors ModelStoppedError), 5 low (plafond Gemini en >, rejeux non recontrôlés…) · 689856d
- 2026-12-16 18:07 · 7.1 · review · lancée (Opus, passe 1), PR #91 · 689856d
- 2026-12-16 18:09 · run · décision · renumérotation demandée par Anaël pour le panneau de suivi : 3a→7.1, 3b→7.2, 4a→8.1, 4b→8.2, 4c→8.3, 4d→8.4, 5a→9.1, 5b→9.2, 6→10.1 (epics 7 à 10) ; sprint-status.yaml réaligné ; état recopié à la racine de la session après chaque mise à jour, sans commit sur main · —
- 2026-12-16 18:21 · 8.3 · dev · tri de courriels rédigé : 200 + 20 de réserve, 0 erreur validate_item, clés de q1 à 20 % chacune, q2 à 50 % ; q2 corrélée à la clé de q1 (sens de l'action), noté pour le README · —
- 2026-12-16 18:21 · 8.3 · dev · rédaction du routage lancée (Opus) · —
- 2026-12-16 18:27 · 7.1 · review · passe 1 : 1 medium corrigé (binaire absent → code 2), plafond Gemini en >=, Gemini seul sans Ollama, environnement enfant sans clé ; prête · 7c95681
- 2026-12-16 18:27 · 7.1 · CI · verte · 7c95681
- 2026-12-16 18:27 · 7.1 · fusion · PR #91 MERGED ; machine.lock libre avant fusion (aucune génération en cours) · 14c60e8
- 2026-12-16 18:28 · 9.1 · dev · lancé (Sonnet, ..\slm-qb-d5a) · —
- 2026-12-16 18:29 · 8.2 · review · passe 1 : 2 medium corrigés (fuite du destinataire : règle v2, item sauté si titre ou libellé du ministère destinataire reste ; 6 213 questions gardées sur 15 297), DecisionBench renvoyée à 8.4 ; prête · 4f5e321
- 2026-12-16 18:29 · 8.2 · décision · main (7.1) fusionnée dans la branche, conflit d'une ligne dans __main__.py résolu, 240 tests ciblés verts · a09e336
- 2026-12-16 18:39 · 9.1 · dev · fini ; 245 tests ciblés verts · 7aae257
- 2026-12-16 18:39 · run · décision · écarts de 9.1 acceptés : verdict « le SLM seul » quand 30 cas sont atteignables mais qu'aucun seuil n'égale S ; p-values par paired_test (bootstrap pour l'IC) ; tranche « contaminated » ; contrat à tenir par 7.2 : manifest.blocking.models[].{id, engine, backend, tag} · —
- 2026-12-16 18:39 · 9.1 · second-avis · lancé (Haiku) · 7aae257
- 2026-12-16 18:41 · 8.2 · CI · verte · a09e336
- 2026-12-16 18:41 · 8.2 · fusion · PR #92 MERGED · 8cc68c5
- 2026-12-16 18:41 · 7.2 · dev · lancé (Sonnet, ..\slm-qb-d3b) · —
- 2026-12-16 18:42 · 9.1 · second-avis · 0 high, 2 medium (décider ou rédiger mêle privé et public ; blocked ignoré par MAE et Brier), 3 low · 7aae257
- 2026-12-16 18:42 · 9.1 · review · lancée (Opus, passe 1), PR #93 · 7aae257
