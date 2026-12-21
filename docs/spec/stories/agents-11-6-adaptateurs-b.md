---
title: 'Banc harnais × SLM, story 11.6 : adaptateurs Goose, Codex, OpenCode, Vibe, Claude Code'
type: 'feature'
created: '2026-12-21'
status: 'review'
route: 'dispatch'
---

# Story 11.6 — Adaptateurs, lot B

Story de [`fiche-banc-harnais.md`](../fiche-banc-harnais.md) (7.6), sur le contrat de [`contrat-agents.md`](../contrat-agents.md) § 6 et § 8.

## Livré

- `agents/adapters/goose.py`, `codex.py`, `opencode.py`, `vibe.py`, `claude_code.py`, sur les aides de `_common.py` (racine des harnais, `local_bin()`, lecture de version, environnement du passage).
- Tests : `tests/test_agents_adapters_b.py` (commandes, configuration, environnement assemblé par `harness_environment`, proxy posé en dernier).

## Revue

### Passe 1 (2026-12-21, SHA revu a652ded, CI jugée sur le commit de revue)

Rebase sur `origin/main` 431ee6b (11.5 fusionnée) : 1 commit, sans conflit ; 59e24b8 devient a652ded, jamais poussé, d'où la CI lue sur le commit de revue. Second avis (Haiku) repris point par point. Vérifié sur le poste, sous `harness_environment` réel et un `config_dir` neuf : les 5 `--version` passent et se lisent (`goose info -v` aussi) ; journaux de Goose sous `config_dir/state/logs`, fichiers temporaires de Codex sous `config_dir/tmp` ; rien de nouveau sous le vrai profil (`%APPDATA%\Block\goose`, `~\.codex`, `~\.config`, `~\.local`, `~\.cache`, `~\.vibe`, `~\.claude`). Aucun appel de modèle.

- **Important**, high, orchestrateur — adaptateurs écrits contre le contrat d'avant 11.5 : chemins en dur (`C:\tools\harnais`, `Path.home()` lu à l'import), copies locales de la lecture de version (rendait `""` au lieu d'une erreur), `XDG_*` propres à OpenCode qui écrasaient le profil redirigé. Corrigé : `harness_root()`, `npm_modules()`, `local_bin()`, `semver`, `relay_v1`, `LOCAL_KEY`, `MAX_TURNS` ; `XDG_*` d'OpenCode retirés (fournis par le profil, OpenCode les lit) ; `GOOSE_PATH_ROOT`, `CODEX_HOME`, `VIBE_HOME`, `CLAUDE_CONFIG_DIR`, `OPENCODE_CONFIG*` gardés (ces harnais les lisent en priorité).
- **Important**, high, second avis 1 — journaux de Goose sous le vrai `%APPDATA%\Block\goose` (dernier le 2026-12-21 à 13:18, hors `GOOSE_PATH_ROOT`). Corrigé par le profil redirigé ; vérifié ci-dessus (aucune écriture nouvelle).
- **Important**, medium, second avis 2 et 3 — tests de profil et de secrets sur `environment()` seul, donc vacueux. Corrigé : tests sur l'environnement assemblé, parent avec `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `MISTRAL_API_KEY`, `GITHUB_TOKEN`, `AWS_SECRET_ACCESS_KEY` et réglages de harnais du poste (`GOOSE_PROVIDER`, `CODEX_HOME`, `OPENCODE_CONFIG`) ; `USERPROFILE`, `HOME`, `APPDATA`, `LOCALAPPDATA`, `XDG_*`, `TEMP` sous `config_dir`.
- **Important**, medium, second avis 4 — Codex sans bac à sable, `-C` n'est pas un confinement. Décision d'Anaël du 2026-12-20 : consigné en limite connue au contrat § 6 (garde-fou : `outside_writes`).
- **Important**, medium, second avis 5 — proxy non testé pour ce lot. Corrigé : `HTTPS_PROXY`, `HTTP_PROXY` et `NODE_USE_ENV_PROXY=1` vérifiés pour les 5 harnais après `guard.env`.
- **Important**, medium, second avis 6 — Claude Code sans refus de WebFetch et WebSearch. Corrigé : `settings.json` (`permissions.deny`) sous `CLAUDE_CONFIG_DIR` et `--disallowedTools` ; `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` et `DISABLE_TELEMETRY` étaient déjà posés.
- **Important**, medium, revue — Claude Code en `acceptEdits`, qui refuse en `-p` toute commande hors édition de fichiers (script, tests), alors que les 4 autres harnais exécutent tout sans approbation : point de repère désavantagé sur les tâches à script et de code. Corrigé : `bypassPermissions` (les refus de `deny` restent appliqués), consigné au contrat § 6. Écart à l'essai du 2026-12-20 (`acceptEdits`, tâche sans commande) : à confirmer par Anaël.
- **Nit**, low, second avis 7 — outils de Goose : dans un `GOOSE_PATH_ROOT` vierge, `goose info -v` (1.64.0) montre actives par défaut summon, tom, scheduler, analyze, developer, extensionmanager et apps, en plus de `--with-builtin developer` (17 outils à l'essai : même configuration). Commentaire corrigé ; restreindre à developer seul changerait l'invite mesurée : reporté, décision d'Anaël.
- **Nit**, low, second avis 7 — profils Vibe et OpenCode modifiés sur le poste : sans objet, profil redirigé et `VIBE_HOME`, `OPENCODE_CONFIG_DIR` sous `config_dir`.
- Complexité : aucun constat.

### Passe 2 (2026-12-21, SHA revu e6c0dbf, CI en cours au rendu : run 50806213935, qualité verte, tests en attente)

Relu `a652ded..e6c0dbf` ; `origin/main` inchangé (431ee6b), pas de rebase. Vérifié sur le poste, sans appel de modèle, sous `harness_environment` réel et un `config_dir` neuf : les 5 exécutables résolus (`harness_root()` pour Goose, Codex, OpenCode ; `local_bin()` pour Vibe et Claude Code) sont ceux que donne `Get-Command` et rendent les versions épinglées ; `claude --help` (2.1.353) accepte `--disallowedTools <tools...>` en liste séparée par virgules, suivie d'une autre option, donc rien d'avalé ; `settings.json` écrit à la racine de `config_dir` = `CLAUDE_CONFIG_DIR` ; `opencode debug paths` place data, cache, config, state, log et tmp sous `config_dir/home` et `config_dir/tmp`, sans ses `XDG_*` ; `goose info -v` : config, sessions et journaux sous `config_dir`. `AdapterError` de `semver` n'est levée que par `parse_version`, que ni `discover_adapters` ni aucun code du banc n'appelle encore : pas de plantage du registre.

- **Important**, medium, orchestrateur — deux choix en attente d'Anaël (mode de permission de Claude Code, extensions par défaut de Goose) codés en dur dans `command()`. Corrigé : `claude_code.PERMISSION_MODE` (`bypassPermissions`, inchangé) et `goose.LOAD_DEFAULT_EXTENSIONS` (`True`, inchangé ; `False` ajoute `--no-profile`, option de `goose run` 1.64.0 « only use CLI-specified extensions ») ; tests de bascule, renvoi au contrat § 6.
- **Nit**, low, revue — `test_executables_follow_the_harness_root` recalcule `~/.local/bin` comme le code pour Vibe et Claude Code : vérifié en vrai ci-dessus, non corrigé.
- **Nit**, low, revue — `--max-turns` n'apparaît pas dans `claude --help` 2.1.353 (option cachée, utilisée à l'essai du 2026-12-20) : à confirmer au premier passage réel.
- Complexité : aucun constat.
