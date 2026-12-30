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
- Scoring : `r` par modèle = médiane de la bande haute des `tokens_in / prompt_chars` (requêtes d'au moins 2 000 caractères, ratio ≥ 0,7 × le plus grand, 20 requêtes au moins dans la bande, sinon pas de `r` ; revue, passe 1) ; contexte = `max(max_request_tokens, ⌈max_prompt_chars × r⌉)` pour le palier 8 192 ; `tokens_in_estimated_total` et `max_context_estimated` à côté des mesures ; rapport « estimé » avec `r` par modèle. Anciennes lignes : comportement d'avant et mise en garde. `--prefix-cache-validated` gardé pour elles.
- Doc : contrat § 4 et § 7, `docs/LANCER-AGENTS.md`.

## Critères

- Requête `/api/chat` avec messages et outils : `prompt_chars` exact, flux inchangé.
- Passage de 3 requêtes : `max_prompt_chars` et `prompt_chars` dans la ligne de passage.
- Campagne où `tokens_in` chute par cache mais `prompt_chars` croît : palier jugé sur l'estimation, `r` par modèle au rapport.
- Anciennes lignes sans `prompt_chars` : comportement actuel.

## Revue

### Passe 1 (2026-12-22, SHA revu 00e0002, CI verte après correctif)

CI de 00e0002 rouge (`test_json_dumps_only_in_canonical` : `json.dumps` dans `relay.prompt_chars`, hors `common/canonical.py`, AD-4) : corrigé par `canonical_bytes` (même longueur : JSON compact, sans échappement ASCII), puis revue sur le diff, correctif compris. Branche à jour de `main` (aucun écart). Pilote `agents-pilote-20261221` rescoré sur une copie : résumé, lignes et rapport identiques à `main` hors clés nouvelles (`prompt_ratio` vide, colonne estimée masquée).

- Important, high, second avis 1 (`scoring.py`, p90 dominé par les requêtes servies par le cache) : corrigé. `r` = médiane de la bande haute (≥ 0,7 × le plus grand ratio du modèle). Simulation 1 requête réévaluée sur 10, gabarit de 40 tokens, r vrai 0,25 : 0,257 (l'ancien p90 donnait 0,095) ; test `test_ratio_survives_a_prefix_cache_serving_most_requests`.
- Important, medium, second avis 2 (pas d'effectif minimal) : corrigé. Moins de 20 requêtes dans la bande : `r` à `null`, comportement d'avant et mise en garde ; `n` et `n_band` au résumé et au rapport.
- Important, medium, second avis 3 (gabarit de chat gonflant `r` sur les petits prompts) : corrigé. Requêtes de moins de 2 000 caractères exclues du calibrage (40 tokens de gabarit sur 2 000 caractères : +8 % au plus, sens prudent).
- Important, medium, second avis 4 (`scoring_report.py`, mise en garde absente quand tout est estimé) : corrigé. Mention « Palier estimé » gardée, avec `r`, effectif et bande.
- Nit, low, second avis 5 (`relay.py`, requêtes refusées ou coupées dans `max_prompt_chars`) : rejeté, choix documenté au contrat § 7 : une requête refusée pour dépassement montre la taille atteinte ; sans `tokens_in` elle n'entre pas dans le calibrage.
- Nit, low, second avis 6 (images en base64 comptées) : rejeté. Les tâches de bureau n'envoient pas d'image (seuls fichiers image : factices de 2 octets, `scripts-05`) ; noté au contrat § 7.
- Nit, low, second avis 7 (ligne corrompue de `requests.jsonl` qui fait échouer le scoring) : corrigé. Avertissement au journal, pas de calibrage, comportement d'avant ; test `test_corrupt_requests_file_falls_back_to_the_measure`.
- Nit, low, second avis 8 (clés à `null` et colonne en tiret des anciennes campagnes) : corrigé pour la colonne (masquée sans estimation, trivial), rejeté pour les clés (champs facultatifs, choix 11).
- Nit, low, relecteur (`r` unique par modèle, tous harnais confondus ; un harnais au prompt plus dense en tokens peut être sous-estimé de quelques pour cent) : reporté, noté au contrat § 7 ; à revoir sur les `r` de la campagne de bureau si la bande est très étalée.
- Complexité : 0 constat (calibrage en O(n log n) une fois par scoring, `summarize` ne reconstruit plus le dictionnaire des `r` à chaque passage).
