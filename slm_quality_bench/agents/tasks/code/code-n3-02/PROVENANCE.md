# Provenance de code-n3-02

- Dépôt : `Aliquanto3/librarian-bench`, https://github.com/Aliquanto3/librarian-bench
- Commit : `aae51740d069cb4b8e20e27464140c4ea875e7ab` ; parent : `f83b806f448d7e8bc0afe7992de158d84f7436b4`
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

Fixture : 11626 octets (10 fichiers) ; consigne : 1890 octets ;
estimation ≈ 3862 tokens (octets / 3,5).

Fichiers de `fixture/` : `pyproject.toml`, `src/wavelibrarian/__init__.py`, `src/wavelibrarian/core/__init__.py`, `src/wavelibrarian/core/ids.py`, `src/wavelibrarian/stats/__init__.py`, `src/wavelibrarian/stats/appariement.py`, `src/wavelibrarian/stats/bootstrap.py`, `src/wavelibrarian/stats/mcnemar.py`, `src/wavelibrarian/stats/pareto.py`, `tests/unit/stats/test_bootstrap_mcnemar_pareto.py`.
