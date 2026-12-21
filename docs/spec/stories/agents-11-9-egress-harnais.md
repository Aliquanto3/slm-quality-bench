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
- Trousseau du système : le profil redirigé (§ 6) ne le couvre pas. Vibe le lisait ; les autres harnais (Claude Code, Copilot…) ne sont pas audités ici.
