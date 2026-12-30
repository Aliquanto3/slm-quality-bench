# Questions privées `decision-fr` : agrégats de rédaction et de vérification

Story 4c (`docs/spec/stories/decision-4c-questions-privees.md`). Ce dossier ne contient que des **comptes agrégés** : aucune question, aucun état, aucune réponse, aucun extrait, et aucun sha256 du fichier privé (il ne va que dans `build.log`, hors dépôt, voir `slm_quality_bench/questions/SOURCES.md`). Les questions vivent dans `$QUALITY_BENCH_DATA/private/decision-fr.yaml`, hors dépôt.

## Méthode

1. **Rédaction** par Opus selon `docs/spec/guide-decision-fr.md`, par lots de 25, `generated: true` ; chaque lot passe `validate_item` et le contrôle d'équilibre.
2. **Vérification par `mimo`** : `verifier_mimo.py` envoie à `mimo` chaque état et chaque question sans la réponse, puis compare à celle de l'auteur. Sorties privées sous `review/decision-fr/` : `desaccords.md`, `echantillon.md`, `stats.json` (comptes seuls, source de ce README).
3. **Arbitrage** des désaccords : Opus propose (correction ou retrait, avec un motif), Anaël décide.
4. **Relecture d'un échantillon de 80 items** (20 par type, tirage à graine fixe, désaccords exclus) par Anaël. Au-delà de 10 % de rejets, arrêt et révision du guide.

Commandes (depuis la racine du dépôt, `MIMO_API_KEY` dans l'environnement) :

```
python docs/mesures/decision-fr-redaction/verifier_mimo.py --dry-run
python docs/mesures/decision-fr-redaction/verifier_mimo.py --max-cost-usd 2
```

Une relance reprend là où la précédente s'est arrêtée (`mimo_answers.jsonl`).

Autre vérificateur (story 4e) : `--judge <id>` (entrée `openai_chat` de `judges.yaml`), sorties sous `review/decision-fr/<id>/`, celles de `mimo` restent intactes. Comparaison : `comparer_verificateurs.py --reference <jeu> --answers mimo=<chemin> --answers <id>=<chemin>`.

## Comptes par type

| Type | Items rédigés | Réserve | Retirés | Items finaux |
|---|---|---|---|---|
| `email_triage` | … | … | … | … |
| `routing` | … | … | … | … |
| `urgency` | … | … | … | … |
| `phishing` | … | … | … | … |

## Équilibre des réponses

| Question | Répartition observée | Borne du guide (§ 5) |
|---|---|---|
| `q1` `email_triage` (A à E) | … | 30 à 50 par clé |
| `q1` `routing` (A à H) | … | 15 à 35 par clé |
| `q1` `urgency` (1 à 4) | … | 40 à 60 par niveau |
| `q1` `phishing` (vrai) | … | 90 à 110 |
| `q2`, par type (vrai) | … | 90 à 110 |

## Désaccords avec `mimo`

| Type | Items vérifiés | Items en désaccord | Taux | Illisibles | Corrigés | Retirés | Gardés |
|---|---|---|---|---|---|---|---|
| `email_triage` | … | … | … | … | … | … | … |
| `routing` | … | … | … | … | … | … | … |
| `urgency` | … | … | … | … | … | … | … |
| `phishing` | … | … | … | … | … | … | … |

Désaccords par question : `q1` …, `q2` ….

## Relecture de l'échantillon

| Type | Relus | Justes | Réponse fausse | Ambigus | Taux de rejet |
|---|---|---|---|---|---|
| `email_triage` | … | … | … | … | … |
| `routing` | … | … | … | … | … |
| `urgency` | … | … | … | … | … |
| `phishing` | … | … | … | … | … |
| Total | … | … | … | … | … (au plus 10 %) |

## Coût et date

| Poste | Valeur |
|---|---|
| Requêtes envoyées à `mimo` | … |
| Coût de la vérification (plafond 2 $) | … $ |
| Version du prompt (`PROMPT_VERSION`) | … |
| Date de la vérification | … |
| Date de la relecture | … |

## Rappel

Le fichier privé n'existe qu'à un endroit : le sauvegarder hors machine (voir `SOURCES.md`). Avant le premier envoi à `mimo`, relire les conditions d'usage de son API (entraînement sur les entrées) ; en cas de doute, arrêt et question à Anaël.
