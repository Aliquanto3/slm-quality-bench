# Provenance de code-n3-01

- Dépôt : `Aliquanto3/librarian-bench`, https://github.com/Aliquanto3/librarian-bench
- Commit : `f83b806f448d7e8bc0afe7992de158d84f7436b4` ; parent : `8b30f60b636f0ad03e5eb1bc9b3cfcae5801450d`
- Licence : Apache-2.0 (`LICENSE` du dépôt, copié à côté de ce fichier, hors `fixture/`)
- Niveau : N3

## Contenu

- `fixture/` : dépôt au parent, réduit aux fichiers utiles ; `pyproject.toml` minimal écrit pour
  la tâche (configuration de pytest seulement).
- `hidden/` : tests du commit, jamais copiés dans le dossier de travail.
- `reference/` : solution de référence (fichiers source du commit), hors du dossier de travail ;
  sert à la preuve « référence → reussi » de `tests/test_agents_tasks_code.py`.
- Modifications des fichiers repris : aucune

## Taille

Fixture : 2768 octets (5 fichiers) ; consigne : 2914 octets ;
estimation ≈ 1623 tokens (octets / 3,5).

Fichiers de `fixture/` : `pyproject.toml`, `src/wavelibrarian/__init__.py`, `src/wavelibrarian/stats/__init__.py`, `src/wavelibrarian/stats/kappa.py`, `tests/unit/stats/test_kappa.py`.
