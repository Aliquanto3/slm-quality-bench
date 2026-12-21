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
3. **Palier 8 192** : `max_request_tokens` < 8 192 (fiche : « reste sous 8 192 ») : verdict tel quel ; 8 192 ou plus : échec (`too_long`, quel que soit le verdict ; à 8 192 tokens d'entrée, plus de place pour la réponse) ; `null` ou 0 (un `prompt_eval_count` nul vient du cache de préfixe ou d'un compte manquant) : exclu du palier (`excluded_unmeasured`), y compris pour un passage déjà en échec, et absent de « Plus longue requête ». Les `bench_error` en sont exclus comme du reste. Limite : les tokens de sortie de la plus longue requête ne sont pas relevés (contrat § 4), une requête juste sous 8 192 dont la réponse aurait débordé compte comme tenue ; le palier déduit reste une borne optimiste.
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

## Revue

### Passe 1 (2026-12-21, SHA revu 8537bb2, CI verte)

Branche à jour sur `origin/main` (pas de rebase). Second avis (Haiku) repris point par point. CI de 8537bb2 rouge (un test, ci-dessous) : corrigée dans cette passe, la passe est jugée sur la CI verte du commit de correctif.

- **Important**, high, relecteur (suite complète, CI rouge de 8537bb2) : `__main__` importe `agents/scoring.py`, qui importait `stats/multiple.py` (statsmodels, donc pandas et pyarrow) au chargement : `tests/test_downloads.py::test_cli_loads_without_network_libraries` échoue (la CLI ne doit charger ni pyarrow ni huggingface_hub). Corrigé : `holm` importé localement dans `paired_comparisons`, comme `decision/scoring.py`.

- **Important**, medium, second avis : `max_request_tokens == 0` (relais et schéma l'acceptent ; `prompt_eval_count` nul possible avec le cache de préfixe) comptait le passage « tenu » au palier 8 192. Corrigé : 0 vaut mesure absente (`excluded_unmeasured`), aussi exclu de « Plus longue requête » ; tests `test_small_tier_is_deduced_from_the_longest_request`, `test_zero_tokens_is_excluded_even_when_failing`.
- **Nit**, low, second avis : seuil `> 8 192` (8 192 exactement tenu) contre la fiche « reste sous 8 192 ». Corrigé : tenu si `< 8 192` (à 8 192 tokens d'entrée, plus de place pour la réponse), choix 3, docstring, rapport et test (8 191 tenu, 8 192 trop long) alignés ; fiche inchangée (déjà « sous »). Tokens de sortie de la plus longue requête non relevés : consigné comme limite (borne optimiste), pas inventé.
- **Nit**, low, second avis : « Trop longs » compte tout passage à 8 192 ou plus, quel que soit son verdict (egress, hors délai compris). Compte gardé (c'est la règle : il n'aurait pas tenu), texte du rapport précisé.
- **Nit**, low, second avis : oracle partagé (`wilson_interval` de production dans deux tests, REVIEW § 5). Corrigé : bornes écrites en dur, recalculées à la main (2 sur 5, 2 sur 4).
- **Nit**, low, second avis : lecture de `runs.jsonl` sans le verrou de la campagne. Rejeté avec motif, documenté dans `scoring.py` : le verrou est exclusif et non bloquant (le prendre refuserait les scores pendant un `agents-run`) ; le manifeste ne change plus après le premier lancement (`os.replace`, `blocking` comparé, `informative` gardé) et `iter_jsonl` ignore le fragment final d'une ligne en cours d'écriture.
- Complexité : 0 constat (parcours par couple et par périmètre, quelques milliers de passages au plus, commande lancée à la main).
