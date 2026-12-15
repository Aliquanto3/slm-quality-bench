# Story F — Juge de décision servi par llama-server

Piste décision (`docs/spec/fiche-piste-decision.md`), décision d'Anaël du 2026-12-15 : le juge
local `systemone` doit accepter `llama-server` (llama.cpp) en plus d'Ollama, pour essayer les
modèles de décision de 2 à 5 B que l'Ollama de la tour ne sert pas (étiquettes MLX refusées sous
Windows, modèles absents de sa bibliothèque). llama.cpp sert `/v1/systemone` nativement depuis
la PR #29818 (incluse dans b13097) si le GGUF porte la métadonnée `{arch}.decision.type`, sinon
statut 501.

## Ce qui ne bouge pas

- Le contrat `/v1/systemone` de `judge/systemone.py` (story 1 de la piste, PR #81) : mêmes
  requêtes, même lecture des réponses, même seuil 0,5, mêmes 64 questions au plus par requête.
- Les juges `server: ollama` existants (`winnow`, `laya-ml`, `d1-omni`, `kev-08b`) : même
  `config_hash`, même manifeste, même comportement. Clé absente = Ollama.
- AD-12 : un juge local prend `machine.lock` ; AD-13 : contrôle du GPU avant le lancement.
- Les tests ne lancent aucun serveur réel : fabrique de processus et transport simulés, comme
  `tests/` le fait déjà pour `LlamaServerBackend`.

## Ce qui change

1. `judges.yaml`, `kind: systemone`, `local: true` : clé `server` (`ollama` par défaut, ou
   `llamacpp`). Pour `llamacpp`, clés propres : `binary` (chemin absolu de `llama-server`),
   `build` (ex. `b13097`), `gguf` (chemin absolu), `ngl` (entier ≥ 0 ; `0` = processeur seul,
   le banc ajoute alors `--device none`), `ctx` (entier, 8192 par défaut), `wait_s` facultatif.
   `ollama_url` et `unload_after` interdits avec `llamacpp`, `endpoint` aussi (le port est
   choisi par le banc). `server`, `build`, `ngl`, `ctx` entrent dans `config_hash` ; `binary` et
   `wait_s` non (exploitation). `weights_sha256` obligatoire avec `llamacpp`. Sans `endpoint`,
   `resolve_judge` ne refuse plus un juge `llamacpp` ; `blocking.judge.endpoint` du manifeste
   vaut alors la chaîne fixe `llama-server://127.0.0.1` (sans port : il change à chaque
   lancement et ne doit pas bloquer la reprise ; `qb.manifest/1` inchangé, décision de revue).
2. `judge` avec un juge `llamacpp` : sous `machine.lock`, contrôle du GPU **avant** le lancement
   (aucun modèle chargé attendu ; `/api/ps` d'Ollama lu au mieux comme aujourd'hui, un modèle
   chargé dans Ollama refuse), sha256 du GGUF calculé et comparé à `weights_sha256` (écart :
   refus, code 2), puis lancement de `llama-server` par le banc : `-m <gguf> -c <ctx> -ngl <ngl>
   --parallel 1 --host 127.0.0.1 --port <libre>` (+ `--device none` si `ngl: 0`), journal sous
   le dossier de la campagne, attente de `/health`, contrôle de `/props` (`model_path`,
   `build_info` dont le premier segment doit valoir `build`). `server_version` du manifeste :
   `llamacpp-<build_info>`. Le juge interroge `http://127.0.0.1:<port>/v1/systemone`. Arrêt du
   serveur à la sortie dans tous les cas (fin, arrêt propre, erreur, Ctrl+C).
3. Réutiliser `llamacpp/client.py` (`free_port`, `popen_process_factory`, Job Object,
   `stop_stale_server`, `serverlog`) sans dupliquer ; extraire au besoin une petite fonction
   commune plutôt que copier `_launch`. Le juge n'importe pas `generation/`.
4. Statut 501 au premier appel (GGUF sans métadonnée de décision) : arrêt avec un message clair
   qui nomme la métadonnée attendue, code 2, rien d'écrit dans `judgment.jsonl`.
5. Doc : `docs/spec/juge-et-calibration.md` (section juge local), en-tête de `judges.yaml`,
   `docs/LANCER-LLAMACPP.md` (une ligne de renvoi). Aucun nouveau juge réel dans `judges.yaml`
   dans cette story (ils viennent avec l'essai).

## Critères d'acceptation

- Étant donné un juge `server: llamacpp` valide, quand on lance `judge` sur une campagne
  simulée, alors le banc lance le serveur avec les arguments ci-dessus, juge tous les critères,
  arrête le serveur et le manifeste porte `server_version: llamacpp-b13097-…` et le sha256.
- Étant donné `ngl: 0`, quand le serveur est lancé, alors l'argv contient `-ngl 0` et
  `--device none`.
- Étant donné un GGUF dont le sha256 diffère de `weights_sha256`, quand on lance `judge`, alors
  refus en code 2 sans lancer de serveur.
- Étant donné un serveur qui répond 501 à `/v1/systemone`, quand on lance `judge`, alors arrêt
  en code 2, message nommant `decision.type`, serveur arrêté, aucun verdict écrit.
- Étant donné une erreur ou un arrêt pendant le jugement, quand la commande sort, alors le
  processus `llama-server` est arrêté.
- Étant donné `server: llamacpp` avec `ollama_url`, `endpoint` ou sans `weights_sha256`, quand
  on charge `judges.yaml`, alors `ConfigError` nommant la clé.
- Les juges Ollama existants gardent leur `config_hash` (test de non-régression sur les quatre).

## Tests à réaligner

`tests/test_judge_config.py` (clés fermées par kind), tests de `judge/commands.py` et de
`judge/systemone.py`, tests de `llamacpp/client.py` si une fonction en est extraite.

## Revue

### Passe 1 (2026-12-15, SHA revu eeb6d17, CI absente)

Base `main` c653518, à jour. CI de branche non lancée (pas de push demandé) : tests ciblés et suite complète en local.

- Important · medium · second avis · corrigé : 501 découvert après l'écriture du manifeste (un GGUF remplacé bloquait la reprise par `ManifestMismatchError`). Sonde `/v1/systemone` (requête fixe de `judge/systemone.py`, sans donnée de campagne) juste après le lancement, avant le manifeste : 501 → code 2, serveur arrêté, rien d'écrit. `/props` ne publie pas `decision.type` dans b13097 (non vérifiable sans serveur réel), d'où la sonde.
- Important · medium · second avis · corrigé : `endpoint` de `qb.manifest/1` rendu nullable sans incrément (REVIEW §1). Schéma remis comme sur `main` ; `blocking.judge.endpoint` = `llama-server://127.0.0.1` (`LLAMACPP_ENDPOINT`) pour un juge `llamacpp`.
- Important · medium · second avis · corrigé : `binary` absent → traceback de `Popen`. `binary` et `gguf` contrôlés avant le lancement (code 2, clé nommée) ; toute `OSError` du lancement devient `JudgeLaunchError` (code 1).
- Important · medium · second avis · corrigé : import `judge/` → `llamacpp/` non documenté. Flèche et phrase ajoutées à la spine.
- Nit · low · second avis · corrigé : `close()` pouvait lever `BackendGoneError` par-dessus l'exception d'origine (et en traceback à une sortie normale). Pendant une exception : journalisé, non levé ; à une sortie normale : `JudgeLaunchError` (code 1).
- Nit · low · second avis · reporté : orphelin possible si Ctrl+C tombe dans `popen_process_factory` entre `Popen` et l'affectation du processus. Même fenêtre que `LlamaServerBackend` (Pre-existing) ; correction non triviale (fabrique à rendre atomique). Vérification : Ctrl+C répété au lancement réel, puis `tasklist | findstr llama-server`.
- Nit · low · second avis · rejeté : refus de `ConfigError` (`ollama_url`, `endpoint`, `weights_sha256` manquant) déjà couverts par `tests/test_judge_llamacpp.py` (`test_llamacpp_judge_refuses_ollama_keys`, `test_llamacpp_judge_requires_weights_sha256`).
- Écart déclaré · accepté : `httpx2` dans `llamacpp/judge_server.py` pour `/health` et `/props` seulement, aucune requête de modèle ; la seule requête de modèle (sonde comprise) reste dans `judge/systemone.py`.
- Écart déclaré · accepté : `gguf` hors `config_hash`, `weights_sha256` (obligatoire) identifie les poids.
- Écart déclaré · accepté : journal `llamacpp-<n>.log` partagé avec les générations, numéro réservé par création exclusive ; `status` montre alors le serveur du juge, ce qui est exact.
- Écart déclaré · accepté : `/api/ps` d'Ollama lu au mieux, comme pour les juges Ollama.
- Nit · low · relecteur · reporté : `stop_stale_server` passe après le contrôle du GPU ; un `llama-server` resté d'un juge tué ferait refuser le GPU avant d'être arrêté. Rare (Job Object `KILL_ON_JOB_CLOSE`) ; `generate` ou un arrêt manuel le libère.
- Complexité : 0 constat.

### Passe 2 (2026-12-15, SHA revu 38f87c4, CI verte)

Base `main` c653518, à jour. Relu : `eeb6d17..38f87c4`. Tests ciblés `test_judge*`, `test_llamacpp*`, `test_schemas*` : 378 réussis en local.

- Correctifs de la passe 1 confirmés : sonde 501 → code 2, manifeste absent, serveur arrêté ; schéma `qb.manifest/1` identique à `main` ; `binary`/`gguf` contrôlés (code 2) ; `OSError` → `JudgeLaunchError` ; `close()` ne masque plus l'exception d'origine. Juges Ollama et `LlamaServerBackend` intacts (tests verts, `endpoint` inchangé hors `llamacpp`).
- Vérifié par exécution (test jetable) : sonde en 500 → ignorée, jugement normal, code 0, serveur arrêté ; sonde en `ReadTimeout` → laissée au jugement, code 1 propre, serveur arrêté.
- Nit · low · relecteur · rejeté : une issue non 501 de la sonde (500, délai) n'est pas journalisée. Le jugement qui suit la rencontre et la traite, avec son propre message.
- Nit · low · relecteur · rejeté : `stop_error` convertirait en `JudgeLaunchError` toute `BackendError` sortie du corps. Aucun chemin après le lancement ne lève de `BackendError` (`systemone.py` passe par `httpx2`), et le code de sortie resterait 1.
- Complexité : 0 constat.
