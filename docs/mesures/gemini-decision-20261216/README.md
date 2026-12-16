# Gemini Decision 2 comme juge (2026-12-16)

Story G de la piste décision ([`fiche-piste-decision.md`](../../spec/fiche-piste-decision.md), décision 7) : Gemini Decision 2 (`gemini-decision-2`, préversion du 2026-12-15), appelé par l'API Decisions de Google en **offre payante** (projet à facturation de niveau 1 ; l'offre gratuite sert à entraîner les modèles de Google), juge le pilote puis passe la calibration sur les 100 étiquettes humaines. Agrégats seulement : aucune question ni réponse ici.

## En bref

- **Accord de 97 %** avec les étiquettes humaines, IC 95 % [91,5 ; 99,0], au niveau de `mimo` (97 %) et sous `opus` (100 %).
- **Non admissible au sens strict** : biais Qwen de **+6,0 pts** pour un maximum de 5. Les trois désaccords tombent tous sur des réponses de modèles non Qwen (accord 100 % sur Qwen, 94 % sur les autres, n = 50 par groupe) : deux indulgences (juge vrai, humain faux) et une sévérité. Un désaccord de moins le rendait admissible ; l'écart repose sur 3 unités sur 100.
- **Le meilleur séparateur mesuré** : AUC 0,981, Brier 0,025, 10 réponses fausses refusées sur 12 au seuil de 0,5 (justesse équilibrée 0,911 ; 0,941 au meilleur seuil choisi après coup). Les modèles de décision locaux plafonnent à une AUC de 0,84 (Kev-4B).
- **Coût et vitesse** : 875 critères jugés en 35 s pour 0,0189 $, sans erreur ; coût projeté de la campagne complète 0,24 $, contre 4,68 $ pour `mimo` et 35,24 $ pour `opus`.

## Tableau

| Juge | Accord | Biais Qwen | AUC | Fausses refusées | Coût du pilote | Coût projeté | Admissible |
|---|---|---|---|---|---|---|---|
| `opus` | 100 % | 0,0 pt | — | — | 2,80 $ | 35,24 $ | oui |
| `mimo` | 97 % | +2,0 pts | — | — | 0,37 $ | 4,68 $ | oui |
| `gemini-decision` | 97 % | **+6,0 pts** | 0,981 | 10 / 12 | 0,019 $ | 0,24 $ | non (biais) |
| `kev-4b-q4` | 89 % | −2,0 pts | 0,835 | 2 / 12 | local | local | non (accord) |
| `d1-3b-q4` | 85 % | −6,0 pts | 0,763 | 0 / 12 | local | local | non (accord, biais) |

AUC et refus calculés par [`note_juge.py`](../decision-2-5b-20261215/note_juge.py) ; `opus` et `mimo` rendent un verdict sans probabilité. Seuils : accord ≥ 95 %, biais Qwen ≤ 5 pts (`calibrate --min-agreement 0.95 --max-qwen-bias 0.05`).

## Réserves

- **Nom de modèle non daté, préversion** : Google peut changer le modèle derrière `gemini-decision-2` ; sa doc demande de recaler les seuils d'une version à l'autre. Un rejeu (`gemini-decision-replay`) n'a pas été fait : la stabilité n'est pas mesurée.
- **Français non documenté** par Google ; le résultat ci-dessus est la seule mesure.
- **Petit échantillon** : 12 étiquettes fausses et 50 réponses par groupe ; le biais de +6 pts tient à 3 unités.

## Méthode

`judge --campaign pilot-20261017 --judge gemini-decision --max-cost-usd 1` (processus détaché, branche `feat/juge-gemini-decision` au commit `7e1f258`), puis `calibrate --campaign pilot-20261017 --min-agreement 0.95 --max-qwen-bias 0.05`. Le rapport de calibration de la campagne a été réécrit (version précédente gardée hors dépôt, sous `review/essai-gemini-decision/`).
