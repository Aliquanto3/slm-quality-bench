# Recherche : harnais pour la piste harnais × SLM (2026-12-20)

Recherche web du 2026-12-20, avant cadrage. Sources surtout secondaires (guides, blogs) : chaque point marqué « à vérifier » se tranche à l'essai de faisabilité, sur le poste, avec la version installée.

## 1. Contrainte qui domine tout : l'invite fixe et le contexte

- Règle d'admission actuelle : pas de débordement GPU à partir de 8 192 tokens (paliers 8 192 et 16 384). Un harnais dont l'invite fixe (consignes et descriptions d'outils) prend déjà 10 000 tokens est hors jeu au palier 8 192.
- Ordres de grandeur relevés : OpenCode démarre à environ 10,3 k tokens, ramenés à 1,3 k avec un agent réduit à bash ([billet](https://lorenzogermini.substack.com/p/drop-the-bloat)) ; Pi a une invite système de moins de 1 000 tokens ([Zechner](https://www.mariozechner.at/posts/2025-11-30-pi-coding-agent/), [Ronacher](https://lucumr.pocoo.org/2026/1/31/pi/)) ; Codex et Claude Code ont de longues invites (non chiffrées dans les sources : à mesurer).
- Piège Ollama : la taille de contexte par défaut dépend de la version (2 048, puis 4 096, puis selon la VRAM d'après une source secondaire) ; ce qui dépasse est **tronqué sans erreur** ; un `num_ctx` envoyé par le client écrase `OLLAMA_CONTEXT_LENGTH` ([doc Ollama](https://docs.ollama.com/context-length), [FAQ](https://docs.ollama.com/faq)). Le comportement de l'API compatible OpenAI (`/v1`) n'est pas documenté : à tester. Le relais d'enregistrement prévu doit donc imposer et journaliser la taille de contexte réelle.
- Conséquence : la première mesure de l'essai de faisabilité est la taille de la première requête de chaque harnais, relevée au relais.

## 2. Les agents déjà installés sur le poste

| Agent | Modèle local | Mode sans interface | Remarques | Verdict |
|---|---|---|---|---|
| **OpenCode** | Oui, Ollama via `/v1`, `--model ollama/<m>` ; `ollama launch opencode` | `opencode run --format json` ([doc](https://opencode.ai/docs/cli/commands/)) | Invite d'environ 10 k tokens, réductible par un agent personnalisé. Pas d'interrupteur de télémétrie officiel trouvé ; `OPENCODE_DISABLE_AUTOUPDATE`, `"share": "disabled"` ([config](https://opencode.ai/docs/config)) | **v1** |
| **Codex CLI** | Oui, `--oss --local-provider ollama -m <m>` ([Ollama](https://docs.ollama.com/integrations/codex)) | `codex exec` ; fournisseur à préciser explicitement, sinon erreur | Invite longue (à mesurer). Télémétrie : à vérifier | **v1** |
| **Mistral Vibe** | Oui, officiellement (vLLM, llama.cpp, LM Studio, Ollama) ; avec un fournisseur local, aucun appel à mistral.ai ([doc](https://docs.mistral.ai/vibe/code/cli/offline-models)) | `vibe -p`, `--auto-approve` | Seul agent d'un éditeur français ; port 8080 par défaut, à régler pour Ollama ; MCP et connecteurs externes à couper à part | **v1** |
| **Claude Code** | Oui, via l'API compatible Anthropic d'Ollama (≥ 0.14) ou `ollama launch claude` ([doc](https://docs.ollama.com/integrations/claude-code)) | `claude -p` | API partielle côté Ollama ; un retour d'essai juge les modèles locaux peu praticables ([Classmethod](https://dev.classmethod.jp/en/articles/claude-code-ollama-local/)). Invite lourde : risque d'échec au palier 8 192 | **v1, en point de repère** (probable échec au palier 8 192, à confirmer) |
| **Kilo Code** | Oui (`ollama/<m>`) ; un ticket signale « Ollama Cloud » seul proposé en CLI ([#6871](https://github.com/Kilo-Org/kilocode/issues/6871)) | `kilo run --auto` | Proche d'OpenCode par sa conception : apport faible face à OpenCode | **v2**, si OpenCode se montre trop lourd |
| **Antigravity** | CLI : non, modèles Gemini seulement (sources tierces) ; le SDK accepte un serveur compatible OpenAI ([Google](https://developers.googleblog.com/en/introducing-support-for-local-ai-models-in-the-antigravity-sdk/)) | Non trouvé pour la CLI | Hors jeu en CLI ; le SDK serait un harnais de plus à écrire | **Écarté** |

## 3. Harnais à ajouter

| Harnais | Pourquoi | Points relevés | Verdict |
|---|---|---|---|
| **Témoin** (boucle d'outils maison, client Ollama du dépôt) | Isole l'effet du harnais ; respecte AD-9 | À écrire (petit) | **v1, indispensable** |
| **Pi** (`@mariozechner/pi-coding-agent`) | 4 outils (read, write, edit, bash), invite de moins de 1 k tokens, remplaçable par fichier : le mieux taillé pour les petits contextes | Ollama cité parmi les fournisseurs ; mode sans interface et réglage Ollama non confirmés ([README](https://unpkg.com/@mariozechner/pi-coding-agent@0.73.1/README.md)) | **v1** |
| **mini-swe-agent** | Bash pour seul outil, sans appel d'outils structuré : marche avec tout modèle ; Python, via LiteLLM | v2.3.0 (mai 2026) ; un essai Ollama à 1/10 sur SWE-bench ([#798](https://github.com/SWE-agent/mini-swe-agent/issues/798)) | **v1** |
| **FreeHand** (Microsoft, MIT, dérivé de Pi) | Cas extrême : environ 200 mots de consignes (~0,35 k tokens), un seul outil `bash`, et le modèle gère lui-même son contexte. Aucune télémétrie ; `freehand -p` sans interface ; tout serveur compatible OpenAI (`--provider openai-chat --api-base <url>`) ; un mode d'exécution « runtime » prévu pour les bancs, en Python 3.9+ et bibliothèque standard seulement ([README](https://github.com/microsoft/FreeHand)) | **Windows natif non pris en charge** (« bientôt ») : WSL2, absent du poste, est exigé. L'auteur prévient lui-même : avec un modèle plus faible, les harnais classiques font mieux ; une critique rapporte un 7B local qui n'a jamais démarré ([Towards AI](https://pub.towardsai.net/microsofts-freehand-beat-claude-code-my-local-7b-never-got-started-90da812d1b72)) | **v1 sous condition** : à l'essai, tenter son runtime Python sous Windows avec Git Bash ; s'il échoue, v2 quand Windows sera pris en charge |
| **CodeAF** (AgentField, Apache 2.0, binaire Go unique, v0.8.x) | Seul candidat **multi-rôles** : il découpe la tâche, la répartit entre planificateur, exécutants et vérificateur, et ne fusionne que ce qui passe un contrôle. Conçu pour les modèles ouverts. Binaire Windows natif ; Ollama et tout serveur compatible OpenAI intégrés ; `codeaf do "<consigne>" --timeout 30m --json` (plan, exécution, contrôle, un objet JSON et un code de sortie) et `codeaf exec` (un seul exécutant, sans plan), prévus pour les bancs ([README](https://github.com/Agent-Field/CodeAF)) | **Télémétrie active par défaut** : `CODEAF_TELEMETRY=off` ou `DO_NOT_TRACK=1` obligatoire (AD-15) ; mise en commun des mesures de modèles coupée par défaut. Jeune : frictions signalées avec Ollama en local ([MindStudio](https://www.mindstudio.ai/blog/codeaf-coding-agent-ollama-local/)). Sur un seul GPU, tous les rôles partagent le même modèle (sinon, rechargements). Banc de l'éditeur auto-déclaré, hors SWE-bench | **v1** : comparer `do` (multi-rôles) et `exec` (un exécutant) mesure l'apport de l'orchestration à modèle égal |
| **Goose** (fondation AAIF, ex-Block) | Agent généraliste, MCP natif : le plus proche des tâches bureautiques | `goose run -t` sans interface ; installation Windows native par PowerShell ; télémétrie sur consentement, variable `GOOSE_TELEMETRY_OFF` à confirmer ([install](https://goose-docs.ai/docs/getting-started/installation), [données](https://goose-docs.ai/docs/guides/usage-data)) | **v1** |
| **smolagents** (agent qui écrit du code, agent qui appelle des outils) | Bibliothèque Python : scénarios bureautiques pilotés finement, deux styles d'agent comparables | Faire attention à `num_ctx` (défaut trop bas) | **v2** (doublon partiel avec le témoin) |
| **Qwen Code** | Mode sans interface `-p`, sortie JSON, télémétrie coupée par défaut ([doc](https://qwenlm.github.io/qwen-code-docs/en/users/features/headless)) | Branchement sur Ollama par variables `OPENAI_*` | **v2** |
| **Aider** | Classique des modèles locaux | Plus de nouvelle version depuis 0.86 (août 2025, correctif en février 2026) ; éditeur de code plus qu'agent | **Écarté** |

## 4. Liste v1 (validée par Anaël le 2026-12-20)

Le témoin, Pi, mini-swe-agent, OpenCode, Codex CLI, Mistral Vibe, Goose et CodeAF, soit 8 harnais, plus FreeHand si son runtime tourne sous Windows. Claude Code s'ajoute en point de repère, avec un échec probable au palier 8 192.

**Ajout du 2026-12-21 : Copilot CLI, dans sa version à 4 outils** (décision d'Anaël du 2026-12-21, après l'essai de faisabilité : `docs/essai-harnais-2026-12-20.md`, section Copilot CLI). Les clients d'Anaël utilisent Copilot. Le banc compte désormais 9 harnais, plus FreeHand sous condition et Claude Code en point de repère. Configuration exacte, épinglée :
- Copilot CLI 1.0.129 (npm), lancé par `node <préfixe npm>\node_modules\@github\copilot\npm-loader.js` (sous Windows, le `copilot` du PATH peut être le raccourci de VS Code) ;
- ligne de commande : `-p <tâche> --available-tools powershell view create edit --allow-all-tools --allow-all-paths --no-custom-instructions --no-auto-update --disable-builtin-mcps --no-ask-user --stream off` ;
- fournisseur : `COPILOT_PROVIDER_TYPE=openai`, `COPILOT_PROVIDER_BASE_URL=<serveur>/v1` (API `/v1/chat/completions`), `COPILOT_MODEL=<alias du modèle>`, `COPILOT_PROVIDER_MAX_PROMPT_TOKENS` réglé sur le palier (8 192 ou 16 384 ; plus petit que les consignes et les outils, Copilot refuse d'envoyer), `COPILOT_PROVIDER_MAX_OUTPUT_TOKENS=2048` ;
- trafic et isolation : `COPILOT_OFFLINE=true` (aucun trafic sortant observé), `COPILOT_AUTO_UPDATE=false`, `COPILOT_TELEMETRY_DISABLED=true`, `COPILOT_HOME` et `COPILOT_CACHE_HOME` vierges par passage, `GH_TOKEN`, `GITHUB_TOKEN` et `COPILOT_GITHUB_TOKEN` retirés de l'environnement ;
- taille de la première requête : environ 5,2 k tokens (qwen3.5:4b), donc admis aux deux paliers.

La version complète de Copilot (19 outils, environ 14,5 k tokens) n'entre pas dans la liste : elle reste une option, comme point de repère au palier 16 384 seulement. Branchements essayés le 2026-12-21 : les variables `COPILOT_PROVIDER_*` marchent sur Ollama comme sur llama-server (template d'origine du GGUF, environ 5,2 k tokens, tâche réussie aux deux budgets). La détection d'Ollama par `OLLAMA_HOST` est écartée : le mode hors ligne la refuse, et sans lui Copilot exige de valider un jeton GitHub auprès de `api.github.com`.

Trois profils se dégagent :
- **invites minimales** (environ 1 k tokens) : témoin, Pi, mini-swe-agent, et FreeHand s'il tourne sous Windows (le plus minimal, ~0,35 k tokens) ;
- **agent de code réduit** (environ 5 k tokens) : Copilot CLI à 4 outils ;
- **agents de code complets** (10 k tokens et plus) : OpenCode, Codex CLI, Vibe, Claude Code ;
- **agent généraliste MCP** : Goose ;
- **orchestration multi-rôles** : CodeAF, réduit à `exec` (un exécutant) : `do` exclu du banc par Anaël le 2026-12-20, car ses sous-processus contournent le blocage du trafic sortant (voir `docs/essai-harnais-2026-12-20.md`).

La question de fond que le banc tranche : **un petit modèle s'en sort-il mieux avec un harnais minimal ?**

## 5. Ce que l'essai de faisabilité doit établir, harnais par harnais

1. Installation et version, épinglée.
2. Lancement sans interface sous Windows natif, contre Ollama puis contre llama-server.
3. Taille de la première requête, relevée au relais.
4. Taille de contexte effectivement appliquée (`ollama ps`).
5. Appels d'outils compris par 2 modèles admis.
6. Aucun trafic sortant hors localhost : télémétrie, mise à jour automatique, téléchargement de liste de modèles.
7. Durée d'une tâche simple.

Résultats du premier essai (un modèle, Ollama, 2026-12-20) : `docs/essai-harnais-2026-12-20.md`.
