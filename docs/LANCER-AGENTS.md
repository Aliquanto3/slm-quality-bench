# Lancer une campagne d'agents

Commande `agents-run` du banc harnais × SLM (story 11.7, AD-21, `docs/spec/contrat-agents.md`). Les lignes `qb.agent_run/1` vont dans `agent-campaigns\<c>\runs.jsonl` sous `$QUALITY_BENCH_DATA` (défaut : `data\quality_bench\`), avec `manifest.json`, `requests.jsonl` et `log-agents-run.log`.

## Avant le lancement

- YAML de campagne versionné : `slm_quality_bench/campaigns/<c>.yaml`, `kind: agents` (forme dans la docstring de `slm_quality_bench/agents/runner.py` ; exemple : `agents-bureau-20261222.yaml`).
- Harnais installés aux versions épinglées par les adaptateurs (`$QUALITY_BENCH_HARNESS_ROOT`, défaut `C:\tools\harnais`) : la version lue avant le premier passage, puis avant chaque modèle, est comparée au manifeste ; un écart refuse le lancement ou arrête la campagne (code 1). Couper la mise à jour automatique des harnais pendant une campagne.
- **ripgrep 15.1.0 pour OpenCode** : `rg.exe` de la release officielle (`ripgrep-15.1.0-x86_64-pc-windows-msvc.zip`, SHA-256 `124510b94b6baa3380d051fdf4650eaa80a302c876d611e9dba0b2e18d87493a`) sous `<racine>\ripgrep\rg.exe`. Bloquant au manifeste (`blocking.tools`, contrat § 5) : absent ou d'une autre version, le runner refuse le lancement avant tout passage (code 1), sans quoi OpenCode le téléchargerait depuis GitHub et chaque passage finirait `invalide/egress`. Installation sur un autre poste :

  ```powershell
  $zip = "$env:TEMP\ripgrep-15.1.0-x86_64-pc-windows-msvc.zip"
  Invoke-WebRequest https://github.com/BurntSushi/ripgrep/releases/download/15.1.0/ripgrep-15.1.0-x86_64-pc-windows-msvc.zip -OutFile $zip
  (Get-FileHash $zip -Algorithm SHA256).Hash   # 124510B94B6BAA3380D051FDF4650EAA80A302C876D611E9DBA0B2E18D87493A
  Expand-Archive $zip "$env:TEMP\rg"
  New-Item -ItemType Directory -Force C:\tools\harnais\ripgrep
  Copy-Item "$env:TEMP\rg\ripgrep-15.1.0-x86_64-pc-windows-msvc\rg.exe" C:\tools\harnais\ripgrep\
  (Get-FileHash C:\tools\harnais\ripgrep\rg.exe -Algorithm SHA256).Hash   # DECDD4992F3F1B9A5EF9898F1B40AB16886D579D6516B4EFD3D5EAA19364E408
  C:\tools\harnais\ripgrep\rg.exe --version   # ripgrep 15.1.0 (rev af60c2de9d)
  ```
- **Ollama lancé avec `OLLAMA_CONTEXT_LENGTH=16384`** (contrat § 8) : sur les API compatibles OpenAI et Anthropic, Ollama ignore `num_ctx` et prend le contexte du serveur. Le runner refuse une autre valeur dans son propre environnement (code 2) et lit `/api/ps` après chaque passage : un contexte chargé différent arrête la campagne (code 1) sans écrire le passage joué, rejoué à la reprise.

  ```powershell
  [Environment]::SetEnvironmentVariable("OLLAMA_CONTEXT_LENGTH", "16384", "User")
  # puis quitter et relancer Ollama (icône de la barre des tâches)
  ```

- Modèles installés (`ollama pull`) : leur `digest` entre au manifeste.
- Dossiers de travail : `$QUALITY_BENCH_AGENT_RUNS` (défaut `C:\tools\harnais\runs`), refusé s'il est dans un dépôt git.
- Aucune génération en cours : `agents-run` prend `machine.lock` pour toute la campagne.

## Lancement (processus détaché)

Dans un terminal PowerShell à part, ou détaché par un agent (`Start-Process`, journal sous `data\`), jamais au premier plan du shell de Claude Code :

```powershell
cd <dépôt slm-quality-bench>
Start-Process -WindowStyle Hidden .venv\Scripts\python -ArgumentList "-m","slm_quality_bench","agents-run","--campaign","agents-bureau-20261222" -RedirectStandardError data\quality_bench\agents-run-20261222.err
```

Options : `--keep-workdirs` (garde les dossiers de travail, diagnostic), `--no-sync` (pas de synchronisation en fin de campagne), `--ollama-url`.

## Déroulement

- Ordre : modèle, puis passage (1 à 3), puis tâche, puis harnais. Un relais par modèle ; le modèle est déchargé à la fin de sa série.
- Campagne de code (`task_kind: code`) : avant tout passage, le runner contrôle l'environnement partagé (`$QUALITY_BENCH_CODE_PYTHON`, `docs/LANCER-TACHES-CODE.md`) : interpréteur absent ou cassé, ou paquet de `requirements-code-env.txt` non importable, refuse le lancement (code 1, rien d'écrit). Le dossier de cet interpréteur (`Scripts`) est placé en tête du `PATH` du harnais, pour que `python -m pytest` vise cet environnement. Le manifeste porte l'empreinte de `requirements-code-env.txt` et la version de Python (`blocking.code_env`) : les changer en cours de campagne refuse la reprise. Une campagne de bureau n'est pas concernée.
- Chaque passage : dossier neuf `<passages>\<c>\<clé>-<empreinte>\` (`work\` copie de `fixture\`, `config\` profil redirigé neuf et vide, `harness.log`), supprimé après l'écriture de la ligne.
- Verdicts du runner : `hors_delai` (délai de la tâche dépassé, harnais et descendants tués, vérificateur non joué) ; `invalide` de motif `egress` (proxy piège ou connexion directe), `outside_write` (écriture sous le dossier des passages ou les dossiers de tâches, hors `work\` et `config\`) ou `bench_error` (Ollama injoignable, relevé du trafic en échec, vérificateur qui lève, erreur du banc). Hôte de démarrage connu (Goose : `models.dev:443`, décision d'Anaël du 2026-12-21) : bloqué et relevé dans `egress_startup`, sans invalider le passage ; fixé au manifeste (`blocking.startup_hosts`) : une campagne avec Goose lancée avant ce correctif voit sa reprise refusée (manifeste différent), la relancer sous un nouveau nom. Champ facultatif `task_path_seen` : le journal du harnais cite le paquet de tâches (signalé, pas invalidé).
- Plafond par modèle (24 h, A 6) : durée cumulée des passages du modèle, et projection `cumul / faits × prévus` dès 6 passages ; au-delà, le modèle est arrêté (journalisé) et la campagne passe au suivant. Cinq erreurs du banc d'affilée (`bench_error_limit`) écartent aussi le modèle pour la session ; ses passages restants sont rejoués à la reprise.

## Suivi, arrêt, reprise

- `status --campaign <c> [--json | --watch 60]` : passages faits sur prévus, par modèle, verdicts, projection face au plafond (lecture seule).
- Arrêt propre : fichier `STOP` dans `agent-campaigns\<c>\` ou Ctrl+C, lu entre deux passages (code 0).
- Reprise : la même commande ; les passages déjà écrits ne sont pas rejoués. Un champ bloquant du manifeste changé (harnais, version, modèle, digest, tâches, code, passages…) refuse la reprise en le nommant (code 1) : prendre un nouvel identifiant de campagne.

## Synchronisation des résultats

`agents-score --campaign <c> [--prefix-cache-validated]` (story 11.8) lit le manifeste et `runs.jsonl` (lecture seule) et écrit dans le dossier de la campagne `agent_scores.jsonl` (une ligne par couple harnais × modèle et par périmètre : tout, famille, niveau), `agent_summary.json` et `agent_report.md` (comptes et motifs fermés seulement, aucun contenu de modèle). Utilisable sur une campagne en cours (mention « partielle », passages faits / prévus). Score principal : taux de `reussi` et intervalle de Wilson ; `presque`, `egress`, `outside_write` et `bench_error` comptés à part ; palier 8 192 déduit de `max_request_tokens`, estimé par `prompt_chars × r` (taille du prompt mesurée au relais, indépendante du cache de préfixe, `r` par modèle dans le rapport) quand la campagne la porte ; comparaisons appariées (McNemar exact, Holm). `--prefix-cache-validated` ne concerne plus que les anciennes campagnes sans `prompt_chars` : sans lui, le rapport met en garde sur leur palier 8 192. Le runner n'empêche plus l'écran de s'éteindre (le système reste éveillé).

`agents-sync --campaign <c> [--repo <clone>]` copie `manifest.json`, `runs.jsonl`, `requests.jsonl` et les scores (fichiers `*.json`, `*.jsonl`, `*.md` du dossier de la campagne, jamais les dossiers de travail ni les journaux) vers `agent-campaigns\<c>\` du clone du dépôt **privé** de résultats (`$QUALITY_BENCH_RESULTS_REPO`, défaut `..\slm-quality-bench-resultats`), puis commit et push sur `main`, sans PR. Un push en échec est journalisé et rend le code 0 (le commit local part à la synchro suivante) ; code 1 : commit impossible ou synchro déjà en cours ; code 2 : campagne ou dépôt introuvable, adresse de push de `origin` qui ne nomme pas `slm-quality-bench-resultats` (jamais un clone ou un worktree du dépôt public), branche autre que `main`. `agents-run` l'appelle en fin de campagne (`sync: true`) sans jamais échouer pour elle ; la synchro horaire est une tâche planifiée (story 11.9).
