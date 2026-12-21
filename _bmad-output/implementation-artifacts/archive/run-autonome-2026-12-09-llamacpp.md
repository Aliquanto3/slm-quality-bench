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
| V4 | 4.1 (génération) | 4.1 ← 3.4 ; machine libre (5.2 finie) |
| V5 | 3.6 · 5.3 (génération, mixte) | 3.6 ← 4.1 ; 5.3 ← 3.5, 4.1 |

## Sprint 3 — Publication

| Vague | Stories en parallèle | Après |
|---|---|---|
| V6 | 6.1 (mixte) | 6.1 ← 1.2, 3.6, 5.2, 5.3 |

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

## À la reprise (après `/clear`, état du 2026-12-10 08:20)

- 5.2 terminée (#73, #74). Aucune génération en cours ; checkout principal à jour sur `main` (f4274f6).
- 5.3 décidée par Anaël : lancer dès que prête ; applications ouvertes tout le long, nuit comprise (bureautique simulée). Préparation lancée :
  - Téléchargements lancés à 08:15 (`hf download`, session précédente ; peuvent avoir été coupés par le `/clear`) vers `data/quality_bench/sources/gguf/` : `bonsai2/Ternary-Bonsai-2-4B-Q2_0.gguf` (1,21 Go), `bonsai2/Ternary-Bonsai-2-9B-Q2_0.gguf` (2,56 Go), `inkling/Inkling-2-Mini-IQ4_NL.gguf` (17,6 Go, `ggml-org/Inkling-2-Mini-GGUF`). Déjà là : Bonsai 2 2B, Olala Q5_K_M. Vérifier tailles et sha256 ; relancer la même commande au besoin (reprise sans doublon). Aucun téléchargement pendant une campagne.
  - YAML non commencés. Deux campagnes, une par build (`docs/LANCER-LLAMACPP.md`) : fork OVHcloud `C:\tools\llama-ovh-7c8d1e7` pour Olala ; amont b13097 pour Bonsai 2 (2B, 4B, 9B) et Inkling 2 Mini IQ4_NL. Gabarit : `slm_quality_bench/campaigns/calib-llamacpp-20261209.yaml` (backend llamacpp, `sampling` explicite relevé du modèle, `-lv 4`) ; réglages de génération de `nouveaux-slm-ollama-20261209b.yaml`. Entrées `llamacpp/...` déjà dans `models.yaml` (5.1). Tests de configuration : `tests/test_campaign_files.py`. Chaîne : dev-story → second-avis → reviewer, PR, puis essais de chargement (à faire : Bonsai 4B et 9B, Inkling ; section « À vérifier avant chaque campagne » du guide), `precheck`, génération détachée.
  - Admissions limites : Inkling (17,6 Go, RAM, boucle de couches ; arrêt au-delà de 20 h projetées, décision du 2026-12-09) et Bonsai 2 9B (durée). Gemma 4 26B (16 Go) a laissé 391 Mio de RAM : Inkling risque le même verdict.
- Suivi long pendant une génération : processus détaché (`Start-Process`), car Claude Code tue ses commandes de fond quand la RAM manque (deux fois le 2026-12-10).
- Puis 6.1 : refaire le relevé AA daté (avertissement du rapport de 20261209b), validation d'Anaël avant la page publique et la release.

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
- 2026-12-09 09:31 · 3.0 · fini · Anaël : CUDA 13.5 (nvcc V13.5.79) et VS 2022 Build Tools (MSVC 14.44, SDK 10.0.26100, cl via vcvars64) installés, vérifiés ; cmake 4.4.4 · —
- 2026-12-09 09:31 · 3.1 · dev · agent interrompu par la fin de session, relancé (seul common/backend.py écrit) · —
- 2026-12-09 09:31 · 3.5 · dev · lancé, avancée car 3.0 faite (fork OVHcloud seul ; PrismML inutile ; PR #32704 à vérifier) · —
- 2026-12-09 09:36 · 5.1 · CI · verte · 8d0423b
- 2026-12-09 09:36 · 5.1 · fusion · PR #59 MERGED · 15f1b81
- 2026-12-09 09:42 · 3.1 · dev · fini, 931 tests ciblés verts ; empreintes des campagnes Ollama figées en dur ; preflight déplacé dans common/ · b926b01
- 2026-12-09 09:42 · 3.1 · second-avis · lancé · b926b01
- 2026-12-09 09:42 · 3.2 · dev · lancé (Sonnet, empilée sur feat/llamacpp-contrat) · —
- 2026-12-09 09:43 · 3.5 · dev · fini : fork OVHcloud 7c8d1e7 compilé en 9 min sous C:\tools\llama-ovh-7c8d1e7, Olala Q5_K_M chargé (37/37 couches GPU, 6135 Mio de VRAM à -c 4096) ; PR #32704 dans b13097 · 4390383
- 2026-12-09 09:43 · 3.5 · second-avis · lancé · 4390383
- 2026-12-09 09:44 · 3.5 · second-avis · 3 medium (essai Olala sans les arguments d'AD-19, marge de VRAM non établie aux paliers 8192/16384) · 4390383
- 2026-12-09 09:44 · 3.5 · review · lancé (Opus, avec nouvel essai Olala aux paliers 8192 et 16384) · —
- 2026-12-09 09:46 · 3.5 · review · 6 constats corrigés ; Olala aux paliers AD-19 : 2069 Mio libres à 8192, 1725 Mio à 16384 ; PR #61 · 9e39ab2
- 2026-12-09 09:46 · 3.1 · second-avis · 0 high ; generate ne refuse pas encore une campagne llamacpp, extra_args peut réécrire --host · b926b01
- 2026-12-09 09:46 · 3.1 · review · lancé (Opus, fusion de main avec 2.1 d'abord) · —
- 2026-12-09 09:48 · 3.2 · dev · fini, 301 tests ciblés verts, test d'intégration réel sur b13097 passé (2,1 s) ; écarts de noms /props (n_ctx_train dans /v1/models, n_ctx dans default_generation_settings) · 8619328
- 2026-12-09 09:48 · 3.2 · second-avis · lancé · 8619328
- 2026-12-09 09:50 · 3.2 · second-avis · 8 medium (classement erreur banc / échec modèle dans le flux SSE, comparaison de version par sous-chaîne, pid orphelin, Job Object silencieux) ; revue après celle de 3.1 (pile) · 8619328
- 2026-12-09 09:53 · 3.1 · review · 2 corrigés (refus de generate/precheck sous llamacpp avant 3.3, extra_args sans --host/--port/-m/-c/-ngl/-hf) ; PR #62 · 491d2fe
- 2026-12-09 09:53 · 3.2 · review · lancé (Opus, rebasé sur 3.1 revue) · —
- 2026-12-09 09:55 · 3.5 · CI · verte · 9e39ab2
- 2026-12-09 09:55 · 3.5 · fusion · PR #61 MERGED · a914cd5
- 2026-12-09 09:56 · 3.2 · review · passe 1 : 10 corrigés (anomalies de flux = erreur du banc, version par premier segment, Job Object) ; AD-19 réaligné ; pid orphelin reporté à 3.3 ; préexistant côté Ollama (flux illisible = échec du modèle) à reporter · 99979dd
- 2026-12-09 10:00 · 3.2 · review · passe 2 : 0 Important, 1 nit corrigé ; main fusionné · 6bbb2ca
- 2026-12-09 10:00 · 3.2 · décision · PR #63 vers main (pile 3.1 + 3.2), à fusionner après #62 · 6bbb2ca
- 2026-12-09 10:02 · 3.1 · CI · verte · 491d2fe
- 2026-12-09 10:02 · 3.1 · fusion · PR #62 MERGED · ea214d8
- 2026-12-09 10:03 · 3.3 · dev · lancé (Opus, empilée sur feat/llamacpp-client) · —
- 2026-12-09 10:03 · 1.2 · dev · lancé (Sonnet, avec le relevé 1.1) · —
- 2026-12-09 10:09 · 3.2 · CI · verte · 6bbb2ca
- 2026-12-09 10:09 · 3.2 · fusion · PR #63 MERGED · 9342f99
- 2026-12-09 10:10 · 5.2 · dev · lancé (Sonnet : YAML de campagne nouveaux-slm-ollama-20261209) ; téléchargement des 3 modèles Ollama lancé en détaché · —
- 2026-12-09 10:12 · 5.2 · dev · fini : YAML aux réglages de minicpm5-20261205, Nanbeige en think_off seul (think nul) faute de capacité thinking déclarée · e266d03
- 2026-12-09 10:12 · 5.2 · second-avis · lancé · e266d03
- 2026-12-09 10:13 · 5.2 · second-avis · 1 medium (aucun arrêt automatique à 20 h dans le code : STOP posé par l'orchestrateur) + 2 low, corrigés dans l'en-tête ; revue Opus non lancée (YAML seul, réglages vérifiés par test) · d3ac3c5
- 2026-12-09 10:13 · 1.2 · dev · fini, 349 tests ciblés verts · 13fdf04
- 2026-12-09 10:13 · 1.2 · second-avis · lancé · 13fdf04
- 2026-12-09 10:15 · 3.3 · dev · fini, 773 tests ciblés verts ; reports pour 3.4 (rejeu de precheck, moteur dans status, journaux écrasés) et 3.6 · 6244c4f
- 2026-12-09 10:15 · 3.3 · second-avis · lancé · 6244c4f
- 2026-12-09 10:15 · 5.2 · décision · essai Nanbeige sous Ollama 0.40.21 : thinking déclaré, think false non respecté (réflexion entre balises dans la réponse) → piste think_on seule, capacité rendue au registre (décision d'Anaël 4d) · —
- 2026-12-09 10:16 · 1.2 · second-avis · 3 medium (ancienneté de la référence, --aa-date contourne aa.yaml, qb.report/1 fermé élargi) · 13fdf04
- 2026-12-09 10:16 · 1.2 · review · lancé (Opus) · —
- 2026-12-09 10:17 · 3.3 · second-avis · 3 medium (échec de tasklist lu comme « aucun processus », contrôle du pid par nom seul, STOP non lu pendant une attente de relance) · 6244c4f
- 2026-12-09 10:17 · 3.3 · review · lancé (Opus) · —
- 2026-12-09 10:21 · 1.2 · review · passe 1 : 2 Important corrigés (--aa-date refuse une autre version que aa.yaml ; qb.report/2) ; PR #65 ; passe 2 lancée · 6b4670e
- 2026-12-09 10:23 · 3.3 · review · passe 1 : 1 Important (tasklist en échec) et 3 low corrigés, STOP pendant l'attente rejeté (conforme à AD-13) ; passe 2 lancée · a692747
- 2026-12-09 10:28 · 5.2 · fusion · PR #64 MERGED · 0122215
- 2026-12-09 10:28 · 5.2 · attente humaine · precheck refusé : steam.exe occupe le GPU ; contrôles manuels AD-13 à confirmer par Anaël (mises à jour d'Ollama et Windows Update en pause) · —
- 2026-12-09 10:32 · 1.2 · review · passe 2 : 0 Important · b7dcd91
- 2026-12-09 10:36 · 3.3 · review · passe 2 : 2 corrigés (serveur qui ne s'arrête pas : plus de second lancement par-dessus ; close() en precheck) ; passe 3 lancée · 83c5c13
- 2026-12-09 10:38 · 3.3 · review · passe 3 : 0 constat · 1af7c8d
- 2026-12-09 10:42 · 1.1+1.2 · CI · verte · b7dcd91
- 2026-12-09 10:42 · 1.1+1.2 · fusion · PR #65 MERGED · d1b013d
- 2026-12-09 11:00 · 3.3 · CI · verte, sur la branche réunie avec main (1.1+1.2) · 855047f
- 2026-12-09 11:00 · 3.3 · fusion · PR #66 MERGED · 15d52cb
- 2026-12-09 11:00 · 3.4 · dev · lancé (Sonnet ; reports de 3.3 inclus) · —
- 2026-12-09 11:05 · 3.4 · dev · fini, 368 tests ciblés verts ; STOP au-delà de 20 h en avertissement ; regex du journal à confirmer sur un vrai journal -lv 4 · c761a69
- 2026-12-09 11:05 · 3.4 · second-avis · lancé (contrôle des regex sur les journaux réels) · c761a69
- 2026-12-09 11:07 · 3.4 · second-avis · regex confirmées sur les journaux réels ; 2 medium (projection mesurée à 2048 donc indicative ; STOP en avertissement contre « n'est pas lancé » de 5.2) · c761a69
- 2026-12-09 11:07 · 3.4 · review · lancé (Opus) · —
- 2026-12-09 11:10 · 3.4 · review · passe 1 : 2 medium corrigés en doc (projection indicative ; STOP en avertissement, écart de spec consigné), 3 low corrigés · af2c057
- 2026-12-09 11:22 · 3.4 · CI · verte · af2c057
- 2026-12-09 11:22 · 3.4 · fusion · PR #67 MERGED · a0435c9
- 2026-12-09 11:34 · 5.2 · décision · Anaël : Steam fermé, contrôles AD-13 confirmés (mises à jour d'Ollama coupées, Windows Update en pause, OLLAMA_NUM_PARALLEL) ; Steam resté en zone de notification arrêté par steam.exe -shutdown · —
- 2026-12-09 11:34 · 5.2 · CI · precheck sans refus (GPU libre, RAM disponible 17,5 Gio) · a0435c9
- 2026-12-09 11:34 · 5.2 · dev · génération lancée en détaché (pid 9796, journal data/quality_bench/logs/generate-nouveaux-slm-ollama-20261209-20261209-1133.*.log) ; status --watch 60 --notify en détaché (pid 7436) · a0435c9
- 2026-12-09 11:42 · 5.2 · CI · contrôle : status sans alerte, G9v3 think_off 245/800 (242 ok, 3 truncated), 0 % d'erreur ; durées projetées 0,27 h, 0,14 h et 0,27 h par modèle (estimées), très loin des 20 h ; Nanbeige pas encore commencé · a0435c9
- 2026-12-09 11:42 · 4.1 · dev · lancé (Sonnet, worktree, feat/calib-llamacpp : YAML seul) ; blob Ollama gemma4:e4b-it-qat sha256-e8b6a059… (projecteur vision écarté) ; essai de chargement sous b13097 après 5.2 · —
- 2026-12-09 11:47 · 4.1 · dev · fini : calib-llamacpp-20261209.yaml (mainline-b13097, sampling top_k 64, top_p 0.95, min_p 0, repeat_penalty 1.0, repeat_last_n 64), registre llamacpp/gemma4-e4b-it-qat:q4_0, 102 tests ciblés verts · 6128eb5
- 2026-12-09 11:47 · 4.1 · second-avis · 1 high (repeat_penalty 1.0 contre un défaut possible de 1.1 sous Ollama 0.40.5, la version de la référence), 3 medium (justification sur 0.40.21, sampling figé en dur dans le test, écart « du moteur » qui inclut le rendu du gabarit) · 6128eb5
- 2026-12-09 11:47 · 4.1 · review · lancé (Opus, avec la liste du second avis) · —
- 2026-12-09 11:53 · 4.1 · review · passe 1 : 2 Important corrigés (justification sur 0.40.5, écart du moteur complet), high du second avis rejeté (repeat_penalty 1.0 confirmé aux tags v0.40.5 et v0.40.21) · 09dd983
- 2026-12-09 11:53 · 4.1 · PR · #68 ouverte · 09dd983
- 2026-12-09 11:55 · 3.0 · clôture · terminée sans PR (étape humaine, installation vérifiée le 2026-12-09 09:31) · —
- 2026-12-09 11:55 · run · décision · vagues numérotées V0 à V6 sur tout le run (le script avancement-run du kit 0.24.0 écrase les vagues de même nom d'un sprint à l'autre) ; correction du kit dans une session dédiée · —
- 2026-12-09 12:03 · 4.1 · CI · verte · 09dd983
- 2026-12-09 12:03 · 4.1 · fusion · PR #68 MERGED (YAML ; génération après 5.2 et essai de chargement) · 546c51e
- 2026-12-09 14:35 · 5.2 · décision · Anaël : arrêt et scission. G9v3 think_on tourne en boucle (~180 tronquées sur ~230, ~6 h restantes pour un score très bas) ; aucun moyen de sauter une piste dans une campagne commencée (pistes dans le manifeste bloquant) ; STOP posé, G9v3 reste dans la campagne d'origine (rapport --partial), Nanbeige et Gemma 4 26B dans nouveaux-slm-ollama-20261209b · —
- 2026-12-09 14:35 · 5.2 · dev · lancé (Sonnet, worktree, bench/nouveaux-slm-ollama-20261209b) · —
- 2026-12-09 14:36 · 5.2 · CI · arrêt propre à 14:35 : 1041 lignes (ok 837, truncated 193, context_exceeded 11), G9v3 think_off complète, think_on partielle · 546c51e
- 2026-12-09 14:36 · 4.1 · CI · precheck : 43/43 couches sur le GPU, 57,1 tok/s, capacités completion/thinking/tools ; blob Ollama lu par b13097 ; STOP indicatif à 29,7 h (plafond num_predict), contre 6,2 h réelles sous Ollama dans full-20261018 · 546c51e
- 2026-12-09 14:36 · 4.1 · dev · génération lancée en détaché (pid 14220, journal data/quality_bench/logs/generate-calib-llamacpp-20261209-20261209-1436.*.log) ; status --watch 60 --notify (pid 368) · 546c51e
- 2026-12-09 14:36 · 5.2 · dev · fini : nouveaux-slm-ollama-20261209b (Nanbeige think_on, Gemma 4 26B), 104 tests ciblés verts · a696974
- 2026-12-09 14:36 · 5.2 · second-avis · lancé · a696974
- 2026-12-09 14:49 · 5.2 · second-avis · 1 medium (chiffres de l'arrêt faux : think_on 241 lignes, 132 tronquées) et 1 low (verrou machine), corrigés ; revue Opus non lancée (YAML seul, égalité prouvée par test) · 78a8bd4
- 2026-12-09 14:49 · 5.2 · CI · verte · 78a8bd4
- 2026-12-09 14:49 · 5.2 · fusion · PR #69 MERGED (nouveaux-slm-ollama-20261209b) ; checkout principal laissé à 546c51e tant que 4.1 génère · 26b86f2
- 2026-12-09 14:49 · 3.6 · dev · lancé (Sonnet, worktree, feat/llamacpp-marque), avancée pendant la génération 4.1 ; écart de calibration en source configurable, rempli après 4.1 · —
- 2026-12-09 14:59 · 3.6 · dev · fini, 371 tests ciblés verts ; écart de calibration dans slm_quality_bench/calibration_gap.yaml (gap: null) · af4d984
- 2026-12-09 14:59 · 3.6 · second-avis · 1 high (schéma qb.results/1 publié sans backend ni backend_version : exports invalides), 3 medium (‡ absent de plusieurs tableaux, qb.report/2 élargi sans incrément, backend_version omis si inconnu) · af4d984
- 2026-12-09 14:59 · 3.6 · review · lancé (Opus, avec la liste du second avis) · —
- 2026-12-09 15:07 · 3.6 · review · passe 1 : 2 Important corrigés (‡ sur toutes les mentions de modèle, isort), high du second avis rejeté (champs déjà dans le schéma depuis 3.1), qb.report/2 sans incrément (champ facultatif, usage du dépôt) ; passe 2 lancée · 35fde3b
- 2026-12-09 15:07 · 3.6 · PR · #70 ouverte · 35fde3b
- 2026-12-09 15:29 · 3.6 · review · passe 2 : 0 Important (rapport Ollama identique à l'octet, vérifié sur rendu synthétique) · 1d06d85
- 2026-12-09 15:29 · 3.6 · CI · verte · 1d06d85
- 2026-12-09 15:29 · 3.6 · fusion · PR #70 MERGED ; écart de calibration à remplir dans calibration_gap.yaml après 4.1 · c979c62
- 2026-12-09 17:32 · run · décision · REVIEW.md §1 : champ facultatif sans incrément de version (option A), PR #71 fusionnée · 9ed4640
- 2026-12-09 20:30 · 4.1 · génération · finie 20:29, 1 600 lignes (ok 1 492, truncated 60, context_exceeded 48) · 9ed4640
- 2026-12-09 20:30 · 5.2 · génération · nouveaux-slm-ollama-20261209b lancée (precheck OK, pid 7036) · 9ed4640
- 2026-12-09 20:52 · 4.1 · décision · jugement opus de la calibration, plafond relevé de 4 à 10 $ (estimation prudente 8,37 $), dépensé 1,91 $ · 9ed4640
- 2026-12-09 20:52 · 4.1 · PR · #72 ouverte (écart global +0,6 pt [−0,5 ; +1,8]) · 6460248
- 2026-12-09 20:52 · 5.2 · contrôle · Nanbeige : réflexion séparée, sans balise ; 27 tronquées sur 53 (RAG) ; projection 5,1 h, Gemma 26B 12,2 h · 9ed4640
- 2026-12-09 21:02 · 4.1 · fusion · #72 fusionnée (CI verte) · 2f4ca90
- 2026-12-09 21:02 · 5.2 · PR · #73 ouverte, rapport partiel G9v3 (juge 0,86 $) · 2f4ca90
- 2026-12-09 21:14 · 5.2 · fusion · #73 fusionnée (CI verte), rapport partiel G9v3 ; reste 20261209b en génération · d6419ab
- 2026-12-10 07:20 · 5.2 · décision · Anaël : Gemma 4 26B hors usage bureautique (RAM disponible 391 Mio à la pointe, la nuit, sans bureautique ; Nanbeige ~10 Gio) ; finir think_off puis STOP posé automatiquement à 799 lignes, think_on non générée, rapport --partial ; Nanbeige fini (492 tronquées sur 800) · —
- 2026-12-10 07:53 · 5.2 · décision · Anaël : arrêt immédiat (STOP 07:53) : boucles de fond tuées par manque de mémoire, think_off ralentie (~5 h restantes) ; Gemma 4 26B think_off 427/800, partielle, hors usage (RAM) ; arrêt propre, 1 228 lignes · —
- 2026-12-10 07:56 · 5.2 · grade+judge · 1 228 lignes ; juge opus 22 critères, 0,08 $ ; Nanbeige think_on 24,6 % [21,4 ; 27,7] ; Gemma 26B think_off partielle 74,5 % sur 420 unités, non représentative · —
- 2026-12-10 07:56 · 5.2 · PR · #74 ouverte, rapport partiel 20261209b ; avertissement AA (relevé du 2026-12-09 antérieur à la fin de campagne, à refaire avant 6.1) · —
- 2026-12-10 08:08 · 5.2 · fusion · #74 MERGED (CI verte), rapport partiel 20261209b ; 5.2 done · f4274f6
- 2026-12-10 08:53 · 5.3 · décision · Anaël : génération dès que prête ; applications ouvertes tout le long, nuit comprise (bureautique simulée, p. ex. agents de code en run autonome) ; préparation tout de suite · —
- 2026-12-10 08:57 · 5.3 · reprise · Bonsai 2 4B complet ; 9B figé à 11 Mo (processus orphelin) tué et relancé avec Inkling en processus détaché (journal data/quality_bench/logs/telechargements-5.3.log) ; ancien status --watch de 20261209b arrêté · —
- 2026-12-10 08:57 · 5.3 · dev · lancé (Sonnet, bench/admission-llamacpp-20261210 : admission-llamacpp-ovh-20261210 et admission-llamacpp-amont-20261210) · —
- 2026-12-10 09:07 · 5.3 · téléchargement · Bonsai 2 9B fini 09:01 ; second téléchargement Inkling concurrent (reste de la session précédente) tué, un seul en cours · —
- 2026-12-10 09:07 · 5.3 · essais de chargement · b13097 : Bonsai 4B et 9B 33/33 couches GPU, VRAM 2,4 et 3,5 Gio à 32K, enable_thinking ; fork OVH : Olala 37/37, VRAM 7 152/8 192 Mio à 32K (1 040 Mio libres, limite), build_info b10-7c8d1e7d9, gabarit reasoning_effort ; résultats sous data/quality_bench/review/essais-5.3/ · —
- 2026-12-10 09:07 · 5.3 · dev · fini : deux YAML, Olala et Inkling en think_off seule (reasoning_effort fixé par --chat-template-kwargs), 3 questions pour Anaël · 50f4743
- 2026-12-10 09:07 · 5.3 · second-avis · lancé · 50f4743
- 2026-12-10 09:14 · 5.3 · second-avis · 10 constats (1 medium : think_on glouton, règle du banc), aucun high · 50f4743
- 2026-12-10 09:14 · 5.3 · review · aucun Important ; essais consignés dans LANCER-LLAMACPP.md ; Olala gardé à 32 768 (1 040 Mio libres) · ec1373f
- 2026-12-10 09:14 · 5.3 · décision · orchestrateur : Inkling sort de la campagne amont (Bonsai seuls), campagne à part après son essai de chargement (ngl, --n-cpu-moe dans generation_hash) ; dev relancé · ec1373f
- 2026-12-10 09:28 · 5.3 · essais de chargement · Inkling 2 Mini IQ4_NL (sha256 local = publié) : tampon de calcul CUDA ~6,8 Gio quel que soit -ub ; experts sur CPU (--n-cpu-moe 99) 7 984/8 192 Mio, -fit on 0/49 couches et encore 7 320 Mio : règle ≥ 1 Gio libre impossible sous b13097 sur la RTX 3050 ; non admis, décision à confirmer par Anaël · —
- 2026-12-10 09:28 · 5.3 · fusion · #75 MERGED (CI verte), campagnes ovh et amont (Bonsai seuls) · 7abe0cc
- 2026-12-10 09:28 · 5.3 · génération · lancer-5.3.ps1 détaché (precheck puis generate, ovh puis amont, QUALITY_BENCH_MACHINE=tour-rtx3050) ; precheck Olala OK, 37/37 GPU, 28,6 tok/s, 29,6 h projetées au plafond (avertissement) : à juger sur status · 7abe0cc
- 2026-12-10 09:28 · 6.1 · note · calib-llamacpp-20261209 et nouveaux-slm-ollama-20261209b portent le nom d'hôte (machine) : relabel-machine avant export-release · —
- 2026-12-10 09:49 · 5.3 · contrôle · Olala 112/800 en 20 min, 4 tronquées, 0 % d'échecs, fin estimée 11:16 (~2 h réelles, sous 20 h) ; amont (Bonsai) s'enchaîne ensuite par lancer-5.3.ps1 · 7abe0cc
- 2026-12-10 09:55 · 5.3 · décision · Anaël : Inkling 2 Mini retiré (trop juste en VRAM) ; Olala à séparer en 4 modèles, un par niveau de raisonnement (disabled, low, medium, high) ; recommandation pour Bonsai 2 demandée · —
- 2026-12-10 10:18 · 5.3 · décision · Anaël : Bonsai 2, option A (règles du banc, T=0 et 4 096 ; STOP de think_on si plus d'environ 40 % de tronquées sur ses ~50 premières lignes, think_off gardée, précédent G9v3) · —
- 2026-12-10 10:18 · 5.4 · cadrage · fiche « Olala par niveau de raisonnement » (clé de modèle reasoning_effort, tags -low/-medium/-high, campagne admission-llamacpp-ovh-raisonnement-20261210, ordre low, medium, high, STOP au-delà de 20 h) · 7bff9aa
- 2026-12-10 10:18 · 5.4 · dev · lancé (Sonnet, worktree slm-qb-54, feat/olala-niveaux-raisonnement) · —
- 2026-12-10 10:18 · run · règle · ne pas mettre à jour le checkout principal pendant la génération amont (harness_hash : une reprise serait bloquée) ; fusionner 5.4 sur GitHub, tirer main seulement entre deux campagnes · —
- 2026-12-10 10:21 · 5.4 · dev · fini, 407 tests ciblés verts ; generation_hash des 3 campagnes llama.cpp figés et inchangés ; aucun dédoublonnage par digest trouvé · 3e40acc
- 2026-12-10 10:21 · 5.4 · second-avis · lancé · 3e40acc
- 2026-12-10 10:23 · 5.4 · second-avis · 6 constats (2 medium d'exploitation : harness_hash, durée ; 4 low), aucun high ; generation_hash vérifiés sur la base réelle · 3e40acc
- 2026-12-10 10:23 · 5.4 · review · lancé (Opus) · —
- 2026-12-10 10:38 · 5.4 · review · aucun Important ; 2 Nit corrigés (thinking seulement si le gabarit lit reasoning_effort ; none et disabled refusés) · 401cc1d
- 2026-12-10 10:38 · 5.4 · fusion · #76 MERGED (CI verte) sur GitHub ; checkout principal NON mis à jour (génération en cours) · a695680
- 2026-12-10 10:38 · 5.4 · génération · lancer-5.4.ps1 détaché : attend la fin de lancer-5.3 (Olala puis Bonsai), fast-forward de main, precheck puis generate de admission-llamacpp-ovh-raisonnement-20261210 · a695680
- 2026-12-10 10:54 · 5.3 · contrôle · Olala 268/800, fin estimée 15:15 (~5,8 h, ralentie) ; llama-server 12 Gio de RAM, RAM libre 3,6 Gio : cache de prompts en RAM de llama-server activé par défaut (8 192 Mio, --cache-ram), inutile (cache_prompt false) ; ma boucle d'attente tuée par manque de mémoire (Claude Code) · —
- 2026-12-10 10:54 · 5.5 · dev · lancé (fix/llamacpp-cache-ram : --cache-ram 0 dans les arguments fixes du client, generation_hash inchangés) ; à fusionner et tirer sur le checkout principal AVANT la fin d'Olala pour que Bonsai en profite (risque accepté : reprise d'Olala bloquée si interrompue après) · —
- 2026-12-10 11:07 · 5.5 · second-avis · aucun high (harness_hash connu) · 58ccfbd
- 2026-12-10 11:07 · 5.5 · review · aucun Important (Sonnet, story mécanique) ; 2 Nit corrigés · f4abe79
- 2026-12-10 11:07 · 5.5 · fusion · #77 MERGED (CI verte) ; checkout principal avancé en fast-forward pendant Olala (risque accepté) : Bonsai partira avec --cache-ram 0 · 545d255
- 2026-12-10 18:05 · 5.3 · décision · Olala sans raisonnement fini à 16:52 (code 0) ; Bonsai 2B think_on gardé : 58 tronquées sur 253 (23 %, seuil 40 %) ; llama-server à 1,2 Go de RAM, sans cache de prompts · —
- 2026-12-10 18:33 · 5.3 · report · pause demandée par Anaël (jeu vidéo) : lancer-5.4 tué, STOP posé, Bonsai arrêté proprement à 18:33 (lancer-5.3.log écrit « fin des deux campagnes » à tort) ; reprise : supprimer STOP, relancer generate amont puis la campagne raisonnement · —
- 2026-12-10 19:19 · 5.3 · décision · reprise demandée par Anaël : lancer-reprise.ps1 détaché (STOP retiré, Bonsai amont puis Olala raisonnement, sans git merge pour garder le harness_hash) · —
- 2026-12-11 06:13 · 5.3 · décision · think_on gardé pour les trois Bonsai : 2B 25 % tronquées (final), 4B 28 % (final), 9B 34 % sur 274 ; 9B ~8,7 h projetées, fin Bonsai vers 10:40 · —
- 2026-12-11 14:00 · 5.3 · dev · Bonsai fini à 11:17 (code 0, 18 h 25 au total, 9B 9,2 h) · —
- 2026-12-11 14:00 · 5.4 · dev · Olala raisonnement lancée à 11:18 ; low 227/800, réflexion sur 227/227 (médiane 435 jetons), 12 % tronquées, ~8,5 h projetées (< 20 h) · —
- 2026-12-11 17:15 · 5.4 · report · pause demandée par Anaël : STOP posé, Olala raisonnement arrêtée proprement à 17:14 (411/2 400, low à 51 %, ~12,4 h projetées) ; reprise : precheck puis generate de la campagne raisonnement · —
- 2026-12-11 22:07 · 5.4 · décision · reprise demandée par Anaël : lancer-reprise-2.ps1 détaché, precheck OK, première nouvelle réponse à 22:07 (412/2 400) · —
- 2026-12-12 06:37 · 5.4 · dev · Olala low fini à 05:24 (13,2 h, 21 % tronquées) ; medium 136/800, ~8,3 h projetées ; alerte RAM disponible 1,9 Gio à la pointe (llama-server 6,4 Go, reste du poste) · —
- 2026-12-12 06:43 · 5.4 · report · pause demandée par Anaël : STOP posé, arrêt propre à 06:43 (941/2 400, medium 141/800) ; projection corrigée de l'ordre des familles : medium ~17-18 h, high probablement > 20 h · —
- 2026-12-12 07:09 · 5.4 · décision · reprise demandée par Anaël : lancer-reprise-2.ps1 relancé, precheck OK, première nouvelle réponse à 07:09 (942/2 400) · —
- 2026-12-12 09:48 · 5.4 · report · pause demandée par Anaël : STOP posé, arrêt propre à 09:48 (1 053/2 400, medium 253/800) · —
- 2026-12-12 13:09 · 5.4 · décision · reprise demandée par Anaël : lancer-reprise-2.ps1 relancé, precheck OK, première nouvelle réponse à 13:09 (1 054/2 400) · —
- 2026-12-12 15:16 · 5.4 · report · pause demandée par Anaël : STOP posé, arrêt propre à 15:16 (1 127/2 400, medium 327/800) · —
- 2026-12-12 16:05 · 5.4 · décision · reprise demandée par Anaël : lancer-reprise-2.ps1 relancé, precheck OK, génération repartie à 16:04 (medium 41 %, ~8,4 h pour medium puis ~13 h pour high) ; alerte RAM disponible 1,1 Gio à la pointe · —
- 2026-12-12 17:19 · 5.4 · report · pause demandée par Anaël : STOP posé, arrêt propre à 17:19 (medium à 49 %) ; reprise : lancer-reprise-2.ps1 · —
- 2026-12-12 18:00 · 5.4 · décision · reprise demandée par Anaël : lancer-reprise-2.ps1 relancé, precheck OK, première nouvelle réponse à 18:00 (medium 49 %) ; fin estimée dim. 13/12 vers 14:14, peu fiable sans durée connue pour high · —
- 2026-12-12 19:49 · 5.4 · décision · panne de courant (redémarrage à 19:40) ; generation.jsonl intact (1 234 lignes valides), verrous OS levés ; lancer-reprise-2.ps1 relancé par Anaël, precheck OK, première nouvelle réponse avant 19:49 (medium 54 %) ; fin estimée dim. 13/12 vers 16:49 · —
- 2026-12-12 20:15 · 5.4 · report · pause demandée par Anaël : STOP posé, arrêt propre à 20:14 (1 247 lignes, medium à 56 %) ; reprise : lancer-reprise-2.ps1 · —
- 2026-12-12 20:55 · 5.4 · décision · reprise demandée par Anaël : lancer-reprise-2.ps1 relancé, precheck OK, première nouvelle réponse avant 20:55 (1 248 lignes, medium 56 %) ; fin estimée dim. 13/12 vers 17:37 · —
- 2026-12-13 08:06 · 5.4 · dev · medium fini (16,7 h, 28 % tronquées) ; high 187/800, 88 tronquées (47 %), ~16 h projetées (< 20 h) ; fin estimée dim. 13/12 vers 20:54 · —
- 2026-12-13 08:19 · 5.4 · décision · Anaël : arrêt d'Olala high (STOP posé, arrêt propre à 08:19, 1 795/2 400, high 195/800 sans aucune question de raisonnement) ; projection high ~22,7 h (> 20 h, rapport 1,36 sur medium) et coupures en hausse (47 %) ; reprise éventuelle si les autres résultats d'Olala le placent sur la frontière de Pareto, par lancer-reprise-2.ps1 · —
- 2026-12-13 08:25 · 5.4 · dev · grade et report --partial (sans juge) : Olala think_off 37,0 % (admission-llamacpp-ovh-20261210), low 53,3 %, medium 49,6 %, high hors classement ; rapports non commités (juge opus à décider par Anaël) · —
- 2026-12-13 08:39 · 5.4 · décision · Anaël : high abandonné (Olala hors frontière de Pareto) ; jugement opus de la rédaction autorisé (plafond 15 $ par campagne), lancé sur les deux campagnes Olala · —
- 2026-12-13 09:06 · 5.4 · dev · jugement opus fini (2,43 $) ; Olala think_off 41,6 %, low 56,7 %, medium 52,4 % ; rapports en PR #78 (bench/olala-rapports) · —
- 2026-12-13 11:00 · 5.3 · dev · Bonsai notée, jugement opus 4,50 $ ; think_off 9B 64,8 %, 4B 62,5 %, 2B 43,2 % ; think_on 4B 61,2 %, 9B 59,6 %, 2B 49,6 % ; rapport en PR (bench/bonsai-rapport) · —
- 2026-12-13 21:13 · 5.3 · décision · analyse Pareto score / VRAM médiane : Bonsai 4B (1,7 Go) sur la frontière dans les deux pistes, 9B (2,8 Go) sur la frontière sans réflexion seulement, 2B en bas de frontière ; les trois dans les seuils bureautiques (RAM dispo ≥ 10,4 Gio, ≤ 9,2 h) ; verdict office_use à confirmer par Anaël · —
- 2026-12-21 09:55 · 5.3 · décision · Anaël : Bonsai 2 (2B, 4B, 9B) utilisables au bureau (office_use au registre, mesures de la campagne) ; Olala non conclu (RAM faussée par le cache de prompts, pas de remesure, hors frontière de Pareto) · —
- 2026-12-21 09:55 · 5.3 · fusion · #79 MERGED (rapport Bonsai et verdicts, CI verte) · 5e8127d
- 2026-12-21 09:55 · 5.3 · fusion · #78 MERGED (rapports Olala, non conclu consigné, CI verte) ; story 5.3 terminée · c7c88e8
- 2026-12-21 09:55 · 6.1 · note · v0.6.0 publiée le 2026-12-20 comme version d'outillage, sans export des campagnes 4.1, 5.2 et 5.3 : leur publication demande une nouvelle version, à décider par Anaël · —
- 2026-12-21 10:38 · 6.1 · décision · story passée à done par Anaël : v0.6.0 (outillage, 2026-12-20) puis v0.6.1 (résultats llama.cpp, tag sur 1a06a58) publiées, page publique mise à jour · —
