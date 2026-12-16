# Story G — Juge Gemini Decision 2 (API Decisions de Google)

Piste décision (`docs/spec/fiche-piste-decision.md`), décision d'Anaël du 2026-12-16 : essayer
Gemini Decision 2 (`gemini-decision-2`, préversion sortie le 2026-12-15) comme juge, par l'offre
**payante** seulement (l'offre gratuite sert à améliorer les produits de Google, avec relecture
humaine possible : elle contaminerait le banc). Coût annoncé : 0,10 $ par million de tokens
d'entrée, sortie nulle. Doc : https://aistudio.google.com/docs/decisions-api.

## Contrat de Google (relevé le 2026-12-16)

    POST https://generativelanguage.googleapis.com/v1beta/decisions
    en-tête x-goog-api-key: <clé>
    {"model": "gemini-decision-2",
     "input": "<texte partagé>",
     "questions": {"c1": {"type": "noul", "instructions": "…",
                          "criteria": {"true_description": "…", "false_description": "…"}}}}
    → {"answers": {"c1": {"type": "noul", "noul": 0.99, "confidence": 0.99}},
       "usage": {"total_input_tokens": 100, "total_output_tokens": 0, "total_tokens": 100,
                 "input_tokens_by_modality": [...]}}

Clés de question : `[A-Za-z0-9_-]{1,64}` ; 1 à 1 000 questions ; contexte de 262 144 tokens.
Erreur de sécurité : statut 400, `{"error": {"code": "safety" | "prohibited_content" |
"blocklist" | "image_safety" | "content_blocked", "message": "…"}}`. Quota : 429
(`RESOURCE_EXHAUSTED`).

## Ce qui ne bouge pas

- Le contrat TypeSafe de `judge/systemone.py` et tous les juges existants : `config_hash` et
  `prompt_template_hash` inchangés (figer ceux d'aujourd'hui dans un test).
- Juge hébergé = juge cloud : questions privées refusées, `--max-cost-usd` obligatoire, pas de
  `machine.lock` (AD-12). Clé par l'environnement seulement (`api_key_env`).
- Seuil 0,5, groupement par génération, 64 questions au plus par requête.

## Ce qui change

1. `judges.yaml`, `kind: systemone` : clé facultative `api` (`typesafe` par défaut, ou
   `gemini`). Absente = `typesafe`, hachages inchangés. `api: gemini` exige `local: false`,
   `endpoint` https, `api_key_env`, `prices` ; il entre dans `config_hash`.
2. Dialecte `gemini` dans `judge/systemone.py` (pas de nouveau module si le code reste lisible ;
   sinon une petite classe sœur) : chemin `/v1beta/decisions`, en-tête `x-goog-api-key` au lieu
   de `Authorization: Bearer`, champ `input` au lieu de `state` (même texte, `systemone_state`),
   `criteria` en `true_description` / `false_description` (mêmes phrases que
   `SYSTEMONE_CRITERIA`), lecture de `usage.total_input_tokens` / `total_output_tokens`.
   `prompt_template_hash` distinct pour ce dialecte (les clés de critères diffèrent).
3. Identifiant de critère hors `[A-Za-z0-9_-]{1,64}` : clés de position (`q0`, `q1`…) dans la
   requête, remises sur les vrais identifiants à la lecture.
4. Statuts : 400 avec `error.code` de sécurité → échec de l'unité (`UnitError`, motif
   « bloqué par le filtre de sécurité de Google : <code> »), comme les autres 400 ; 429 et 5xx →
   essai à refaire ; 401, 403, 404 → arrêt de lancement (comme aujourd'hui).
5. Nouveau juge `gemini-decision` dans `judges.yaml` : `api: gemini`, endpoint
   `https://generativelanguage.googleapis.com`, modèle `gemini-decision-2`,
   `api_key_env: GEMINI_API_KEY`, prix 0,10 / 0 avec source et date, commentaire : offre payante
   obligatoire, préversion, nom de modèle non daté (Google peut le changer ; seuils à recaler
   d'une version à l'autre selon sa doc), français non documenté.
6. Doc : `docs/spec/juge-et-calibration.md` (juges hébergés), en-tête de `judges.yaml`.

## Critères d'acceptation

- Étant donné le juge `gemini-decision` et un faux serveur, quand on juge une génération de
  3 critères, alors une requête part sur `/v1beta/decisions` avec `x-goog-api-key`, `input`,
  `true_description` / `false_description`, et les verdicts, tokens et coût sont écrits.
- Étant donné une réponse 400 `{"error": {"code": "safety"}}`, quand on juge, alors les unités
  de la requête sont en `error` avec le motif de sécurité, sans arrêt du jugement.
- Étant donné un identifiant de critère `a.b`, quand on construit la requête, alors la clé
  envoyée est positionnelle et le verdict revient sur `a.b`.
- Étant donné une réponse avec `usage.total_input_tokens: 1000`, alors le coût vaut
  0,0001 $ et se répartit sur les lignes.
- Étant donné `api: gemini` avec `local: true` ou sans `api_key_env`, alors `ConfigError`.
- Les `config_hash` et `prompt_template_hash` des juges existants ne changent pas.

## Tests à réaligner

`tests/test_judge_config.py`, `tests/test_judge_systemone.py`, faux serveur de
`tests/` pour le contrat systemone.

## Revue

### Passe 1 (2026-12-16, SHA revu adab688, CI absente : branche non poussée, suite complète par la CI après push)

- Important · high · second avis · corrigé : clé Google invalide ou expirée = statut 400 (`API_KEY_INVALID`), traité en échec d'unité, la campagne entière finissait en lignes `error`. Désormais `JudgeLaunchError` (raison `API_KEY_INVALID`, ou message qui parle de clé d'API) ; sécurité reconnue aussi au format d'erreur standard de Google (`error.status`, `details[].reason`). Tests des deux formats et de la clé refusée.
- Important · medium · second avis · corrigé : réponse 200 sans `usage` lisible d'un juge hébergé = coût 0, plafond `--max-cost-usd` inopérant. Coût estimé par `estimate()`, avertissement au journal ; test (juge local inchangé, coût nul).
- Nit · medium · second avis · rejeté : prix de sortie à 0, conforme à la doc Google (`total_output_tokens` toujours 0) ; source et date gardées.
- Nit · low · second avis · corrigé avec le premier constat : codes de sécurité testés en chaînes seulement.
- Nit · low · second avis · rejeté : offre payante non vérifiable par le code ; `judges.yaml` et `juge-et-calibration.md` disent « offre payante obligatoire » et pourquoi.
- Nit · low · second avis · rejeté : 429 de quota journalier, arrêt code 1 après `max_attempts`, reprise par la même commande.
- Écarts du développeur, acceptés : clés de position pour toute la requête dès qu'un identifiant est invalide (plus simple, sans collision avec un vrai identifiant `qN`) ; `api: gemini` avec `server: llamacpp` refusé (cohérent : hébergé) ; contrat Google simulé par un `MockTransport` (frontière HTTP externe, conforme à REVIEW.md §5).
- Report : vérifier sur l'API réelle (clé payante) le format exact d'un blocage de sécurité et d'une clé refusée, et que `usage.total_input_tokens` est bien rendu.
- Complexité : 0 constat.

### Passe 2 (2026-12-16, SHA revu deb28f1, CI verte)

Relu : `aee25b8` (correctifs de la passe 1) et `deb28f1` (doc). Base à jour de `main` (15c8a15).

- Correctifs de la passe 1 tenus : 400 `API_KEY_INVALID` ou message de clé d'API → `JudgeLaunchError` avant la lecture du code de sécurité ; 400 ordinaire (`invalid_argument`, corps non JSON) reste un échec d'unité ; sécurité lue dans `error.code` en chaîne, `error.status` et `details[].reason`, sans casse ; dialecte TypeSafe ne lit jamais le code de Google (test). Coût estimé seulement si `not config.local` ; `llamacpp` exige `local: true` (config), donc toujours nul pour un juge local ; un juge hébergé a toujours `prices` et `chars_per_token`, `estimate()` ne peut pas échouer. L'avertissement ne porte que l'id du juge, le nom du champ et le coût : pas de clé. `config_hash` et hachages figés inchangés (aucune modification de config).
- Nit · low · relecteur · non corrigé : l'avertissement « usage illisible » part à chaque requête ; si Google ne rend jamais `usage`, le journal en reçoit un par ligne de génération. Sans impact sur le résultat ; à revoir avec le report sur l'API réelle.
- Nit · low · relecteur · non corrigé : la reconnaissance par « api key » dans le message est une heuristique de secours ; aucun message de 400 hors clé connu ne la déclenche.
- Complexité : 0 constat.
