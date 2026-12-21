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

## Revue

### Passe 1 (2026-12-21, SHA revu ef4ee09, CI verte)

Base déjà à jour (`origin/main` 5beb9c7) : pas de rebase. CI d'ef4ee09 rouge sous Windows (`test_task_hash_stable_and_sensitive` : le `__pycache__` laissé par le chargement de `verify.py` dans `tests/samples/` était recopié, puis `mkdir` levait `FileExistsError`) ; correctif de test dans le commit de revue, CI verte jugée sur ce commit. Second avis (Haiku) repris point par point.

- **Important**, medium, CI — test dépendant de l'ordre d'exécution (voir ci-dessus). Corrigé : copie sans `__pycache__`, `mkdir(exist_ok=True)`.
- **Important**, high, second avis 1 — `compare_text` normalisait aussi l'attendu : `compare_text(b'abc', '"abc"')` et `compare_text(b'a\nb\n', 'a  \nb\n')` rendaient `reussi`. Corrigé : seule la sortie est normalisée, l'attendu est pris tel quel ; contrat § 3 précisé.
- **Important**, medium, second avis 2 — `validate_run` ne recoupait ni famille, ni niveau, ni identifiant (`family=code`, `level=1` acceptés). Corrigé : règles croisées communes avec `validate_task` (`_check_identity`, `kind_of_family`).
- **Important**, medium, second avis 3 — `additionalProperties: false` sur les lignes et le manifeste, contraire à REVIEW §1. Corrigé : `qb.agent_run/1`, `qb.agent_request/1`, `qb.agent_manifest/1` ignorent un champ inconnu ; `task.yaml` reste fermé (faute de frappe), motif consigné (choix 11, AD-21).
- **Important**, medium, second avis 4 — `ensure_manifest` écrivait un manifeste neuf à côté de `runs.jsonl`/`requests.jsonl` orphelins. Corrigé : `OrphanLinesError` (sous-classe de `ManifestMismatchError`).
- **Nit**, low, second avis 5 — motifs terminés par `$` (saut de ligne final accepté). Corrigé : `\Z`.
- **Nit**, low, second avis 6 — dossier `bureau/` de la racine privée ignoré en silence. Corrigé : refus (`TaskError`).
- **Nit**, low, second avis 7 — `verify.py` et données cachées absents de `package-data`. Corrigé : `agents/tasks/bureau/**/*` et `agents/tasks/code/**/*`, test sur les motifs.
- **Nit**, low, second avis 8 — nom de module d'adaptateur non contrôlé contre l'`id`. Rejeté : le critère d'acceptation 4 nomme `adapters/faux.py` ; la règle de nommage du contrat § 6 reste une convention, vérifiée en revue de 11.5 et 11.6.
- **Nit**, low, second avis 9 — `models` non triés dans le manifeste. Corrigé : tri par `id`.
- **Nit**, low, relecteur (complexité) — `output_tail` retirait un caractère à la fois en réencodant la queue (quadratique sur une sortie d'octets invalides). Corrigé : une seule coupe en octets.

### Passe 2 (2026-12-21, SHA revu a39bd7c, CI verte)

Base à jour (`origin/main` 5beb9c7) : pas de rebase. Relu `git diff ef4ee09 a39bd7c` et ses appelants (aucun appelant d'`ensure_manifest` d'`agents/` hors tests à ce stade).

- **Important**, medium, relecteur — régression du correctif de `compare_text` : l'attendu n'étant plus normalisé, une apostrophe attendue (« L'eau… », courante en français) rendait le motif `guillemets` inatteignable ; une sortie entourée de guillemets tombait en `echec` au lieu de `presque`, ce qui fausse le taux « presque » publié (décision A 3). Corrigé : une étape ne compte que si elle change la sortie, qui est alors comparée à l'attendu tel quel puis à l'attendu passé par les mêmes étapes ; un guillemet ou un espace attendu et absent reste un `echec` (tests de la passe 1 inchangés, `test_compare_text_apostrophe_in_expected`).
- **Nit**, low, relecteur — schémas ouverts à toute profondeur : un champ facultatif mal orthographié (`rewrite` pour `rewrites`) ou un champ de contenu (`prompt`) passe la validation. Rejeté : choix 11 consigné (REVIEW §1) ; les valeurs fermées (`enum`, motifs) restent contrôlées dans les sous-objets et tout champ de `blocking` entre dans la comparaison de reprise. Le garde « jamais de contenu » est à revoir dans la revue du relais (11.2).
- **Nit**, low, relecteur — recoupement famille/niveau/id dans `validate_run` : vérifié correct pour le code (`code-n2-01`, `N2`) ; le contrat ne définit pas de tâche piège à part. Aucun écart.
- **Nit**, low, relecteur — `OrphanLinesError` : dossier neuf ou dossier sans lignes accepté ; refus aussi sur un `runs.jsonl` vide (0 octet), sans conséquence tant que le runner écrit le manifeste avant toute ligne (à tenir en 11.4).
- **Nit**, low, relecteur — `package-data` : motifs limités à `agents/tasks/bureau|code` du paquet ; les tâches privées vivent sous `$QUALITY_BENCH_DATA`, hors paquet. Un `__pycache__` local y serait embarqué (sans contenu privé). Aucun correctif.

### Passe 3 (2026-12-21, SHA revu c2a981e, CI verte)

Base à jour (`origin/main` 5beb9c7) : pas de rebase. Relu `git diff a39bd7c c2a981e` ; cas limites exécutés (attendu avec guillemets ou espaces voulus, BOM + guillemets, sortie et attendu vides, CRLF).

- **Important**, medium, relecteur — classement non monotone de `compare_text`, contraire au contrat § 3 : comparer à l'attendu normalisé excusait un caractère attendu et absent dès que la sortie avait un autre défaut (`'"Leau"'` contre « L'eau » → `presque guillemets` alors que `Leau` → `echec` ; `x = 1 ` contre `  x = 1`, indentation Python perdue → `presque espaces`). Corrigé : la comparaison à l'attendu normalisé exige que la sortie, fins de ligne en `\n`, contienne l'attendu dans l'ordre (elle n'a fait qu'ajouter des espaces ou des guillemets) ; contrat § 3 précisé ; `test_compare_text_missing_expected_char_never_near` (4 cas, rouges avant le correctif) et `test_compare_text_extra_form_on_expected_with_quotes_and_spaces`.
- **Nit**, low, relecteur — `'abc'` contre `"abc"` (guillemets simples pour doubles) passe de `presque` à `echec` : conforme à la règle « guillemet attendu absent → `echec` ». Aucun correctif.
- **Nit**, low, relecteur — sortie `""` contre attendu vide → `presque guillemets`, `\r\n` contre vide → `presque fin_de_ligne`, vide contre vide → `reussi` : cohérent avec § 3. Aucun correctif.
