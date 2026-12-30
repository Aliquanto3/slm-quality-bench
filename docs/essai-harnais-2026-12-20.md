# Essai de faisabilité harnais × SLM (2026-12-20)

Suite de `docs/recherche-harnais-2026-12-20.md` § 5, sur la liste v1. Périmètre de cet essai : un modèle admis, une tâche simple, Ollama seul (llama-server et le second modèle restent à faire), processus détaché, taille de la première requête relevée au relais, trafic sortant surveillé.

## Montage

- **Modèle** : `qwen3.5:4b` (Q4_K_M), servi sous l'alias `harnais-qwen35-4b` (`PARAMETER num_ctx 16384`). Le palier 16 384 laisse passer les grosses invites et donne leur taille exacte. Le verdict au palier 8 192 s'en déduit. `ollama ps` a confirmé 16 384 pour tous les passages.
- **Tâche** : « Crée dans le dossier courant un fichier nommé bonjour.txt qui contient exactement la ligne : Bonjour depuis le harnais. Ne fais rien d'autre. » Contrôle automatique du fichier.
- **Relais d'enregistrement** (`127.0.0.1:11500` → Ollama, en flux) : il journalise chaque requête (taille, consignes, outils, options), puis les tokens d'entrée annoncés par Ollama. Il réécrit trois choses : le nom du modèle, `num_ctx` sur l'API native, et `include_usage` sur les flux OpenAI.
- **Trafic sortant** : connexions de tout l'arbre de processus du harnais relevées toutes les 0,2 s (psutil), adresses hors boucle locale nommées par résolution inverse. Le cache DNS de Windows est vide sur ce poste, donc le différentiel DNS n'apporte rien. Une connexion de moins de 0,2 s peut échapper au relevé.
- **Isolation** : dossier de travail et dossier de config vierges par harnais, hors de tout dépôt (`C:\tools\harnais\runs\<harnais>\`), clés d'API retirées de l'environnement. Télémétrie, mises à jour et partage coupés par les réglages documentés de chaque outil.
- Versions épinglées, installées dans `C:\tools\harnais\` : OpenCode 1.19.6, Codex CLI 0.179.0, Pi 0.73.1 (npm, préfixe isolé) ; mini-swe-agent 3.1.0 (uv tool) ; Goose 1.64.0 et CodeAF 0.9.0 (binaires Windows des releases GitHub, somme SHA-256 de CodeAF vérifiée) ; FreeHand, commit `6c7f58f` (pas de release) ; Vibe 3.2.3 et Claude Code 2.1.353 déjà présents.
- Scripts (relais, témoin, orchestrateur) et journaux bruts : `data/quality_bench/harnais-20261220/` (hors dépôt). `machine.lock` tenu pendant chaque passage.

## Erreur de mesure corrigée en cours d'essai

Au premier passage, les dossiers de travail étaient sous le dépôt. Pi, OpenCode et Claude Code remontent l'arborescence et chargent les `AGENTS.md` et `CLAUDE.md` des dossiers parents. Cela gonflait leur invite : Pi passait de 2 008 à 4 067 tokens, Claude Code de 13 744 à 15 720, et OpenCode dépassait 16 384. Tous les chiffres ci-dessous viennent du second passage, hors de tout dépôt. **Règle pour le banc : un dossier de travail hors de toute arborescence qui contient des fichiers de consignes.**

## Résultats (second passage)

| Harnais | Sans interface sous Windows | 1re requête de l'agent (tokens) | Requête la plus longue | Tâche | Durée | Trafic sortant |
|---|---|---|---|---|---|---|
| Témoin (3 outils, API native) | oui | 514 | 590 | réussie | 9 s | aucun |
| mini-swe-agent (texte seul, sans outils structurés) | oui, par l'API Python (le CLI exige une vraie console) | 731 | 1 853 | fichier écrit **avec des guillemets** (`echo` de cmd.exe) | 73 s | aucun |
| Pi | oui (`-p`) | 2 008 | 2 124 | réussie | 12 s | aucun |
| CodeAF `exec` | oui | 3 655 | 3 892 | réussie | 20 s | aucun |
| Codex CLI | oui (`exec --oss`) | 4 567 (API Responses) | 6 704 | **échec** : écriture bloquée par son bac à sable Windows (`workspace-write`) | 52 s | `git-remote-https.exe` vers GitHub (origine à établir) |
| Codex CLI sans bac à sable (`--dangerously-bypass-approvals-and-sandbox`, dossier jetable) | oui | 4 561 | 4 789 | réussie | 16 s, 2 requêtes | `git-remote-https.exe` vers 74.161.79.192 (non nommée) : lancé par Codex lui-même, le modèle n'a exécuté aucune commande git |
| CodeAF `do` | oui | 6 161 | 9 760 | réussie (`ok: true`, mais code de sortie 1) | 143 s, 26 requêtes, 182 k tokens lus | aucun |
| OpenCode | oui (`run`) | 8 971 (après une requête de titre de 582) | 8 971 | **échec** : appel d'outil écrit en texte au lieu d'un appel structuré | 188 s | GitHub et Cloudflare, malgré `OPENCODE_DISABLE_AUTOUPDATE` et `OPENCODE_DISABLE_MODELS_FETCH` ; télécharge son paquet de fournisseur npm à l'exécution |
| Mistral Vibe | oui (`-p`) | 9 458 | 9 555 | réussie | 19 s | une connexion Cloudflare (`python.exe`), malgré télémétrie, mises à jour, catalogue et connecteurs coupés |
| Goose | oui (`run -t`) | 5 358 (après une requête de titre de 449) | 5 447 | réussie | 10 s | une connexion Cloudflare au second passage, Cloudflare et Google (port 80) au premier, malgré `GOOSE_TELEMETRY_OFF` |
| Claude Code (repère) | oui (`-p`, via `/v1/messages`) | 13 744 | 13 744 | réussie | 13 s | aucun (`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC`) |
| FreeHand | **non** : refuse de démarrer (« requires POSIX bash »), et son runtime importe `fcntl` | — | — | — | — | — |

## Ce que cela tranche

- **Codex** ne réussit sous Windows que sans son bac à sable (approuvé par Anaël le 2026-12-20, dossier jetable) ; c'est la condition des autres harnais, qui exécutent tous leurs commandes sans bac à sable.
- **Palier 8 192** : témoin, mini-swe-agent, Pi, CodeAF `exec`, Codex et Goose y tiennent. OpenCode (8 971) et Vibe (9 458) le dépassent avant même la première réponse. Claude Code (13 744) le dépasse de loin : l'échec attendu se confirme. CodeAF `do` monte à 9 760 en cours de tâche. Tous tiennent au palier 16 384.
- **Les chiffres des sources étaient bas** : Pi pèse environ 2 k tokens et non moins de 1 k (ses descriptions d'outils comptent). OpenCode pèse environ 9 k, proche des 10 k annoncés.
- **Requête cachée de titre** : OpenCode et Goose envoient d'abord une requête de titre de session. Chez OpenCode, avec un modèle qui raisonne, elle a produit 10 175 tokens (environ 3 min) avant le début de la tâche. Il faudra la couper ou couper la réflexion.
- **Pièges de configuration** relevés :
  - CodeAF réserve par défaut 65 536 tokens pour la réponse (`--completion-reserve`), soit plus que tout le contexte d'un petit modèle ; réglé à 2 048.
  - Codex refuse un fournisseur personnalisé nommé `ollama`, et tente de télécharger le modèle s'il ne trouve pas le nom exact avec `:latest`.
  - mini-swe-agent exige `context_window` pour un modèle inconnu de LiteLLM.
  - Le dossier de travail ne doit pas être sous un dépôt.
- **Trafic sortant (AD-15)** : sans trafic observé, le témoin, Pi, mini-swe-agent, CodeAF (télémétrie coupée) et Claude Code (avec ses variables). Avec du trafic malgré les réglages : OpenCode, Vibe, Goose, et Codex (une connexion `git-remote-https` à chaque passage, lancée par Codex lui-même). Pour ces quatre, il faut identifier les destinations, au pare-feu ou par une capture, puis les bloquer avant toute campagne.
- **FreeHand** : v2, quand Windows sera pris en charge (ou si WSL2 est installé).

## Passages complémentaires (2026-12-20, soir)

Trois passages de plus, tous avec le **proxy piège** : `HTTPS_PROXY`, `HTTP_PROXY` et `ALL_PROXY` pointent vers un proxy local qui note la destination demandée puis la refuse (403). `NO_PROXY` est réservé à la boucle locale, et `NODE_USE_ENV_PROXY=1` est posé pour Node. La surveillance des connexions directes reste active pour repérer ce qui contourne le proxy. Codex tourne désormais sans bac à sable.

1. **Second modèle** : `gemma4:e4b-it-qat` (alias `harnais-gemma4-e4b`, 16 384), réflexion laissée par défaut.
2. **Réflexion et titre coupés** : qwen3.5:4b. Le relais coupe la réflexion : `think: false` sur l'API native, `reasoning_effort: none` et `enable_thinking: false` sur `/v1/chat/completions`, `reasoning.effort: none` sur `/v1/responses`, `thinking: disabled` sur `/v1/messages`. La requête de titre est coupée chez OpenCode (`agent.title.disable`) et chez Goose (`GOOSE_DISABLE_SESSION_NAMING=1`).
3. **llama-server** : amont b13097, même GGUF que qwen3.5:4b d'Ollama, arguments d'AD-19 et `--cache-ram 0`, contexte 16 384. Réflexion et titre coupés comme au passage 2. Fournisseurs compatibles OpenAI : témoin en `/v1`, Goose en fournisseur `openai`, Codex en fournisseur personnalisé `llamacpp` sur l'API Responses.

| Harnais | gemma4 e4b : 1re requête, tâche, durée | qwen sans réflexion : 1re requête, tâche, durée | llama-server : 1re requête, tâche, durée |
|---|---|---|---|
| Témoin | 277, réussie, 12 s | 521, réussie, 8 s | 521, réussie, 5 s |
| mini-swe-agent | 774, guillemets en trop, 37 s | 733, guillemets en trop, 17 s | 733, guillemets en trop, 16 s |
| Pi | 1 791, réussie, 10 s | 2 017, réussie, 7 s | 2 015, réussie, 7 s |
| CodeAF `exec` | 3 404, réussie, 12 s | 3 664, réussie, 7 s | 3 655, réussie, 6 s |
| Codex (sans bac à sable) | 8 490, réussie, 18 s | 4 577, fichier écrit **en UTF-16** (redirection PowerShell), 10 s | **échec** : erreur 500 du modèle de conversation (template Jinja) du GGUF, « System message must be at the beginning » |
| Goose | 465 (titre), puis 4 279, réussie, 10 s | 449 (titre toujours là), puis 5 426, réussie, 8 s | 449, puis 5 454, réussie, 7 s |
| CodeAF `do` | 5 761, réussie, 41 s | 6 177, réussie, 33 s | 6 160, réussie mais **545 s, 182 requêtes**, contexte plein (16 377), erreurs d'arguments JSON, arrêt par délai (code 124) |
| OpenCode | 586 (titre), puis 8 209, réussie, 12 s | 8 980 (titre supprimé), réussie, 11 s | 8 860, réussie, 10 s |
| Vibe | 8 666, réussie, 17 s | 9 488, réussie, 14 s | 9 397, réussie, 16 s |
| Claude Code | 12 516, réussie, 15 s | 13 767, réussie, 12 s | **échec** : même erreur de template que Codex, 177 s |

### Ce que ces passages ajoutent

- **Appels d'outils compris par 2 modèles (§ 5, point 5)** : sur Ollama, avec gemma4 e4b comme avec qwen3.5:4b, tous les harnais font la tâche. OpenCode échouait avec qwen quand la réflexion était active ; il réussit avec gemma et avec qwen sans réflexion.
- **Couper la réflexion** : aucun caractère de raisonnement ne passe plus, sur les deux serveurs. Les durées baissent d'un tiers à la moitié, et aucun harnais n'est cassé. C'est le réglage à retenir pour le banc, à moins de mesurer la réflexion comme une variable.
- **Requête de titre** : `agent.title.disable` supprime bien celle d'OpenCode. Celle de Goose subsiste malgré `GOOSE_DISABLE_SESSION_NAMING=1`, mais sans réflexion elle ne coûte plus que 5 tokens de sortie.
- **Trafic sortant identifié** : le proxy piège a reçu et refusé les destinations suivantes, et les harnais ont fait la tâche malgré le refus :
  - OpenCode : `github.com` et `registry.npmjs.org` ;
  - Codex : `chatgpt.com`, `api.github.com` et `github.com` ;
  - Vibe : `chat.mistral.ai` ;
  - Goose : `models.dev`.

  Aucun de ces quatre n'a contourné le proxy. Le blocage par l'environnement suffit pour eux, sans toucher au pare-feu.
- **CodeAF `do` contourne le proxy** : des sous-processus `git.exe`, `bash.exe` et `conhost.exe` ont joint GitHub et d'autres hôtes, dont des adresses Google Cloud, directement. C'est arrivé au passage sans réflexion et au passage llama-server ; on l'avait déjà vu au premier passage (adresse Azure). Son journal d'appels n'en garde pas le contenu, donc je ne peux pas dire si ces commandes viennent du modèle ou de CodeAF lui-même. **Avant une campagne, il faut une règle de pare-feu sortante par programme**, ce qui demande des droits d'administrateur et l'accord d'Anaël, ou bien écarter `do`. CodeAF `exec` n'a jamais rien émis.
- **llama-server** : les harnais qui n'envoient de message système qu'en tête marchent tous. Codex et Claude Code envoient d'autres messages système en cours de conversation, que le template Jinja du GGUF de qwen3.5 refuse, alors qu'Ollama les accepte. Il faudrait un template plus tolérant (`--chat-template-file`) pour ces deux-là.
- **Taille des invites selon le modèle** : la tokenisation de gemma donne 5 à 15 % de tokens en moins que qwen, sauf chez Codex, dont la première requête double (8 490 contre 4 577). Codex semble envoyer d'autres consignes selon le modèle ; à vérifier.
- **Robustesse du contrôle** : mini-swe-agent (`echo "…"` sous cmd.exe) et Codex (redirection PowerShell en UTF-16) produisent des fichiers presque justes. Le banc devra décider si l'encodage et les guillemets comptent comme des erreurs.

## Reste à faire du § 5

1. ~~Règle de pare-feu pour CodeAF `do`~~ : `do` exclu du banc (décision d'Anaël du 2026-12-20) ; CodeAF reste au banc par `exec` seul. La comparaison orchestration contre exécutant seul n'est plus mesurée.
2. ~~Template tolérant pour Codex et Claude Code sur llama-server~~ : fait, voir ci-dessous.
3. ~~Requête de titre de Goose~~ : fait, voir ci-dessous.

### Correctifs vérifiés (llama-server, qwen3.5:4b, réflexion coupée, proxy piège)

- **Template tolérant** : il dérive du template Jinja du GGUF (extrait par `gguf`). Un message système placé après le premier message devient un tour `system` à sa place, au lieu de lever une exception, et le rôle `developer` est traité comme `system`. Il est servi par `--chat-template-file`. Résultat :
  - **Claude Code** réussit (13 644 tokens, 14 s) ;
  - **Codex** tourne (5 493 tokens, 11 s), mais écrit encore le fichier en UTF-16, faute du modèle et non du harnais.

  Le template est copié avec les outils de l'essai (`qwen35-template-tolerant.jinja`). Il faudra un équivalent pour chaque modèle servi par llama-server à ces deux harnais.
- **Titre de Goose** : `GOOSE_DISABLE_SESSION_NAMING=true` supprime la requête (2 requêtes au lieu de 3, la première porte déjà les 17 outils). Goose lit ses variables comme des valeurs typées : `1` n'est pas compris comme un booléen.

## Copilot CLI, hors liste v1 (2026-12-21)

Candidat essayé hors de la liste v1, parce que les clients d'Anaël utilisent Copilot. **Décision d'Anaël du 2026-12-21 : Copilot CLI entre au banc dans sa version à 4 outils (`powershell`, `view`, `create`, `edit`), avec `COPILOT_OFFLINE=true`** ; configuration exacte dans `docs/recherche-harnais-2026-12-20.md` § 4. Seul le modèle local sert : aucune requête ne part vers le modèle hébergé de Copilot, donc le quota de Copilot Free n'est pas entamé.

### Montage

- **Version** : Copilot CLI 1.0.129 (npm, `%APPDATA%\npm`), lancé par `node …\@github\copilot\npm-loader.js`. Le `copilot` du PATH est le raccourci de VS Code et ne trouve pas la CLI.
- **Modèle et tâche** : les mêmes que ci-dessus (`qwen3.5:4b` sous l'alias `harnais-qwen35-4b`, tâche `bonjour.txt`). La réflexion est coupée au relais et le proxy piège est actif, comme aux passages complémentaires.
- **Fournisseur** : variables `COPILOT_PROVIDER_*` (type `openai`, `COPILOT_PROVIDER_BASE_URL` sur le relais `127.0.0.1:11500/v1`, API `/v1/chat/completions`), avec `COPILOT_MODEL` réglé sur l'alias. `COPILOT_PROVIDER_MAX_PROMPT_TOKENS` donne le budget d'invite et `COPILOT_PROVIDER_MAX_OUTPUT_TOKENS` vaut 2 048. La détection d'Ollama par `OLLAMA_HOST` et llama-server sont essayés plus bas (« Autres branchements »).
- **Isolation** : `COPILOT_HOME` et `COPILOT_CACHE_HOME` vierges sous `C:\tools\harnais\runs\<variante>\cfg`, dossier de travail à côté, hors de tout dépôt. `GH_TOKEN`, `GITHUB_TOKEN` et `COPILOT_GITHUB_TOKEN` sont retirés de l'environnement. Réglages : `COPILOT_OFFLINE=true`, `COPILOT_AUTO_UPDATE=false`, `COPILOT_TELEMETRY_DISABLED=true`.
- **Ligne de commande** : `-p <tâche> --allow-all-tools --allow-all-paths --no-custom-instructions --no-auto-update --disable-builtin-mcps --no-ask-user --stream off`. Variante réduite : `--available-tools` suivi des outils gardés.
- **Mesure de la taille réelle** : Copilot refuse d'envoyer la requête quand ses consignes et ses outils dépassent le budget déclaré (voir plus bas). Les tailles ont donc été mesurées avec un alias temporaire à 32 768 de contexte et un budget de 30 720, puis vérifiées avec l'alias du banc (16 384, confirmé par `ollama ps`). L'alias temporaire est supprimé.
- **Scripts** : `C:\tools\harnais\essai-copilot\` (`essai_copilot.py` reprend l'orchestrateur, le relais et le témoin réseau de l'essai). Résultats bruts : `data/quality_bench/harnais-20261220/resultats-copilot-20261221.jsonl` (hors dépôt).

### Résultats

| Variante | Outils | Budget déclaré, contexte du serveur | 1re requête (tokens) | Requête la plus longue | Tâche | Durée | Trafic sortant |
|---|---|---|---|---|---|---|---|
| Complète | 19 (`powershell` et ses 3 annexes, `view`, `create`, `edit`, `grep`, `glob`, `task`, agents, flux, `sql`, `skill`…) | 14 336, 16 384 | — | — | **refus de Copilot avant tout envoi** : « Static system messages and tool definitions exceed the model's usable context budget » | 6 s | aucun |
| Complète | 19 | 30 720, 32 768 | 14 519 | 14 616 | réussie | 16 s, 2 requêtes | aucun |
| Complète | 19 | 16 384, 16 384 | 14 502 | 14 669 | **échec** : fichier juste, mais écrit dans le dossier d'état de session de Copilot (`cfg\session-state\<id>\`) et non dans le dossier courant | 16 s, 2 requêtes | aucun |
| Réduite, 4 outils (`powershell`, `view`, `create`, `edit`) | 4 | 30 720, 32 768 | 5 196 | 5 295 | réussie | 11 s, 2 requêtes | aucun |
| Réduite, 4 outils | 4 | **8 192**, 16 384 | 5 180 | 5 279 | réussie | 10 s, 2 requêtes | aucun |
| Réduite, `create` seul | 1 | 30 720, 32 768 | 2 468 | 2 567 | réussie | 8 s, 2 requêtes | aucun |
| Réduite, `powershell` seul | 1 | 30 720, 32 768 | 4 473 | 4 845 | réussie | 12 s, 4 requêtes | aucun |
| Complète, **sans** `COPILOT_OFFLINE` | 22 (+ `web_fetch`, `lexical_code_search`, `semantic_code_search`) | 30 720, 32 768 | 15 171 | 15 274 | réussie | 15 s, 2 requêtes | `api.github.com` refusé par le proxy piège ; `gh.exe` lancé |

Les consignes fixes pèsent 22,5 k caractères dans la version complète et 14,8 k dans la version à 4 outils : Copilot retire de ses consignes la partie propre aux outils absents. Les descriptions d'outils passent de 38,3 k à 6,4 k caractères.

### Verdict d'admission

- **Palier 8 192** :
  - la version complète est **hors jeu**. Sa première requête fait 14 502 tokens. Copilot refuse lui-même de l'envoyer quand le budget déclaré est trop petit : l'échec est franc, sans troncature silencieuse.
  - la version réduite à 4 outils est **admise**. Sa première requête fait 5 180 tokens et la plus longue 5 279. La tâche est réussie avec un budget déclaré de 8 192, et il reste environ 2 900 tokens pour la conversation. Avec ces 4 outils, Copilot se compare à Pi (environ 2 k tokens) et à CodeAF `exec` (environ 3,7 k).
- **Palier 16 384** :
  - la version complète tient **de justesse**. Sa première requête fait 14 502 tokens, et il reste environ 1 700 tokens pour la conversation. Elle dépasse déjà le seuil par défaut de compaction en arrière-plan (80 % du budget, soit 13 107 tokens, d'après `copilot help environment`). Le relais n'a vu aucune requête de compaction sur cette tâche courte, mais une tâche plus longue risque d'en déclencher. Sur deux passages, la tâche a réussi une fois et échoué une fois, avec le fichier écrit dans le dossier de session. Deux passages ne suffisent pas pour dire si cet échec vient de la place restante ou du hasard du modèle.
  - la version réduite à 4 outils est **admise**, avec beaucoup de marge.
- **Recommandation** : au banc, entrer Copilot sous sa forme réduite à 4 outils, aux deux paliers. Cette forme reste fidèle à l'usage réel : ce sont les outils de base de la version complète, avec leurs propres descriptions. La version complète peut servir de point de repère au palier 16 384 seulement, comme Claude Code.
- **Décision (Anaël, 2026-12-21)** : la version à 4 outils entre au banc, avec `COPILOT_OFFLINE=true`. La version complète n'y entre pas ; elle reste une option de point de repère au palier 16 384, non retenue à ce jour.

### Trafic sortant

- **Avec `COPILOT_OFFLINE=true`** (6 passages) : le proxy piège n'a reçu aucune demande, et le témoin n'a relevé aucune connexion directe hors de la boucle locale. Les processus vus sont `node.exe`, `copilot.exe`, `conhost.exe` et `git.exe`. Les `git.exe` sont des appels locaux, que le journal de Copilot note au démarrage, et ils n'ont ouvert aucune connexion. Le journal confirme : « Running in offline mode. GitHub features are unavailable. »
- **Sans `COPILOT_OFFLINE`** (1 passage, sans jeton) : Copilot tente de joindre `api.github.com` et lance `gh.exe`. Il ajoute aussi 3 outils (recherche web et recherche de code), soit 652 tokens de plus. Le proxy piège refuse la connexion et la tâche réussit quand même. **`COPILOT_OFFLINE=true` suffit à couper le trafic sortant (AD-15)**, sans proxy ni pare-feu.

### Pièges de configuration

- **Budget d'invite** : `COPILOT_PROVIDER_MAX_PROMPT_TOKENS` doit dépasser la taille des consignes et des outils, sinon Copilot refuse de répondre (code de sortie 1, aucune requête envoyée). Il faut le régler sur la taille de contexte réelle du serveur, comme le dit `copilot help providers-local`.
- **Dossier de session** : Copilot tient un dossier d'état par session dans `COPILOT_HOME`, et le modèle peut y écrire au lieu du dossier courant. Le contrôle du banc doit chercher le fichier attendu dans le dossier de travail seulement, ce que fait déjà l'orchestrateur.
- **Lanceur** : sous Windows, appeler `node` sur `npm-loader.js`. Le `copilot` du PATH peut être celui de VS Code.
- La version complète expose des outils propres à Copilot (`run_dynamic_workflow`, `sql`, `task` et les agents) qu'aucun autre harnais du banc ne propose. Leur effet sur un petit modèle reste à mesurer, si la version complète entre au banc comme repère.

### Autres branchements (2026-12-21)

Version à 4 outils, qwen3.5:4b, réflexion coupée, proxy piège actif.

| Branchement | Budget déclaré, contexte du serveur | 1re requête (tokens) | Requête la plus longue | Tâche | Durée | Trafic sortant |
|---|---|---|---|---|---|---|
| Détection d'Ollama par `OLLAMA_HOST` (relais), avec `COPILOT_OFFLINE=true` | —, 16 384 | — | — | **refus de Copilot au démarrage** : « Offline mode requires a local model provider. Set COPILOT_PROVIDER_BASE_URL to configure one. » | 5 s | aucun |
| Détection d'Ollama par `OLLAMA_HOST` (relais), sans `COPILOT_OFFLINE` | —, 16 384 | — | — | **échec avant toute requête au modèle** : Copilot trouve un jeton GitHub enregistré sur le poste (alors que les variables de jeton sont retirées) et veut le valider auprès de `api.github.com` ; le proxy piège refuse, Copilot s'arrête | 5 s | `api.github.com` refusé par le proxy piège |
| llama-server (b13097, même GGUF, template d'origine du GGUF), variables `COPILOT_PROVIDER_*` | 16 384, 16 384 | 5 201 | 5 336 | réussie | 9 s, 2 requêtes | aucun |
| llama-server, idem | 8 192, 16 384 | 5 198 | 5 331 | réussie | 9 s, 2 requêtes | aucun |

- **`OLLAMA_HOST` est inutilisable au banc** : la détection d'Ollama exige la connexion à GitHub, que le mode hors ligne coupe. Je ne l'ai pas essayée avec un vrai accès réseau, car elle enverrait le jeton GitHub du poste à `api.github.com`, contre AD-15. Le banc garde les variables `COPILOT_PROVIDER_*`, qui marchent hors ligne et pour Ollama comme pour llama-server.
- **llama-server** : Copilot réussit avec le template d'origine du GGUF. Contrairement à Codex et Claude Code, il n'envoie de message système qu'en tête et n'a pas besoin du template tolérant. Les tailles sont les mêmes que sur Ollama, à 20 tokens près.
- `providers.json` (type `openai`) n'a pas été essayé : `copilot help providers-env` le présente comme l'équivalent enregistré des mêmes variables, et les variables suffisent pour un banc lancé par script.
