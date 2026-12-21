# Provenance de code-n3-04

- Dépôt : `Aliquanto3/librarian-bench`, https://github.com/Aliquanto3/librarian-bench
- Commit : `94de848f0c0bb135add2b1fe98da4f00895cd7ca` ; parent : `760c97713697e01df65c2befc5e5171579e934ff`
- Licence : Apache-2.0 (`LICENSE` du dépôt, copié à côté de ce fichier, hors `fixture/`)
- Niveau : N3

## Contenu

- `fixture/` : dépôt au parent, réduit aux fichiers utiles ; `pyproject.toml` minimal écrit pour
  la tâche (configuration de pytest seulement).
- `hidden/` : tests du commit, jamais copiés dans le dossier de travail.
- `reference/` : solution de référence (fichiers source du commit), hors du dossier de travail ;
  sert à la preuve « référence → reussi » de `tests/test_agents_tasks_code.py`.
- Modifications des fichiers repris : src/wavelibrarian/config/experiment.py réduit à `Amount` et `Budget` (le reste du schéma de l'Expérience importe `ports/components`, hors sujet et trop gros).

## Taille

Fixture : 19634 octets (13 fichiers) ; consigne : 3570 octets ;
estimation ≈ 6630 tokens (octets / 3,5).

Fichiers de `fixture/` : `pyproject.toml`, `src/wavelibrarian/__init__.py`, `src/wavelibrarian/config/__init__.py`, `src/wavelibrarian/config/experiment.py`, `src/wavelibrarian/config/schemas.py`, `src/wavelibrarian/core/__init__.py`, `src/wavelibrarian/core/errors.py`, `src/wavelibrarian/core/ids.py`, `src/wavelibrarian/core/types.py`, `src/wavelibrarian/llm/__init__.py`, `src/wavelibrarian/ports/__init__.py`, `src/wavelibrarian/ports/gateway.py`, `tests/conftest.py`.
