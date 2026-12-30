# Story I — Juge `opus-5-6` étalonné contre `opus` (Opus 5.5)

Demande d'Anaël du 2026-12-26 : passer le juge du banc de qualité de Claude Opus 5.5 à Claude
Opus 5.6, sorti le 2026-12-21. D'après la documentation d'Anthropic (page du modèle et guide de
migration, relevés le 2026-12-26), le prix est le même : 4 $ en entrée et 20 $ en sortie par
million de tokens, −50 % en Message Batches. Les réglages de réflexion adaptative et d'effort
restent valables. Le juge change, mais les campagnes passées restent comparables : on **ajoute**
un juge et on l'étalonne, sans modifier `opus`.

## Ce qui ne bouge pas

- `opus`, `opus-replay*`, `opus-rationale`, `haiku*`, `mimo` : entrées, gabarits, `config_hash`
  et `prompt_template_hash` inchangés. Les tests qui figent ces hachages restent verts sans
  retouche.
- Les dossiers `judgment-opus*` existants ne sont jamais réécrits.
- Juge cloud : questions privées refusées avant tout envoi (`check_private`, AD-15),
  `--max-cost-usd` respecté, lots et reprise (AD-12, AD-16) inchangés.
- `opus` reste le juge des campagnes tant qu'Anaël n'a pas tranché sur les chiffres de la
  section « Mesure ».

## Choix techniques (consignés, non soumis à arbitrage)

1. **Deux entrées dans `judges.yaml` :** `opus-5-6`, qui reprend les réglages d'`opus` (kind
   `anthropic_batch`, effort medium, réflexion adaptative, `max_tokens` 8192, lots de 100) avec
   `model: claude-opus-5-6`, et son alias de rejeu `opus-5-6-replay`. Les prix sont relevés sur la
   page de prix, datés. Un test vérifie que tout réglage autre que `model` est égal à celui
   d'`opus`.
2. **Jury paramétrable dans `calibrate`** : une option `--jury <id,id,…>` (par défaut
   `DEFAULT_JURY`, inchangé) pour mettre `opus-5-6` dans le rapport d'étalonnage à côté d'`opus`.
   La sortie par défaut reste identique, octet pour octet, sur les fixtures existantes.
3. **Refus du modèle :** Opus 5.6 peut refuser davantage dans certains domaines, dont le
   développement de modèles d'IA (`stop_reason: "refusal"`). Un refus devient une unité non
   jugée, comptée à part dans le manifeste et dans le rapport. On ne le compte jamais comme un
   verdict faux.
4. **Conservation des données :** Opus 5.6 exige la conservation de 30 jours par Anthropic,
   sauf pour une organisation éligible à la conservation zéro. Une erreur 400 de ce type arrête
   le lot avec un message clair, sans réessai.

## Critères d'acceptation

- Étant donné `judges.yaml`, quand on charge `opus-5-6`, alors son modèle est `claude-opus-5-6`
  et ses autres réglages sont ceux d'`opus`, et les hachages d'`opus` restent ceux figés dans les
  tests.
- Étant donné une réponse simulée `stop_reason: "refusal"`, quand le juge écrit l'unité, alors
  elle est marquée refusée (sans verdict) et le manifeste compte les refus.
- Étant donné `calibrate --jury opus,opus-5-6`, quand le rapport est construit sur les fixtures,
  alors les deux juges y figurent avec leur accord avec les étiquettes humaines, et
  `calibrate` sans `--jury` produit la même sortie qu'avant.
- Aucun appel réseau dans les tests (faux client, AD des tests).

## Mesure (après fusion, par l'orchestrateur, avec l'accord d'Anaël pour la dépense)

1. `judge --campaign <campagne de calibration> --judge opus-5-6 --max-cost-usd <plafond>` sur les
   unités déjà jugées par `opus`, en processus détaché. Le plafond est estimé avant l'envoi.
2. `calibrate --campaign <c> --jury opus,opus-5-6` : accord de chacun avec les étiquettes
   d'Anaël, accord entre les deux juges, taux de refus et coût réel.
3. Règle de bascule proposée à Anaël : basculer si `opus-5-6` atteint un accord avec les
   étiquettes au moins égal à celui d'`opus`, avec au plus 1 % de refus. La bascule elle-même
   (juge des campagnes à venir) reste sa décision.

## Fichiers

`slm_quality_bench/judges.yaml`, `slm_quality_bench/judge/` (traitement du refus),
`slm_quality_bench/report/calibration.py` (`--jury`), tests associés. Documentation : ligne dans
`docs/deferred-work.md` si la bascule est reportée.

## Aiguillage

Besoin moyen et multi-couches (configuration, juge, rapport) : `dev-story` → `second-avis` →
`reviewer`. Indépendant de la piste décision, peut avancer en parallèle de la relecture 8.3.
