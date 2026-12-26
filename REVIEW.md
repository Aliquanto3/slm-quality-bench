# REVIEW.md

Points vérifiés par le relecteur, humain ou agent, sur chaque diff. Un écart à la section 1 est toujours un constat Important. Architecture : `docs/architecture/ARCHITECTURE-SPINE.md` (AD-1 à AD-19).

## 1. Invariants non négociables

- Dépôt public : aucun fichier de `data/`, aucune question privée, aucun extrait de réponse de modèle, ni dans le code, les tests, les docs, les journaux ou les messages de commit.
- `benchmarks/quality/` n'est écrit que par `build-set`, `report` et `export-release`, et par `build-decision-set` pour `decision-sets/<set>/index.jsonl` et `manifest.json` seulement ; seules `references/aa-<date>.json` s'éditent à la main.
- Sens des imports (spine, « Sens des dépendances ») : `generation/` n'importe ni `grading/`, ni `judge/`, ni `stats/`, ni `report/` ; `stats/` n'importe rien du paquet ; `llamacpp/` et `ollama/` n'importent que `common/`.
- Seuls `ollama/client.py` et `llamacpp/client.py` construisent des requêtes de modèle (AD-9, AD-19) ; hôte `localhost` ou `127.0.0.1` seulement. Exception d'AD-20 : une requête hébergée de décision (Gemini) ne part que de `decision/hosted.py`, pour les seuls items `cloud_ok`, filtrés par le code (`decision/campaign.py`), comme `judge/` pour les juges en ligne.
- Banc harnais (AD-21) : les schémas `qb.agent_*` vivent dans `agents/schema.py` et non dans `common/schemas.py` (exception à §2, comme AD-20) ; le relais `agents/relay.py` ne fait que transmettre à `localhost` les requêtes construites par les harnais ; le harnais témoin `agents/temoin_harness.py` construit les siennes et ne parle qu'au relais (exception à AD-9, comme le relais) ; un harnais ne reçoit du parent que la liste blanche de `agents/adapters/_common.py`, profil redirigé sous `config_dir` (contrat § 6) ; une tâche à `source.private: true` ne vit que sous `$QUALITY_BENCH_DATA/agent-tasks/`.
- Un seul écrivain par fichier (AD-2) ; JSON canonique et empreintes (AD-4) ; un champ requis ajouté, ou un champ dont le sens ou le type change, incrémente `qb.<type>/<n>` ; un champ facultatif ajouté ne l'incrémente pas (les anciens lecteurs l'ignorent).
- Erreur du banc ≠ échec du modèle : aucun `except` ne convertit l'un en l'autre.
- `disable_telemetry()` en tête de la CLI et avant tout import de `huggingface_hub`.
- Tests sans Ollama, sans `llama-server`, sans GPU ni réseau : `tests/ollama_fake.py`, `tests/llamacpp_fake.py`, processus injectés.
- Code sous `grading/vendored/` et `envs/vendored/` : inchangé, sauf modification listée dans `PROVENANCE.md`.
- Textes, journaux et messages en français ; identifiants en anglais.

## 2. Points d'accroche partagés

| Quand on ajoute… | Penser aussi à… |
|---|---|
| un champ de campagne (`generation.*`) | `common/config.py` : clé émise seulement hors du cas par défaut (AD-19), sinon `generation.hash` des campagnes existantes change ; test d'égalité sur une empreinte écrite en dur ; manifeste (AD-8) |
| un champ de ligne ou de manifeste | `common/schemas.py` (champ de `blocking` facultatif et omis pour Ollama), manifeste de jugement (`judge/commands.py`), tous les lecteurs (`grading/`, `judge/`, `report/`, `monitor/`), `docs/schemas/` si publié |
| un moteur ou un appel au moteur | `common/backend.py` (protocole, `ChatResult`, erreurs `Backend*`), `generation/backend.py` (fabrique), `precheck.py`, `monitor/` (`status`), `common/memory.py`, `warmups.jsonl`, panne et arrêt (AD-13) |
| un modèle | `slm_quality_bench/models.yaml` (registre AD-18), famille, `office_use` |
| un champ publié | `docs/schemas/qb.results-1.schema.json`, `report/release.py`, note de version |
| une marque de moteur (‡) | `report/markdown.py` (`engine_mark`, `engine_note`), `report/charts.py`, `summary.json` (`engine`, llama.cpp seulement), `slm_quality_bench/calibration_gap.yaml` (écart relevé à la main, jamais deviné) |
| une commande | `__main__`, aide, `AGENTS.md` ou guide `docs/LANCER-*.md` |

## 3. Tests exclus de la boucle rapide

- Marqueur `integration` (inactif sauf `QUALITY_BENCH_INTEGRATION=1`) et tests qui sautent sans `QUALITY_BENCH_OLD_BENCH` / `QUALITY_BENCH_CATALOG`.
- Quand un schéma, `config.py`, `runner.py` ou un client change : `git grep` des fonctions touchées dans `tests/`, puis `python -m pytest -q <fichiers>` ciblés, et réalignement dans le même commit.

## 4. Concurrence, processus et état partagé

- `machine.lock` : une seule génération à la fois ; jamais contourné, jamais supprimé par le code hors de son propriétaire.
- Reprise (AD-12) : écriture atomique, pas de doublon de clé, manifeste comparé avant toute ligne.
- Tout processus lancé (`llama-server`) est arrêté dans un `finally` et à l'arrêt propre ; aucun orphelin qui garde la VRAM.
- `STOP` et SIGINT ne lèvent qu'un drapeau lu entre deux questions.
- Un appel fait dans un `finally` qui peut lever (écriture de manifeste, compteur) ne masque jamais l'exception en cours : il la journalise si une exception est déjà en cours.

## 5. Hygiène des tests

- On n'imite que les frontières externes (HTTP des moteurs, processus, `nvidia-smi`, horloge, système hors `tmp_path`) ; les modules du paquet s'exécutent.
- `QUALITY_BENCH_DATA` sur `tmp_path` (fixture `autouse`).
- Valeurs attendues écrites en dur, bornes et messages d'erreur vérifiés ; pas d'oracle qui recalcule la formule du code.
