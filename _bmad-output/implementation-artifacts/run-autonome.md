# Run autonome : piste décision, stories 3 à 6 (« décider ou rédiger »)

Fiche : `docs/spec/fiche-piste-decision.md` (décisions 9 à 15 du 2026-12-16, « Découpage révisé »). Contrats partagés : `docs/spec/contrat-decision.md` (AD-20). Fiches des stories : `docs/spec/stories/decision-*.md`. Run précédent (stories 1 et 2, F et G) : `archive/run-autonome-2026-12-15-decision-1-2.md`.

## Périmètre

| Périmètre | Epics | Note |
|---|---|---|
| Dans le run | Epics 3 à 6 | stories 4a, 3a, 4b, 4c, 3b, 5a, 6 et 5b de la piste décision |
| Hors run | Epics 1 à 2 | stories 1, 2, F et G, déjà fusionnées |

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
| V0 | 4a ★ | — |
| V1 | 3a ★ · 4b · 4c (mixte) | 3a ← 4a ; 4b ← 4a ; 4c ← 4a |
| V2 | 3b · 5a | 3b ← 3a ; 5a ← 3a, 4a |
| V3 | 6 (mixte) · 5b | 6 ← 3b, 4b, 4c, 5a ; 5b ← 5a |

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
- 2026-12-16 17:12 · 4a · dev · lancé (Sonnet, worktree d-4a) · —
- 2026-12-16 17:13 · 4c · décision · conditions de MiMo relues (politique de confidentialité de la plateforme MiMo, mise à jour du 2026-06-25, privacy.mi.com/XiaomiMiMoPlatformos) : le contenu envoyé à l'API n'est pas utilisé pour l'entraînement ; pas d'arrêt · —
- 2026-12-16 17:13 · 4c · dev · lancé : guide de rédaction (Opus), avant la rédaction des questions, qui attend 4a · —
- 2026-12-16 17:15 · 4c · blocked · guide rédigé, mais un hook refuse l'écriture dans le worktree sous .claude/worktrees ; question posée à la session parente · —
- 2026-12-16 17:18 · 4a · dev · fini ; tests ciblés et contrôles verts · 1d9451f
- 2026-12-16 17:18 · 4a · second-avis · lancé (Haiku) · 1d9451f
- 2026-12-16 17:19 · run · décision · Anaël : « Oui, crée les worktrees à côté du dépôt » ; worktrees des stories en dossiers frères ..\slm-qb-d<story> (hook inchangé), à supprimer en fin de run (git worktree remove puis prune) · —
- 2026-12-16 17:19 · 4c · dev · guide de rédaction versionné (docs/spec/guide-decision-fr.md) ; la rédaction des questions attend la fusion de 4a · 4c8ab1a
- 2026-12-16 17:20 · 4a · second-avis · 0 high, 0 medium, 7 low (count 200 au lieu de 800, decision_type en texte libre publié, test set-v3 sur constante…) · 1d9451f
- 2026-12-16 17:20 · 4a · review · lancée (Opus, passe 1), PR #90 · 1d9451f
- 2026-12-16 17:44 · 4a · review · passe 1 : 1 medium corrigé (decision_type en texte libre publié → identifiant [a-z][a-z0-9_]{0,31}), count 800 avec per_type 200 ; prête · 62bc81d
- 2026-12-16 17:44 · 4a · CI · verte · 62bc81d
- 2026-12-16 17:44 · 4a · fusion · PR #90 MERGED · e6bab43
- 2026-12-16 17:44 · run · décision · écart au contrat § 2 : decision_type doit être un identifiant [a-z][a-z0-9_]{0,31} (refus en code 2) ; à envoyer aux stories 4b et 4c ; le group d'un item public doit garder le préfixe <source>/ (à imposer en 4b) · —
- 2026-12-16 17:45 · 3a · dev · lancé (Opus, ..\slm-qb-d3a) · —
- 2026-12-16 17:45 · 4b · dev · lancé (Sonnet, ..\slm-qb-d4b) · —
- 2026-12-16 17:45 · 4c · dev · rédaction lancée (Opus), un type à la fois, 200 items + 20 de réserve par type, sous data/ · —
