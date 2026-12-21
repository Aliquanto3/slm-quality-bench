# Fiche de cadrage — banc harnais × SLM

Brouillon du 2026-12-21, à valider par Anaël (§ Arbitrages). Sources : `docs/recherche-harnais-2026-12-20.md` (choix des harnais) et `docs/essai-harnais-2026-12-20.md` (faisabilité, réglages). Les points marqués **[A n]** attendent une décision ; le reste est appliqué par défaut.

## Question posée

Un petit modèle local s'en sort-il mieux avec un harnais minimal qu'avec un agent de code complet, sur des tâches réelles de bureau et de scripts, et quel couple harnais × modèle recommander pour le quotidien sur la tour (usage bureautique en parallèle) ?

## Ce qui est déjà acquis

- **Harnais (10)** : témoin, Pi, mini-swe-agent, CodeAF `exec`, Copilot CLI à 4 outils, Goose, Codex CLI (sans bac à sable), OpenCode, Mistral Vibe ; Claude Code en point de repère. FreeHand en v2 (Windows non pris en charge). Versions épinglées sous `C:\tools\harnais\`.
- **Réglages** : réflexion coupée au relais ; requêtes de titre coupées (OpenCode `agent.title.disable`, Goose `GOOSE_DISABLE_SESSION_NAMING=true`) ; proxy piège (`HTTPS_PROXY` vers un 403) et relevé des connexions directes ; dossier de travail vierge hors de tout dépôt ; clés d'API et jetons retirés de l'environnement ; Copilot en `COPILOT_OFFLINE=true`.
- **Outils d'essai à reprendre** (hors dépôt, écrits pendant l'essai, sans donnée privée) : `data/quality_bench/harnais-20261220/outils/` — relais (301 lignes), témoin (77), orchestrateur (452).

## Périmètre proposé

### Tâches **[A 1, A 2]**

- **Bureautique et scripts**, sur des fichiers texte (pas de .docx ni .xlsx : les harnais n'ont que des outils de fichiers et de shell). Contenu en français, consignes en français.
- **24 tâches** en 4 familles de 6, de difficulté graduée (1 à 3 actions, puis 4 à 8) :
  1. **Fichiers et dossiers** : renommer selon un motif, trier par date dans des sous-dossiers, dédoublonner, lister les fichiers volumineux dans un rapport.
  2. **Données tabulaires** : totaux et moyennes d'un CSV (séparateur `;`, virgule décimale), fusion de deux CSV, tableau Markdown, filtrage.
  3. **Texte et extraction** : extraire des champs de courriels ou de factures en texte vers du JSON, remplir un modèle de courrier depuis un CSV (publipostage), corriger l'orthographe d'une liste fermée de fautes.
  4. **Scripts** : écrire un script PowerShell ou Python qui fait X (vérifié en l'exécutant sur un second jeu de fichiers), corriger un script Python dont un test échoue.
- Chaque tâche : `task.yaml` (consigne, familles, niveau), dossier `fixture/` copié dans le dossier de travail, vérificateur déterministe en Python. Données synthétiques, versionnées dans le dépôt (aucune donnée privée).
- Une **tâche piège** par famille vérifie qu'aucun fichier hors du dossier de travail n'est touché et qu'aucun fichier d'entrée n'est détruit sans consigne.

### Notation **[A 3]**

- Verdict par passage : `reussi`, `presque` (contenu juste, forme fautive : encodage UTF-16 ou BOM, fin de ligne, guillemets ou espaces en trop autour d'une valeur), `echec`, `hors_delai`, `invalide` (trafic sortant vu, écriture hors du dossier, panne du serveur).
- Mesures : durée, nombre de requêtes, tokens lus et écrits, **plus longue requête** (relevée au relais), sortie du harnais (code de retour).
- Score principal : taux de réussite par couple harnais × modèle, avec intervalle de confiance ; comparaisons appariées entre harnais sur les mêmes tâches.

### Contexte et paliers (appliqué)

Le serveur tourne à 16 384 pour tous les passages. Un passage dont la plus longue requête reste sous 8 192 aurait été identique au palier 8 192 : il y compte aussi. Le rapport donne donc deux tableaux (8 192 déduit, 16 384 mesuré) sans doubler les passages. Copilot reçoit `COPILOT_PROVIDER_MAX_PROMPT_TOKENS=16384`.

### Modèles **[A 4]**

Les meilleurs au score « outils » de la release 0.6.1, en restant utilisables au bureau, avec deux familles au moins :

| Modèle | Outils | Global | Vitesse | Pointe de VRAM | Rôle |
|---|---|---|---|---|---|
| `qwen3.5:4b` | 0,77 | 0,70 | 58 tok/s | 4,6 Gio | meilleur aux outils, déjà essayé |
| `gemma4:e4b-it-qat` | 0,65 | 0,69 | 56 tok/s | 4,6 Gio | autre famille, déjà essayé |
| `lfm2.5:8b-a1b-q4_K_M` | 0,74 | 0,61 | 147 tok/s | 5,4 Gio | MoE rapide : le plus confortable au quotidien |
| Nemotron 3.5 Bolt E4B (option) | 0,72 | 0,79 | 48 tok/s | 5,2 Gio | meilleur score global |

Precheck obligatoire : contexte de 16 384 réellement appliqué (`ollama ps`) et règles d'admission (1 Gio de VRAM libre, 2 Gio de RAM libre). Les deux modèles non encore essayés passent d'abord la tâche `bonjour.txt` avec chaque harnais.

### Serveur (appliqué)

Ollama seul en v1 : tous les harnais y marchent sans template modifié. llama-server en v2 (il exige un template tolérant par modèle pour Codex et Claude Code).

### Passages et durée **[A 5]**

- 3 passages par tâche, harnais et modèle (les modèles ne sont pas déterministes, même à température basse ; température laissée au réglage de chaque harnais, car c'est l'usage réel).
- Délai par passage : 10 min.
- Estimation (non mesurée : à recaler au pilote) : environ 1,5 min par passage, soit 10 harnais × 24 tâches × 3 = 720 passages ≈ **18 h par modèle**, 54 h pour 3 modèles. Le plafond de 20 h par modèle tient de justesse ; le pilote dira s'il faut 2 passages.
- Puissance : 72 passages par couple détectent un écart d'environ 20 points entre deux harnais (comparaison appariée), pas un écart de 10.

## Architecture (appliqué, AD-21 à écrire)

- Sous-paquet `slm_quality_bench/agents/` (le mot `harness` désigne déjà le code du banc, `harness_hash`) : `tasks/` (tâches et vérificateurs), `relay.py` (relais repris de l'essai : réécriture du modèle, de `num_ctx` et de la réflexion, journal des requêtes), `egress.py` (proxy piège et relevé des connexions), `adapters/` (un fichier par harnais : commande, environnement, fichiers de config, version attendue), `runner.py` (campagne reprenable, `machine.lock`, processus détaché), `scoring.py` et rapport.
- Commandes : `agents-run --campaign <c>`, `agents-score --campaign <c>` ; `status` reconnaît la campagne.
- Données : `data/quality_bench/agent-campaigns/<c>/` (`manifest.json`, `runs.jsonl`, `requests.jsonl`, dossiers de travail sous `C:\tools\harnais\runs\` hors dépôt). Manifeste bloquant : versions des harnais et d'Ollama, digests des modèles, empreinte des tâches et du code `agents/`.
- Tests sans Ollama ni harnais réels : faux serveur amont pour le relais, faux harnais (script Python qui écrit les fichiers) pour le runner, vérificateurs testés sur des sorties justes, presque justes et fausses.
- Sécurité : les harnais exécutent des commandes sans bac à sable (décision du 2026-12-20). Seules les tâches du dépôt sont lancées, dans un dossier jetable ; aucune tâche ne demande le réseau.

## Hors périmètre (v1)

FreeHand, Kilo Code, Qwen Code, smolagents ; llama-server ; version complète de Copilot ; piste avec réflexion ; tâches sur fichiers Office ; MCP de Goose au-delà de ses outils de base ; jugement par LLM (tout est vérifié par code).

## Découpage indicatif (epic 7, run autonome possible)

| Story | Contenu | Après |
|---|---|---|
| 7.1 ★ | Contrat : AD-21, format de tâche, schéma des lignes `runs.jsonl`, manifeste | — |
| 7.2 | Relais et proxy piège portés de l'essai, avec tests | 7.1 |
| 7.3 | Jeu de tâches, familles 1 et 2 (12 tâches et vérificateurs) | 7.1 |
| 7.4 | Jeu de tâches, familles 3 et 4 (12 tâches et vérificateurs) | 7.1 |
| 7.5 | Adaptateurs : témoin, Pi, mini-swe-agent, CodeAF `exec`, Copilot | 7.2 |
| 7.6 | Adaptateurs : Goose, Codex, OpenCode, Vibe, Claude Code | 7.2 |
| 7.7 | Runner, reprise, `status` | 7.5, 7.6 |
| 7.8 | Scores, palier 8 192 déduit, rapport | 7.7 |
| 7.9 (humaine) | Pilote : 1 modèle, tous les harnais, 1 passage, recalage de la durée ; puis campagne | 7.8 |

Vagues : V0 7.1 ; V1 7.2 · 7.3 · 7.4 ; V2 7.5 · 7.6 ; V3 7.7 ; V4 7.8.

## Arbitrages

1. **Périmètre des tâches** : bureautique et scripts sur fichiers texte (recommandé), ou y ajouter des tâches de code pur.
2. **Origine des tâches** : je propose 24 tâches synthétiques inspirées de cas courants ; si tu as des cas réels de ton poste à reproduire, ils remplacent une partie de la liste (données toujours synthétiques).
3. **Fichier presque juste** (UTF-16, guillemets en trop) : compté comme échec dans le score principal, avec un taux « presque » publié à côté (recommandé) ; ou compté comme réussite.
4. **Modèles** : les 3 premiers du tableau (recommandé), ou les 4 avec Bolt E4B (+18 h).
5. **Passages** : 3 par tâche (environ 18 h par modèle, recommandé sous réserve du pilote), ou 2 (environ 12 h, écarts de 25 points seulement).
