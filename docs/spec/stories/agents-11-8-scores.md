---
title: 'Banc harnais × SLM, story 11.8 : scores, palier 8 192 déduit, rapport, agents-score'
type: 'feature'
created: '2026-12-21'
status: 'review'
route: 'dispatch'
---

# Story 11.8 — Scores, palier 8 192 déduit, rapport

Story de [`fiche-banc-harnais.md`](../fiche-banc-harnais.md) (7.8), sur le contrat de [`contrat-agents.md`](../contrat-agents.md) § 3 et 4. Guide : [`docs/LANCER-AGENTS.md`](../../LANCER-AGENTS.md).

## Livré

- `agents/scoring.py` : `agents-score --campaign <c> [--prefix-cache-validated]`, lecture seule du manifeste et de `runs.jsonl`, écrit dans `agent-campaigns/<c>/` `agent_scores.jsonl` (`qb.agent_scores/1`), `agent_summary.json` (`qb.agent_summary/1`) et `agent_report.md` : fichiers de premier niveau en `.json`, `.jsonl`, `.md`, donc déjà copiés par `agents-sync` sans changement.
- `agents/scoring_report.py` : rendu Markdown (comptes et motifs fermés ; ni `output_tail`, ni `detail`, ni message `bench_error`, ni hôte ou chemin relevé).
- `common/keepawake.py` : `keep_awake(display=True)` ; `agents/runner.py` appelle `keep_awake(display=False)` (le système reste éveillé, l'écran peut s'éteindre). Autres usages inchangés.
- Tests : `tests/test_agents_scoring.py` (lignes synthétiques, valeurs calculées à la main), `tests/test_keepawake.py`, `tests/test_agents_runner.py` (appel du runner).

## Choix

1. **Dénominateur** = passages hors `bench_error` ; `presque`, `hors_delai`, `egress`, `outside_write` y restent comme échecs. Taux « réussi + presque » en indicateur secondaire avec son propre Wilson.
2. **Périmètres** : `all`, `family`, `level` (niveaux de bureau 1 et 2 compris, clé texte) ; le type de campagne est le `kind` du manifeste, porté par chaque ligne.
3. **Palier 8 192** : `max_request_tokens` ≤ 8 192 : verdict tel quel ; au-delà : échec (`too_long`) ; nul : exclu du palier (`excluded_unmeasured`), y compris pour un passage déjà en échec. Les `bench_error` en sont exclus comme du reste.
4. **Drapeau de validation** : `--prefix-cache-validated` pose `max_request_tokens_validated: true` dans le résumé ; sans lui, le rapport affiche la mise en garde sur le cache de préfixe. Aucune écriture de ce drapeau ailleurs : il se repasse à chaque lancement.
5. **Comparaisons appariées** : par modèle et par paire de harnais, sur les (tâche, passage) où les deux ont un passage hors `bench_error` ; McNemar exact sur `reussi` ; Holm sur toutes les paires d'un même modèle (pas sur toute la campagne : les tests d'un modèle à l'autre répondent à des questions distinctes). Nombre de paires et de passages non appariés publiés.
6. **« Ollama en erreur »** : message `bench_error` du runner commençant par « Ollama » (en erreur ou injoignable), publié en compte et en part des passages du modèle ; le message lui-même n'est jamais écrit.
7. **Campagne partielle** : `informative.runs_expected` du manifeste ; absent, « nombre prévu inconnu », sans bloquer les scores. Un doublon de clé dans `runs.jsonl` compte une fois (le premier).
8. **Rapport en Markdown seulement** (pas de HTML) : `agents/` n'importe pas `report/` (contrat § 1), les mises en forme françaises sont redites localement.
9. **`status`** inchangé.

## Écarts au contrat

Aucun. `agents/schema.py` n'est pas touché.

## Reports

- Rapport HTML à la charte (primaire `#1D5BC2`) et graphiques : non fait, le Markdown suffit pour `agents-sync` et la page publique.
- Valider le cache de préfixe (`tokens_in`, `max_request_tokens`) sur un vrai Ollama au pilote, puis relancer `agents-score --prefix-cache-validated`.
- Aucune puissance statistique calculée dans le rapport (fiche : ~20 points bureau, ~30 points code) ; les intervalles et le nombre de paires la rendent lisible.
- Vérification WSL non faite (aucun chemin, mmap ni flottant de plateforme ajouté).
