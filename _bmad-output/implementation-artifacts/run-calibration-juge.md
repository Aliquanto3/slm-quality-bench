# Run — calibration du juge renforcée (epic 11)

Fichier compagnon de `run-autonome.md`, qui reste à la piste décision (epics 7 à 10) : les deux runs avancent en parallèle sans toucher les mêmes fichiers. Cadrage : [`docs/spec/fiche-calibration-renforcee.md`](../../docs/spec/fiche-calibration-renforcee.md), validé par Anaël le 2026-12-20.

## Périmètre

| Périmètre | Epics | Note |
|---|---|---|
| Dans le run | Epics 11 à 11 | calibration du juge : tirage stratifié, plusieurs annotateurs, rejeux, rapport enrichi |
| Hors run | Epics 7 à 10 | piste décision, dans `run-autonome.md` |

Au plus 2 stories en développement à la fois.

## Sprint 1 — Calibration renforcée

| Vague | Stories en parallèle | Après |
|---|---|---|
| V0 | 11.1 · 11.3 | — |
| V1 | 11.2 ★ | 11.2 ← 11.1 |
| V2 | 11.4 | 11.4 ← 11.2 |

## Règles du run

- Seuils inchangés (`--min-agreement 0.95`, `--max-qwen-bias 0.05`) ; aucun nouveau seuil proposé.
- Aucune étiquette posée par un agent ; fichiers d'étiquetage sous `data/`, jamais commités.
- Rejeux autorisés par Anaël le 2026-12-20 : `opus-replay` (`--max-cost-usd 4`) et `gemini-decision-replay` (`--max-cost-usd 0.10`) sur `pilot-20261017`, en processus détaché.
- Annotateurs pseudonymes `A1` (Anaël), `A2`, `A3` ; correspondance tenue par Anaël hors des fichiers.

## Journal

- 2026-12-20 10:41 · — · décision · Anaël valide la fiche et les six recommandations (tirage unique de 60, majorité humaine, mesures pondérées par strate, pseudonymes, page HTML, rejeux plafonnés) · —
