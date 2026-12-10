# Chantiers du 2026-12-09 : nouveaux petits modèles et moteur llama.cpp

Cadrage du 2026-12-09. Source : `docs/deferred-work.md` (section « Deux chantiers décidés le 2026-12-09 »). Décision d'architecture : AD-19 de `docs/architecture/ARCHITECTURE-SPINE.md`. Relecture : `REVIEW.md`. Exécution : `_bmad-output/implementation-artifacts/run-autonome.md`.

## Fiche

- **Objectif.** Ajouter au banc les petits modèles récents qui ont une chance d'être sur la frontière de Pareto (qualité, temps de réponse, VRAM, débit), y compris ceux qu'Ollama ne lit pas, grâce à un second moteur, `llama-server`. Chiffrer l'écart entre les deux moteurs, puis publier v0.6.0.
- **Décisions déjà prises (Anaël, 2026-12-09).**
  - Les agents lancent les générations, en processus détaché, une seule à la fois (`machine.lock`).
  - Les compilateurs (Visual Studio Build Tools, CUDA Toolkit) sont à installer.
  - Il faut au moins 2 Gio de RAM disponibles à la pointe, machine entière, applications de bureau ouvertes. Restent inchangés : 1 Gio de VRAM libre aux paliers 8 192 et 16 384, et le plafond de 20 h par modèle.
  - Le modèle de calibration est `gemma4:e4b-it-qat`.
  - Les résultats mesurés sous llama.cpp sont marqués ‡ sur la même frontière, l'écart de calibration figurant en note, sans correction des scores.
- **Ce qui ne bouge pas.**
  - Le jeu `set-v3` et les réglages de génération de `minicpm5-20261205`.
  - Les campagnes existantes : même empreinte, même rapport.
  - `qb.results/1`, auquel on n'ajoute que des champs facultatifs, et `qb.generation/1`, dont la structure ne change pas.
  - Les tests restent sans moteur réel, ni GPU, ni réseau.
- **Hors périmètre.**
  - Le tag officiel `qwen4:35b-a3b` de 37 Go, et Qwen4 sous llama.cpp : l'essai du 2026-12-09 l'a montré non bureautique.
  - K2 Horizon MoVA 36B A4B et Exaone 4.0 1.2B, écartés d'avance.
  - Toute correction de score par l'écart de calibration.
  - `set-v4`.
- **Risques.**
  - Les noms d'API de `llama-server` (réflexion, outils, `timings`) peuvent varier selon le build et le fork : on les vérifie par un test d'intégration.
  - Les forks peuvent ne pas compiler sous Windows.
  - Une campagne en cours ne doit pas voir changer le code de son checkout (`harness_hash`).
  - La mesure de RAM de la machine entière est perturbée par les agents de développement.
  - Le site d'Artificial Analysis peut refuser la lecture automatique.

## Epic 1 — Relevé Artificial Analysis v5.0.2 (chantier A)

### 1.1 Relevé daté de l'indice v5.0.2 (mixte)
Écrire à la main `benchmarks/quality/references/aa-<date>.json` pour les modèles du banc et les candidats de l'epic 5. Le format est celui d'`aa-2026-10-17.json`, et le champ `source` cite l'indice v5.0.2 et les URL. Lecture par le navigateur ; Anaël valide les valeurs avant la fusion.
- Given les pages AA des modèles, When le relevé est écrit, Then chaque entrée a `tag`, `index`, `status` (`measured` ou `estimated`) et `variant`, et un modèle absent d'AA est cité dans `source`.
- Given l'ancien fichier, When le nouveau est ajouté, Then `aa-2026-10-17.json` reste inchangé.

### 1.2 Deux colonnes AA : version de référence et dernière version (décision d'Anaël, 2026-12-09)
Le rapport garde une **version de référence** de l'indice AA (aujourd'hui v4.3.2), qui seule sert à la corrélation de Spearman, et ajoute une colonne **dernière version** (aujourd'hui v5.0.2), affichée à côté, avec sa propre corrélation si au moins 3 modèles y ont une valeur. Les deux versions ne se mélangent jamais dans une même colonne. Chaque relevé porte un champ `version` : `qb.aa_reference` passe à `/2`, le lecteur accepte `/1` (`aa-2026-10-17.json` = v4.3.2, déduit de `source`). La version de référence est un réglage versionné (pas un argument de ligne de commande) ; on ne la change que par décision d'Anaël, quand la dernière version couvre la majorité des modèles du banc. Un relevé daté est refait par le navigateur avant le rapport de chaque nouvelle campagne et avant chaque release (étape ajoutée à `docs/LANCER-LA-CAMPAGNE.md` et à la story 6.1), validé par Anaël.
- Given les relevés v4.3.2 (2026-10-17) et v5.0.2 (2026-12-09), When `report` tourne, Then la colonne de référence montre les valeurs v4.3.2, la colonne « dernière version » les valeurs v5.0.2, et la légende nomme chaque version et la date de son relevé.
- Given un modèle absent du relevé de la dernière version, When `report` tourne, Then sa case « dernière version » est vide : pas de reprise de la valeur v4.3.2.
- Given une dernière version avec moins de 3 modèles appariés, When `report` tourne, Then sa corrélation est remplacée par « trop peu de modèles notés », sans erreur.
- Given un relevé plus ancien que la fin de la campagne, When `report` tourne, Then un avertissement demande un nouveau relevé.
- Given un tag du relevé absent du registre `models.yaml`, When `report` tourne, Then un avertissement le nomme (aujourd'hui, un tag mal aligné sort de la corrélation sans message).
- La story 1.1 (relevé v5.0.2) se fusionne avec celle-ci, jamais avant : seule, elle viderait la corrélation actuelle.

#### Revue (story 1.2)

##### Passe 1 (2026-12-09, SHA revu 8511e06, CI absente : tests ciblés et contrôles en local)
- Rejeté, medium, second avis 1 : tester l'ancienneté de chaque relevé ferait avertir à chaque rapport sur la référence v4.3.2, qui ne peut plus être relevée (AA n'affiche plus que v5.0.2) ; le critère 4 vise le relevé le plus récent, celui qu'on refait avant chaque rapport.
- Important, medium, second avis 2 : `--aa-date` pouvait faire d'un relevé v5.0.2 la référence en contournant `aa.yaml`. Corrigé : refus (`ReportError`, code 1) si la version du relevé désigné diffère de `reference_version` ; deux tests.
- Important, medium, second avis 3 : champs ajoutés au schéma fermé `qb.report/1` (REVIEW.md §1). Corrigé : `qb.report/2` (`aa_warnings` obligatoire, versions, `latest`, `rows`), `/1` rendu inchangé ; les `summary.json` publiés restent `/1` et valides (`test_exports` accepte `/1` et `/2`) ; aucun lecteur de `summary.json` dans le code, `export-release` (`qb.results/1`) ne publie rien d'AA.
- Rejeté, low, second avis 4 : les relevés sont datés et AA ne publie que vers l'avant ; le plus récent par date est la dernière version.
- Nit, low, second avis 5 : `export-release` ne passe pas le registre, mais ne publie ni avertissement ni colonne AA. Rejeté.
- Nit, low, second avis 6 : `epics.md` (revue 5.1) réaligné sur `llamacpp/inkling-2-mini:iq4_nl`. Corrigé.
- Nit, low, second avis 7 : fin de campagne = dernière génération retenue ; le jugement ne change pas la période mesurée. Rejeté.
- Nit, low, second avis 8 : un modèle absent du relevé de référence a une case vide dans le tableau AA du rapport, donc visible. Rejeté.
- Nit, low, reviewer : sans relevé de la version de référence, `summary.aa_reference` est `null` et le chemin et l'empreinte du relevé de la dernière version ne sont pas consignés (version et date restent dans `spearman.latest`). Reporté : sans effet tant que v4.3.2 existe.

##### Passe 2 (2026-12-09, SHA revu 6b4670e, CI verte)
- Aucun constat Important. Vérifié : seul producteur (`build_summary`, `export_files`) en `qb.report/2` ; `qb.report/1` identique à `main` hors factorisation ; les 5 `summary.json` publiés valident en `/1` sans modification ; `/2` refuse un résumé sans `aa_warnings` ou un `aa_reference` sans `version` ; aucun lecteur de `summary.json` dans le code (`markdown` lit `aa_warnings` par `.get`) ; `export-release` et `qb.results/1` inchangés ; `--aa-date` d'une autre version refusé en code 1 au chargement des entrées, avant toute écriture ; docs cohérentes. 651 tests ciblés verts, ruff, black et isort propres.
- Nit, low, reviewer : régénérer un rapport publié (`report --campaign <c>`) réécrit son `summary.json` en `/2` sous `benchmarks/quality/` ; permis (fichier écrit par `report`), à faire seulement avec un relevé de la version de référence présent. Rejeté.
- Nit, low, reviewer : `test_aa_date_of_another_version_is_refused` vérifie l'absence de `summary.json` sans export préalable, donc sans prouver qu'un export existant reste intact ; le refus intervient au chargement des entrées, avant `write_export_dir`. Rejeté.

## Epic 2 — Règle de RAM bureautique

### 2.1 Au moins 2 Gio de RAM disponibles à la pointe
Mesurer la RAM *disponible* de la machine (pas la RAM utilisée : le mmap la fausse) pendant la génération. La publier dans `memory.jsonl` (`ram_available_min_mib`, avec passage à `qb.memory/2` ; le lecteur accepte `/1`). L'afficher dans `status` et `precheck`, et l'appliquer à la règle d'admission (`office_use`), pour les deux moteurs. Fichiers : `common/memory.py`, `monitor/`, `precheck.py`, lecteurs de `memory.jsonl`.
- Given des échantillons de RAM disponible simulés, When un segment se ferme, Then `ram_available_min_mib` vaut le minimum observé.
- Given une campagne dont le minimum est sous 2 048 Mio, When `status` ou `precheck` s'affiche, Then un avertissement « RAM disponible < 2 Gio à la pointe » est affiché.
- Given un `memory.jsonl` en `qb.memory/1`, When le rapport le lit, Then le champ vaut `null`, sans erreur.

## Epic 3 — Moteur llama.cpp (chantier C, AD-19)

### 3.0 Installation des compilateurs (humaine)
Anaël installe, en administrateur, Visual Studio Build Tools (charge de travail C++ desktop, CMake) et le CUDA Toolkit compatible avec le pilote et llama.cpp b13097 (CUDA 13.5). Il le signale dans la session. Vérification par l'agent : `cl`, `nvcc --version`, `cmake --version`.

### 3.1 ★ Contrat : protocole `Backend`, configuration et manifeste
Premier commit poussé tôt : `common/backend.py` (protocole `Backend`, `ChatResult` déplacé et réexporté par `ollama/client.py`, erreurs `Backend*` dont héritent les erreurs `Ollama*`), base de 3.2. Puis : adaptateurs d'`OllamaClient` (`resolve_models`, `loaded_models`, `recover`) sans changer une requête ; fabrique `generation/backend.py` ; runner et `generation/commands.py` sur le protocole et les seules erreurs `Backend*`, compteur de `recover()` par question ; `generation.backend`, `generation.llamacpp` et `gguf`/`gguf_sha256` dans `common/config.py`, émis seulement sous llama.cpp ; `backend`, `backend_version` facultatifs dans `blocking`, domaines élargis de `backend`/`ollama_version` dans `qb.generation/1` (`common/schemas.py`) ; recopie dans le manifeste de jugement (`judge/commands.py`) ; `HARNESS_DIRS` couvre `llamacpp`.
- Given le YAML de `minicpm5-20261205` et son manifeste existant, When la configuration est résolue et le `blocking` reconstruit avec les mêmes entrées, Then `generation.hash` égale la valeur écrite en dur et le `blocking` égale l'existant à l'octet près hors `harness_hash` (aucune clé ajoutée).
- Given `backend: llamacpp` sans bloc `llamacpp`, sans `sampling`, sans `gguf` ou `gguf_sha256`, ou avec un `think` en chaîne ; ou `gguf` sous Ollama, When la configuration est lue, Then elle est refusée avec un message qui nomme le champ.
- Given un manifeste llama.cpp et une reprise dont `backend_version` diffère (le reste égal), When `generate` reprend, Then elle est refusée avec le chemin `blocking.backend_version`.
- Given un client simulé qui lève `BackendUnavailableError` service mort deux fois sur la même question, `recover_limit = 1`, When le runner tourne, Then un seul `recover()` est fait, puis `BackendGoneError` sort sans ligne ; avec `recover_limit = None` (Ollama), le comportement actuel est inchangé (tests existants du runner verts sans retouche de leurs attentes).
- Given une ligne `backend: llamacpp` avec `ollama_version: null`, puis une ligne `backend: ollama` avec `ollama_version: null`, When elles sont validées, Then la première passe et la seconde est refusée.

#### Revue (story 3.1)

##### Passe 1 (2026-12-09, SHA revu b3a5a15, CI absente : la CI ne tourne que sur PR vers `main` ; tests ciblés des stories 2.1 et 3.1 en local, 677 verts)
Fusion d'`origin/main` (15f1b81) sans conflit : la story 2.1 était déjà dans la base eda2f95.
- Important, medium, second avis 1 : `generate` et `precheck` passaient une campagne `backend: llamacpp` au client Ollama (refus tardif et trompeur au préflight). Corrigé : `unsupported_backend` refuse ces campagnes avant tout appel (code 2 pour `generate`, refus nommé pour `precheck`), testé sur les deux commandes ; à retirer par 3.3.
- Rejeté, medium, second avis 2 : `harness_hash` change, donc la reprise d'une campagne existante est refusée. C'est la règle d'AD-8 pour tout changement du harnais, et aucune génération n'est en cours.
- Rejeté, low, second avis 3 : le commentaire « si et seulement si » porte sur les lignes `qb.generation/1`, dont le schéma l'impose (`if`/`then`/`else`) ; le `blocking` du manifeste garde `ollama_version` nullable comme avant la story.
- Nit, low, second avis 4 : `make_backend` passe `expected_version=campaign.ollama_version`, éventuellement nul ; non appelée hors tests, et `generate` appelle `configure_recovery` avec la version servie. Reporté à 3.3 : au branchement, garder cet appel.
- Important, low (invariant d'hôte local de REVIEW.md), second avis 5 : `extra_args` pouvait réécrire `--host`, `--port`, `-m`, `-c`, `-ngl` ou télécharger (`-hf`, `-mu`). Corrigé : options réservées refusées (formes `--opt v` et `--opt=v`), testé.
- Rejeté, low, second avis 6 : `_capabilities`, `_check_think`, `_tag_candidates` sans appelant externe ni test qui les importe depuis `generation.preflight`.
- Complexité : aucun constat (compteur `recovers` remis à zéro par question).

### 3.2 Client `llama-server` et faux serveur
`llamacpp/client.py` (`LlamaServerBackend`) et `tests/llamacpp_fake.py`. Le client couvre le lancement injecté, `/health`, `/props`, `/v1/chat/completions` en streaming, la réflexion, les outils, `timings`, le 400 de contexte, l'arrêt dans un `finally` et l'hôte local seulement. Branche empilée sur celle de 3.1 dès que `common/backend.py` y est poussé (le client lève les erreurs `Backend*` et rend `ChatResult`) ; développement en parallèle du reste de 3.1. Toutes les traductions d'AD-19 (SSE, `response_format`, `tool_calls` réassemblés, historique rendu en forme OpenAI, `timings`, `sampling`, `--reasoning-format`) et le cycle de vie (Job Object, fichier pid, 503 de chargement, contrôle de `model_path` et `n_ctx` par `/props`).
- Given un faux serveur SSE qui renvoie `reasoning_content`, des deltas `tool_calls` en morceaux et `timings`, When `chat` est appelé, Then `ChatResult` porte `thinking`, `tool_calls` en forme Ollama (`arguments` objet), `done_reason` et des durées en ns égales aux valeurs écrites en dur.
- Given un flux coupé avant `[DONE]`, When `chat` est appelé, Then `BackendUnavailableError` est levée ; Given un `/health` à 503 puis 200, When le serveur se lance, Then il est attendu sans erreur ; Given un `/props` dont `n_ctx` ou `model_path` diffère, Then le lancement échoue et le processus est arrêté.
- Given un historique avec un appel d'outil et sa réponse en forme Ollama, When `chat` est appelé, Then le corps envoyé porte `arguments` sérialisés et des `tool_call_id` appariés, plus `seed`, `temperature: 0`, `max_tokens`, `cache_prompt: false` et `sampling`.
- Given un 400 « exceeds the available context size », When `chat` est appelé, Then l'erreur de contexte du banc est levée, avec le nombre de tokens.
- Given une URL hors `127.0.0.1` ou `localhost`, When le client est construit, Then il est refusé.
- Given une exception pendant le couple (modèle, `num_ctx`), When le bloc se termine, Then le processus injecté est arrêté.
- Un test `integration` (inactif par défaut) vérifie les noms de champs sur `C:\tools\llama-b13097`.

#### Revue (story 3.2)

##### Passe 1 (2026-12-09, SHA revu 61e6101, CI absente : la CI ne tourne que sur PR vers `main` ; tests ciblés en local)
Fusion d'`origin/feat/llamacpp-contrat` (491d2fe, story 3.1 revue) sans conflit. Principe appliqué (AD-13, REVIEW.md 1) : anomalie du serveur ou du protocole = erreur du banc ; seul un refus 4xx de la requête écrit une ligne. AD-19 réaligné dans le même commit.
- Important, medium, second avis 1 : `_version_from` comparait par sous-chaîne (`b1309` acceptait `b13097-…`). Corrigé : premier segment de `build_info` comparé au build, tests aux bornes (`b1309`, `b130971`, `xb13097`, vide, sans suffixe).
- Important, medium, second avis 2 : objet `error` dans le flux → `BackendRequestError` (ligne écrite). Corrigé : `BackendUnavailableError` ; test réaligné.
- Important, medium, second avis 3 : fragment SSE illisible ou non objet → `BackendRequestError`. Corrigé : `BackendUnavailableError`, testé.
- Important, medium, second avis 4 : `timings` absent → `BackendRequestError`. Corrigé : `BackendUnavailableError` ; test réaligné.
- Important, medium, second avis 5 : `finish_reason` absent ou inconnu devenait `stop`. Corrigé : `stop`/`tool_calls` → `stop`, `length` → `length`, absent ou autre → `BackendUnavailableError`, testé.
- Important, medium, second avis 6 : échec du Job Object silencieux. Corrigé : enfant tué, `BackendUnavailableError`, testé (plateforme et rattachement simulés).
- Reporté à 3.3, medium, second avis 7 : `llamacpp.pid` jamais relu. C'est le critère « fichier pid vivant arrêté et journalisé au démarrage de `generate` » de 3.3 (le `machine.lock` doit être détenu, ce que le client ne sait pas).
- Rejeté, medium, second avis 8 : après fusion de 3.1, `common/config.py` refuse `--host`, `--port`, `-m`, `-c`, `-ngl`, `-hf`, `-mu` dans `extra_args` ; l'ordre d'AD-19 (`extra_args` en dernier) est gardé.
- Important, low, second avis 9 : formes inattendues (`choices`, `delta`, `content`, `tool_calls`, `index`, `arguments` objet) levaient `TypeError`/`AttributeError`. Corrigé : validées, `BackendUnavailableError`, testé.
- Rejeté, low, second avis 10 : `name` concaténé : llama-server n'envoie le nom qu'au premier fragment, et la concaténation est la règle d'accumulation des deltas OpenAI.
- Rejeté, low, second avis 11 : `recover()` laisse passer `BackendVersionChangedError` à dessein ; le runner la traite (arrêt, AD-8).
- Important, low, second avis 12 : tests de version sans cas de sous-chaîne. Corrigé avec le 1.
- Important, medium, revue : `_get_json` (`/props`, `/v1/models`) classait un 4xx, une réponse illisible ou non objet en `BackendRequestError`, et un modèle absent de la configuration aussi : au lancement depuis `chat`, le runner l'aurait compté comme essai du modèle. Corrigé : `BackendUnavailableError` pour les lectures, `ValueError` (défaut du banc) pour le modèle absent ; testé.
- Pre-existing, medium, revue : `ollama/client.py` classe encore une erreur ou un fragment illisible dans le flux en `OllamaRequestError` (docstring de `BackendRequestError` dans `common/backend.py` aussi). Hors story ; à trancher pour Ollama (changement de comportement d'une campagne existante).
- Complexité : aucun constat (fragments accumulés en listes, jointure unique en fin de flux).

##### Passe 2 (2026-12-09, SHA revu 99979dd, CI absente : la CI ne tourne que sur PR vers `main` ; 348 tests ciblés verts en local)
Fusion d'`origin/main` (story 3.5, docs seules) sans conflit. Correctifs de passe 1 relus avec le runner : un serveur muet mène à `recover()` puis `BackendGoneError` sans ligne (`recover_limit = 1`, compteur remis à zéro par question) ; un serveur vivant compte un essai, borné par `max_attempts` (ligne `error`, score `None` à la correction) ; aucune boucle sans borne. `ValueError` (modèle absent) : relancée par le runner (`ChatFailedError` dont la cause n'est pas `BackendRequestError`), non attrapée par la chauffe ni par `recover()` ; jamais un essai. `tool_calls` → `stop` : conforme à `conversation.py`, qui ne lit que `length` puis `tool_calls`. Job Object refusé : enfant tué et attendu avant que `_launch` écrive le pid, `_stop` du `except` efface le fichier ; handle du job fermé dans `_assign_kill_on_close_job`. AD-19 cohérent avec AD-13 (5xx serveur vivant = essai) et AD-7.
- Nit, low, revue : `finish_reason` non hachable (liste) levait `TypeError` au lieu de `BackendUnavailableError`. Corrigé (type contrôlé), cas ajouté au test paramétré.
- Nit, low, revue : la passe 1 et la docstring du test d'anomalies disaient « seul un refus 4xx écrit une ligne » ; un serveur vivant écrit aussi une ligne `error` après `max_attempts` (AD-13, inchangé). Docstring corrigée.
- Nit, low, revue : `test_job_object_refuse_tue_l_enfant` ne vérifie pas que l'enfant est mort (pas de pid exposé par l'exception). Non corrigé : `popen.wait()` dans le code le garantit.
- Complexité : aucun constat nouveau.

### 3.3 Génération sous llama.cpp
Le runner et `generate` passent par le moteur de la campagne. Ce qu'il faut faire :
- la fabrique `make_backend` branchée dans `generate` et `precheck` ;
- un serveur par couple (modèle, `num_ctx`) ;
- la chauffe, et `warmups.jsonl` alimenté par `nvidia-smi` ;
- les lignes `backend: llamacpp` avec `ollama_version: null` ;
- la panne (un seul relancement) et l'arrêt par `STOP` ;
- le contrôle de `backend_version` ;
- la mise à jour de chaque lecteur qui suppose `ollama_version` non nul.

Fichiers : `generation/runner.py`, `generation/commands.py`, lecteurs.
- Given une campagne llama.cpp de 3 questions sur le faux serveur, When `generate` tourne, Then 3 lignes `qb.generation/1` valides sont écrites, `backend = "llamacpp"`, et le processus est arrêté.
- Given un serveur qui meurt une fois, When la question suivante part, Then le serveur est relancé une fois et la question refaite entière. S'il meurt une seconde fois sur la même question, la sortie est non nulle et aucune ligne n'est écrite pour elle.
- Given une campagne Ollama, When `generate` tourne, Then les lignes sont identiques à celles d'avant la story (test existant `test_generate_command.py`).
- Given un fichier `llamacpp.pid` qui désigne un `llama-server` vivant (processus simulé), When `generate` démarre, Then il est arrêté et journalisé avant tout lancement.

#### Livraison (story 3.3, 2026-12-09, status: review)
Tests : `tests/test_generate_llamacpp.py` (critères ci-dessus, `STOP`, version, binaire absent, pid repris par un autre programme, `precheck`). Choix et écarts :
- `make_backend` prend `ollama_factory` (point d'injection `make_client` des tests Ollama gardé) et `llamacpp_options` (frontières de `LlamaServerBackend`, `commands.LLAMACPP_OPTIONS` dans les tests) ; `configure_recovery` reste appelé avec la version servie.
- Sous llama.cpp, la version de campagne est `<fork>-<build>` (contrôlée par `/props` à chaque lancement, préflight compris) ; binaire absent : code 2.
- Fichier pid : arrêt seulement si le pid désigne un `llama-server` (nom de `tasklist`/`ps` comparé à `llama-server` ou au nom du binaire configuré) ; sinon fichier effacé sans rien arrêter. Échec de l'arrêt : code 1, fichier gardé.
- `precheck` sous llama.cpp prend `machine.lock` le temps des contrôles (refus si une génération tourne) et écrit les journaux `llamacpp-<n>.log` des serveurs du préflight ; sous Ollama, inchangé (n'écrit rien).
- Message du runner « le moteur ne répond plus » ; `status`, `notify` et le rapport du pilote comptent aussi l'ancien libellé. Clés `ollama_unresponsive*` de `qb.status/1` gardées. Historique de `status` rangé par moteur et version (`engine_label`).
- Reports : à 3.4, contrôle de rejeu de `precheck` comparé au moteur (il ne compare que `ollama_version`, nul des deux côtés sous llama.cpp), affichage du moteur dans `status` ; `llamacpp-<n>.log` renuméroté à chaque processus (une reprise réécrit les journaux de la précédente) ; à 3.6, `backend` dans `campaigns[]` de `release.py` (qui tolère déjà `ollama_version` nul).

#### Revue

##### Passe 1 (2026-12-09, SHA revu d82cf6b, CI absente : branche non poussée avant la revue, CI de branche lancée sur le correctif)
- Important · medium · second avis 1 · corrigé : `tasklist`/`ps` en échec (code non nul, délai, `OSError`) était lu comme « aucun processus » (fichier pid effacé, serveur peut-être vivant). `process_name` lève `BackendUnavailableError` (code 1, fichier gardé) ; seul `ps` code 1 sans sortie vaut « absent ». Testé (3 cas).
- Nit · medium → low · second avis 2 · rejeté, à reprendre si un cas se présente : contrôle de la ligne de commande du pid. Sous Windows, elle ne se lit qu'en PowerShell/CIM ou par le PEB (ctypes), sans gain proportionné : le Job Object tue déjà le serveur avec le banc, le pid doit avoir été repris par un autre `llama-server` lancé à la main pendant que le banc détient `machine.lock`.
- Nit · medium → rejeté · second avis 3 : AD-19 (cycle de vie) et AD-13 prévoient `STOP` lu entre deux questions, « une attente en cours se termine d'abord, au plus `wait_s` » ; REVIEW.md §4 aussi. Conforme.
- Nit · low · second avis 4 · corrigé (docstring) : `recover` laisse passer `BackendVersionChangedError`, plus parlante qu'une perte du service ; docstring complétée.
- Nit · low · second avis 5 · corrigé : `TimeoutExpired` après `kill` dans `_stop` devient `BackendUnavailableError` et le fichier pid est gardé (arrêt au prochain lancement). Testé.
- Nit · low · second avis 6 · corrigé : après `taskkill`/`kill`, le banc vérifie que le processus est parti (au plus 10 s) ; une commande en échec sur un processus déjà sorti n'est plus une erreur, un processus resté vivant malgré un arrêt accepté en est une. Testé (course, toujours vivant).
- Nit · low · second avis 7 · rejeté : orphelin d'une autre campagne, refusé proprement par le contrôle GPU (aucun pid connu de cette campagne).
- Nit · low · second avis 8 · rejeté : `configure_recovery` rappelé sous Ollama avec la version servie, voulu (passe 1 de 3.2, second avis 4), résultat identique.
- Nit · low · second avis 9 · rejeté : journaux de `precheck` sous `campaigns/<c>/`, documenté dans la livraison.
- Nit · low · second avis 10 · corrigé : tests ajoutés (liste des processus illisible, course de `taskkill`, processus vivant après arrêt, serveur sourd à l'arrêt).
- Complexité : 0 constat.

##### Passe 2 (2026-12-09, SHA revu a692747, CI en cours sur a692747, relancée sur le correctif ; 741 tests ciblés verts en local)
- Important · medium · reviewer · corrigé : un serveur sourd à l'arrêt (`_stop`, `TimeoutExpired` après `kill`) levait `BackendUnavailableError` et oubliait le processus. Au changement de couple, le runner lisait « moteur mort », appelait `recover()`, qui lançait un second serveur par-dessus le premier et écrasait `llamacpp.pid` (pid du serveur sourd perdu, fichier effacé à la fermeture ; reproduit). `_stop` garde désormais le processus (chaque lancement retente l'arrêt, aucun serveur n'est posé par-dessus) et lève `BackendGoneError` : erreur fatale du banc, ni essai du modèle ni relance, code 1 et `machine.lock` relâché par `generate`. Test étendu (changement de couple, `recover`, `close`, un seul processus, pid gardé).
- Important · low · reviewer · corrigé : dans `precheck`, `client.close()` en `ExitStack` pouvait lever (serveur sourd) et sortir en trace ; l'échec devient un refus « llama-server arrêté après les contrôles ».
- Vérifié sans constat : `process_name` en échec est attrapé par `generate` (`BackendError` → code 1, message « Moteur de génération », fichier pid gardé, `machine.lock` relâché par le `with`) et par `precheck` (`guarded` → refus) ; un échec transitoire de `tasklist` se règle en relançant la même commande, le message nomme la commande et le pid. Attente après `taskkill` bornée (19 pauses de 0,5 s), `sleep` injecté dans les tests. Les 6 tests ajoutés passent par le vrai `stop_stale_server` et `generate`, seule la frontière système (`RUN`) est simulée.
- Nit · low · reviewer · noté : `_launch` (`except BaseException: self._stop()`) remplace l'exception d'origine par `BackendGoneError` si le serveur est sourd ; l'origine reste chaînée (`__context__`) et les deux sont fatales.
- Complexité : 0 constat.

##### Passe 3 (2026-12-09, SHA revu 83c5c13, CI verte : run 48270901674 ; branche en retard sur `main` de la PR #64, sans fichier commun, non rebasée)
- Vérifié sans constat : (1) aucun second serveur tant que le premier vit : `_launch` appelle `_stop` avant la fabrique, `_stop` garde `self._proc` et lève ; `recover` ne convertit que `Unavailable`/`Request`, `BackendGoneError` passe ; `_unload` du runner l'avale en avertissement, mais le `chat` suivant retente l'arrêt et relève (délai d'un modèle, jamais de serveur posé par-dessus). `llamacpp.pid` n'est effacé qu'après un arrêt réussi ; serveur sourd puis arrêt réussi au relancement : un seul processus vivant, pid du nouveau (essai ad hoc). (2) Dans le runner, `ChatFailedError` de cause `BackendGoneError` est relevée sans `_write` ; le `close()` du `finally` peut remplacer l'exception par une autre `BackendGoneError`, toujours `BackendError` → code 1 dans `_run`, `machine.lock` relâché par le `with FileLock` (essai ad hoc). (3) `close()` deux fois après un arrêt normal : sans erreur, pid absent ; serveur sourd : relève à chaque appel, en refus dans `precheck` et en message dans `generate`, jamais en trace. (4) Le test étendu couvre le changement de couple (`num_ctx=4096`), `recover` et `close`, un seul processus, pid gardé. 408 tests ciblés verts.
- Complexité : 0 constat.

### 3.4 `precheck` et `status` sous llama.cpp
Pour llama.cpp, `precheck` lit les capacités dans `/props` et les couches sur le GPU dans le journal du serveur. Il mesure aussi le débit et la durée projetée au regard du plafond de 20 h, et la RAM disponible (2.1). `status` affiche le moteur, sa version et le serveur actif. Fichiers : `precheck.py`, `monitor/`.
- Given une campagne llama.cpp, un faux serveur et une fixture de journal de serveur écrite à la main, When `precheck` tourne, Then il affiche les capacités, `context_length`, les couches sur le GPU, le débit et la durée projetée, et signale « STOP » au-delà de 20 h.
- Given une campagne en cours sous llama.cpp, When `status --json` tourne, Then la sortie contient `backend` et `backend_version`.

#### Revue (story 3.4)

##### Passe 1 (2026-12-09, SHA revu c761a69, CI absente : la CI ne tourne que sur PR vers `main` ; branche à jour sur `origin/main` 15d52cb ; 164 tests ciblés verts en local, ruff, black, isort)
- Important · medium · second avis 1 · corrigé (docs) : le débit est mesuré sur 64 tokens au contexte de préflight (2048), sans préremplissage ; la durée projetée n'est pas une « borne haute » et peut sous-estimer. Docstrings, libellé (« estimation indicative, à confirmer par status sur les premières lignes ») et guide corrigés ; mesure inchangée (pas plus coûteuse).
- Important · medium · second avis 2 · corrigé (docs), écart de spec assumé : « STOP » au-delà de 20 h reste un avertissement (code 0). La spec de 3.4 dit « signale STOP » (tenu) ; celle de 5.2/5.3 dit « n'est pas lancé ». Refuser une campagne sur une estimation à 64 tokens serait abusif : la règle des 20 h s'applique, comme sous Ollama, par `STOP` au vu de `status` sur les premières lignes réelles, le precheck ne fait qu'avertir. Écrit dans `docs/LANCER-LA-CAMPAGNE.md` et dans la docstring de `precheck.py`.
- Nit · low · second avis 3 · corrigé : le numéro de `llamacpp-<n>.log` est réservé par création exclusive (`"xb"`, numéro suivant sur `FileExistsError`) dans `_launch`, avant la fabrique (course théorique : `machine.lock` sérialise déjà les lanceurs).
- Nit · low · second avis 4 · corrigé : plan vide (jeu en refus) : « débit …, durée non projetée (plan vide) » au lieu de « 0.0 h » (essai ad hoc).
- Nit · low · second avis 5 · corrigé : tests avec chemins Windows à antislashes (`served_pair`, et `status` qui rend l'étiquette du registre) ; le remplacement du test de `status` était sans effet (même chaîne des deux côtés). Aucun journal réel disponible sur le poste, ligne écrite à la main (forme seulement).
- Nit · low · second avis 6 · rejeté : `llamacpp_version` ne rend `None` que hors llama.cpp ; `config` exige le bloc `llamacpp` (`fork`, `build`) sous ce moteur, et le rejeu ne compare les versions llama.cpp que si les deux campagnes sont sous llama.cpp. `tasklist` à chaque rafraîchissement de `status --watch` : un appel borné par minute, seulement sous llama.cpp avec fichier pid, coût négligeable.
- Vérifié sans constat : sens des imports (`llamacpp/serverlog.py` n'importe rien du paquet) ; RAM disponible (2.1) contrôlée quel que soit le moteur ; `machine.lock` détenu pendant la mesure ; serveur arrêté (`unload`, `close` en `ExitStack`) ; aucun contenu de réponse journalisé.
- Complexité : 0 constat (`list_logs` parcourt le dossier à chaque lancement et à chaque `status`, quelques fichiers).

### 3.5 Compilation des forks et guide d'exploitation
Ce qu'il faut faire :
- compiler llama.cpp en CUDA depuis les forks OVHcloud (`OVHai-LLM/llama.cpp`, architecture `olala`) et PrismML (PQ2_0, PTQ1_0), à des commits épinglés, sous `C:\tools\llama-<fork>-<commit>` ;
- vérifier dans llama.cpp amont si la PR #32704 (Inkling 2 Mini) est fusionnée, sinon compiler l'amont avec cette PR ;
- documenter dans un guide `docs/LANCER-LLAMACPP.md`.

Aucun binaire dans le dépôt.
- Given chaque build, When `llama-server --version` tourne, Then le commit épinglé est affiché, et le guide le consigne.
- Given le GGUF Olala, When un serveur du fork OVHcloud le charge, Then `/health` répond « ok » (essai consigné dans le guide, sans contenu de réponse).

#### Revue

##### Passe 1 (2026-12-09, SHA revu 105e529, CI absente : diff de documentation seule)
- Important · medium · second avis 1 · corrigé : « seul build qui la charge » devient « seul build essayé » (Olala non essayé sous b13097).
- Important · medium · second avis 2 · corrigé : essai Olala refait avec les arguments d'AD-19 (`--parallel 1 --jinja --reasoning-format deepseek`), premier essai marqué hors AD-19.
- Important · medium · second avis 3 · corrigé : VRAM avant et après chargement aux paliers 8 192 (2069 MiB libres) et 16 384 (1725 MiB libres), règle ≥ 1 Gio respectée ; avertissement `common_fit_params` consigné en réserve ; pic de génération non mesuré.
- Nit · low · second avis 4 · corrigé : URL de la PR et de la comparaison (`ahead`, 486 commits), relues par `gh`.
- Nit · low · second avis 5 · corrigé : commande de l'essai Bonsai 2 ajoutée.
- Nit · low · second avis 6 · corrigé : renvoi à `generation.llamacpp.sampling`.
- Contrôle `REVIEW.md` : aucun contenu de réponse de modèle ni fichier de `data/` dans le diff.

### 3.6 Marque ‡ dans le rapport et l'export
`campaigns[]` reçoit `backend` et `backend_version` (`report/release.py`, `docs/schemas/qb.results-1.schema.json` : dans `properties`, pas dans `required`, toujours écrits par le producteur). Le rapport et la frontière de Pareto marquent ‡ les résultats llama.cpp, avec en note l'écart de calibration (4.1).
- Given une campagne llama.cpp et une campagne Ollama, When `report` et `export-release` tournent, Then chaque résultat llama.cpp porte ‡, la note cite l'écart mesuré, et le fichier valide le JSON Schema.
- Given seulement des campagnes Ollama, When `export-release` tourne, Then le fichier est identique à l'octet près, à part les champs ajoutés.

#### Livraison (story 3.6, 2026-12-09, status: review)
Tests : `tests/test_llamacpp_mark.py` (réglage, note, rapport, graphiques, export mixte validé par le schéma) et `tests/test_release.py` (non-régression : empreinte du fichier Ollama sans les deux champs, relevée sur le code d'avant). Choix :
- `campaigns[]` : `backend` toujours écrit ; `backend_version` aussi (version d'Ollama sous Ollama, omis si elle est inconnue). Le schéma publié portait déjà les deux propriétés (facultatives).
- Source de l'écart de calibration : `slm_quality_bench/calibration_gap.yaml` (même famille que `aa.yaml`, versionné, lu par `report/inputs.load_engine_gap`), plutôt qu'un fichier sous `benchmarks/quality/references/` : la règle « seules les `aa-<date>.json` s'éditent à la main » reste intacte et le fichier suit le code. `gap: null` (livré) donne « écart de calibration non encore mesuré » ; sinon `date`, `model`, `global_points`, `ci_low`, `ci_high` (points, llama.cpp moins Ollama), `source`, validés (ConfigError sinon). À remplir à la main depuis le rapport de 4.1.
- Rapport : `summary.json` reçoit `engine` (`backend`, `version`, `calibration_gap`) sous llama.cpp seulement (facultatif dans `qb.report/2`, absent sous Ollama : exports Ollama inchangés) ; `‡` après chaque tag des tableaux de modèles et de scores, des graphiques SVG ; note en citation sous le tableau des modèles.
- Report : la frontière de Pareto et la page publique ne sont pas dans ce dépôt ; elles marquent ‡ les résultats dont `campaigns[].backend` vaut `llamacpp` (chaque `results[].campaign` s'y rattache). La calibration `calib-llamacpp-*` n'entre dans l'export que si elle est nommée à `--campaign` (à décider en 6.1).

#### Revue (story 3.6)

##### Passe 1 (2026-12-09, SHA revu af4d984, CI absente : pas de PR, la CI ne tourne que sur `pull_request` ; ruff, black, isort et tests ciblés en local)
- Rejeté, high, second avis 1 : `backend` et `backend_version` sont dans les `properties` de `campaigns[]` de `docs/schemas/qb.results-1.schema.json` depuis la story 3.1 (b926b01), hors `required` ; `test_release_matches_the_schema_and_carries_the_measures` et l'export mixte de `test_llamacpp_mark.py` valident contre ce fichier et passent. La note de livraison est exacte.
- Important, medium, second avis 2 : corrigé. Seuls le tableau des modèles, les tableaux de score et de métrique continue et les graphiques portaient ‡ ; meneurs, comparaisons au meneur (binaire et continue), matrice BH, hors classement, k̂_Bonferroni, colonnes AA, troncatures silencieuses et liste hors usage citaient le tag sans marque. Toute mention passe par `_tag(model, mark)` (`report/markdown.py`) ; test : chaque tag entre accents graves du rapport llama.cpp est suivi de `NBSP‡`, vérifié en échec sur le code revu.
- Rejeté, medium, second avis 3 : clé facultative, absente sous Ollama ; les `summary.json` `qb.report/2` déjà écrits restent valides et gardent leur sens. Usage établi du dépôt : `models[].office_use`, `silent_truncations` et `method.excluded_sources` ajoutés à `qb.report/1` sans incrément (story E), `backend`/`backend_version` ajoutés à `qb.results/1` sans incrément (AD-19) ; `/1` → `/2` n'a eu lieu que pour des champs requis. Aucun lecteur de `summary.json` dans le paquet hors l'écrivain.
- Rejeté, low, second avis 4 : `backend_version` est `minLength 1` au schéma publié (pas de `null`) ; une campagne llama.cpp a toujours `blocking.backend_version` (`dependentRequired`), seul un manifeste Ollama ancien à `ollama_version` nul l'omet, et `ollama_version: null` le dit déjà dans le même objet.
- Confirmé, second avis 5 : empreinte `251f92d4…` recalculée sur le code de 26b86f2 (worktree séparé, même export, version du banc figée) : identique.
- Nit, low, second avis 6 : corrigé. `gap.date` validée aussi par `datetime.date.fromisoformat` (`"2026-02-30"` refusé), cas ajouté au test paramétré.
- Important, medium, reviewer : `isort --check-only .` échouait sur `report/campaign.py` (import de `..common.config` après `..stats`) ; la CI `lint` aurait été rouge. Corrigé.
- Contrôle `REVIEW.md` : aucun fichier de `data/` ni contenu de réponse dans le diff ; sens des imports respecté (`report/` → `common/`) ; écart de calibration relevé à la main (`gap: null` livré, jamais deviné) ; « Complexité : 0 constat ».

##### Passe 2 (2026-12-09, SHA revu 35fde3b, CI verte : run 48319980688 ; branche à jour sur `origin/main` 26b86f2)
- Correctif de passe 1 relu (`git diff af4d984 35fde3b`) : tient. Rapport Ollama inchangé à l'octet : campagne synthétique de 4 modèles rendue sur 26b86f2 et sur 35fde3b, `report.md`, `summary.json`, `manifest.json`, scores et 8 graphiques SVG d'empreintes identiques, sans `‡` ni NBSP de marque (`_tag(model, "")` rend `` `model` `` comme avant).
- Contrôle llama.cpp hors du test : avec une troncature silencieuse et un modèle hors usage injectés dans le `summary.json`, toutes les mentions portent `NBSP‡`, aucune double marque (pas de `†` dans `report/` ; « (hors usage) » suit la marque). La note de calibration cite `gap.model` sans `‡` : c'est le modèle de référence mesuré sous les deux moteurs, pas un résultat llama.cpp.
- Nit, low, reviewer : non corrigé, non bloquant. Le test llama.cpp n'exerce ni la ligne des troncatures silencieuses ni la liste hors usage ; vérifié à la main ci-dessus.
- Pre-existing, low, reviewer : la ligne « Prompts tronqués en silence par Ollama » garde ce libellé sous llama.cpp ; sans objet tant que la détection reste propre à Ollama.
- Aucun constat Important. ruff, black, isort et 220 tests ciblés (`test_llamacpp_mark`, `test_release`, `test_report_*`) verts en local ; « Complexité : 0 constat ».

## Epic 4 — Calibration Ollama contre llama.cpp (chantier D)

### 4.1 `gemma4:e4b-it-qat` sous llama.cpp (génération)
Créer une campagne `calib-llamacpp-<date>`. Elle reprend le jeu et les réglages de la campagne où `gemma4:e4b-it-qat` a été mesuré, et désigne comme `gguf` le blob Ollama de ce modèle : mêmes poids. `generation.llamacpp.sampling` reprend les paramètres de `/api/show` de ce modèle et les défauts d'Ollama, pour que l'écart mesuré vienne du moteur, pas de l'échantillonnage. Lancer la génération en processus détaché, puis `grade`, le jugement et le rapport. Chiffrer l'écart par usage et en global, avec les intervalles, plus le débit et la mémoire. Consigner le résultat dans `docs/deferred-work.md`.
- Given la campagne terminée, When le rapport de calibration est produit, Then l'écart global et par usage est affiché avec les intervalles, et la note ‡ de 3.6 le cite.

#### Revue (story 4.1)

##### Passe 1 (2026-12-09, SHA revu 6128eb5, CI absente : pas de PR, la CI ne tourne que sur `pull_request` ; ruff et tests ciblés en local)
- Rejeté, high, second avis 1 : `RepeatPenalty: 1.0` dans `DefaultOptions` d'`api/types.go` aux tags v0.40.5 et v0.40.21 (relu par `gh api`) ; à temperature 0, `llama_sampler_temp_impl` de llama.cpp b11669 (embarqué par Ollama 0.40.5) et b13097 garde le seul logit maximal : gloutons des deux côtés, top_k, top_p et min_p sans effet sur le jeton retenu, pénalité neutre à 1.0. Commentaire du YAML complété.
- Important, medium, second avis 2 : « depuis 0.40.21, plus de moteur Go » et « moteur de 0.40.5 non relu » faux : `llm/llama_server.go` de v0.40.5 lance déjà llama-server et transmet les mêmes options. Corrigé (commentaire du YAML : relu sur v0.40.5, seule différence de 0.40.21 : `repeat_last_n -1`).
- Rejeté, medium, second avis 3 : valeurs attendues écrites en dur, conformes à `REVIEW.md` 5 ; leur source est dans le YAML, désormais vérifiée sur le code d'Ollama.
- Important, medium, second avis 4 : « l'écart vient du moteur » surpromettait. gemma4 a un renderer Ollama, donc Ollama rend le prompt en Go et appelle `/completion`, alors que le banc passe par `--jinja` et le gabarit du GGUF. Corrigé : l'écart mesuré = moteur complet (llama.cpp b11669 contre b13097, rendu du gabarit, analyse de la réflexion). Gabarit présent dans le GGUF et lisant `enable_thinking`, vérifié sur l'en-tête du blob. Client inchangé.
- Rejeté, low, second avis 5 : AD-19 exige un chemin absolu, lu tel quel (`_absolute_path`, sans expansion) ; « Utilisateur » est le nom de compte générique de la machine, pas une donnée personnelle.
- Rejeté, low, second avis 6 : `-lv, --verbosity, --log-verbosity N` présent dans `llama-server --help` de b13097.
- Nit, low, second avis 7 : les références non URL sont l'usage du registre (`ollama show …`, catalogue figé). Précisée quand même (entrée du registre et en-tête GGUF) ; quantification Q4_0 lue (`general.file_type` 2) au lieu de « supposée ».
- Reporté, low, second avis 8 : `export-release` ne prend que les campagnes nommées (`--campaign`) ; tag distinct `llamacpp/…`, donc pas confondu avec le point Ollama de gemma. La marque ‡ et la note d'écart relèvent de 3.6. À vérifier par 3.6 et 6.1 : la calibration ne doit pas entrer dans l'export comme point Pareto ordinaire.
- Reporté : génération détachée, `grade`, jugement, rapport, chiffrage de l'écart et entrée dans `docs/deferred-work.md` (critère d'acceptation) restent à faire après la génération ; hors de ce diff.
- Contrôle `REVIEW.md` : aucun fichier de `data/` ni contenu de réponse dans le diff ; registre et famille alignés (`test_shipped_registry_families_match_the_campaign_configuration`).

## Epic 5 — Nouveaux petits modèles (chantier B)

### 5.1 Vérification des candidats (Opus, recherche web)
Pour chaque candidat, vérifier : le tag Ollama ou le GGUF, la taille, la licence, le français déclaré, le moteur requis, l'indice AA v5.0.2 et la chance d'être sur la frontière. Candidats sous Ollama : Gemma 4 26B A4B, Nanbeige4.1-3B, G9v3-3B, Ternary Bonsai 2.5 27B Q2_0. Candidats sous llama.cpp : Olala mini 7A1B, Inkling 2 Mini, Ternary Bonsai 2 (2B, 4B, 9B). Rendre une liste ordonnée, avec les raisons d'écart, dans `docs/deferred-work.md`. Ajouter les entrées du registre `models.yaml`.
- Given chaque candidat, When la vérification est écrite, Then chaque champ cite sa source et sa date de relecture, et un candidat écarté porte sa raison.

#### Revue (story 5.1)

##### Passe 1 (2026-12-09, SHA revu 324253f, CI absente : story de docs et de registre, tests du registre lancés en local)
- Important, high, second avis 1 : « Q2_0 lu par llama.cpp amont, b13097 suffit » contredit par le precheck du 2026-10-29 (tenseurs PQ2_0, type 142, dans les fichiers nommés Q2_0). Corrigé : affirmation marquée non rejouée, Bonsai 2 « retenus sous réserve de chargement » sous `llama-server` b13097 avant 5.3.
- Important, medium, second avis 2 : doublons Bonsai 2. Corrigé : anciennes entrées `hf.co/prism-ml/...:Q2_0` gardées (lues par `bonsai2-20261023.yaml` et `tests/test_campaign_files.py`), note « remplacée » ; existant cité dans `deferred-work.md`.
- Rejeté, medium, second avis 3 : pas de KeyError (`_spearman` filtre `entry["model"] in index`), mais un tag AA non aligné exclut le modèle de Spearman sans message. Tags définitifs : `gemma4:26b-a4b-it-qat`, `llamacpp/inkling-2-mini:iq4_nl` (IQ4_NL, décision d'Anaël du 2026-12-09) ; réalignement du relevé 1.1 par l'orchestrateur, exclusion silencieuse reportée à 1.2.
- Important, medium, second avis 4 : `thinking` de Nanbeige contraire à la sémantique du registre (champ `think` d'Ollama). Corrigé : retiré, avec motif dans la source.
- Important, medium, second avis 5 : rangs AA lus par extraction automatique. Corrigé : scores 4 et 20 attribués au relevé 1.1 vérifié, rangs et jetons marqués non vérifiés.
- Nit, low, second avis 6 : en-tête « une entrée par tag Ollama ». Corrigé (une ligne).
- Nit, low, second avis 7 : provenance des paramètres Bonsai 2 déjà dans la note (« repris de hf.co/... »). Rejeté.
- Nit, low, second avis 8 : niveaux de réflexion d'Olala déjà notés dans la source ; champ relevant de 3.1. Rejeté.
- Nit, low, second avis 9 : PR #32704 et b12611 marqués « non rejoué ». Corrigé.

### 5.2 Campagne d'admission sous Ollama
Une campagne, aux réglages de `minicpm5-20261205`, avec les candidats Ollama retenus en 5.1. Téléchargement avant le lancement, puis `precheck`, génération détachée, `grade`, jugement et rapport. Avant de lancer, faire un essai de chargement de Bonsai 2.5 Q2_0 sous Ollama 0.40.21.
- Given chaque modèle, When `precheck` tourne, Then un modèle au-delà de 20 h projetées, sous 1 Gio de VRAM libre aux paliers 8 192 et 16 384, ou sous 2 Gio de RAM disponible n'est pas lancé, et la raison est consignée.

### 5.3 Campagne d'admission sous llama.cpp
Même recette, avec `backend: llamacpp` et une campagne par fork. Modèles : Olala (fork OVHcloud), Inkling 2 Mini (amont avec la PR #32704, campagne à part), Bonsai 2 (amont b13097).
- Given chaque modèle, When le rapport est produit, Then ses résultats portent ‡, et son verdict `office_use` est écrit.

#### Revue (story 5.3)

##### Passe 1 (2026-12-10, SHA revu 50f4743, CI absente : la CI ne tourne que sur PR vers `main`, PR non ouverte ; contrôles et tests ciblés en local)
- Périmètre : deux fichiers de campagne, registre d'Olala et tests, sans lancement. Écart à la spec assumé : Bonsai 2 sous l'amont b13097 et non le fork PrismML (tenseurs `q2_0` lus par b13097, essai du 2026-12-10). Critère d'acceptation (‡, `office_use`) : après la génération, hors de ce diff.
- Nit, medium (second avis 1) : Bonsai en think_on au décodage glouton, déconseillé par la fiche. Température 0 = règle du banc (AD), pas un choix de la story. Reporté : commentaire de campagne et entrée de `docs/deferred-work.md` (avec `presence_penalty` et la traduction de `think` en `reasoning_effort`, signalées « remontées » sans trace écrite).
- Nit, low (second avis 2) : commentaire du sha256 du 9B périmé. Corrigé : le hash local du 9B complet est celui publié.
- Nit, low (second avis 3) : gabarit d'Inkling non vérifié sur le fichier local. Reporté au point 2 de « À vérifier » de `docs/LANCER-LLAMACPP.md` ; le préflight refuse `think: null` s'il lit `enable_thinking` : arrêt au precheck, pas silencieux. Gabarits locaux vérifiés en revue : les trois Bonsai lisent `enable_thinking` et pas `reasoning_effort` (l'option commune est sans effet sur eux), Olala lit `reasoning_effort` et pas `enable_thinking`.
- Nit, low (second avis 4) : `_version_from` ne compare que le premier segment. Rejeté : `build_info` du fork = `b10-7c8d1e7d9` (relevé le 2026-12-10), la version attendue `ovh-b10` passe. Fait consigné dans la campagne OVH et le guide.
- Sans défaut (second avis 5 et 6) : `--chat-template-kwargs` hors des options réservées, fusionné par llama-server avec `chat_template_kwargs` de chaque requête ; sha256 d'Olala, du 4B et du 9B conformes.
- Nit, low (second avis 7) : les tests recopient les valeurs du YAML. Rejeté : valeurs écrites en dur, comme le veut `REVIEW.md` § 5 ; ils gardent la campagne contre une modification non voulue.
- Nit, low (second avis 8) : échantillonnage d'Inkling repris des Bonsai. Rejeté : sans effet à la température 0 (choix glouton), dit dans la campagne.
- Nit, low (second avis 9) : cohérence registre et `/props` non testée pour Olala et Inkling. Rejeté : le préflight compare au lancement ; un test ne peut pas lire `/props` sans serveur.
- Nit, low (second avis 10) : chemins absolus `C:\Users\Utilisateur\…` dans un dépôt public. Rejeté : `config.py` exige un chemin absolu, précédent de `calib-llamacpp-20261209`, nom de compte Windows générique.
- Second avis 11 : `.venv` du worktree ignoré par git, rien à commiter.
- Nit, low (revue) : `extra_args` et `ngl` entrent dans `generation_hash` ; ajouter `--n-cpu-moe` pour Inkling après le début des Bonsai bloquerait la reprise (AD-12). Corrigé (commentaire de campagne, point 2 du guide) : trancher Inkling avant le lancement. Décision à Anaël : options d'Inkling dans la même campagne, ou campagne à part.
  Décision de l'orchestrateur (2026-12-10) : Inkling quitte `admission-llamacpp-amont-20261210` (Bonsai 2 seuls) et aura sa campagne après son essai de chargement ; texte d'en-tête déplacé dans `docs/deferred-work.md`.
- Avis, `num_ctx_max` 32 768 pour Olala : gardé. La règle ≥ 1 Gio libre tient (1 040 Mio à 32 768) ; llama.cpp réserve cache KV et tampon de calcul au chargement, donc la mesure au repos est proche de la pointe ; l'avertissement `common_fit_params` est l'estimation de llama.cpp qui renonce à ajuster `-ngl` imposé, pas un débordement (37/37 couches sur le GPU) ; 32 768 est le contexte publié du modèle, et seules les questions longues prennent ce palier. Marge de 16 Mio seulement : VRAM à vide à vérifier au lancement (guide, point 3) ; si un débordement apparaît (préremplissage sous le seuil à la chauffe), passer à 16 384, avec une nouvelle campagne.
- Essais de chargement du 2026-12-10 (Bonsai 4B et 9B, Olala aux trois paliers) ajoutés au guide, points 1 et 3 de « À vérifier » cochés. Une réponse du 4B et du 9B reste à regarder (charabia possible sans erreur, format Q2_0).
- Contrôle `REVIEW.md` : aucun fichier de `data/` ni contenu de réponse dans le diff ; registre et familles alignés ; pas de code modifié.

### 5.4 Olala par niveau de raisonnement (llama.cpp)
Décision d'Anaël du 2026-12-10 : Olala v1.0 mini 7A1B compte comme quatre modèles, un par niveau de raisonnement. « Sans » est `llamacpp/olala-v1.0-mini-7a1b:q5_k_m` (campagne `admission-llamacpp-ovh-20261210`, `--chat-template-kwargs {"reasoning_effort":"disabled"}` côté serveur, piste think_off), inchangé. Les trois autres sont des entrées distinctes du registre, mêmes poids : `llamacpp/olala-v1.0-mini-7a1b-low:q5_k_m`, `-medium`, `-high`.

Constat (revue 5.3) : le gabarit d'Olala lit `reasoning_effort` (disabled, low, medium, high ; medium par défaut) et non `enable_thinking`. `llamacpp/client.py` ne déclare la capacité `thinking` que si le gabarit lit `enable_thinking` et n'envoie que `chat_template_kwargs {"enable_thinking": think}` ; le préflight refuse donc une piste think_on pour Olala.

Ce qu'il faut faire :
- `common/config.py` : clé de modèle facultative `reasoning_effort` (chaîne non vide), permise seulement sous `backend: llamacpp`, et seulement avec `tracks: [think_on]` et `think_on: true` (sinon `ConfigError` qui nomme le modèle). Absente, rien ne change : la configuration résolue et `generation_hash` des campagnes existantes restent identiques octet pour octet (test sur `calib-llamacpp-20261209`, `admission-llamacpp-ovh-20261210` et `admission-llamacpp-amont-20261210`).
- `llamacpp/client.py` : pour un modèle qui porte `reasoning_effort`, une requête `think: true` envoie `chat_template_kwargs {"reasoning_effort": <valeur>}` (pas `enable_thinking`) ; la capacité `thinking` est ajoutée si le gabarit lit `reasoning_effort` ET que le modèle porte la clé. Les autres modèles gardent exactement le comportement actuel.
- Le préflight (`common/preflight.py`) n'a pas à changer s'il lit les capacités du client ; sinon, adaptation minimale.
- Registre (`models.yaml`) : trois entrées `-low`, `-medium`, `-high`, champs de l'entrée Olala (capacités `[chat, tools, thinking]`), source datée qui cite la décision et le gabarit. Vérifier que rien (rapport, export, Pareto, `office_use`) ne dédoublonne ou ne refuse deux tags de même `digest` ; s'il le fait, le signaler sans corriger.
- Campagne `slm_quality_bench/campaigns/admission-llamacpp-ovh-raisonnement-20261210.yaml` : copie des réglages de `admission-llamacpp-ovh-20261210` (binaire, build, `sampling`, plafonds, paliers, juge, `gpu_check`), `extra_args` `["-lv", "4"]` seulement (sans le `reasoning_effort` serveur), modèles dans l'ordre low, medium, high, piste think_on seule. En-tête : durée à surveiller (28,6 tok/s au precheck ; au plafond de 4 096 jetons, ~30 h par modèle) : `STOP` au-delà de 20 h projetées au vu de `status`.
- Tests : faux serveur (`tests/llamacpp_fake.py`) ; aucun Ollama, GPU ni modèle.
- AD-19 (`docs/architecture/ARCHITECTURE-SPINE.md`) amendé en une ou deux phrases ; `docs/LANCER-LLAMACPP.md` si utile.

Contraintes : sens des imports et règles de `REVIEW.md` ; seul `llamacpp/client.py` construit les requêtes ; `generation_hash` des campagnes existantes inchangé ; pas de modification de `admission-llamacpp-ovh-20261210.yaml` ni de `admission-llamacpp-amont-20261210.yaml` (en génération).

- Given un modèle llama.cpp avec `reasoning_effort: low`, `tracks: [think_on]`, `think_on: true`, When `chat` est appelé avec `think=True`, Then le corps porte `chat_template_kwargs == {"reasoning_effort": "low"}` et pas `enable_thinking`.
- Given un gabarit qui lit `reasoning_effort` et un modèle qui porte la clé, When les capacités sont lues, Then `thinking` y figure ; Given le même gabarit sans la clé au modèle, Then `thinking` n'y figure pas (comportement actuel).
- Given `reasoning_effort` avec une piste think_off, ou sous Ollama, ou vide, When la campagne est chargée, Then `ConfigError`.
- Given les trois campagnes llama.cpp existantes, When elles sont chargées, Then `generation_hash` est égal à la valeur écrite en dur avant le changement.
- Given la nouvelle campagne, When elle est chargée, Then trois modèles low, medium, high, think_on seule, tags présents au registre, même `gguf_sha256` que la campagne Olala.

#### Revue (story 5.4)

##### Passe 1 (2026-12-10, SHA revu 3e40acc, CI absente : la CI ne tourne que sur PR vers `main`, PR non ouverte ; contrôles et tests ciblés en local)
- Base à jour (origin/main = 7abe0cc), pas de rebase. Critères d'acceptation couverts par des tests à valeurs écrites en dur ; les trois `generation_hash` figés recalculés sur 7abe0cc (worktree détaché) : identiques. `reasoning_effort` entre dans `generation_hash` de la nouvelle campagne (section `generation` entière). Rapport, export, Pareto et `office_use` indexent par tag : deux tags de même `digest` ne sont ni dédoublonnés ni refusés.
- Nit, medium (second avis 1) : `client.py` est sous `harness_hash`, une reprise d'une génération lancée avant la fusion serait bloquée. Rejeté pour le code (blocage voulu, AD-12) ; exploitation : checkout principal mis à jour entre deux campagnes seulement (journal du run).
- Nit, medium (second avis 2) : ~30 h projetées par modèle, au-delà de la règle des 20 h. Rejeté : décision d'Anaël (ordre low, medium, high, `STOP` au-delà de 20 h au vu de `status`), dite dans l'en-tête de la campagne.
- Nit, low (second avis 3) : `reasoning_effort` sans liste fermée. Gabarit d'Olala relu dans le GGUF local : la valeur est recopiée telle quelle dans le prompt système, une faute de frappe partirait donc sans erreur. Liste fermée rejetée (valeurs propres à chaque gabarit, Inkling en accepte d'autres) ; les valeurs de la campagne sont figées par test. Corrigé en partie : `none` et `disabled` (qui coupent le raisonnement, contraires à think_on) refusés par `config.py`, test ajouté.
- Nit, low (second avis 4) : ETA de `status`, les niveaux jumeaux (même famille, MoE, paramètres) se servent de référence alors que leurs durées diffèrent. Rejeté : seulement avant les 10 premières lignes d'un modèle (`OWN_USAGE_LINES`), ensuite sa propre moyenne ; la décision `STOP` se prend sur le modèle en cours. medium et high restent sous-estimés tant qu'ils n'ont pas commencé.
- Nit, low (second avis 5) : tests manquants. `recover`, relance et paliers de `num_ctx` relisent `_effort` par tag, sans état de lancement : rien de plus à tester. Refus préflight d'un modèle à niveau sur un gabarit qui ne lit pas `reasoning_effort` : constat de revue ci-dessous, test ajouté. `resolve_models` : couvert (`test_capacite_thinking_du_gabarit_reasoning_effort`).
- Nit, low (second avis 6) : plafond 4 096 en think_on peut couper medium et high. Rejeté : règle du banc (comparabilité entre modèles) ; une coupure se lit en `done_reason = "length"`.
- Sans défaut (second avis 7 à 12) : empreintes figées sur la base réelle, `digest` partagé sans consommateur fautif, préflight, tag passé au corps.
- Nit, low (revue) : un modèle à niveau sur un gabarit qui lit `enable_thinking` mais pas `reasoning_effort` recevait `thinking`, et le client envoyait un `reasoning_effort` que le gabarit ignore : piste think_on sans effet, sans erreur. Corrigé : pour un modèle à niveau, `thinking` seulement si le gabarit lit `reasoning_effort` (refus au préflight sinon) ; AD-19 complété, test ajouté.
- Complexité : aucun constat (dictionnaire par tag, construit une fois).
- Contrôle `REVIEW.md` : aucun fichier de `data/` ni extrait de réponse ; seul `llamacpp/client.py` construit la requête ; imports inchangés ; registre aligné (trois tags, famille `olala`) ; campagnes en génération non modifiées.
- Reste à Anaël : lancement après `admission-llamacpp-ovh-20261210` (`precheck` puis `generate` détaché), `STOP` au-delà de 20 h projetées.

### 5.5 Cache de prompts en RAM coupé
Constat (2026-12-10, `admission-llamacpp-ovh-20261210`) : `llama-server` (amont b13097 et fork OVH b10) active par défaut un cache de prompts en RAM de 8 192 Mio et y sauve les slots inactifs. Le banc envoie `cache_prompt: false`, donc il ne sert à rien, mais le working set monte à 12 Gio pour un GGUF de 6 Go entièrement sur GPU (RAM libre 3,6 Gio) : la mesure de RAM (usage bureautique, 2.1) est faussée et diffère d'Ollama. Correctif : `--cache-ram 0` dans les arguments fixes d'AD-19, `--cache-ram` et `-cram` réservés.

- Given un lancement de `llama-server` par le client, When la ligne de commande est construite, Then elle contient `--cache-ram 0` avant `extra_args`.
- Given `extra_args` contenant `--cache-ram` ou `-cram`, When la configuration est résolue, Then `ConfigError`.
- Given les campagnes llama.cpp existantes, When elles sont chargées, Then `generation_hash` est inchangé.

#### Revue (story 5.5)

Passe 1 (2026-12-10, SHA revu 58ccfbd, CI absente : relecture locale, 149 tests ciblés verts).
- Nit, low, second avis : ligne de 140 caractères dans `tests/test_backend_contract.py` ; corrigé (`black`).
- Nit, low, second avis : `docs/LANCER-LLAMACPP.md` décrivait une commande non lancée pour les essais du 2026-12-10 ; corrigé (commande réellement lancée, argument signalé pour la suite).
- Medium, second avis : `harness_hash` change, reprise d'une génération en cours bloquée ; rejeté, connu et accepté (journal du run, campagne Olala démarrée sur 7abe0cc).
- Low, second avis : aucun test n'épingle le `generation_hash` ; rejeté, `test_existing_llamacpp_campaigns_keep_their_generation_hash` existe et passe sans changement de constantes.
- Aucun constat Important.

## Epic 6 — Publication v0.6.0 (chantier E)

### 6.1 Release v0.6.0 et page publique (mixte)
Lancer `export-release` sur les campagnes de 4.1, 5.2 et 5.3, plus les précédentes. Mettre à jour `CHANGELOG.md`, la version dans `pyproject.toml`, puis créer le tag annoté et la release GitHub avec `slm-quality-results.json`. Rapport des collègues selon la recette de `data/quality_bench/rapport-collegues/LISEZMOI.txt`. Anaël valide avant que la page publique soit republiée.
- Given la release, When elle est publiée, Then `releases/latest/download/slm-quality-results.json` sert v0.6.0, valide le schéma et ne contient rien de privé (AD-6).
