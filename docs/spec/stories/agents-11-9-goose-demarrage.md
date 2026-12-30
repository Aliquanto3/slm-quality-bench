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
- Runner : cibles connues séparées des autres après `guard.stop()` ; `egress` ne garde que les autres ; champ de ligne facultatif `egress_startup` ; une sonde en échec reste une erreur du banc tant qu'aucune cible hors liste n'a été relevée (`egress` vide après séparation, revue passe 1).
- Manifeste : `blocking.startup_hosts` facultatif, bloquant à la reprise.
- Lecteurs aval inchangés (ils lisent `invalid_reason`). `egress_startup` typé et borné dans `RUN_V1` (champ facultatif, sans changement de version, revue passe 1).

## Critères

- Seule cible `models.dev:443` pour Goose : verdict du vérificateur, `egress_startup: ["models.dev:443"]`, `egress: []`.
- Avec `pypi.org:443` en plus : `invalide/egress`, `egress: ["pypi.org:443"]`.
- Manifeste avec `blocking.startup_hosts` ; reprise refusée si la liste change.

## Revue

### Passe 1 (2026-12-22, SHA revu b51a9e4, CI verte)

Branche à jour de `origin/main` (aucun rebase nécessaire).

- Important, medium, second avis 1 — `if guard.probe_failures and not targets` masquait un relevé raté dès qu'un hôte de démarrage était vu (quasi systématique pour Goose) : corrigé, la sonde en échec est une erreur du banc tant que `egress` (cibles hors liste) est vide ; test renommé `test_failed_probe_with_only_a_known_host_stays_a_bench_error`, ajout de `test_failed_probe_with_an_unknown_host_is_egress_not_bench_error` ; fiche et contrat § 8 alignés.
- Nit, low, second avis 2 — tests manquants : corrigé. Chemin réel du proxy piège (`FAKE_PROXY_URLS` du faux harnais) : `models.dev:443` et `MODELS.DEV` (casse ramenée par `parse_target`) relevés sans invalider ; `models.dev:80` et `models.dev.:443` restent `invalide/egress` (comparaison exacte) ; campagne mixte : la cible connue de Goose invalide `pi`.
- Nit, low, second avis 3 — `egress_startup` non typé dans `RUN_V1` : corrigé, ajouté aux `properties` (liste de textes, 50 au plus). Permis : champ facultatif, `required` inchangé, pas de changement de version (REVIEW § 1, choix 11) ; test `test_run_egress_startup_is_optional_typed_and_bounded`.
- Nit, low, second avis 4 — « comparé avant chaque modèle » : la phrase visait `tools`, pas `startup_hosts` ; doc précisée (§ 5) : `startup_hosts` est une constante du code, comparée au lancement et à la reprise par `ensure_manifest`, suffisant.
- Nit, low, second avis 5 — reprise d'une campagne Goose antérieure refusée : documenté dans `LANCER-AGENTS.md` (relancer sous un nouveau nom ; le pilote `agents-pilote-20261221` n'est pas repris).
- Nit, low, second avis 6 — `.venv/` éphémère à la racine du worktree : supprimé (non suivi, rien au commit).
- Vérifié sans constat : `startup_hosts` lu par harnais (`getattr(adapter, …)`), donc sans effet sur les autres adaptateurs ; relevé direct en IP, jamais égal à `models.dev:443` (seul le chemin proxy, celui de Goose, est exempté) ; `blocking.startup_hosts` absent sans harnais déclarant (empreinte des campagnes sans Goose inchangée hors `code_hash`). Complexité : 0 constat (séparation en O(n), n ≤ 50).
