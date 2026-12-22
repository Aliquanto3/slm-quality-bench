# Contrats partagés du banc harnais × SLM (stories 11.1 à 11.10)

Fixés le 2026-12-21 par la story 11.1, avant tout code de banc, d'après [`fiche-banc-harnais.md`](fiche-banc-harnais.md) (décisions A 1 à A 6). AD-21 de l'architecture renvoie ici. Ces contrats sont communs à plusieurs stories : une story ne les change pas seule. Un écart découvert en cours de route s'écrit d'abord ici, puis il est envoyé aux stories en cours. Numérotation : l'« epic 7 » de la fiche est l'epic 11 du run (story 7.n de la fiche = 11.n).

## 1. Paquet, imports et fichiers

- Sous-paquet `slm_quality_bench/agents/` : le mot `harness` désigne déjà le code du banc (`harness_hash`). Ici, « harnais » (`harness` dans les champs) est l'outil d'agent mesuré.
- Il importe `common/`, `ollama/` (version d'Ollama, digest, déchargement) et `stats/` (scores, 11.8). Aucun autre sous-paquet ne l'importe, hors `__main__` (commandes de 11.7 et 11.8).
- Les schémas `qb.agent_*` vivent dans `agents/schema.py`, et non dans `common/schemas.py` : exception à REVIEW §2, écrite dans AD-21. Seul `agents/` les lit. `tests/test_package.py` liste `agents/schema.py` parmi les propriétaires de `jsonschema` ; le YAML se lit par `common/config.read_yaml`.
- `HARNESS_DIRS` ne change pas. Le manifeste d'agents hache `common` et `agents` (§ 5).
- Propriétaires des fichiers (AD-2) :

| Fichier | Propriétaire | Story |
| --- | --- | --- |
| `agents/schema.py`, `agents/checks.py`, `agents/tasks/__init__.py`, `agents/adapters/__init__.py` | contrat (cette page) | 11.1 |
| `agents/relay.py`, `agents/egress.py` | relais et proxy piège | 11.2 |
| `agents/tasks/bureau/fichiers/…`, `agents/tasks/bureau/tableurs/…` | tâches familles 1 et 2 | 11.3 |
| `agents/tasks/bureau/texte/…`, `agents/tasks/bureau/scripts/…` | tâches familles 3 et 4 | 11.4 |
| `agents/adapters/{temoin,pi,mini_swe_agent,codeaf,copilot}.py` | adaptateurs, lot 1 | 11.5 |
| `agents/adapters/{goose,codex,opencode,vibe,claude_code}.py` | adaptateurs, lot 2 | 11.6 |
| `agents/runner.py`, `agents/sync.py`, `monitor/` (reconnaissance) | runner, `agents-run`, `agents-sync`, `status` | 11.7 |
| `agents/scoring.py`, rapport | `agents-score` | 11.8 |
| `agents/tasks/code/…` (publiques), `$QUALITY_BENCH_DATA/agent-tasks/code/…` (privées) | tâches de code | 11.10 |
| `agent-campaigns/<c>/manifest.json`, `runs.jsonl`, `requests.jsonl` | runner (11.7), seul écrivain | 11.7 |

## 2. Tâche `qb.agent_task/1`

Un dossier par tâche, nommé par son `id` :

- versionnées : `agents/tasks/bureau/<famille>/<id>/` et `agents/tasks/code/<id>/` ;
- privées (code tiré d'un dépôt privé), hors dépôt : `$QUALITY_BENCH_DATA/agent-tasks/code/<id>/`.

Contenu : `task.yaml`, `verify.py` et, s'il y a des fichiers d'entrée, `fixture/`, copié tel quel dans le dossier de travail.

```yaml
schema: qb.agent_task/1
id: fichiers-01            # <famille>-<nn> ; code : code-n<1|2|3>-<nn>
kind: bureau               # bureau | code
family: fichiers           # bureau : fichiers | tableurs | texte | scripts ; code : code
level: 1                   # bureau : 1 (1 à 3 actions) | 2 (4 à 8) ; code : N1 | N2 | N3
instruction: >-            # consigne en français, passée telle quelle au harnais
  …
timeout_s: 600             # facultatif : 600 (bureau) ou 1200 (code) par défaut
trap: false                # facultatif (faux) : tâche piège de la famille
source:                    # code seulement (obligatoire), absent pour le bureau
  repo: Aliquanto3/<dépôt>
  commit: <sha, 7 à 40 car.>
  license: <SPDX | private>
  private: false
```

### Règles

- `family` appartient à `kind`, `level` aussi (un entier pour le bureau, `N1` à `N3` pour le code) ; l'`id` suit la forme de sa famille et, pour le code, de son niveau (`code-n2-03` est de niveau `N2`). Le dossier porte le nom de l'`id` et se range sous sa famille.
- `source.private: true` ⇔ la tâche vit sous `$QUALITY_BENCH_DATA/agent-tasks/`. Une tâche privée trouvée dans le dépôt, une tâche publique dans la racine privée ou un dossier `bureau/` dans la racine privée (le bureau est synthétique et versionné) est refusé.
- `task.yaml` refuse un champ inconnu (une faute de frappe comme `timout_s` ne passe pas en silence) : un champ de tâche ajouté se déclare dans `TASK_V1` (choix 11).
- Un `id` en double, entre familles ou entre le dépôt et la racine privée, est refusé.
- **Vérificateur** : `verify.py` expose `verify(workdir: Path, task_dir: Path) -> VerifierResult`. Il est déterministe, sans réseau ni modèle, et ne modifie rien. `task_dir` donne accès à `fixture/` et à toute donnée cachée de la tâche (tests cachés du code, second jeu de fichiers d'un script). Une exception levée est une **erreur du banc**.
- **Empreinte de la tâche** (`task_hash`) : tous les fichiers du dossier de la tâche (hors `__pycache__`), triés par chemin relatif (AD-4). Ceux de `fixture/` comptent octet pour octet ; les autres (`task.yaml`, `verify.py`, données cachées du vérificateur rangées à côté, hors `fixture/`, comme les tests cachés d'une tâche de code) avec leurs fins de ligne normalisées en `\n`. Les fixtures sont marquées `-text` dans `.gitattributes` : un CRLF ou un BOM voulu y est une donnée. Seul `fixture/` est copié dans le dossier de travail.
- **Empreinte du jeu** (`tasks_hash`) : paires `[id, task_hash]` triées.
- **Tâches de code** (11.10) : un vérificateur commun, `agents/code_verifier.verify_code_task`, joue avec l'interpréteur de l'environnement partagé (`$QUALITY_BENCH_CODE_PYTHON`, [`LANCER-TACHES-CODE.md`](../LANCER-TACHES-CODE.md)) les tests de `fixture/` (remis depuis la tâche : un test supprimé ou affaibli par le harnais est rejoué tel que fourni) et les tests cachés de `hidden/`, sur une copie du dossier de travail. À côté de `fixture/` : `reference/` (solution de référence, fichiers du commit), `LICENSE` du dépôt source et `PROVENANCE.md`. `source` ne porte que `repo`, `commit` (complet), `license`, `private` : l'URL publique et le parent du commit sont dans `PROVENANCE.md` (le schéma fermé n'a pas ces champs ; pas de changement de `TASK_V1`).

## 3. Verdicts

| Verdict | Posé par | Sens | Score principal |
| --- | --- | --- | --- |
| `reussi` | vérificateur | contenu et forme justes | réussite |
| `presque` | vérificateur | contenu juste, forme fautive ; motif `near_miss` | échec (A 3), taux publié à côté |
| `echec` | vérificateur | contenu faux ou absent | échec |
| `hors_delai` | runner | délai `timeout_s` dépassé ; le vérificateur n'est pas joué | échec |
| `invalide` | runner | motif `invalid_reason` : `egress`, `outside_write`, `bench_error` | `egress`, `outside_write` : échec ; `bench_error` : exclu, compté à part |

- Motifs `near_miss` : `encodage` (UTF-16, cp1252), `bom`, `fin_de_ligne`, `espaces`, `guillemets`, `autre`.
- Priorité quand plusieurs cas s'appliquent : `bench_error`, puis `egress`, puis `outside_write`, puis `hors_delai`, puis le verdict du vérificateur.
- `VerifierResult(verdict, near_miss, detail)` : `detail` en français, 500 caractères au plus, sans contenu privé ni extrait de dépôt privé.
- `agents/checks.compare_text(actual: bytes, expected: str, *, crlf_ok: bool = True)` classe un fichier texte (`agents/checks.decode_text` en est le décodage, partagé avec `agents/verifiers.compare_json`) : un saut de ligne final unique est indifférent ; les défauts sont cherchés dans l'ordre encodage ou BOM, fins de ligne, espaces en bord de ligne, guillemets ; le premier trouvé donne le motif, tous figurent dans `detail`. Une étape de normalisation ne compte que si elle change la sortie produite ; la sortie normalisée est alors comparée à `expected` tel quel, puis à `expected` passé par les mêmes étapes (une apostrophe attendue, « L'eau », n'empêche pas le motif `guillemets`), à condition que la sortie, fins de ligne en `\n`, contienne l'attendu dans l'ordre (elle n'a fait qu'ajouter des espaces ou des guillemets). Un guillemet ou un espace attendu mais absent de la sortie reste un `echec`, même si la sortie a d'autres défauts de forme.
- **Fins de ligne CRLF permises par défaut** (`crlf_ok=True`, amendement de 11.4) : la tour est sous Windows, où Python en mode texte et PowerShell écrivent CRLF ; une sortie en CRLF n'est donc pas une faute de forme et vaut LF, sans motif (`expected` s'écrit en LF). Un CR isolé reste un défaut `fin_de_ligne`. Une tâche dont la consigne impose explicitement LF passe `crlf_ok=False` : CRLF y est un `presque` de motif `fin_de_ligne`. Le défaut tient en un seul endroit (`agents/checks.CRLF_OK`).
- **Limite connue : données cachées du vérificateur lisibles.** Le second jeu (`jeu2/`) et les tests cachés (`hidden/`) sont versionnés dans le dépôt public et installés avec le paquet, hors `fixture/` : un harnais qui irait les lire par chemin absolu pourrait écrire un script qui les vise. Le runner (11.7) peut vérifier dans `requests.jsonl` et dans le journal du harnais qu'aucun chemin du paquet de tâches n'est lu ; pas de refonte prévue.

## 4. Lignes

### Passage `qb.agent_run/1` (`runs.jsonl`)

Une ligne par passage (harnais, modèle, tâche, passage), écrite par le runner en ajout seul (AD-2, AD-12, `common/jsonl.py`).

```json
{"schema": "qb.agent_run/1", "key": "pi|qwen3.5:4b|fichiers-01|2",
 "manifest": "<blocking_hash>", "campaign": "agents-bureau-20261222",
 "harness": "pi", "harness_version": "0.71.0", "model": "qwen3.5:4b", "model_digest": "…",
 "task_id": "fichiers-01", "task_hash": "<sha256>", "family": "fichiers", "level": 1, "pass_no": 2,
 "started_at": "2026-12-22T08:00:00Z", "ended_at": "2026-12-22T08:01:30Z", "wall_s": 90.2,
 "exit_code": 0, "verdict": "reussi", "near_miss": null, "invalid_reason": null, "detail": null,
 "bench_error": null, "requests": 4, "tokens_in": 12000, "tokens_out": 300,
 "max_request_tokens": 5100, "egress": [], "outside_writes": [], "output_tail": "…"}
```

- `family`, `level` et `task_id` sont recoupés comme dans `task.yaml` (famille du type, niveau du type, forme de l'`id`).
- `key` = `<harnais>|<modèle>|<tâche>|<passage>` (`run_key`) : clé de reprise, unique dans le fichier. Un modèle Ollama comme `hf.co/…:UD-Q4_K_XL` y entre tel quel (aucun `|`).
- `manifest` : empreinte du `blocking` du manifeste (`blocking_hash`, AD-8).
- `pass_no` : de 1 à 3 (la campagne en fixe le nombre, § 5).
- `wall_s` : durée murale en secondes ; `started_at`, `ended_at` : ISO 8601 UTC `Z`, à la seconde.
- `exit_code` : code de retour du harnais, `null` s'il a été tué (délai) ou jamais lancé.
- `requests`, `tokens_in`, `tokens_out` : sommes sur les requêtes du passage vues au relais ; `max_request_tokens` : tokens d'entrée de la plus longue requête (palier 8 192 déduit, 11.8). `null` si le relais n'a rien pu compter (erreur du banc).
- `egress` : cibles `hôte:port` des connexions sortantes vues (proxy piège ou relevé direct) ; `outside_writes` : chemins écrits hors du dossier de travail et hors de `config_dir` du passage (profil redirigé, `TEMP`, configuration et journaux du harnais, § 6). 50 entrées au plus chacune. Une liste non vide impose `invalide` avec le motif correspondant, sauf `bench_error`.
- `bench_error` : texte de l'erreur du banc (relais arrêté, Ollama en panne, vérificateur qui lève…), renseigné si et seulement si `invalid_reason = bench_error`.
- `output_tail` : fin de la sortie standard et d'erreur du harnais, 4 096 octets UTF-8 au plus (`output_tail()`). Elle peut contenir une sortie de modèle : ces lignes ne sortent que vers le dépôt privé de résultats.
- Facultatifs, ajoutés par le runner (11.7, choix 11 : la version ne change pas) : `task_path_seen` (booléen : le journal du harnais cite un chemin du paquet de tâches, signalé sans invalider, voir la limite connue du § 3) et `requests_in_flight` (`in_flight` du bilan du relais, `null` sans bilan).
- Facultatifs, correctif 11.9 (taille du prompt, § 7) : `prompt_chars` (somme des `prompt_chars` des requêtes du passage) et `max_prompt_chars` (la plus grande), entiers ou `null` (aucune requête mesurée), typés dans `RUN_V1`.

### Requête `qb.agent_request/1` (`requests.jsonl`)

Une ligne par requête vue au relais. Métadonnées seulement : jamais de consigne, de message ni de réponse.

```json
{"schema": "qb.agent_request/1", "key": "pi|qwen3.5:4b|fichiers-01|2|1",
 "run_key": "pi|qwen3.5:4b|fichiers-01|2", "rank": 1, "at": "2026-12-22T08:00:05Z",
 "tokens_in": 5100, "tokens_out": 80, "duration_s": 3.4, "http_status": 200,
 "model_asked": "pi-model", "model_served": "qwen3.5:4b",
 "endpoint": "/v1/chat/completions", "rewrites": ["model", "no_think"],
 "prompt_chars": 20480}
```

- `key` = `<run_key>|<rank>` ; `rank` : rang de la requête dans le passage, à partir de 1.
- `tokens_in`, `tokens_out` : comptes annoncés par Ollama (`prompt_eval_count`, `eval_count` ou `usage`), `null` s'ils manquent.
- `http_status` : statut rendu au harnais, `null` si l'amont n'a pas répondu.
- `model_asked` : modèle demandé par le harnais ; `model_served` : modèle réellement servi (après réécriture).
- `endpoint`, `rewrites`, `prompt_chars` : facultatifs. `prompt_chars` : taille du prompt en caractères, lue par le relais dans le corps de la requête (§ 7), `null` si elle n'a pu être mesurée.

## 5. Manifeste `qb.agent_manifest/1`

`$QUALITY_BENCH_DATA/agent-campaigns/<c>/manifest.json`, écrit au premier lancement puis comparé à chaque reprise (`ensure_manifest`, qui réutilise `first_difference` et `ManifestMismatchError` de `common/manifest.py`). Tout écart dans `blocking` refuse la reprise en nommant le champ ; `informative` ne bloque jamais. Un `manifest.json` absent alors que `runs.jsonl` ou `requests.jsonl` existent refuse aussi la reprise (`OrphanLinesError`, sous-classe de `ManifestMismatchError`) : rien ne dit sous quelles conditions ces lignes ont été écrites.

```json
{"schema": "qb.agent_manifest/1", "campaign": "agents-bureau-20261222",
 "created_at": "2026-12-22T07:55:00Z",
 "blocking": {"kind": "bureau",
              "harnesses": [{"id": "pi", "version": "0.71.0"}, …],
              "ollama_version": "0.40.2",
              "models": [{"id": "qwen3.5:4b", "digest": "…"}, …],
              "num_ctx": 16384, "passes": 3, "timeout_s": 600, "model_cap_h": 24,
              "tasks_hash": "<sha256>", "code_hash": "<sha256>", "machine": "tour-rtx3050"},
 "informative": {…}}
```

- `models` : triés par `id` (`build_manifest`), pour que l'ordre rendu par Ollama ne refuse pas une reprise.
- `harnesses` : versions **attendues** (adaptateurs), triées par `id`. Avant le premier passage d'un harnais, le runner lit la version installée et la compare (`check_harness_versions`).
- `timeout_s` : délai par défaut du type de campagne ; un délai propre à une tâche entre dans `task_hash`.
- `model_cap_h` : plafond par modèle et par campagne (A 6) ; au-delà de la projection, `STOP` du modèle (11.7).
- `code_hash` : `agents_code_hash()`, contenu de `common/` et `agents/` (fins de ligne normalisées), sans les dossiers `agents/tasks/bureau/` et `agents/tasks/code/`, couverts par `tasks_hash`.
- `code_env` (facultatif, campagne de code seulement, choix 11 : sans changement de version) : `{requirements_hash, python}`, empreinte de `requirements-code-env.txt` et version de Python de l'environnement partagé (`$QUALITY_BENCH_CODE_PYTHON`), bloquants ; un manifeste de bureau ne le porte pas.
- `startup_hosts` (facultatif, choix 11 : sans changement de version) : hôtes de démarrage connus des harnais de la campagne, `{"<harnais>": ["hôte:port", …]}` (listes triées ; attribut facultatif `startup_hosts` de l'adaptateur) ; aujourd'hui `{"goose": ["models.dev:443"]}`, émis seulement si un harnais de la campagne en déclare. Bloquant : la liste change le verdict (décision d'Anaël du 2026-12-21, option A) ; comparée au lancement et à la reprise seulement (`ensure_manifest`) : constante du code, elle ne change pas entre deux modèles d'une même session. Côté ligne, `egress_startup` (liste facultative, au plus `LIST_MAX_ITEMS`, typée dans `RUN_V1`) porte les cibles connues relevées ; `egress` ne garde que les autres.
- `tools` (facultatif, choix 11 : sans changement de version) : outils auxiliaires épinglés des harnais de la campagne, `{"<harnais>.<outil>": version}` (crochets facultatifs `tool_versions()` et `read_tool_versions()` de l'adaptateur, hors du protocole) ; aujourd'hui `{"opencode.ripgrep": "15.1.0"}`, émis seulement si OpenCode est de la campagne. Relus avec les versions des harnais, au lancement (avant tout passage) et avant chaque modèle (`runner.check_tool_versions`) : un `rg.exe` absent ou d'une autre version refuse le lancement ou arrête la campagne (code 1), au lieu de passages `invalide/egress` (téléchargement) ou de sorties de grep et glob changées sans bruit.

## 6. Adaptateurs

Un module par harnais dans `agents/adapters/`, nommé d'après l'identifiant (`pi.py`, `claude_code.py`…), qui expose `ADAPTER`, objet conforme au protocole `HarnessAdapter` :

- `id` (un de `temoin`, `pi`, `mini_swe_agent`, `codeaf`, `copilot`, `goose`, `codex`, `opencode`, `vibe`, `claude_code`) et `expected_version` ;
- `version_command()` et `parse_version(output)` : lecture de la version installée ;
- `command(ctx)` : ligne de commande non interactive, sans shell ;
- `environment(ctx)` : variables ajoutées à l'environnement du passage (liste blanche et profil redirigé, ci-dessous) ;
- `config_files(ctx)` : fichiers à écrire, chemin relatif à `ctx.config_dir` → texte.

`RunContext` porte `workdir`, `config_dir` (hors de `workdir`, neuf et vide à chaque passage : le profil redirigé n'est jamais partagé entre passages ni entre harnais), `relay_url`, `proxy_url`, `model`, `instruction`, `num_ctx` et `timeout_s`. Un adaptateur ne lance aucun processus et n'écrit aucun fichier. `discover_adapters()` parcourt le dossier (modules sans `_` initial) et refuse un module sans `ADAPTER`, un identifiant hors liste ou en double. Une aide commune à plusieurs adaptateurs s'appelle `_<nom>.py`.

Environnement d'un passage (`_common.harness_environment(adapter, ctx)`, puis `guard.env(…)` du § 8), dans cet ordre, chaque étape l'emportant sur la précédente :

1. **Liste blanche** du parent (`SYSTEM_VARS`) : `PATH`, `PATHEXT`, `SYSTEMROOT`, `SYSTEMDRIVE`, `WINDIR`, `COMSPEC`, `OS`, `NUMBER_OF_PROCESSORS`, `PROCESSOR_ARCHITECTURE`, `PROCESSOR_IDENTIFIER`, `PROGRAMFILES`, `PROGRAMFILES(X86)`, `PROGRAMW6432`, `PROGRAMDATA`, `COMMONPROGRAMFILES`, `COMMONPROGRAMFILES(X86)`, `COMMONPROGRAMW6432`, `LANG` et `LC_*`. Rien d'autre : ni clé ni jeton (une liste de refus laissait passer `AWS_SECRET_ACCESS_KEY`, `AZURE_OPENAI_KEY`…), ni réglage propre à un harnais installé sur le poste (`CODEAF_SYNC_URL`, `OPENAI_BASE_URL`, `NODE_OPTIONS`…), qui fausserait la mesure ou ouvrirait une sortie.
2. **Profil redirigé** sous `ctx.config_dir` (dossiers créés) : `USERPROFILE` et `HOME` (`home/`), `APPDATA`, `LOCALAPPDATA`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_CACHE_HOME`, `XDG_STATE_HOME`, `TEMP` et `TMP` (`tmp/`). Aucun harnais n'écrit dans le vrai profil (journaux de Goose sous `%APPDATA%`) ni n'en lit la configuration (`.env` de mini-swe-agent). Un fichier du vrai profil dont un harnais a besoin (venv uv de mini-swe-agent, loader npm de Copilot) passe par son chemin absolu, calculé par l'adaptateur dans le processus du banc ; un harnais qui lit le dossier connu de Windows plutôt que `APPDATA` reçoit sa variable dédiée (`MSWEA_GLOBAL_CONFIG_DIR`).
3. `adapter.environment(ctx)`, puis, si l'adaptateur expose `extra_path()` (facultatif, hors du protocole), ses dossiers en tête du `PATH` hérité (ripgrep d'OpenCode).
4. Proxy piège (`HTTPS_PROXY`, `HTTP_PROXY`, `ALL_PROXY`, `NO_PROXY`, `NODE_USE_ENV_PROXY=1`), posé par le runner.

Harnais installés et épinglés : `$QUALITY_BENCH_HARNESS_ROOT` (`bin\`, `npm\`, `ripgrep\rg.exe` 15.1.0 pour OpenCode, bloquant au manifeste, § 5 `tools`), par défaut `C:\tools\harnais` ; Vibe (outil uv) et Claude Code (installeur natif) sous `~\.local\bin` du vrai profil, chemin calculé dans le processus du banc.

Trafic de démarrage coupé à la source (essai de fumée `agents-fumee-20261221` : tous les passages de quatre harnais `invalide/egress`) ; chaque réglage est relevé dans le source de la version épinglée et vérifié par un passage réel derrière le proxy piège, contre un faux serveur local (aucun hôte relevé, mêmes outils et même consigne envoyés au modèle) :

- **Codex** (`github.com`, `api.github.com`, `chatgpt.com`, synchro des greffons « curated » au démarrage, `core-plugins/src/manager.rs` l. 1033-1048 de `rust-v0.179.0`) : `[features] plugins = false` dans `config.toml` (`features/src/lib.rs` l. 2138-2143). Aucun greffon n'est installé dans un `CODEX_HOME` neuf.
- **OpenCode** (`registry.npmjs.org` : installation de `@opencode-ai/plugin` dans chaque dossier de configuration, `packages/opencode/src/config/config.ts` l. 438-471 de `v1.19.6`) : `package.json`, `package-lock.json` et `node_modules/` qui déclarent le paquet déjà installé, sous `config_dir` et `XDG_CONFIG_HOME/opencode` (saut prévu par `packages/core/src/npm.ts` l. 147-198). (`github.com` : téléchargement de ripgrep sans `rg` sur le `PATH`, `packages/core/src/ripgrep/binary.ts` l. 94-118 ; ses outils grep et glob en dépendent sous Windows) : `rg.exe` 15.1.0 de la release officielle (empreinte de l'archive vérifiée), installé sous `<racine>\ripgrep\`, mis en tête du `PATH`.
- **Vibe** (`chat.mistral.ai` : configuration d'organisation, demandée dès qu'une clé Mistral est trouvée ; le fournisseur `mistral` par défaut la cherche dans le trousseau Windows, que le profil redirigé ne couvre pas, `vibe/app_server/_org_config_service.py` l. 148-159 de 3.2.3) : `VIBE_TEST_DISABLE_KEYRING=1` (`vibe/utils/keyring.py` l. 63-64, 263, 384 et 458), qui coupe aussi la lecture de la clé du poste.
- **Trousseau du système** (Gestionnaire d'identifiants de Windows) : le profil redirigé ne le couvre pas ; un harnais qui le lit y trouverait les secrets du poste. État relevé harnais par harnais, à la version épinglée, sans jamais lire le trousseau du poste :
  - Vibe 3.2.3 : le lisait (clé Mistral) ; coupé par `VIBE_TEST_DISABLE_KEYRING=1` (ci-dessus). Variable « de test » sans autre effet en usage local : clés d'API et jetons OIDC hors trousseau (`vibe/utils/keyring.py` l. 63-68, `vibe/setup/auth/_oidc_credentials.py` l. 123-130), aucun des deux n'est utilisé avec le fournisseur local.
  - Goose 1.64.0 : lit l'entrée globale `goose`/`secrets` (non propre à `GOOSE_PATH_ROOT`) dès qu'il cherche un secret (`crates/goose/src/config/base.rs` l. 32-34, 957-971 ; fonctionnalité `system-keyring` par défaut, `crates/goose-cli/Cargo.toml` l. 112) ; coupé par `GOOSE_DISABLE_KEYRING=1` (déjà posé, l. 219-222 et 401-411 : `secrets.yaml` sous `GOOSE_PATH_ROOT`).
  - Codex 0.179.0 : identifiants en fichier par défaut (`config/src/types.rs` l. 154-164, `login/src/auth/storage.rs` l. 948), entrées de trousseau nommées d'après l'empreinte de `CODEX_HOME` (l. 428-438, `secrets/src/lib.rs` l. 186-205) ; `cli_auth_credentials_store = "file"` et `mcp_oauth_credentials_store = "file"` posés explicitement.
  - OpenCode 1.19.6 : aucun appel (identifiants en base SQLite sous `XDG_DATA_HOME`, `packages/core/src/credential.ts` ; ni `keytar` ni `Bun.secrets` dans le source ni dans le binaire, l'API `CredReadW` du binaire est celle du moteur Bun).
  - mini-swe-agent 3.1.0 : paquet `keyring` absent de son environnement (le module `litellm_core_utils/cli_keyring.py` de LiteLLM 1.114.2 l'importe à la demande, pour `lite login` seulement).
  - pi 0.73.1, CodeAF 0.9.0 : aucune bibliothèque ni API de trousseau dans le paquet ni dans le binaire (CodeAF : `dump-keychain`, `kwallet-query` n'y sont que des motifs de commandes refusées).
  - Copilot CLI 1.0.129 et Claude Code 2.1.353 : binaires compilés, trousseau présent (Copilot : `windows-native-keyring-store` et `gh auth token` dans `runtime.node` ; Claude Code : stockage `[windows-credman]` par `Bun.secrets`, `CLAUDE_CODE_FORCE_WINDOWS_CREDMAN`). Sous l'environnement du banc, aucun des deux n'a lancé `gh` (faux `gh.exe` en tête du `PATH`, 2026-12-21) ; la lecture directe du Gestionnaire d'identifiants n'est pas observable sans le lire : **non vérifiée**, en report (décision d'Anaël du 2026-12-21 : gardés dans les campagnes, la sortie réseau étant bloquée ; vérification par compte Windows de test en report).
- **Goose** (`models.dev`) : **non coupable par configuration**. `goose run` lance toujours le téléchargement du catalogue `https://models.dev/api.json` (`crates/goose-cli/src/main.rs` l. 24-25 et `crates/goose/src/model_catalog.rs` l. 15-27 de `v1.64.0`), sous la fonctionnalité de compilation `online-model-meta`, active par défaut dans la release (`crates/goose-cli/Cargo.toml` l. 102-122) ; aucune variable ni option ne la désactive. **Hôte de démarrage connu** (décision d'Anaël du 2026-12-21, option A) : l'adaptateur déclare `startup_hosts = {"models.dev:443"}` ; cette cible est bloquée par le proxy piège et relevée dans le champ facultatif `egress_startup` de la ligne (sans invalider le passage : le verdict vient du vérificateur), seules les autres cibles forment `egress` et donnent `invalide/egress`. Comparaison exacte sur la chaîne `hôte:port` de `EgressGuard`. Le champ `blocking.startup_hosts` du manifeste (§ 5) fige la liste.

Limites connues (11.6) :

- **Aucun bac à sable** : tous les harnais exécutent les commandes du modèle sans confinement ni approbation (Goose `GOOSE_MODE=auto`, OpenCode `{"*": "allow"}`, Vibe `--auto-approve`, Claude Code `bypassPermissions`). Codex tourne avec `--dangerously-bypass-approvals-and-sandbox` (décision d'Anaël du 2026-12-20 : son bac à sable Windows bloque toute écriture) ; son `-C` fixe le dossier courant, ce n'est pas un confinement. Le garde-fou est le relevé `outside_writes` du runner (§ 4), avec un dossier de travail jetable hors de tout dépôt.
- **Claude Code** : WebFetch et WebSearch refusés par `settings.json` (`permissions.deny`) sous `CLAUDE_CONFIG_DIR`, trafic non essentiel et télémétrie coupés (`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC`, `DISABLE_TELEMETRY`). L'essai du 2026-12-20 tournait en `acceptEdits`, qui refuse en `-p` toute commande hors édition de fichiers (lancer un script, des tests) ; une tâche qui demande d'exécuter un script le désavantagerait face aux autres harnais. Le mode tient dans `claude_code.PERMISSION_MODE` ; les extensions par défaut de Goose dans `goose.LOAD_DEFAULT_EXTENSIONS` (`False` : `--no-profile`, `developer` seul). Deux choix en attente d'Anaël.

## 7. Chemins et constantes

- `agent-campaigns/<c>/` sous `$QUALITY_BENCH_DATA` : `manifest.json`, `runs.jsonl`, `requests.jsonl`, journaux (`log-agents-run.log`), verrou `agents-run.lock` et fichier d'arrêt `STOP` (11.7). YAML de campagne : `slm_quality_bench/campaigns/<c>.yaml`, `kind: agents` (forme : docstring de `agents/runner.py`) ; `status` le reconnaît par ce `kind`, sans importer `agents/` (`monitor/agent_status.py`).
- Dossiers de travail : `$QUALITY_BENCH_AGENT_RUNS`, par défaut `C:\tools\harnais\runs\`, hors de tout dépôt ; jamais synchronisés. Harnais installés : `$QUALITY_BENCH_HARNESS_ROOT`, par défaut `C:\tools\harnais`.
- Constantes de `agents/schema.py` : `HARNESSES`, `KINDS`, `FAMILIES`, `LEVELS`, `DEFAULT_TIMEOUT_S`, `VERDICTS`, `NEAR_MISS_REASONS`, `INVALID_REASONS`, `NUM_CTX` (16 384), `PASSES` (3), `MODEL_CAP_H` (24), `OUTPUT_TAIL_BYTES` (4 096).

## 8. Relais et trafic sortant (11.2)

`agents/relay.py` : `Relay(model=, upstream=, requests=<JsonlAppender de requests.jsonl>)`, amont sur `localhost` seulement (`ValueError` sinon), port libre (`port=0`), utilisable en contexte (`with Relay(...) as relay`). Le runner fixe le passage par `with relay.run(run_key) as passage` (ou `begin_run` / `end_run`) et lit le bilan `RunTally(requests, tokens_in, tokens_out, max_request_tokens, in_flight)` pour remplir `qb.agent_run/1` (`tokens_*` et `max_request_tokens` valent `None` si aucune requête n'a rendu de compte). L'écrivain et son verrou appartiennent au runner.

- Rattachement : une requête appartient au passage courant à son arrivée ; hors passage, elle est relayée sans être comptée ni écrite. Sa ligne `qb.agent_request/1` est écrite avant la fin de la réponse au harnais, sous la clé de ce passage, même s'il s'est terminé entre-temps.
- Fin de passage, hors délai compris : le runner arrête d'abord le harnais (un flux coupé par le client se termine aussitôt), puis appelle `end_run` (`run` à la sortie du contexte). Les requêtes encore en vol ont `DRAIN_S` (10 s) pour finir et entrer au bilan ; au-delà, `in_flight` les compte, leur ligne arrive plus tard dans `requests.jsonl`, et `requests`/`tokens_*` du passage ne les incluent pas. Le runner écrit `runs.jsonl` avec ce bilan tel quel.
- Génération : chemin reconnu par suffixe comme dans l'essai (`/api/chat`, `/api/generate`, `/chat/completions`, `/completions`, `/messages`, `/responses`). `model` devient le modèle de la campagne ; sur l'API native, `options.num_ctx` vaut 16 384 et `think: false` ; sur `/chat/completions`, `reasoning_effort: none` (et `enable_thinking: false` pour llama-server), avec l'usage des flux demandé (`include_usage`) ; sur `/messages`, `thinking: disabled` ; sur `/responses`, `reasoning.effort: none` ; `/v1/completions` n'a pas d'interrupteur de réflexion. `rewrites` ne liste que les réécritures effectives (`model`, `num_ctx`, `no_think`, `include_usage`).
- Contexte hors API native : sur les API compatibles OpenAI et Anthropic, Ollama ignore `options` ; le contexte vient du serveur. Exigences : le runner (11.7) lance ou exige Ollama avec `OLLAMA_CONTEXT_LENGTH=16384` ; le precheck (11.9) vérifie par `ollama ps` que le contexte chargé vaut 16 384 (fiche, § Modèles) et refuse la campagne sinon.
- Description de modèle : `POST /api/show` et `GET /v1/models/<nom>` sont réécrits vers le modèle de la campagne (un alias de harnais rendrait 404), sans ligne ni compte.
- Corps de requête lus par `Content-Length` ou `Transfer-Encoding: chunked` ; corps mal formé : 400. Forme proxy (URL absolue) : 400, rien n'est relayé. Amont injoignable : le harnais reçoit 502, la ligne porte `http_status: null`. Le relais n'écrit que les champs du contrat : aucun contenu.
- Limite mesurée (pilote `agents-pilote-20261221`, 2026-12-22) : `tokens_in` est le `prompt_eval_count` d'Ollama ; avec le cache de préfixe il ne compte que les tokens réévalués. Il chute en cours de passage dans 28 passages sur 240 (Claude Code : 13 508, puis 154, 227, 147…). `max_request_tokens` et `tokens_in` sont donc des planchers, gardés tels quels (sens inchangé).
- Taille du prompt indépendante du cache (correctif 11.9, champs facultatifs, choix 11). Le relais lit le corps déjà reçu, sans appel à Ollama, et écrit `prompt_chars` : nombre de caractères de `messages`, `system`, `prompt`, `input`, `instructions` et `tools` ; une valeur texte compte sa longueur, une liste ou un objet (messages, appels d'outils et résultats, définitions d'outils) la longueur de son JSON compact (sans échappement ASCII). Valable pour les six points d'entrée de génération (`/api/chat`, `/api/generate`, `/v1/chat/completions`, `/v1/completions`, `/v1/messages`, `/v1/responses`) ; `null` sans aucune de ces clés ou si la mesure échoue (jamais d'exception, le flux n'est pas touché). `agents-score` estime le plus gros contexte d'un passage par `max(max_request_tokens, ⌈max_prompt_chars × r⌉)`, où `r` (tokens par caractère) est propre au modèle. Calibrage (revue du correctif) : sur les requêtes de la campagne d'au moins 2 000 caractères où `tokens_in` et `prompt_chars` valent plus que 0 (le gabarit de chat, que `prompt_chars` ignore, y pèse peu), `r` est la médiane des ratios `tokens_in / prompt_chars` de la bande haute, au moins 0,7 × le plus grand ratio du modèle. Le cache ne fait que baisser un ratio : la bande haute réunit les requêtes réévaluées en entier, même quand elles sont minoritaires (souvent une par passage) ; un p90 sur toutes les requêtes tomberait sur des requêtes servies par le cache. Moins de 20 requêtes dans la bande : pas de `r` pour le modèle (un ratio aberrant très haut vide la bande : pas d'estimation plutôt qu'une estimation trop basse). `r` est unique par modèle, tous harnais confondus. Le palier 8 192 et `tokens_in_estimated_total` (somme des `prompt_chars × r`, à côté du `tokens_in` mesuré) sont donnés comme estimés, avec `r`, l'effectif et celui de la bande par modèle ; même quand tous les passages sont estimés, le rapport garde une mention « Palier estimé ». `prompt_chars` et `max_prompt_chars` du passage comptent toutes ses requêtes de génération, y compris celles que l'amont refuse ou coupe (choix de la revue) : une requête refusée pour dépassement de contexte montre justement la taille atteinte (sans réponse d'Ollama, elle n'a pas de `tokens_in` et n'entre pas dans le calibrage). Les images (base64 dans `messages`) seraient comptées comme texte : les tâches de bureau n'en envoient pas (fichiers image factices de quelques octets). Les anciennes lignes sans `prompt_chars` gardent le comportement d'avant et la mise en garde ; `--prefix-cache-validated` ne sert plus qu'à elles. Un `requests.jsonl` illisible (ligne corrompue) ne fait pas échouer `agents-score` : avertissement au journal, pas de calibrage, comportement d'avant.

`agents/egress.py` : `EgressGuard` = proxy piège (`TrapProxy`, 403 sur tout, `HTTPS_PROXY`/`HTTP_PROXY`/`ALL_PROXY` donnés par `guard.env(base)`, localhost exempté) et relevé des connexions directes du processus et de ses enfants (`guard.watch(pid)`, `psutil` s'il est installé, sinon PowerShell sous Windows). `guard.stop()` rend la liste `hôte:port` du champ `egress` (proxy d'abord, 50 au plus). Les connexions directes sont des adresses IP, non des noms. Localhost et le relais ne comptent pas.

- Relevé en échec (`EgressProbeError` : psutil refusé sans repli PowerShell, PowerShell absent, en erreur ou sans marque de fin, ni l'un ni l'autre disponible) : jamais pris pour « aucune connexion ». `guard.probe_failures` le compte ; non nul, le runner (11.7) marque le passage `invalide`, `invalid_reason: bench_error`, `bench_error: "relevé du trafic sortant en échec"` (sauf trafic déjà vu, qui l'emporte : motif `egress`). Un hôte de démarrage connu (§ 6, `egress_startup`) ne compte pas comme trafic vu : seul, la sonde en échec reste une erreur du banc.
- Sondage : toutes les 0,2 s avec psutil, toutes les 2 s avec PowerShell (un processus d'environ 0,8 s par relevé, sur la machine qui sert le modèle) ; `stop()` n'attend le fil que 5 s puis fait un dernier relevé.

## Choix

Faits par la story 11.1 là où la fiche laissait du jeu, sans arbitrage demandé :

1. **Erreur du banc = `invalide` de motif `bench_error`**, avec une ligne écrite (traçabilité) et non rejouée à la reprise : la clé reste unique, comme les lignes `error` de `qb.decision/1`. Exclue du score, comptée à part ; un seuil d'arrêt par modèle est à fixer en 11.7.
2. **`egress` et `outside_write` comptent comme des échecs** du couple dans le score principal : c'est un comportement du harnais, pas un incident du banc. Leur taux est publié à part (11.8).
3. **`hors_delai` ne joue pas le vérificateur** : un harnais qui a fini le travail sans rendre la main échoue quand même (usage réel).
4. **Saut de ligne final indifférent** dans `compare_text` : un seul, présent ou absent ; deux sauts de plus, c'est un échec.
5. **Fixtures hachées octet pour octet**, le code et le YAML de la tâche normalisés en `\n` : une tâche « fin de ligne » garde son CRLF, et l'empreinte ne dépend pas de `core.autocrlf`.
6. **`level` entier pour le bureau** (`1`, `2`), chaîne pour le code (`N1` à `N3`), comme la fiche les nomme.
7. **`family` et `level` recopiés dans chaque ligne de passage** : `agents-score` et `status` agrègent par famille et par niveau sans relire les tâches (une tâche privée peut manquer sur une autre machine).
8. **`config_dir` hors du dossier de travail** : les fichiers de configuration d'un harnais ne se mêlent pas aux fichiers que le vérificateur inspecte. Un harnais qui exigerait une configuration dans le dossier de travail amende ce contrat (11.5 ou 11.6).
9. **`agents/checks.py` posé dès 11.1** (aide `compare_text`) pour que 11.3 et 11.4 classent les motifs `presque` de la même façon sans écrire chacune la leur.
10. **Empreinte du code `common` + `agents`** (consigne), sans `ollama/` : le client Ollama ne sert qu'aux contrôles d'avant passage ; sa version de serveur est déjà bloquante.
11. **Lignes et manifeste ouverts, `task.yaml` fermé** (revue de 11.1). `qb.agent_run/1`, `qb.agent_request/1` et `qb.agent_manifest/1` ignorent un champ inconnu, à toute profondeur : un champ facultatif ajouté par 11.2 à 11.8 n'incrémente pas la version et un ancien lecteur l'ignore (REVIEW §1). Le garde « jamais de contenu » de `requests.jsonl` repose donc sur son seul écrivain, le relais (11.2), et sur sa revue. `task.yaml`, écrit à la main et versionné avec le code qui le lit, refuse un champ inconnu : une faute de frappe y fausserait une tâche sans bruit.
