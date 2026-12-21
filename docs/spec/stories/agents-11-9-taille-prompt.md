---
title: 'Banc harnais × SLM, correctif de 11.9 : taille du prompt indépendante du cache'
type: 'fix'
created: '2026-12-22'
status: 'review'
route: 'dispatch'
---

# Correctif 11.9 — Taille du prompt

## Objectif

Estimer la taille du plus gros contexte d'un passage et la consommation d'entrée sans dépendre du `prompt_eval_count` d'Ollama, que le cache de préfixe fait chuter.

## Constat

Pilote `agents-pilote-20261221` (mesure du 2026-12-22) : `tokens_in` d'une requête chute en cours de passage dans 28 passages sur 240 (Claude Code : 13 508, puis 154, 227, 147…). `max_request_tokens` (palier 8 192) et `tokens_in` sont sous-estimés. La validation du cache de préfixe échoue : il faut une mesure qui ne dépend pas du cache, avant la campagne de bureau.

## Livré

- Relais : `prompt_chars` par requête de génération, lu dans le corps déjà reçu (messages, `system`, `prompt`, `input`, `instructions`, `tools` ; JSON compact pour les structures), `null` si la mesure échoue ; bilan du passage `prompt_chars` (total) et `max_prompt_chars`, reportés par le runner.
- Schéma : champs facultatifs typés (`RUN_V1`, `REQUEST_V1`), `required` et versions inchangés (choix 11).
- Scoring : `r` par modèle = p90 de `tokens_in / prompt_chars` (requêtes où les deux > 0) ; contexte = `max(max_request_tokens, ⌈max_prompt_chars × r⌉)` pour le palier 8 192 ; `tokens_in_estimated_total` et `max_context_estimated` à côté des mesures ; rapport « estimé » avec `r` par modèle. Anciennes lignes : comportement d'avant et mise en garde. `--prefix-cache-validated` gardé pour elles.
- Doc : contrat § 4 et § 7, `docs/LANCER-AGENTS.md`.

## Critères

- Requête `/api/chat` avec messages et outils : `prompt_chars` exact, flux inchangé.
- Passage de 3 requêtes : `max_prompt_chars` et `prompt_chars` dans la ligne de passage.
- Campagne où `tokens_in` chute par cache mais `prompt_chars` croît : palier jugé sur l'estimation, `r` par modèle au rapport.
- Anciennes lignes sans `prompt_chars` : comportement actuel.

## Revue
