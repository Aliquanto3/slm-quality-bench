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

### Passe 2 (2026-12-21, SHA revu 393af93, CI en cours au rendu)

`origin/main` inchangé (d419b8a, ancêtre) : pas de rebase. Relu `git diff 59b7c66 393af93`. Vérifié sur le poste, sous `harness_environment` réel : Python (`os.urandom`, `ssl`, `asyncio`, résolution DNS), Node (`os.homedir`, `os.tmpdir`, `dns`, `child_process`) et PowerShell 5.1 (`ConvertTo-Json`, `Get-FileHash` : `PSModulePath` reconstruit par PowerShell) passent ; `mini_lance.py` exécuté par le vrai venv uv construit `DefaultAgent` + `LitellmTextbasedModel` (step_limit 15, context_window 16384), dossier global sous `config_dir`, rien sous le vrai profil.

- **Important**, medium, revue — `TEMP`, `TMP` et le profil redirigés sous `config_dir`, alors que le contrat comptait dans `outside_writes` toute écriture hors du dossier de travail et ne disait pas `config_dir` propre au passage : un runner (11.7) fidèle au texte aurait invalidé chaque passage, ou partagé profil et sessions entre passages. Corrigé dans le contrat (§ 4 `outside_writes` hors `config_dir`, § 6 `config_dir` neuf et vide à chaque passage) ; à tester dans le runner (11.7).
- **Nit**, low, revue — `USERNAME`, `COMPUTERNAME`, `PSModulePath` hors liste blanche : sans effet constaté (PowerShell reconstruit `PSModulePath`, Node et Python lisent l'identité par l'API). Rejeté : rien à corriger.
- **Nit**, low, revue — `PATH` hérité : `node` (Pi, Copilot) et les commandes du modèle se résolvent par le `PATH` du poste. Pas une régression (déjà le cas) ; la version lue par `version_command` passe par le même `node`. Rejeté.
- **Nit**, low, revue — chemins du venv mini-swe-agent et du loader Copilot calculés depuis `os.environ` du banc (vrai profil), jamais depuis l'environnement redirigé : correct. `errors="replace"` du témoin : ne masque qu'un octet illisible, pas la sortie. Doublure de `minisweagent` dans `test_mini_lance_builds_the_agent_from_its_arguments` conforme au vrai paquet 3.1.0 (vérifié ci-dessus). Aucun correctif.
- Complexité : aucun constat.
