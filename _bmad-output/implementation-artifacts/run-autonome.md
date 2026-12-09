# Run autonome : nouveaux petits modèles et moteur llama.cpp

Stories : `_bmad-output/planning-artifacts/epics.md`. Architecture : AD-19 de `docs/architecture/ARCHITECTURE-SPINE.md`. Relecture : `REVIEW.md`. Modèle de run : `modeles/run-autonome.md` d'agent-cost-kit.

## Périmètre

| Périmètre | Epics | Note |
|---|---|---|
| Dans le run | Epics 1 à 6 | chantiers A à E du 2026-12-09 |
| Hors run | — | tag officiel `qwen4:35b-a3b`, Qwen4 sous llama.cpp, `set-v4` |

Au plus 3 stories en développement à la fois ; au plus 2 pendant une génération (voir Règles).

## Sprint 1 — Contrats, règle de RAM, moteur, premières mesures sous Ollama

| Vague | Stories en parallèle | Après |
|---|---|---|
| V0 | 1.1 (mixte) · 3.0 (humaine) · 5.1 · relecture de la spec AD-19 (second-avis puis reviewer, sans code) | PR #57 fusionnée |
| V1 | 3.1★ · 3.2 · 2.1 | 3.1 ← relecture AD-19 ; 3.2 ← 3.1 (premier commit common/backend.py poussé ; branche empilée sur 3.1) |
| V2 | 1.2 · 3.3 · 5.2 (génération, mixte) | 1.2 ← 1.1 ; 3.3 ← 3.1, 3.2 ; 5.2 ← 5.1, 2.1 |
| V3 | 3.4 · 3.5 | 3.4 ← 3.3, 2.1 ; 3.5 ← 3.0 |

## Sprint 2 — Calibration et modèles sous llama.cpp

| Vague | Stories en parallèle | Après |
|---|---|---|
| V0 | 4.1 (génération) | 4.1 ← 3.4 ; machine libre (5.2 finie) |
| V1 | 3.6 · 5.3 (génération, mixte) | 3.6 ← 4.1 ; 5.3 ← 3.5, 4.1 |

## Sprint 3 — Publication

| Vague | Stories en parallèle | Après |
|---|---|---|
| V0 | 6.1 (mixte) | 6.1 ← 1.2, 3.6, 5.2, 5.3 |

## Étapes humaines (Anaël)

- **3.0** : installation, en administrateur, de Visual Studio Build Tools (C++ desktop, CMake) et du CUDA Toolkit compatible avec CUDA 13.5 et le pilote. À faire dès le début : seule 3.5 en dépend, le reste avance.
- **1.1** : validation des valeurs AA relevées avant la fusion.
- **RAM au bureau** : pendant au moins une partie de chaque génération de 5.2 et 5.3, travailler avec les applications de bureau ouvertes, pour que `ram_available_min_mib` mesure l'usage réel. Verdict `office_use` à valider pour les cas limites (entre 2 et 3 Gio).
- **Admissions limites** : un modèle proche des 20 h projetées ou de la marge de VRAM attend une décision ; on n'en lance pas d'autre à sa place sans accord.
- **6.1** : validation avant de republier la page publique et de publier la release.

Chaque attente se signale par notification. Le run avance pendant ce temps sur ce qui n'en dépend pas.

## Règles du run

- Chaîne par story : `dev-story` (Sonnet ; Opus pour 3.1 et 3.3) → `second-avis` → `reviewer` (Opus, rebasé avant de juger). Les stories de génération (4.1, 5.2, 5.3) sont conduites par l'orchestrateur : campagne YAML par `dev-story`, revue, fusion, puis lancement.
- **Générations** : processus détaché (`Start-Process`, journal sous `data/`), une seule à la fois (`machine.lock`), suivie par `status --campaign <c> --watch 60 --notify`. Aucun téléchargement pendant une campagne : modèles et GGUF récupérés avant le lancement.
- **Checkout figé pendant une génération** : la génération tourne depuis le checkout principal, installé en mode éditable. Tant qu'elle court, interdiction d'y faire `git switch`, `pull` ou une édition : le code chargé et `harness_hash` doivent rester ceux du lancement. Les stories avancent dans des worktrees ; le checkout principal n'est mis à jour qu'entre deux campagnes.
- **Agents pendant une génération** : au plus 2 en développement, ruff et tests ciblés seulement. La RAM de la machine entière est mesurée, et une suite de tests lourde fausserait la pointe. Consigner au journal tout pic dû à un agent.
- Suite complète : par la CI de branche, jamais en local pendant le run ; `gh run watch <id> --interval 60`.
- Fichier d'état hors des PR de story : PR `chore/etat-run` à part. Après `gh pr merge`, vérifier `MERGED`, puis `git log -1` sur `main`.
- Branches : `feat/llamacpp-<sujet>`, `feat/ram-bureautique`, `bench/<campagne>` (seulement `benchmarks/quality/` et les YAML de campagne), `docs/…`. Fusion par merge commit.
- Contrat partagé envoyé tôt aux agents de V1 : signature du protocole `Backend` et noms des champs de configuration d'AD-19. Un changement de ces noms passe par l'orchestrateur et touche l'AD dans la même PR.
- STOP de génération : selon la règle de mémoire de `docs/LANCER-LA-CAMPAGNE.md` et la durée projetée au-delà de 20 h.

## Journal

- 2026-12-09 08:21 · cadrage · décision · AD-19 (marque ‡, une campagne par moteur, version dans le manifeste), REVIEW.md, epics.md et ce fichier écrits · branche docs/cadrage-llamacpp
- 2026-12-09 08:24 · run · décision · démarrage du Sprint 1 V0 ; branche docs/cadrage-llamacpp poussée, PR #57 en CI · 12b288f
- 2026-12-09 08:24 · AD-19 · second-avis · lancé (spec seule, sans code) · 12b288f
- 2026-12-09 08:24 · 1.1 · dev · lancé (worktree, feat/releve-aa-v5) · —
- 2026-12-09 08:24 · 5.1 · dev · lancé (Opus, worktree, docs/candidats-nouveaux-slm) · —
- 2026-12-09 08:24 · 3.0 · attente humaine · installation des compilateurs demandée à Anaël · —
- 2026-12-09 08:26 · PR #57 · fusion · CI verte, MERGED · 1715120
- 2026-12-09 08:27 · AD-19 · second-avis · 12 constats (6 high : harness_hash, generation.hash, signature Backend, erreurs neutres, panne, schéma qb.generation/1) · 12b288f
- 2026-12-09 08:27 · AD-19 · review · lancé (Opus, avec la liste du second avis) · —
- 2026-12-09 08:27 · 1.1 · dev · fini : 4 entrées seulement, AA v5.0.2 affiche N/A pour 13 modèles du banc ; validation d'Anaël attendue · 2f097f8
- 2026-12-09 08:27 · 1.1 · attente humaine · valeurs AA et sort de la story 1.2 (indice v5 quasi vide) · —
- 2026-12-09 08:31 · AD-19 · review · 11 constats retenus et corrigés dans la spec, 2 décisions pour Anaël (qb.generation/1 élargi sans incrément ; chemins binary et gguf dans generation.hash) · 23055e0
- 2026-12-09 08:32 · cadrage · décision · PR #58 ouverte, fusion après les 2 décisions d'Anaël sur AD-19 · 850026a
- 2026-12-09 08:32 · 2.1 · dev · lancé (Sonnet, worktree, feat/ram-bureautique), avancée car sans dépendance · —
- 2026-12-09 08:32 · 3.1 · attente humaine · décisions AD-19 (qb.generation/1, chemins dans generation.hash) · —
- 2026-12-09 08:33 · 5.1 · dev · fini : 7 candidats retenus sur 8 (Bonsai 2.5 27B écarté), fork PrismML inutile, Inkling sur llama.cpp amont ; 4 décisions pour Anaël · 4397e0f
- 2026-12-09 08:33 · 5.1 · second-avis · lancé · 4397e0f
- 2026-12-09 08:35 · 5.1 · second-avis · 9 constats (1 high : lecture de Q2_0 par llama.cpp amont non rejouée, contredite par le precheck du 2026-10-29) · 4397e0f
- 2026-12-09 08:35 · 5.1 · review · lancé (Opus) · —
- 2026-12-09 08:38 · 2.1 · dev · fini, 306 tests ciblés verts ; office_use appliqué en avertissement (décision humaine dans models.yaml) · 1d5ab6e
- 2026-12-09 08:38 · 2.1 · second-avis · lancé · 1d5ab6e
- 2026-12-09 08:40 · 5.1 · review · 4 Important corrigés (Bonsai 2 sous réserve de chargement, Nanbeige sans thinking) ; PR #59 empilée sur #58 · a355a13
- 2026-12-09 08:40 · 1.1 · décision · tags réalignés sur le registre de 5.1 ; second-avis lancé · c0d6c7b
- 2026-12-09 08:40 · 2.1 · second-avis · 3 medium (règle office_use non appliquée, minimum sans filtre de manifeste) + tests lisant la RAM réelle · 1d5ab6e
- 2026-12-09 08:40 · 2.1 · review · lancé (Opus) · —
- 2026-12-09 08:41 · 1.1 · second-avis · 1 medium : le lecteur prend le relevé le plus récent, fusionner 1.1 seul viderait la corrélation AA des rapports ; 1.1 ne se fusionne qu'avec 1.2 ou après décision d'Anaël · c0d6c7b
- 2026-12-09 08:43 · 2.1 · review · aucun Important ; tests lisant la RAM réelle corrigés ; PR #60 en CI · 549c56d
- 2026-12-09 08:52 · 2.1 · CI · verte (qualité, tests Windows) · 549c56d
- 2026-12-09 08:52 · 2.1 · fusion · PR #60 MERGED · b7f0ea6
- 2026-12-09 09:14 · run · décision · Anaël : AD-19 validée (qb.generation/1 élargi, chemins dans generation.hash) ; AA en deux colonnes (référence v4.3.2 + dernière version, relevé à chaque campagne), 1.2 réécrite ; Bonsai 2.5 27B écarté ; modèles limites lancés avec arrêt à 20 h ; Inkling en IQ4_NL (la plus fidèle), version plus compressée = autre modèle si trop lourd · —
- 2026-12-09 09:17 · run · décision · Anaël : valeurs AA v5.0.2 validées (1.1) ; Nanbeige réduit à think_on si think_off non respecté ; Bonsai 2 : question posée sur l'intérêt · —
- 2026-12-09 09:18 · run · décision · Anaël : Bonsai 2 (2B, 4B, 9B) mesurés sous llama.cpp, après un essai de chargement sous b13097 ; fork PrismML à reposer si l'essai échoue · —
- 2026-12-09 09:23 · 5.3 · décision · essai de chargement Bonsai 2 2B Q2_0 sous llama-server b13097 réussi (réponse cohérente en français, réflexion séparée) : fork PrismML inutile pour le fichier Q2_0 ; journal sous data/quality_bench/review/essai-bonsai2-20261209 · —
- 2026-12-09 09:25 · cadrage · fusion · PR #58 MERGED ; PR #59 reciblée sur main · eda2f95
- 2026-12-09 09:25 · 3.1 · dev · lancé (Opus, worktree, feat/llamacpp-contrat) · —
