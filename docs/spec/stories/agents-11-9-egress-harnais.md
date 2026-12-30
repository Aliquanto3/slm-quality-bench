---
title: 'Banc harnais × SLM, correctif de 11.9 : trafic de démarrage de Codex, OpenCode, Vibe et Goose'
type: 'fix'
created: '2026-12-21'
status: 'review'
route: 'dispatch'
---

# Correctif 11.9 — Trafic de démarrage des harnais

L'essai de fumée `agents-fumee-20261221` (2 modèles × 10 harnais × `fichiers-01`) a marqué `invalide/egress` tous les passages de Goose, Codex, OpenCode et Vibe : des appels de démarrage des harnais eux-mêmes, bloqués (403) par le proxy piège. Objectif : les couper à la source par la configuration de chaque adaptateur, sans changer l'agent mesuré (outils, approbation, modèle, contexte). Réglages et sources : [`contrat-agents.md`](../contrat-agents.md) § 6.

## Livré

- Codex : `[features] plugins = false` (synchro des greffons « curated » : `github.com`, `api.github.com`, `chatgpt.com`).
- OpenCode : manifeste npm « déjà résolu » de `@opencode-ai/plugin` sous `config_dir` et `XDG_CONFIG_HOME/opencode` (`registry.npmjs.org`) ; `rg.exe` 15.1.0 épinglé sous `<racine>\ripgrep\`, mis en tête du `PATH` par `extra_path()` (`github.com`). `_common.harness_environment` lit ce crochet facultatif.
- Vibe : `VIBE_TEST_DISABLE_KEYRING=1` (`chat.mistral.ai` : configuration d'organisation déclenchée par la clé Mistral du trousseau Windows du poste).
- Goose : `models.dev` non coupable par configuration (fonctionnalité de compilation `online-model-meta`, appel inconditionnel) ; rien de changé, en attente d'arbitrage.
- Tests : `tests/test_agents_adapters_b.py` (configuration Codex, environnement Vibe, fichiers et `PATH` d'OpenCode, casse de `Path` gardée).

## Vérification réelle

Chaque harnais lancé une fois sous l'environnement du banc (`harness_environment` puis `EgressGuard`), contre un faux serveur local qui imite l'API (ni Ollama ni modèle) : sortie relevée avant et après. Codex, OpenCode et Vibe : aucune cible ; corps des requêtes au modèle comparés avant et après le réglage (mêmes outils, même consigne, aux identifiants près). OpenCode : un appel `grep` du faux modèle rend son résultat avec le `rg` épinglé. Goose : `models.dev:443` reste relevé.

## Reports

- Goose `models.dev` : amendement du contrat (« hôte de démarrage connu, bloqué et consigné sans invalider ») en attente d'Anaël.
- Trousseau du système : audité harnais par harnais en revue (contrat § 6). Reste non vérifié : lecture directe du Gestionnaire d'identifiants par Copilot CLI 1.0.129 et Claude Code 2.1.353 (binaires compilés, API présente). À vérifier sur un compte Windows de test (Gestionnaire d'identifiants vide puis garni d'une entrée factice `gh:github.com` et `Claude Code-credentials`) ou avec un moniteur d'API (`CredReadW`, `CredEnumerateW`) le temps d'un passage de chacun.

## Revue

### Passe 1 (2026-12-21, SHA revu ea887ba, CI verte)

Rebase sur `origin/main` (bf2bb75, retouche du runner pour le code) sans conflit ; second avis (Haiku) repris point par point.

- Important, medium, second avis 1 — `rg.exe` hors du manifeste bloquant : corrigé. Crochets facultatifs `tool_versions()` et `read_tool_versions()` d'OpenCode (`rg --version`), champ facultatif `blocking.tools` (`{"opencode.ripgrep": "15.1.0"}`, choix 11, `agents/schema.py` inchangé : `blocking` accepte les champs inconnus), `runner.check_tool_versions` relu avec les versions des harnais.
- Important, medium, second avis 2 — `rg.exe` absent non refusé : corrigé par le même contrôle, au lancement avant tout passage (`<absent : …>` ≠ `15.1.0`) puis avant chaque modèle ; tests `test_missing_auxiliary_tool_refuses_the_launch_before_any_run`, `test_auxiliary_tool_changed_between_models_stops_the_campaign`.
- Important, medium (sécurité), second avis 3 — trousseau du système : audit par harnais au contrat § 6. Vibe coupé (`VIBE_TEST_DISABLE_KEYRING=1`, sans effet de bord en usage local : clés d'API et jetons OIDC seulement) ; Goose déjà coupé (`GOOSE_DISABLE_KEYRING=1`, assertion de test ajoutée) ; Codex : `cli_auth_credentials_store = "file"` et `mcp_oauth_credentials_store = "file"` explicites (défauts et noms d'entrée déjà hors du trousseau du poste) ; OpenCode, mini-swe-agent, pi, CodeAF : aucun accès. Copilot CLI et Claude Code : aucun `gh auth token` lancé sous l'environnement du banc (faux `gh.exe` en tête du `PATH`, les neuf harnais lancés contre un relais fermé) ; lecture directe du Gestionnaire d'identifiants non vérifiable sans le lire : reporté (ci-dessus).
- Important, medium, second avis 4 — Goose `models.dev` : rejeté pour la story (arbitrage d'Anaël attendu) ; spec (Reports) et contrat § 6 le disent déjà clairement.
- Nit, low, second avis 5-7 — effets du faux greffon OpenCode et de `[features] plugins = false` sur les outils : rejeté comme défaut ; le source le borne (`@opencode-ai/plugin` ne sert qu'aux greffons utilisateur, aucun dans `config_dir` ; Codex sans greffon installé dans un `CODEX_HOME` neuf) et la vérification réelle de l'implémentation a comparé les corps envoyés au modèle avant et après. Les tests restent structurels (aucun harnais lancé en CI).
- Nit, low, second avis 9 — installation de `rg.exe` sur un autre poste : corrigé (`docs/LANCER-AGENTS.md` : URL, SHA-256 de l'archive, vérifié contre le `.sha256` publié, et de `rg.exe`, `rg --version`).
- Complexité : 0 constat (aucune structure qui grossit).
