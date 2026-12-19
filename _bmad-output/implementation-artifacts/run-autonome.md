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
- 2026-12-16 18:51 · 7.2 · dev · fini ; 841 tests ciblés verts, tests de génération sans réalignement · 5fcb55c
- 2026-12-16 18:51 · run · décision · écarts de 7.2 acceptés : clé tag pour un modèle llama.cpp slm_probs ; slm_prompt_hash au blocking du manifeste seulement avec un modèle slm_probs ; à reporter dans contrat-decision.md § 4 par la revue de 7.2 · —
- 2026-12-16 18:51 · 7.2 · second-avis · lancé (Haiku) · 5fcb55c
- 2026-12-16 18:53 · 7.2 · second-avis · 0 high, 2 medium (sonde llama.cpp qui écrit dans la campagne ; forme logprobs d'Ollama supposée), 7 low · 5fcb55c
- 2026-12-16 18:53 · 7.2 · review · lancée (Opus, passe 1), PR #94 · 5fcb55c
- 2026-12-16 18:56 · 8.3 · dev · routage rédigé : 200 + 20 de réserve, 0 erreur validate_item, 25 par service, q2 entre 48 et 52 % par service, longueurs au quota du guide · —
- 2026-12-16 18:56 · 8.3 · dev · rédaction de l'urgence lancée (Opus) · —
- 2026-12-16 19:04 · 9.1 · décision · Anaël : « Garde-la pour la latence, sors-la de la justesse du tri » : q2 des items email_triage exclue de toutes les mesures de justesse de score-decisions (repérée par nom et type, écrite dans decision_summary.json), gardée pour la latence du mode all ; envoyé à la revue de 9.1 ; phrase de méthode à prévoir en 9.2 ; point ajouté au contrat § 5 par la revue · —
- 2026-12-16 19:15 · 7.2 · review · passe 1 : 2 medium corrigés (sonde hors du dossier de campagne ; forme logprobs d'Ollama vérifiée sur docs.ollama.com/api/chat), chauffe refusée en code 2, logprob positif refusé, lettre majuscule seule, seed fixe ; prête · 9b0d0db
- 2026-12-16 19:15 · 7.2 · CI · verte · 9b0d0db
- 2026-12-16 19:15 · 7.2 · fusion · PR #94 MERGED ; machine.lock libre avant fusion · e8a2930
- 2026-12-16 19:15 · 8.4 · dev · lancé (Sonnet, ..\slm-qb-d4d) · —
- 2026-12-16 19:20 · 9.1 · review · passe 1 : 3 medium corrigés (privé et public séparés dans décider ou rédiger ; blocked compté faux pour Brier, probabilité et rang ; CLI qui chargeait pyarrow par statsmodels), décision d'Anaël sur q2 du tri appliquée ; prête · f31f28d
- 2026-12-16 19:20 · 9.1 · décision · main (7.2) fusionnée dans la branche sans conflit, 274 tests ciblés verts · 3f52d25
- 2026-12-16 19:25 · 8.4 · dev · fini ; 259 items DecisionBench gardés sur 280 cas (890 questions), 19 cas à état calculé sautés ; 329 tests ciblés verts · 8bcaea5
- 2026-12-16 19:25 · 8.4 · second-avis · lancé (Haiku) · 8bcaea5
- 2026-12-16 19:27 · 8.4 · second-avis · 0 high, 3 medium (fin d'instruction non vérifiée dans le lecteur TS ; vérité Python pour [] et {} ; base 0 des rangs de score non prouvée), 6 low · 8bcaea5
- 2026-12-16 19:27 · 8.4 · review · lancée (Opus, passe 1), PR #95 · 8bcaea5
- 2026-12-16 19:33 · 8.3 · dev · urgence rédigée : 200 + 20 de réserve, 0 erreur validate_item, 50 par niveau, q2 de 48 à 52 % par niveau, registres et pièges au quota ; ambiguïté notée (niveau = celui de la situation décrite, même sans demande au lecteur), à préciser au guide § 2.3 · —
- 2026-12-16 19:33 · 8.3 · dev · rédaction de l'hameçonnage lancée (Opus) · —
- 2026-12-16 19:34 · 8.3 · décision · ambiguïtés levées dans le texte vu par les modèles (demande de la session parente) : instructions d'urgence « …degré d'urgence de la situation qu'il décrit, même s'il ne vous demande rien ? » sur les 220 items ; q2 du routage « …action de la part de l'organisation qui le reçoit ? » sur les 220 items (le rédacteur l'avait jugée ainsi) ; tri et hameçonnage relus, sans ambiguïté du même genre ; validate_item et équilibre relancés (0 erreur) ; guide révisé · 23f6aa4
- 2026-12-16 19:36 · 9.1 · CI · verte · 3f52d25
- 2026-12-16 19:36 · 9.1 · fusion · PR #93 MERGED · 9c5f30b
- 2026-12-16 19:36 · 9.2 · dev · lancé (Sonnet, ..\slm-qb-d5b) · —
- 2026-12-16 19:39 · 8.3 · dev · script verifier_mimo.py et squelette du README écrits (client simulé, 12 tests verts, aucun envoi) ; coût estimé ~0,6 $ pour 800 items · 23db5e8
- 2026-12-16 19:39 · 8.3 · attente humaine · MIMO_API_KEY absente de l'environnement de la session (et GEMINI_API_KEY pour 10.1) : le lancement réel de verifier_mimo.py reviendra à Anaël, après l'assemblage du fichier privé et un --dry-run · —
- 2026-12-16 19:43 · 9.2 · dev · fini (points 1, 2 et 4 ; page des collègues non touchée) ; 161 tests ciblés verts, rapport de génération inchangé · 01ea5dd
- 2026-12-16 19:43 · run · décision · courbe couverture/justesse : champ facultatif curve (points de la partie test, sans texte) ajouté au résumé de 9.1, plutôt qu'un SVG sans courbe ; à faire dans la revue de 9.2 · —
- 2026-12-16 19:43 · 9.2 · second-avis · lancé (Haiku) · 01ea5dd
- 2026-12-16 19:45 · 9.2 · second-avis · 2 high (massive-fr dans « En bref » ; « sans perte » pour une différence non significative), 3 medium (amélioration non établie, marge de 2 points omise, meilleure paire sans compte), 4 low · 01ea5dd
- 2026-12-16 19:45 · 9.2 · review · lancée (Opus, passe 1), PR #96 · 01ea5dd
- 2026-12-16 19:48 · 8.4 · review · passe 1 : 2 medium corrigés (fin d'instruction, vérité JS), base 0 des rangs prouvée sur l'amont (validate.ts:58-62, stats.ts:74-76), erreurs internes en TsError ; comptes inchangés (259 items) ; prête · 30d5f67
- 2026-12-16 19:48 · 8.4 · décision · main (9.1) fusionnée dans la branche sans conflit, 343 tests ciblés verts · b904ca4
- 2026-12-16 19:59 · 8.4 · CI · verte · b904ca4
- 2026-12-16 19:59 · 8.4 · fusion · PR #95 MERGED · 3f1d6e9
- 2026-12-16 19:59 · 10.1 · dev · préparation lancée (étapes 1 et 2 : téléchargements, contrôles, sondes ; ..\slm-qb-d6) · —
- 2026-12-16 20:06 · 10.1 · dev · étape 1 faite : sources publiques épinglées et vérifiées, GGUF et 8 tags Ollama contrôlés ; Julia-1 retiré (français non déclaré, risque de contamination MASSIVE) · 4fbf8db
- 2026-12-16 20:06 · 10.1 · attente humaine · sondes arrêtées après 2 sur 5 : RAM disponible ~4 Gio sur 32 au repos (mémoire noyau non paginée 14,3 Gio, fuite probable d'un pilote), creux sous 1 Gio pendant la sonde ; redémarrage de la tour demandé à Anaël avant les 3 sondes restantes ; carte dans le cadre (Nemotron et Gemma4 E4B rendent leurs logprobs) · —
- 2026-12-16 20:10 · 8.3 · dev · hameçonnage rédigé (200 + 20, 0 erreur, moitié hameçonnage moitié injection, domaines rééquilibrés pour qu'ils ne trahissent pas la réponse) ; fichier privé assemblé : 800 items (200 par type) et 80 de réserve, validate_item sans erreur ; verifier_mimo --dry-run : 1 600 requêtes, coût estimé 0,54 $ · —
- 2026-12-16 20:10 · run · décision · la variante injection est exclue pour le type phishing (sa phrase est elle-même une consigne à un assistant : un item faux deviendrait défendable en vrai) ; exclusion comptée au manifeste ; correctif fix/decision-injection-phishing · —
- 2026-12-16 20:10 · 8.3 · dev · correctif de la variante injection lancé (Sonnet, ..\slm-qb-dfix) · —
- 2026-12-16 20:10 · 8.3 · attente humaine · lancement réel de verifier_mimo.py demandé à Anaël (clé MIMO_API_KEY), commande transmise · —
- 2026-12-16 20:12 · 9.2 · review · passe 1 Opus : 4 Important corrigés (textes alignés sur la statistique, tranche contaminée à part), champ curve ajouté ; main fusionnée dans la branche · dabe0e8 / ffb9630
- 2026-12-16 20:12 · 8.3 · dev · correctif injection fini, PR #97 ouverte, second avis lancé · a902862
- 2026-12-16 20:14 · 8.3 · second-avis · correctif injection : 1 medium (forme de variants_skipped) corrigé, robustesse injection sans phishing notée pour le rapport · b0e2f96
- 2026-12-16 20:15 · 9.2 · décision · robustesse : phrase de méthode ajoutée (injection mesurée sans l'hameçonnage, non comparable aux deux autres variantes ; nombre de questions par variante déjà dans la table), demande de la session parente · 4aeaa53
- 2026-12-16 20:25 · 8.3 · fusion · PR #97 correctif injection fusionnée (CI verte sur b0e2f96), MERGED vérifié · b6b935a
- 2026-12-16 20:26 · 9.2 · fusion · PR #96 rapport de décision fusionnée (CI verte sur 4aeaa53, fusion propre avec b6b935a, fichiers disjoints), MERGED vérifié · ab37d22
- 2026-12-16 20:40 · 10.1 · décision · Anaël : « Garder Julia si c'est juste une heure. OK pour redémarrer quand nécessaire. » Julia-1 Q8_0 téléchargé (sha256 ff6cbbe8… conforme, révision 28ada03), chargé par llama-server b13097, /v1/systemone répond en 228 ms ; remis dans la campagne, réserve de méthode au rapport (français non déclaré, aucune conclusion sur massive-fr) · aca19e7 / 242517c
- 2026-12-16 20:40 · 8.3 · attente humaine · vérification mimo lancée par Anaël à 20:40 (sa clé), en cours · —
- 2026-12-17 03:42 · 10.1 · blocked · tour figée dans la nuit, redémarrée à la main par Anaël (reprise le 2026-12-17 à 03:40) ; pool non paginé 14,3 → 0,89 Gio (fuite de pilote confirmée), 21,3 Gio libres ; vérification mimo arrêtée à 834 réponses sur ~1 600, relancée par Anaël (reprise) ; surveillances de fond perdues · —
- 2026-12-17 03:44 · 10.1 · dev · sondes : qwen35-4b label_mass 0,9996 (pic carte 3 719 Mio), gemma4-e2b 0,9995 (2 613 Mio), lfm25-26b 0,0198 (1 981 Mio) ; pool non paginé 0,90 → 0,95 Gio, RAM ≥ 19 Gio (fuite.csv) · —
- 2026-12-17 03:44 · 10.1 · décision · lfm25-26b : Ollama le sert avec le moteur de rendu lfm2-thinking, il ouvre <think> malgré think:false (98 % de la masse du 1er jeton) ; question posée à Anaël (retrait recommandé) · —
- 2026-12-17 03:45 · 10.1 · dev · essai de build-decision-set (non commité) : 1 327 items de base, 3 419 lignes, 796 en test ; cloud_ok faux pour les 106 lignes reprises de set-v3 seulement, conforme au contrat · —
- 2026-12-17 03:46 · 10.1 · décision · Anaël : « Retire LFM2.5 et signale-le dans le rapport ». lfm25-26b retiré de la campagne (4 SLM restent) ; champ not_measured (campagne → résumé → rapport) en développement, Sonnet, ..\slm-qb-dnm · b55e741
- 2026-12-17 03:50 · 10.1 · second-avis · not_measured (PR #98) : 1 medium (recoupement avec le manifeste non refusé par score-decisions) et 1 low (raison sur plusieurs lignes) corrigés ; tests ciblés verts · 901cc63
- 2026-12-17 04:04 · 10.1 · fusion · PR #98 not_measured fusionnée (CI verte sur 901cc63), MERGED vérifié ; main fusionnée dans bench/decision-campagne, la campagne se charge (11 modèles, lfm25-26b non mesuré) · 2a4b252 / 4b86b53
- 2026-12-17 04:45 · 8.3 · dev · vérification mimo finie (04:43) : 800 items, 1 600 réponses, 1 512 accords, 7 illisibles, 80 items en désaccord (10 %), 0,52 $ ; propositions de correction lancées (Opus) · —
- 2026-12-17 04:46 · 8.3 · décision · arbitrage : Opus propose dans desaccords.md seulement, Anaël tranche (d'accord / autre / retirer), application au fichier privé après sa décision puis validate_item et équilibre ; fichier privé intact (sha256 cd0e552a…, version vérifiée par mimo), sauvegardé sous private/sauvegardes/ · —
- 2026-12-17 04:51 · 8.3 · dev · propositions Opus remplies (25 garder, 2 corriger, 50 réécrire, 3 retirer ; 10 règles de guide à valider) ; erreur relevée : consignes révisées d'urgence et q2 du routage absentes du fichier privé (15 désaccords) ; report puis mimo sur urgence et routage proposés à Anaël · —
- 2026-12-17 06:57 · 8.3 · décision · Anaël : « oui » au report des consignes ; urgence q1 et routage q2 reportés (400 + 40 en réserve), 0 erreur validate_item, équilibre inchangé ; fichier réduit de 444 items pour mimo (0,31 $ estimé) ; desaccords.md et echantillon.md réduits au tri et à l'hameçonnage · —
- 2026-12-19 08:32 · 8.3 · dev · mimo repassé sur urgence et routage avec les nouvelles consignes (888 réponses, 0,30 $, 2 illisibles) : 27 items en désaccord (urgence 25 dont 2 de réserve, routage 2, tri 2 anciens illisibles) ; échantillon urgence et routage retiré au sort (40 items) ; propositions Opus en cours ; relecture désormais dans une page HTML locale · —
- 2026-12-19 08:37 · 8.3 · dev · propositions Opus urgence et routage (27 items : urgence 23 dont 843 et 854 de réserve — et non 25 comme noté à 08:32 —, routage 2, tri 2 ; 3 garder, 1 corriger, 22 réécrire, 1 retirer → réserve 846 ; règles R11 à R13) ; page review/decision-fr-consignes/relecture.html générée (générateur adapté aux niveaux d'urgence) ; en attente de la relecture d'Anaël · —
- 2026-12-19 18:01 · 8.3 · décision · Anaël : « OK pour la reco de finir avec MiMo » ; mimo reste le vérificateur jusqu'à la fin de la 8.3 (prochain passage : items réécrits, réserve 846, 448 et 467) ; choix d'un autre vérificateur après la 8.3, hors run · —
