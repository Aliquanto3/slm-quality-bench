# Run autonome : piste décision, stories 1 et 2

Stories : `docs/spec/fiche-piste-decision.md` (« Découpage indicatif », fiche validée le 2026-12-15). Contrat de référence : § 1 de `docs/spec/etat-de-l-art-modeles-decision.md`. Modèle de run : `modeles/run-autonome.md` d'agent-cost-kit. Run précédent (llama.cpp, nouveaux SLM) : `archive/run-autonome-2026-12-09-llamacpp.md`, avec ses PR #78 et #79 et le verdict `office_use` de Bonsai en attente d'Anaël, hors de ce run.

## Périmètre

| Périmètre | Epics | Note |
|---|---|---|
| Dans le run | Epics 1 à 2 | stories 1 (contrat du juge `systemone`) et 2 (essai des modèles de décision sur la tour) de la fiche |
| Hors run | Epics 3 à 5 | moteur de génération `systemone`, jeu `decision-fr`, rapport : décidés par Anaël sur les résultats de 1 et 2 |

Au plus 1 story en développement à la fois.

## Règles du run

- Chaîne par story : `dev-story` (Sonnet) → `second-avis` (Haiku) → `reviewer` (Opus, rebasé, avec l'état de la CI). Branches `fix/…` (story 1), `bench/…` ou `docs/…` (story 2). Fusion par merge commit, jamais de squash ni de push sur `main`.
- Story 2 : générations et essais de chargement en processus détaché (`Start-Process`, journal sous `data/`), un seul à la fois, `status` vérifié avant (aucune campagne en cours). Aucune donnée de `data/`, question privée ni extrait de réponse dans un commit.
- Fichier d'état hors des PR de story : branche `chore/etat-run`, PR à part en fin de run. Après `gh pr merge`, vérifier `MERGED` puis `git log -1` sur `main`.
- Arrêt et notification d'Anaël : choix du juge de campagne, suite des stories 3 à 5, téléchargement, Ollama ou GPU en panne.
- Heure du journal prise par `date`.

## Sprint 1 — Piste décision

| Vague | Stories en parallèle | Après |
|---|---|---|
| V0 | 1 | — |
| V1 | 2 (mixte) | 2 ← 1 |

## Journal

- 2026-12-15 06:46 · run · décision · run lancé par la session de cadrage (stories 1 et 2 de la fiche) ; état du run précédent archivé · —
- 2026-12-15 06:47 · 1 · dev · lancé (dev-story Sonnet, worktree slm-qb-d1, branche fix/juge-systemone-contrat) · —
- 2026-12-15 06:52 · 1 · dev · fini, 407 tests ciblés verts · 1f2f949
- 2026-12-15 06:57 · 1 · second-avis · 8 low, aucun medium ni high · 1f2f949
- 2026-12-15 06:57 · 1 · PR · #81 ouverte · 1f2f949
- 2026-12-15 07:48 · 1 · review · passe 1 Opus : 1 medium corrigé (id de critère en double refusé à la lecture), 4 low corrigés, 1 pre-existing reporté · 8aa37df
- 2026-12-15 08:03 · 1 · CI · verte · 8aa37df
- 2026-12-15 08:03 · 1 · review · passe 2 Opus : aucun Important ; revue consignée dans la fiche · e116e52
- 2026-12-15 08:20 · 1 · CI · verte · e116e52
- 2026-12-15 08:20 · 1 · fusion · PR #81 MERGED · f39b584
- 2026-12-15 · 2 · décision · d1:2b et pplx-decider-flash : tags Ollama MLX seulement (Mac) ; remplacés par d1:3b-q8_0 et kev:4b-q4_K_M · —
- 2026-12-15 08:39 · 2 · dev · fini : laya-ml, d1-omni, kev-08b mesurés (GPU et processeur seul) et calibrés, accord 62 à 79 %, aucun admissible · f9fe717
- 2026-12-15 08:39 · 2 · report · d1-3B et kev 4 B non essayés : téléchargement à ~150 Ko/s (~4 h), arrêté ; décision à Anaël · —
- 2026-12-15 08:43 · 2 · second-avis · 2 medium (conclusion « hasard » trop forte, généralisation dans deferred-work), 9 low · f9fe717
- 2026-12-15 08:54 · 2 · review · passe 1 Opus : 2 medium corrigés (formulations), 8 low corrigés ; correctifs de rédaction vérifiés par l'orchestrateur, pas de passe 2 · 9a0834c
- 2026-12-15 09:06 · 2 · CI · verte · 9a0834c
- 2026-12-15 09:06 · 2 · fusion · PR #82 MERGED · e30e77e
- 2026-12-15 09:06 · run · attente humaine · Anaël : juge de campagne (recommandation : opus, repli mimo), essai des modèles de 3 à 5 B (téléchargement lent), suite des stories 3 à 5 · —
