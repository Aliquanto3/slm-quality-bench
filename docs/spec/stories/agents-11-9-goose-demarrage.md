---
title: 'Banc harnais × SLM, correctif de 11.9 : hôte de démarrage connu de Goose'
type: 'fix'
created: '2026-12-21'
status: 'review'
route: 'dispatch'
---

# Correctif 11.9 — Hôte de démarrage connu (Goose)

## Objectif

Goose 1.64.0 contacte toujours `models.dev:443` au démarrage (catalogue de modèles, fonctionnalité de compilation `online-model-meta`, non coupable par configuration ; contrat [§ 6](../contrat-agents.md)). Le proxy piège le bloque et le relevé le voit : sans correctif, tous les passages de Goose finissent `invalide/egress`.

## Décision

Décision d'Anaël du 2026-12-21, option A : un « hôte de démarrage connu » d'un harnais est bloqué et relevé, mais n'invalide pas le passage. Seul cas : Goose, `models.dev:443`. Pour Copilot et Claude Code (trousseau non vérifié) : gardés dans les campagnes, la sortie réseau étant bloquée ; vérification par compte Windows de test en report.

## Livré

- Adaptateur : attribut facultatif `startup_hosts` (`hôte:port`), déclaré par `goose.py`.
- Runner : cibles connues séparées des autres après `guard.stop()` ; `egress` ne garde que les autres ; champ de ligne facultatif `egress_startup` ; une sonde en échec reste une erreur du banc seulement si aucune cible n'a été relevée.
- Manifeste : `blocking.startup_hosts` facultatif, bloquant à la reprise.
- Lecteurs aval inchangés (ils lisent `invalid_reason`). `agents/schema.py` inchangé (lignes ouvertes, choix 11).

## Critères

- Seule cible `models.dev:443` pour Goose : verdict du vérificateur, `egress_startup: ["models.dev:443"]`, `egress: []`.
- Avec `pypi.org:443` en plus : `invalide/egress`, `egress: ["pypi.org:443"]`.
- Manifeste avec `blocking.startup_hosts` ; reprise refusée si la liste change.

## Revue
