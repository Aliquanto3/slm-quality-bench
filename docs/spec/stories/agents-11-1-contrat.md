---
title: 'Banc harnais × SLM, story 11.1 ★ : contrat (AD-21, tâche, lignes, manifeste)'
type: 'feature'
created: '2026-12-21'
status: 'review'
route: 'dispatch'
---

# Story 11.1 ★ — Contrat du banc harnais × SLM

Story 7.1 de [`fiche-banc-harnais.md`](../fiche-banc-harnais.md) (epic 11 du run autonome). Elle pose le contrat partagé pour que 11.2 à 11.10 avancent en parallèle.

## Livré

- AD-21 dans `docs/architecture/ARCHITECTURE-SPINE.md` (CAP-12, sens des imports) et détail dans [`contrat-agents.md`](../contrat-agents.md), avec sa section « Choix ».
- `slm_quality_bench/agents/` : `schema.py` (schémas `qb.agent_task/1`, `qb.agent_run/1`, `qb.agent_request/1`, `qb.agent_manifest/1`, `VerifierResult`, constantes, chemins, manifeste bloquant), `checks.py` (`compare_text`), `tasks/__init__.py` (découverte, chargement, empreintes), `adapters/__init__.py` (protocole `HarnessAdapter`, `RunContext`, registre par découverte).
- Tâche d'exemple `tests/samples/agent_tasks/bureau/fichiers/fichiers-01/` ; aucune tâche réelle ni aucun adaptateur réel.
- `REVIEW.md` §1 (exception des schémas, relais, tâches privées), `tests/test_package.py` (`agents/schema.py` propriétaire de `jsonschema`), `.gitattributes` (fixtures `-text`), `pyproject.toml` (fixtures dans les données du paquet).
- Aucune commande (`agents-run`, `agents-score` : 11.7, 11.8).

## Critères d'acceptation

- Given un `task.yaml` valide sous `tests/samples/`, when on le charge, then on obtient la tâche, son empreinte (figée dans un test) et son vérificateur appelable.
- Given une ligne `qb.agent_run/2` ou un verdict `ok`, when on la lit, then le lecteur la refuse avec un message français.
- Given un manifeste de campagne existant, when on reprend avec une autre version de harnais ou un autre digest, then la reprise est refusée (champ nommé).
- Given un module `adapters/faux.py` exposant `ADAPTER`, when on liste le registre, then il apparaît sans modification de `adapters/__init__.py`.

## Reports

- Seuil d'arrêt d'un modèle sur les erreurs du banc (`bench_error`) : 11.7.
- `tests/test_package.py` : 11.2 ajoute `agents/relay.py` aux propriétaires de `httpx2` (exception à AD-9 écrite dans AD-21).
