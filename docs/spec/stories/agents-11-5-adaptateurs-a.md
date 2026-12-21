---
title: 'Banc harnais × SLM, story 11.5 : adaptateurs témoin, Pi, mini-swe-agent, CodeAF, Copilot'
type: 'feature'
created: '2026-12-21'
status: 'review'
route: 'dispatch'
---

# Story 11.5 — Adaptateurs, lot A

Story de [`fiche-banc-harnais.md`](../fiche-banc-harnais.md) (7.5), sur le contrat de [`contrat-agents.md`](../contrat-agents.md) § 6 et § 8.

## Livré

- `agents/adapters/temoin.py`, `pi.py`, `mini_swe_agent.py`, `codeaf.py`, `copilot.py`, aide `_common.py` (environnement du passage, racine des harnais, lecture de version) ; témoin porté dans `agents/temoin_harness.py`, lanceur `agents/mini_lance.py`.
- Tests : `tests/test_agents_adapters_a.py` (commandes, environnements, témoin de bout en bout contre le vrai relais, `mini_lance.py` exécuté devant une doublure de `minisweagent`).

## Revue

### Passe 1 (2026-12-21, SHA revu 59b7c66, CI jugée sur le commit de revue)

Rebase sur `origin/main` d419b8a (11.2 et 11.3 fusionnées) : 1 commit, sans conflit ; ecab422 devient 59b7c66, jamais poussé, d'où la CI lue sur le commit de revue. Second avis (Haiku) repris point par point.

- **Important**, high, orchestrateur + second avis 1, 2 et 3 — environnement par liste de refus : `AWS_SECRET_ACCESS_KEY`, `AZURE_OPENAI_KEY`, réglages d'un harnais installé (`CODEAF_SYNC_URL`, `OPENAI_BASE_URL`, `NODE_OPTIONS`) hérités ; profil réel ouvert (mini-swe-agent y crée son dossier et charge un `.env`). Corrigé : liste blanche `SYSTEM_VARS` (+ `LC_*`), profil redirigé sous `config_dir` (dossiers créés), `MSWEA_GLOBAL_CONFIG_DIR` sous `config_dir`, contrat § 6 mis à jour. Vérifié sur le poste : les 5 `version_command` passent sous cet environnement et `minisweagent` + `litellm` s'importent dans le venv uv, dossier global sous `config_dir`. Le proxy (`NODE_USE_ENV_PROXY=1`) reste posé en dernier (test).
- **Important**, medium, second avis 4 — témoin qui construit ses requêtes hors `ollama/client.py`. Corrigé par décision de l'orchestrateur : exception à AD-9 écrite dans AD-21 et REVIEW.md (le témoin est un harnais, il ne parle qu'au relais).
- **Nit**, low, second avis 5 — témoin : arguments en chaîne non décodés. Corrigé : `json.loads` comme l'essai (chaîne illisible rendue au modèle comme erreur au lieu d'arrêter le témoin, écart déclaré). Sortie de `run_command` : encodage de la locale comme l'essai, `errors="replace"` gardé (déclaré).
- **Nit**, low, second avis 5 — `C:\tools\harnais` en dur. Corrigé : `$QUALITY_BENCH_HARNESS_ROOT`, lu à chaque appel.
- **Nit**, low, second avis 5 — tests manquants. Corrigé : parent avec clés et réglages de harnais, profil sous `config_dir`, `MSWEA_GLOBAL_CONFIG_DIR`, registre vide ou incomplet, `mini_lance.py` exécuté.
- Complexité : aucun constat (historique du témoin borné à 10 tours).
