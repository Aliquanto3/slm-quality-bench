# Provenance de code-n1-03

- Dépôt : `Aliquanto3/agent-cost-kit`, https://github.com/Aliquanto3/agent-cost-kit
- Commit : `be134c6e790ad426bc72cdef8ed3b61cf02d322a` ; parent : `c5665d368e2b8c3a77401fc99b7a3e6de86d43fd`
- Licence : MIT (`LICENSE` du dépôt, copié à côté de ce fichier, hors `fixture/`)
- Niveau : N1

## Contenu

- `fixture/` : dépôt au parent, réduit aux fichiers utiles ; `pyproject.toml` minimal écrit pour
  la tâche (configuration de pytest seulement) ; `tests/test_retention.py` à la version du commit (test qui échoue, fourni).
- `hidden/` : tests du commit, jamais copiés dans le dossier de travail (aucun : le test du commit est fourni dans `fixture/`).
- `reference/` : solution de référence (fichiers source du commit), hors du dossier de travail ;
  sert à la preuve « référence → reussi » de `tests/test_agents_tasks_code.py`.
- Modifications des fichiers repris : tests/test_retention.py réduit aux tests de `retention.periode` et `retention.horizon` (imports de `bilan_tokens`, `mesurer_couts` et `test_mesurer_comparer` et tests qui les jouent retirés : modules de 120 Ko, hors sujet).

## Taille

Fixture : 5316 octets (3 fichiers) ; consigne : 1082 octets ;
estimation ≈ 1828 tokens (octets / 3,5).

Fichiers de `fixture/` : `pyproject.toml`, `scripts/retention.py`, `tests/test_retention.py`.
