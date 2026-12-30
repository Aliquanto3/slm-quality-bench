---
title: 'Banc harnais × SLM, story 11.2 : relais et proxy piège'
type: 'feature'
created: '2026-12-21'
status: 'review'
route: 'dispatch'
---

# Story 11.2 — Relais et proxy piège

Story 7.2 de [`fiche-banc-harnais.md`](../fiche-banc-harnais.md) (epic 11 du run autonome). Livré : `agents/relay.py`, `agents/egress.py`, tests sans Ollama ni réseau, [`contrat-agents.md`](../contrat-agents.md) § 8.

## Revue

### Passe 1 (2026-12-21, SHA revu 5795b26, CI verte)

Base à jour (origin/main b12b5e9, pas de rebase). Second avis (Haiku) repris point par point.

- Important, medium, second avis : corps `Transfer-Encoding: chunked` jamais lu (amont vide, keep-alive désynchronisé). Corrigé : `_read_body`, 400 si mal formé ; tests chunked + keep-alive et corps mal formé.
- Important, medium, second avis : requête en vol à la fin du passage perdue (cas des hors délai). Corrigé : rattachement à l'arrivée, ligne toujours écrite sous la clé de son passage, `end_run(drain_s=10)` attend les requêtes en vol, `RunTally.in_flight` compte le reste ; contrat § 8 dit ce que le runner lit. Tests au-delà et en deçà du délai.
- Important, medium, second avis : `num_ctx` forcé dans `options` sur les API OpenAI/Anthropic où Ollama l'ignore, et noté dans `rewrites`. Corrigé : API native seulement ; exigence `OLLAMA_CONTEXT_LENGTH=16384` (runner 11.7) et `ollama ps` (precheck 11.9) dans le contrat ; tests réalignés, exemple du § 4 corrigé.
- Important, medium, second avis : `except psutil.Error: return []` confondait échec et « aucune connexion », sans repli PowerShell ; PowerShell muet en échec (`SilentlyContinue`). Corrigé : `EgressProbeError`, repli PowerShell, marque de fin `qb-ok`, `failures` / `probe_failures` ; le runner marque `bench_error` (contrat § 8). Tests psutil simulé (arbre, processus fini, repli, échec) et PowerShell simulé.
- Important, medium, revue : amont du relais non contraint à localhost (REVIEW § 1, AD-21). Corrigé : `ValueError` hors localhost ; test.
- Nit, low, second avis : forme proxy (URL absolue) relayée vers un hôte arbitraire. Corrigé : 400 ; test.
- Nit, low, second avis : chemins comparés exactement (l'essai : suffixe). Corrigé : `generation_kind` par suffixe ; test.
- Nit, low, second avis : `/v1/completions` noté `no_think` sans coupure. Corrigé ; test (et `/messages`, `/responses`).
- Nit, low, second avis : `/api/show` et `/v1/models/<nom>` sans réécriture du modèle (404 sur alias). Corrigé, sans ligne ni compte ; test.
- Nit, low, second avis : sondage PowerShell toutes les 0,2 s (charge), `stop()` jusqu'à 30 s. Corrigé : 2 s sans psutil, délai PowerShell 20 s, `stop()` n'attend que 5 s ; tests. Mesure locale : environ 0,8 s par relevé PowerShell.
- Nit, low, second avis : branche psutil non testée. Corrigé (psutil simulé ; psutil n'est pas une dépendance du projet).
- Nit, low, second avis : `prompt_eval_count` et cache de préfixe. Reporté (Ollama réel requis) : avant 11.8, envoyer deux requêtes de même préfixe long à un vrai Ollama et comparer `prompt_eval_count` à la longueur du prompt ; limite écrite au contrat § 8.
- Complexité : 0 constat (`_Targets.add` en O(n) borné à 50 entrées).

### Passe 2 (2026-12-21, SHA revu 161c12c, CI verte)

Relu `git diff 5795b26 161c12c` ; base à jour (origin/main b12b5e9, pas de rebase). Tests relais et relevé lancés trois fois : stables.

- Nit, low, revue : taille de morceau `-1` dans un corps chunked : `rfile.read(-1)` attendait la fermeture par le client au lieu de rendre 400. Corrigé : taille négative refusée ; test paramétré.
- Nit, low, revue : `psutil` refusant l'arbre de processus (`children`, droits) levait `psutil.Error` brut : compté, mais sans repli PowerShell. Corrigé : `EgressProbeError`, repli ; test.
- Nit, low, revue : aucune borne de taille sur le corps de requête (chunked comme `Content-Length`) ; mémoire bornée par ce que le harnais local envoie réellement. Rejeté : client local, hors menace du banc.
- Nit, low, revue : une requête dont les en-têtes arrivent juste avant `end_run` mais rattachée après la lecture du corps n'est pas comptée (ou, si `begin_run` suit aussitôt, l'est au passage suivant). Rejeté : le runner arrête le harnais avant `end_run` (contrat § 8), fenêtre de l'ordre de la lecture d'un corps.
- Nit, low, revue : après `stop()` (attente de 5 s), un relevé PowerShell encore en cours peut ajouter une cible ou un échec après lecture du bilan ; le sous-processus est tué par `subprocess.run` à 20 s. Rejeté : sans effet sur le bilan au-delà de ce dernier relevé, aucun orphelin durable.
- Vérifié sans constat : `end_run` attend au plus `drain_s` (sans tenir le verrou pendant l'attente), `_record` est toujours appelé après `_claim` (décrément d'`in_flight` garanti) ; suffixes : aucun chemin non génératif d'Ollama (`/api/embed`, `/api/show`, `/v1/embeddings`, `/v1/models`, `/v1/messages/count_tokens`) n'est reconnu ; `EgressProbeError` est capturée par `poll()`, y compris au dernier relevé de `stop()`.
- Complexité : 0 constat.
