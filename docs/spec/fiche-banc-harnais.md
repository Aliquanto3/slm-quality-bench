# Fiche de cadrage — banc harnais × SLM

Cadrage du 2026-12-21, arbitré par Anaël le même jour (§ Décisions). Sources : `docs/recherche-harnais-2026-12-20.md` (choix des harnais) et `docs/essai-harnais-2026-12-20.md` (faisabilité, réglages). Les points marqués **[A n]** renvoient aux décisions ; le reste est appliqué par défaut.

## Question posée

Un petit modèle local s'en sort-il mieux avec un harnais minimal qu'avec un agent de code complet, sur des tâches réelles de bureau, de scripts et de code ? Quel couple harnais × modèle recommander pour le quotidien sur la tour (usage bureautique en parallèle), et **quelles tâches de code sont délégables à un outil local** plutôt qu'à Claude Code ?

## Ce qui est déjà acquis

- **Harnais (10)** : témoin, Pi, mini-swe-agent, CodeAF `exec`, Copilot CLI à 4 outils, Goose, Codex CLI (sans bac à sable), OpenCode, Mistral Vibe ; Claude Code en point de repère. FreeHand en v2 (Windows non pris en charge). Versions épinglées sous `C:\tools\harnais\`.
- **Réglages** : réflexion coupée au relais ; requêtes de titre coupées (OpenCode `agent.title.disable`, Goose `GOOSE_DISABLE_SESSION_NAMING=true`) ; proxy piège (`HTTPS_PROXY` vers un 403) et relevé des connexions directes ; dossier de travail vierge hors de tout dépôt ; clés d'API et jetons retirés de l'environnement ; Copilot en `COPILOT_OFFLINE=true`.
- **Outils d'essai à reprendre** (hors dépôt, écrits pendant l'essai, sans donnée privée) : `data/quality_bench/harnais-20261220/outils/` — relais (301 lignes), témoin (77), orchestrateur (452).

## Périmètre proposé

### Tâches **[A 1, A 2]**

- **Bureautique et scripts**, sur des fichiers texte (pas de .docx ni .xlsx : les harnais n'ont que des outils de fichiers et de shell), **plus une famille de code** (décision A 1). Contenu en français, consignes en français.
- **24 tâches de bureau** en 4 familles de 6, de difficulté graduée (1 à 3 actions, puis 4 à 8) :
  1. **Fichiers et dossiers** : renommer selon un motif, trier par date dans des sous-dossiers, dédoublonner, lister les fichiers volumineux dans un rapport.
  2. **Données tabulaires** : totaux et moyennes d'un CSV (séparateur `;`, virgule décimale), fusion de deux CSV, tableau Markdown, filtrage.
  3. **Texte et extraction** : extraire des champs de courriels ou de factures en texte vers du JSON, remplir un modèle de courrier depuis un CSV (publipostage), corriger l'orthographe d'une liste fermée de fautes.
  4. **Scripts** : écrire un script PowerShell ou Python qui fait X (vérifié en l'exécutant sur un second jeu de fichiers), corriger un script Python dont un test échoue.
5. **Code (12 tâches, campagne à part)** : de véritables tâches passées de Claude Code sur les dépôts d'Anaël (décision A 2), à trois niveaux, 4 tâches chacun, pour situer la limite de ce qui est délégable :
   - **N1, correctif localisé** : un fichier, cause visible, test qui échoue fourni ;
   - **N2, petite story** : au plus 3 fichiers, critères d'acceptation dans la consigne, tests cachés ;
   - **N3, story multi-fichiers ou refactoring** : plusieurs modules, contrat à tenir, tests cachés.

   Construction : un commit de story (ou de correctif) relu et fusionné ; le dépôt à l'état de son parent, réduit aux fichiers utiles pour tenir dans 16 384 tokens avec l'invite du harnais ; la consigne reprend le prompt de `dev-story` ; le vérificateur joue les tests du commit (cachés) et les tests existants (aucune régression), puis `ruff` à titre indicatif. Dépendances installées d'avance dans un environnement partagé, aucun réseau. Tâches tirées d'un dépôt public d'Anaël sous licence compatible : versionnées ici ; d'un dépôt privé : sous `data/` (hors dépôt), comme les questions privées.
- Chaque tâche : `task.yaml` (consigne, familles, niveau), dossier `fixture/` copié dans le dossier de travail, vérificateur déterministe en Python. Données synthétiques, versionnées dans le dépôt (aucune donnée privée).
- Une **tâche piège** par famille vérifie qu'aucun fichier hors du dossier de travail n'est touché et qu'aucun fichier d'entrée n'est détruit sans consigne.

### Notation **[A 3]**

- Verdict par passage : `reussi`, `presque` (contenu juste, forme fautive : encodage UTF-16 ou BOM, fin de ligne, guillemets ou espaces en trop autour d'une valeur), `echec`, `hors_delai`, `invalide` (trafic sortant vu, écriture hors du dossier, panne du serveur).
- Mesures : durée, nombre de requêtes, tokens lus et écrits, **plus longue requête** (relevée au relais), sortie du harnais (code de retour).
- Score principal : taux de réussite par couple harnais × modèle, avec intervalle de confiance ; comparaisons appariées entre harnais sur les mêmes tâches.

### Contexte et paliers (appliqué)

Le serveur tourne à 16 384 pour tous les passages. Un passage dont la plus longue requête reste sous 8 192 aurait été identique au palier 8 192 : il y compte aussi. Le rapport donne donc deux tableaux (8 192 déduit, 16 384 mesuré) sans doubler les passages. Copilot reçoit `COPILOT_PROVIDER_MAX_PROMPT_TOKENS=16384`.

### Modèles **[A 4]**

Les quatre retenus (décision A 4), parmi les meilleurs au score « outils » de la release 0.6.1 et utilisables au bureau :

| Modèle | Outils | Global | Vitesse | Pointe de VRAM | Rôle |
|---|---|---|---|---|---|
| `qwen3.5:4b` | 0,77 | 0,70 | 58 tok/s | 4,6 Gio | meilleur aux outils, déjà essayé |
| `gemma4:e4b-it-qat` | 0,65 | 0,69 | 56 tok/s | 4,6 Gio | autre famille, déjà essayé |
| `lfm2.5:8b-a1b-q4_K_M` | 0,74 | 0,61 | 147 tok/s | 5,4 Gio | MoE rapide : le plus confortable au quotidien |
| Nemotron 3.5 Bolt E4B | 0,72 | 0,79 | 48 tok/s | 5,2 Gio | meilleur score global |

Precheck obligatoire : contexte de 16 384 réellement appliqué (`ollama ps`) et règles d'admission (1 Gio de VRAM libre, 2 Gio de RAM libre). Les deux modèles non encore essayés passent d'abord la tâche `bonjour.txt` avec chaque harnais.

### Serveur (appliqué)

Ollama seul en v1 : tous les harnais y marchent sans template modifié. llama-server en v2 (il exige un template tolérant par modèle pour Codex et Claude Code).

### Passages et durée **[A 5]**

- 3 passages par tâche, harnais et modèle (décision A 5 ; les modèles ne sont pas déterministes ; température laissée au réglage de chaque harnais, car c'est l'usage réel).
- Délai par passage : 10 min (bureau), 20 min (code).
- Deux campagnes, dans cet ordre : **bureau**, puis **code**. Estimations non mesurées, à recaler au pilote :
  - bureau : 10 harnais × 24 tâches × 3 ≈ 720 passages à ~1,5 min ≈ **18 h par modèle**, 72 h pour 4 modèles ;
  - code : 10 × 12 × 3 = 360 passages à ~4 min ≈ **24 h par modèle**, 96 h pour 4 modèles.
- Arrêt automatique (`STOP`) d'un modèle dont la projection dépasse le plafond décidé en A 6.
- Puissance : 72 passages par couple (bureau) détectent un écart d'environ 20 points entre deux harnais (comparaison appariée) ; 36 par couple (code), environ 30 points, et 12 par niveau : le code dit surtout **jusqu'à quel niveau** un couple réussit.

## Architecture (appliqué, AD-21 à écrire)

- Sous-paquet `slm_quality_bench/agents/` (le mot `harness` désigne déjà le code du banc, `harness_hash`) : `tasks/` (tâches et vérificateurs), `relay.py` (relais repris de l'essai : réécriture du modèle, de `num_ctx` et de la réflexion, journal des requêtes), `egress.py` (proxy piège et relevé des connexions), `adapters/` (un fichier par harnais : commande, environnement, fichiers de config, version attendue), `runner.py` (campagne reprenable, `machine.lock`, processus détaché), `scoring.py` et rapport.
- Commandes : `agents-run --campaign <c>`, `agents-score --campaign <c>` ; `status` reconnaît la campagne.
- Données : `data/quality_bench/agent-campaigns/<c>/` (`manifest.json`, `runs.jsonl`, `requests.jsonl`, dossiers de travail sous `C:\tools\harnais\runs\` hors dépôt). Manifeste bloquant : versions des harnais et d'Ollama, digests des modèles, empreinte des tâches et du code `agents/`.
- Tests sans Ollama ni harnais réels : faux serveur amont pour le relais, faux harnais (script Python qui écrit les fichiers) pour le runner, vérificateurs testés sur des sorties justes, presque justes et fausses.
- Sécurité : les harnais exécutent des commandes sans bac à sable (décision du 2026-12-20). Seules les tâches du dépôt sont lancées, dans un dossier jetable ; aucune tâche ne demande le réseau.

## Hors périmètre (v1)

FreeHand, Kilo Code, Qwen Code, smolagents ; llama-server ; version complète de Copilot ; piste avec réflexion ; tâches sur fichiers Office ; MCP de Goose au-delà de ses outils de base ; jugement par LLM (tout est vérifié par code) ; tâches de code sur de gros dépôts (au-delà de 16 384 tokens).

## Découpage indicatif (epic 7, run autonome possible)

| Story | Contenu | Après |
|---|---|---|
| 7.1 ★ | Contrat : AD-21, format de tâche, schéma des lignes `runs.jsonl`, manifeste | — |
| 7.2 | Relais et proxy piège portés de l'essai, avec tests | 7.1 |
| 7.3 | Jeu de tâches, familles 1 et 2 (12 tâches et vérificateurs) | 7.1 |
| 7.4 | Jeu de tâches, familles 3 et 4 (12 tâches et vérificateurs) | 7.1 |
| 7.10 (mixte) | Jeu de tâches de code : 12 tâches réelles (N1 à N3), environnement partagé, vérificateurs par tests cachés | 7.1 |
| 7.5 | Adaptateurs : témoin, Pi, mini-swe-agent, CodeAF `exec`, Copilot | 7.2 |
| 7.6 | Adaptateurs : Goose, Codex, OpenCode, Vibe, Claude Code | 7.2 |
| 7.7 | Runner, reprise, `status`, synchronisation horaire vers le dépôt privé de résultats (`agents-sync`, aucun échec du run si le push échoue) | 7.5, 7.6 |
| 7.8 | Scores, palier 8 192 déduit, rapport | 7.7 |
| 7.9 (mixte) | Pilote : 1 modèle, tous les harnais, 1 passage par tâche, recalage de la durée ; puis campagnes bureau et code | 7.8, 7.10 |

Vagues : V0 7.1 ; V1 7.2 · 7.3 · 7.4 ; V2 7.5 · 7.6 · 7.10 ; V3 7.7 ; V4 7.8 ; V5 7.9.

## Décisions d'Anaël (2026-12-21)

1. **Périmètre : B.** Bureautique, scripts **et code** : le code est l'objectif à terme, une fois établi qu'un couple harnais × modèle suffit.
2. **Tâches : propositions acceptées** pour le bureau ; pour le code, de véritables tâches passées de Claude Code, à plusieurs niveaux de difficulté, pour identifier ce qui est délégable à un outil local.
3. **Fichier presque juste : A.** Échec dans le score principal, taux « presque » publié à côté.
4. **Modèles : B.** Les quatre, Bolt E4B compris.
5. **Passages : A.** 3 par tâche, à revoir si le pilote montre des tâches plus longues que prévu.

6. **Plafond de durée : 24 h par modèle et par campagne**, arrêt automatique au-delà. Campagne bureau d'abord ; la campagne de code ne part qu'après lecture des résultats de bureau.

## Exploitation pendant une absence d'Anaël (décisions du 2026-12-21)

- **Pilotage à distance** par le Remote Control de l'app Claude ; notification sur téléphone à chaque décision qui revient à Anaël et à la fin de chaque campagne.
- **Extinction de la tour : seulement sur demande explicite d'Anaël**, jamais automatiquement à la fin d'un run (`shutdown /s /t 600`, annulable par `shutdown /a`).
- **Synchronisation en ligne régulière des résultats** (au moins toutes les heures pendant une campagne, et à chaque fin de story ou de campagne) : manifeste, `runs.jsonl`, `requests.jsonl` et scores, jamais les dossiers de travail. Destination : dépôt GitHub **privé** `Aliquanto3/slm-quality-bench-resultats` (créé le 2026-12-21, clone à côté du banc dans `Documents\GitHub\slm-quality-bench-resultats`), commit et push sur `main` sans PR ; jamais le dépôt public, car les lignes contiennent des sorties de modèles et, pour le code, des extraits de dépôts privés.
- **Préparation vérifiée le 2026-12-21** : les 4 modèles sont présents dans Ollama (`qwen3.5:4b`, `gemma4:e4b-it-qat`, `lfm2.5:8b-a1b-q4_K_M`, `hf.co/unsloth/NVIDIA-Nemotron-3.5-Bolt-E4B-GGUF:UD-Q4_K_XL`) ; mise en veille et hibernation sur « jamais » sur secteur ; Windows Update suspendu jusqu'au 2027-01-01 ; mises à jour automatiques d'Ollama coupées.
